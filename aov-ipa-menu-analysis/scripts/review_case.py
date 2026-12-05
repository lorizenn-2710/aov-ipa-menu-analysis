#!/usr/bin/env python3
"""Produce a scoped evidence/acceptance review. Always read-only for the IPA.

prepare_rebuild checks input eligibility; it never builds, signs or installs.
Current user requests and authorization must be assessed by the calling agent,
not inferred from historical manifests, runtime reports, or this tool's output.
"""

import argparse
import json
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from xml.parsers.expat import ExpatError

import analyze_variants as variants
import audit_installation as installation_auditor
import inspect_ipa_menu as inspector
from report_io import publish_json
import validate_package


MODES = ('research', 'diagnose', 'prepare_rebuild')
REMEDIATIONS = {
    'code_page_hash_mismatch': 'Review the modified member and resign with an appropriate supported signing workflow; do not alter stored hashes to suppress the mismatch.',
    'signature_special_slot_mismatch': 'Check the changed plist/resource/entitlement material and regenerate the signature using the signing tool.',
    'signature_sealed_material_missing': 'Restore the expected bundle material or produce a consistent build before signing.',
    'profile_app_identifier_mismatch': 'Check the bundle ID and intended provisioning profile before signing.',
    'signed_app_identifier_bundle_mismatch': 'Correct the signing configuration so the signed app identifier belongs to this bundle.',
    'signed_entitlement_profile_mismatch': 'Compare the requested capability with the profile allowlist; do not remove unrelated entitlements blindly.',
    'binary_minimum_os_exceeds_target': 'Use a device OS/build combination that supports the declared binary requirement.',
    'minimum_os_exceeds_target': 'Use a compatible OS/build rather than changing only the plist declaration.',
    'non_device_build_platform': 'Obtain or build the correct device-platform executable.',
    'main_executable_missing': 'Correct the bundle structure or executable entry from a complete source.',
}


def source_digest(report):
    if not isinstance(report, dict) or not isinstance(report.get('source'), dict):
        raise ValueError('Report is missing its source identity')
    value = report['source'].get('sha256')
    if not isinstance(value, str) or re.fullmatch('[0-9a-f]{64}', value) is None:
        raise ValueError('Report source SHA-256 is invalid')
    return value


def evaluate(discovery, installation, mode, *, expected_source_sha256=None):
    """Summarize freshly produced reports; no historical validation booleans."""
    if mode not in MODES:
        raise ValueError('Unsupported review mode')
    sha = source_digest(discovery)
    if discovery.get('tool') != 'ipa-variant-discovery' or discovery.get('schema_version') != 1:
        raise ValueError('Expected a discovery report')
    if installation is not None:
        if installation.get('tool') != 'ipa-installation-auditor' or installation.get('schema_version') != 1:
            raise ValueError('Expected an installation audit')
        if source_digest(installation) != sha:
            raise ValueError('Discovery and audit describe different source hashes')
        if discovery['source'].get('app_root') != installation.get('app', {}).get('root'):
            raise ValueError('Discovery and audit describe different selected app roots')
    if mode != 'research' and installation is None:
        raise ValueError('Selected mode requires an installation audit')
    if expected_source_sha256 is not None and not isinstance(expected_source_sha256, str):
        raise ValueError('Expected source SHA-256 is invalid')
    expected = expected_source_sha256.lower() if expected_source_sha256 else None
    if expected is not None and re.fullmatch('[0-9a-f]{64}', expected) is None:
        raise ValueError('Expected source SHA-256 is invalid')
    identity_matches = expected is None or sha == expected
    components = discovery.get('components')
    if not isinstance(components, list):
        raise ValueError('Discovery component list is missing')
    slices = [item for component in components for item in component.get('slices', [])]
    unsupported = sum(item.get('status') != 'parsed' for item in slices)
    unsupported += sum(not component.get('slices') for component in components)
    incomplete_metadata = sum(item.get('status') == 'parsed' and
                              not variants.metadata_complete(item['objc_metadata']) for item in slices)
    candidates = discovery.get('candidate_members', [])
    audit_findings = installation.get('findings', []) if installation is not None else []
    static_errors = [item for item in audit_findings if item.get('severity') == 'error']
    matrix = []
    def requirement(name, status, scope, evidence):
        matrix.append({'requirement': name, 'status': status, 'scope': scope, 'evidence': evidence})
    requirement('observed_source_identified', 'verified_static', 'current_archive', {'sha256': sha})
    requirement('matches_user_expected_source', 'verified_static' if expected and identity_matches else
                'failed' if expected else 'unverified', 'optional_explicit_hash_pin', {'expected_sha256': expected})
    requirement('archive_crc', 'verified_static' if discovery.get('archive', {}).get('crc') == 'passed' else 'failed',
                'archive_bytes', {'crc': discovery.get('archive', {}).get('crc')})
    requirement('binary_and_metadata_coverage', 'partially_verified' if unsupported or incomplete_metadata or not components else 'verified_static',
                'supported_slices_and_selected_objc_metadata_only',
                {'components': len(components), 'unsupported_slices_or_components': unsupported,
                 'incomplete_metadata_slices': incomplete_metadata})
    requirement('menu_candidate_discovery', 'verified_static' if candidates else 'unverified',
                'metadata_candidates_not_execution_proof', {'candidate_members': candidates})
    requirement('installation_static_audit', 'verified_static' if installation is not None else 'not_applicable',
                'bounded_linux_diagnostics', {'finding_count': len(audit_findings) if installation is not None else None})
    requirement('no_detected_static_installation_errors', 'failed' if static_errors else 'verified_static' if installation is not None else 'not_applicable',
                'checked_material_only_not_installability', {'error_codes': sorted({f['code'] for f in static_errors})})
    requirement('cms_certificate_and_device_trust', 'unverified', 'not_implemented_by_these_tools', None)
    for name in ('menu_opening_current_device', 'menu_features_individually_validated',
                 'game_login_current_device', 'network_behavior_current_device'):
        requirement(name, 'unverified', 'requires_current_device_evidence', None)
    requirement('ipa_artifact_created', 'unverified' if mode == 'prepare_rebuild' else 'not_applicable',
                'review_tool_never_builds_an_ipa', None)
    eligible = (identity_matches and discovery.get('archive', {}).get('crc') == 'passed' and
                discovery.get('compatibility', {}).get('primary_rebuilder_supported_input') is True)
    if not identity_matches:
        verdict = 'intended_source_mismatch_stop_before_modification'
    elif mode == 'prepare_rebuild':
        verdict = 'exact_primary_input_verified_for_separate_rebuild_step' if eligible else 'new_source_needs_its_own_code_review'
    elif mode == 'diagnose':
        verdict = 'static_issues_identified_device_cause_not_proven' if static_errors else 'no_proven_installation_cause_in_checked_scope'
    else:
        verdict = 'static_research_report_with_explicit_limits'
    issues = [{'code': f['code'], 'member': f.get('member'), 'severity': f['severity'],
               'evidence_scope': 'static_audit',
               'next_check': REMEDIATIONS.get(f['code'], 'Review the documented scope and current evidence before deciding a change.')}
              for f in audit_findings]
    return {'schema_version': 1, 'tool': 'ipa-case-review', 'mode': mode,
            'source': discovery['source'], 'verdict': verdict, 'acceptance_matrix': matrix,
            'issue_register': issues,
            'input_eligibility': {'exact_primary_rebuild_input_verified': eligible,
                                  'only_relevant_to_prepare_rebuild_mode': True,
                                  'current_request_and_authorization_still_required': True},
            'completion': {'static_review_finished': True, 'ipa_created_by_this_tool': False,
                           'current_device_behavior_verified': False, 'whole_rebuild_and_runtime_goal_complete': False},
            'actions': {'ipa_modified': False, 'signing_or_installation_performed': False,
                        'authorization_inferred_from_historical_files': False,
                        'mutation_step_automatically_started': False},
            'decision_record': [
                {'decision': 'mode', 'basis': 'explicit_current_invocation', 'value': mode},
                {'decision': 'target_identity', 'basis': 'fresh_source_hash', 'value': sha},
                {'decision': 'component_selection', 'basis': 'metadata_candidates_need_current_code_review', 'value': candidates},
                {'decision': 'completion_scope', 'basis': 'static_evidence_does_not_prove_device_behavior', 'value': verdict},
            ],
            'limits': ['Historical user reports and validation flags are not evidence for a new run or source.',
                       'The calling agent must resolve the current request mode and authorized scope; this read-only report grants no authority.',
                       'Partial/unsupported evidence and unmet behavior requirements remain explicit.']}


def review(path, mode, *, app_root=None, ios_version=None, install_log=None, expected_source_sha256=None):
    if mode not in MODES:
        raise ValueError('Unsupported review mode')
    root = Path(__file__).resolve().parents[1]
    package = validate_package.verify(root)
    if not package['valid']:
        raise ValueError('Skill package inventory/hash validation failed')
    manifest = json.loads((root / 'references/evidence-manifest.json').read_text())
    discovery = variants.scan(path, manifest, app_root)
    audit = (installation_auditor.audit(path, app_root, ios_version, install_log)
             if mode in {'diagnose', 'prepare_rebuild'} else None)
    report = evaluate(discovery, audit, mode, expected_source_sha256=expected_source_sha256)
    # Detect an archive changed between the two stages or during the last stage.
    if inspector.file_hash(path) != report['source']['sha256']:
        raise ValueError('Input changed during review; findings cannot be combined')
    report['package_validation'] = {'inventory_and_hashes': 'matched',
                                   'package_revision': manifest.get('package_revision'),
                                   'package_origin_or_historical_assertions_reverified': False}
    report['discovery'] = discovery
    if audit is not None:
        report['installation_audit'] = audit
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ipa', type=Path, required=True)
    parser.add_argument('--mode', required=True, choices=MODES)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--app-root')
    parser.add_argument('--ios-version')
    parser.add_argument('--install-log', type=Path)
    parser.add_argument('--expected-source-sha256')
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise FileExistsError('Report destination already exists')
        if args.mode == 'research' and (args.ios_version or args.install_log):
            raise ValueError('Installation target/log options require diagnose or prepare_rebuild mode')
        report = review(args.ipa.resolve(strict=True), args.mode, app_root=args.app_root,
                        ios_version=args.ios_version, install_log=args.install_log,
                        expected_source_sha256=args.expected_source_sha256)
        publish_json(args.output, report)
        print(json.dumps({'report': str(args.output.resolve()), 'mode': args.mode,
                          'verdict': report['verdict'], 'completion': report['completion']}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zlib.error, zipfile.BadZipFile, struct.error, ExpatError) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
