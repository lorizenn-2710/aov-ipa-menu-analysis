#!/usr/bin/env python3
"""Read-only packaging, signature-hash and provisioning diagnostics for an IPA.

Never signs, patches, installs or executes code. Does not verify CMS trust or
promise installation success. Profile/entitlement values are not dumped.
"""

import argparse
import hashlib
import json
import plistlib
import posixpath
import re
import struct
import sys
import unicodedata
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from xml.parsers.expat import ExpatError

import analyze_variants as variants
import inspect_ipa_menu as inspector
import profile_checks
import signature_checks
from report_io import publish_json


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{1,3}(?:\.\d{1,3}){0,2}', value):
        return None
    result = tuple(int(n) for n in value.split('.'))
    return result + (0,) * (3 - len(result))


def commands(image):
    """Use validated Mach64 headers; only read installation-relevant commands."""
    macho = inspector.Mach64(image, 0, len(image), parse_functions=False)
    signatures, rpaths, platforms = [], [], []
    cursor = 32
    for _ in range(macho.unpack('I', 16)[0]):
        kind, size = macho.unpack('II', cursor)
        if kind == 0x1d:
            if size < 16:
                raise ValueError('Truncated code-signature command')
            offset, length = macho.unpack('II', cursor + 8)
            inspector.checked_region(image, offset, length)
            signatures.append((offset, length))
        elif kind == 0x8000001c:
            if size < 12:
                raise ValueError('Truncated rpath command')
            at, = macho.unpack('I', cursor + 8)
            if not 12 <= at < size:
                raise ValueError('Invalid rpath string offset')
            rpaths.append(macho.cstring(cursor + at, min(1024, size - at)))
        elif kind == 0x32:
            if size < 24:
                raise ValueError('Truncated build-version command')
            platform, minimum = macho.unpack('II', cursor + 8)
            platforms.append({'platform': platform, 'minimum_os': f'{minimum >> 16}.{minimum >> 8 & 255}.{minimum & 255}',
                              'source_load_command': 'LC_BUILD_VERSION'})
        elif kind == 0x25:
            if size < 16:
                raise ValueError('Truncated minimum-iPhoneOS-version command')
            minimum, = macho.unpack('I', cursor + 8)
            platforms.append({'platform': 2, 'minimum_os': f'{minimum >> 16}.{minimum >> 8 & 255}.{minimum & 255}',
                              'source_load_command': 'LC_VERSION_MIN_IPHONEOS'})
        cursor += size
    if len(signatures) > 1:
        raise ValueError('Ambiguous multiple code-signature commands')
    return macho, signatures, rpaths, platforms


def expand_path(value, member, app_root):
    if value == '@loader_path' or value.startswith('@loader_path/'):
        return posixpath.normpath(posixpath.dirname(member) + value[len('@loader_path'):])
    if value == '@executable_path' or value.startswith('@executable_path/'):
        return posixpath.normpath(app_root + value[len('@executable_path'):])
    return None


def dependency_checks(dependencies, rpaths, member, app_root, names):
    result = []
    for dependency in dependencies:
        if dependency.startswith(('/System/Library/', '/usr/lib/')):
            result.append({'dependency': dependency, 'status': 'system_path_not_verified_on_linux'})
            continue
        if dependency.startswith('@rpath/'):
            candidates = [expand_path(path, owner, app_root) for path, owner in rpaths]
            candidates = list(dict.fromkeys(posixpath.normpath(path + '/' + dependency[7:])
                                           for path in candidates if path))
            present = [p for p in candidates if p in names]
            result.append({'dependency': dependency, 'status': 'candidate_present' if present else 'unresolved_rpath',
                           'candidate_count': len(present), 'runtime_loader_resolution_verified': False})
        else:
            path = expand_path(dependency, member, app_root)
            result.append({'dependency': dependency, 'status': ('present' if path in names else 'missing_direct_member') if path else 'external_or_unhandled_path'})
    return result


def log_hints(text):
    patterns = [
        ('entitlement_rejection', 'installation', r'0xe8008016|entitlements?.{0,80}(?:not supported|do not match|not permitted)'),
        ('profile_not_found', 'installation', r'valid provisioning profile.{0,80}(?:not found|missing)'),
        ('signature_verification', 'installation_or_launch', r'failed to verify code signature|namespace codesigning'),
        ('dyld_dependency', 'launch', r'library not loaded:|namespace dyld'),
        ('memory_exception', 'runtime', r'exc_bad_access|sigsegv'),
        ('network_ui', 'runtime', r'connect timeout|no internet connection|network error'),
    ]
    return [{'category': name, 'stage': stage, 'evidence': 'literal_pattern_in_user_log',
             'root_cause_proven': False} for name, stage, pattern in patterns if re.search(pattern, text, re.I)]


def audit(path, app_root=None, ios_version=None, install_log=None):
    if ios_version is not None and version(ios_version) is None:
        raise ValueError('iOS version must contain one to three numeric components')
    result = {'schema_version': 1, 'tool': 'ipa-installation-auditor',
              'source': {'name': path.name, 'sha256': inspector.file_hash(path)},
              'components': [], 'findings': [], 'installation_acceptance': 'not_determined',
              'ios_runtime_tested': False, 'cryptographic_cms_trust_verified': False,
              'privacy': 'No UDIDs, profile names/UUIDs, team values, certificate blobs or raw entitlement payloads emitted.'}
    finding_keys = set()
    def finding(code, member=None, severity='warning'):
        key = (code, member, severity)
        if key not in finding_keys:
            finding_keys.add(key)
            result['findings'].append({'code': code, 'member': member, 'severity': severity})
    with zipfile.ZipFile(path) as z:
        entries = z.infolist()
        if len(entries) > inspector.MAX_ENTRIES or sum(e.file_size for e in entries) > inspector.MAX_TOTAL:
            raise ValueError('Archive exceeds analysis limits')
        names = [i.filename for i in entries]
        if len(names) != len(set(names)) or any(not inspector.safe_member_name(n) for n in names):
            raise ValueError('Duplicate or unsafe ZIP paths')
        normalized = [unicodedata.normalize('NFC', n.rstrip('/')).casefold() for n in names]
        if len(normalized) != len(set(normalized)):
            raise ValueError('Case or Unicode-normalization path collision')
        for entry in entries:
            if entry.flag_bits & 1 or entry.file_size > inspector.MAX_MEMBER:
                raise ValueError('Encrypted or oversized archive member')
            if entry.file_size > 1024**2 and entry.file_size / max(entry.compress_size, 1) > 1000:
                raise ValueError('Archive compression ratio exceeds analysis limit')
        roots = [n.rsplit('/', 1)[0] for n in names if len(PurePosixPath(n).parts) == 3
                 and n.startswith('Payload/') and n.endswith('.app/Info.plist')]
        if app_root is None:
            if len(roots) != 1:
                raise ValueError('Select a top-level app with --app-root')
            app_root = roots[0]
        if app_root not in roots:
            raise ValueError('Selected top-level app does not exist')
        if z.testzip() is not None:
            raise ValueError('ZIP CRC validation failed')
        result['archive'] = {'crc': 'passed', 'entries': len(entries)}
        def read(name, limit=inspector.MAX_MEMBER):
            return inspector.bounded_zip_read(z, z.getinfo(name), limit)
        info = plistlib.loads(read(app_root + '/Info.plist', 1024**2))
        if not isinstance(info, dict):
            raise ValueError('App Info.plist is not a dictionary')
        bundle = info.get('CFBundleIdentifier')
        executable = info.get('CFBundleExecutable')
        if not isinstance(executable, str) or executable in {'', '.', '..'} or '/' in executable or '\\' in executable:
            raise ValueError('Invalid CFBundleExecutable')
        main_member = app_root + '/' + executable
        result['app'] = {'root': app_root, 'bundle_id': bundle if isinstance(bundle, str) else None,
                         'minimum_os': info.get('MinimumOSVersion') if version(info.get('MinimumOSVersion')) else None,
                         'target_ios_version': ios_version}
        if ios_version and version(info.get('MinimumOSVersion')) and version(ios_version) < version(info['MinimumOSVersion']):
            finding('minimum_os_exceeds_target', main_member, 'error')
        if main_member not in names:
            finding('main_executable_missing', main_member, 'error')
        names_set = set(names)
        # Each app/extension is a separate process root. Never resolve an
        # extension using its host app's executable path or rpath stack.
        process_roots = {app_root}
        for name in names:
            if name.startswith(app_root + '/'):
                parts = PurePosixPath(name).parts[:-1]
                for index, part in enumerate(parts):
                    if part.endswith(('.app', '.appex')):
                        process_roots.add('/'.join(parts[:index + 1]))
        process_info = {app_root: info}
        process_executables = {app_root: main_member}
        for root in sorted(process_roots - {app_root}):
            try:
                nested = plistlib.loads(read(root + '/Info.plist', 1024**2))
                name = nested.get('CFBundleExecutable') if isinstance(nested, dict) else None
                if not isinstance(name, str) or name in {'', '.', '..'} or '/' in name or '\\' in name:
                    raise ValueError('Invalid process executable')
                process_info[root] = nested
                process_executables[root] = root + '/' + name
                if process_executables[root] not in names_set:
                    finding('process_executable_missing', process_executables[root], 'error')
            except (KeyError, ValueError, ExpatError):
                finding('process_info_not_verified', root)
        process_rpaths = {}
        for root, executable_member in process_executables.items():
            if executable_member not in names_set:
                continue
            executable_entry = z.getinfo(executable_member)
            if (executable_entry.external_attr >> 16) & 0o170000 == 0o120000:
                continue
            executable_data = read(executable_member)
            try:
                for base, size in inspector.macho_slices(executable_data):
                    try:
                        macho, _, paths, _ = commands(memoryview(executable_data)[base:base + size])
                        key = (root, macho.cpu, macho.subtype)
                        # Duplicate architecture records are ambiguous; merging
                        # their rpaths could invent a valid loader candidate.
                        if key in process_rpaths:
                            process_rpaths[key] = []
                            finding('duplicate_process_architecture', executable_member)
                        else:
                            process_rpaths[key] = [(p, executable_member) for p in paths]
                    except (ValueError, struct.error):
                        continue
            except ValueError:
                finding('process_executable_not_supported_macho', executable_member, 'error')
            del executable_data
        total_bytes = 0
        signed_slices = {root: [] for root in process_roots}
        for entry in entries:
            member = entry.filename
            if entry.is_dir() or not member.startswith(app_root + '/'):
                continue
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                finding('symlink_member_not_followed', member)
                continue
            with z.open(entry) as stream:
                magic = stream.read(4)
            if magic not in variants.MAGICS:
                continue
            total_bytes += entry.file_size
            if total_bytes > variants.MAX_BINARY_TOTAL or len(result['components']) >= variants.MAX_COMPONENTS:
                raise ValueError('Mach-O analysis budget exceeded')
            data = read(member)
            component = {'member': member, 'sha256': hashlib.sha256(data).hexdigest(), 'slices': []}
            try:
                slices = inspector.macho_slices(data)
            except ValueError as error:
                component['status'] = 'unsupported'
                component['reason'] = str(error)
                finding('component_not_verified', member)
                slices = []
            bundle_root = member.rsplit('/', 1)[0]
            external = {}
            if bundle_root.endswith(('.app', '.appex', '.framework')):
                for slot, suffix in [(1, '/Info.plist'), (3, '/_CodeSignature/CodeResources')]:
                    external[slot] = None  # The archive was checked: known missing.
                    if bundle_root + suffix in names_set:
                        external[slot] = read(bundle_root + suffix, 8 * 1024**2)
            process_root = max((root for root in process_roots if member.startswith(root + '/')), key=len)
            for base, size in slices:
                item = {'slice_file_offset': hex(base)}
                signed_slice = {'member': member, 'slice_file_offset': hex(base),
                                'entitlements_status': 'not_verified', 'entitlements': None}
                try:
                    image = memoryview(data)[base:base + size]
                    macho, signs, paths, platforms = commands(image)
                    signed_slice.update(cpu_type=macho.cpu, cpu_subtype=macho.subtype)
                    inherited_rpaths = process_rpaths.get((process_root, macho.cpu, macho.subtype), [])
                    item.update(cpu_type=macho.cpu, cpu_subtype=macho.subtype, platforms=platforms,
                                process_root=process_root,
                                dependencies=dependency_checks(macho.dependencies,
                                    [(p, member) for p in paths] + inherited_rpaths,
                                    member, process_root, names_set))
                    if any(p['platform'] in {1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12} for p in platforms):
                        finding('non_device_build_platform', member)
                    if any(p['platform'] not in set(range(1, 13)) for p in platforms):
                        finding('build_platform_not_verified', member)
                    if ios_version and any(version(p['minimum_os']) > version(ios_version) for p in platforms if p['platform'] == 2):
                        finding('binary_minimum_os_exceeds_target', member, 'error')
                    if not signs:
                        item['signature'] = {'status': 'absent', 'cms_trust_verified': False}
                        signed_slice['entitlements_status'] = 'signature_absent'
                        finding('embedded_code_signature_absent', member)
                    else:
                        sig, entitlements = signature_checks.inspect_signature(image, *signs[0], external,
                            encrypted=any(e['cryptid'] for e in macho.encryption))
                        item['signature'] = sig
                        if not sig['code_directories']:
                            finding('code_directory_absent_or_unsupported', member)
                        if not sig['cms_blob_present']:
                            finding('cms_signer_authentication_not_present', member)
                        signed_slice.update(entitlements=entitlements,
                                            entitlements_status=sig['entitlements_status'])
                        for cd in sig['code_directories']:
                            if cd.get('unsigned_pre_signature_bytes', 0):
                                finding('unsigned_pre_signature_coverage_gap', member)
                            if cd.get('page_hash_status') == 'mismatch':
                                finding('code_page_hash_mismatch', member, 'error')
                            if any(s['status'] == 'mismatch' for s in cd.get('special_slots', [])):
                                finding('signature_special_slot_mismatch', member, 'error')
                            if any(s['status'] == 'missing' for s in cd.get('special_slots', [])):
                                finding('signature_sealed_material_missing', member, 'error')
                            if any(s['status'] == 'not_supplied' for s in cd.get('special_slots', [])):
                                finding('signature_external_material_not_verified', member)
                            if cd.get('status') == 'unsupported':
                                finding('code_directory_layout_not_verified', member)
                            if 5 in [s['slot'] for s in cd.get('special_slots', []) if s['status'] not in {'not_sealed'}] and not sig['der_entitlement_blob_present']:
                                finding('legacy_entitlements_without_der_blob', member)
                    item['status'] = 'inspected'
                except (ValueError, struct.error) as error:
                    item.update(status='unsupported', reason=str(error))
                    finding('component_slice_not_verified', member)
                if member == process_executables.get(process_root):
                    signed_slices[process_root].append(signed_slice)
                component['slices'].append(item)
            result['components'].append(component)
        result['provisioning_by_process'] = []
        for root in sorted(process_roots):
            profile_member = root + '/embedded.mobileprovision'
            process_bundle = process_info.get(root, {}).get('CFBundleIdentifier')
            process_bundle = process_bundle if isinstance(process_bundle, str) else ''
            profile = None
            if profile_member in names_set:
                try:
                    profile = profile_checks.decode_profile(read(profile_member, 8 * 1024**2))
                    summary = profile_checks.summarize_profile(profile, process_bundle, None)
                    if summary.get('expired') is True:
                        finding('embedded_profile_expired', profile_member, 'error')
                    if summary.get('app_identifier_matches_bundle') is False:
                        finding('profile_app_identifier_mismatch', profile_member)
                except ValueError as error:
                    summary = {'status': 'unsupported', 'reason': str(error), 'cms_signature_verified': False}
            else:
                summary = {'status': 'absent', 'note': 'Absence alone does not classify distribution or prove failure.'}
            checks_by_slice = []
            available = []
            for signed in signed_slices[root]:
                # Copy only public metadata. The internal raw plist is never
                # attached to any report object, including failure branches.
                entry = {k: signed[k] for k in ('member', 'slice_file_offset', 'cpu_type',
                         'cpu_subtype', 'entitlements_status') if k in signed}
                entry['entitlement_checks'] = {}
                entry['signed_app_identifier_matches_bundle'] = None
                if signed['entitlements'] is not None:
                    available.append(signed['entitlements'])
                    signed_summary = profile_checks.summarize_profile(
                        profile if profile is not None else {}, process_bundle, signed['entitlements'])
                    entry['signed_app_identifier_matches_bundle'] = signed_summary['signed_app_identifier_matches_bundle']
                    if entry['signed_app_identifier_matches_bundle'] is False:
                        finding('signed_app_identifier_bundle_mismatch', signed['member'])
                    if profile is not None:
                        entry['entitlement_checks'] = signed_summary['entitlement_checks']
                        if any(c['status'] in {'mismatch', 'missing_profile_entitlement'}
                               for c in entry['entitlement_checks'].values()):
                            finding('signed_entitlement_profile_mismatch', signed['member'])
                checks_by_slice.append(entry)
            conflict = len(available) > 1 and any(value != available[0] for value in available[1:])
            if conflict:
                finding('signed_entitlements_differ_across_slices', process_executables.get(root, root))
            summary['signed_entitlements_checks_by_slice'] = checks_by_slice
            summary['signed_entitlements_comparison'] = ('conflict' if conflict else
                'consistent_parsed_values' if available and len(available) == len(signed_slices[root]) else 'incomplete')
            result['provisioning_by_process'].append({'process_root': root, 'provisioning': summary})
            if root == app_root:
                # Stable profile-only top level plus explicit per-slice checks;
                # no architecture silently supplies the process-wide verdict.
                result['provisioning'] = summary
        if main_member in names_set and not any(c['member'] == main_member for c in result['components']):
            finding('main_executable_not_macho', main_member, 'error')
    if install_log:
        if install_log.stat().st_size > 2 * 1024**2:
            raise ValueError('Install log exceeds diagnostic read limit')
        result['log_hints'] = log_hints(install_log.read_text(encoding='utf-8', errors='replace'))
    result['summary'] = {'components': len(result['components']),
                         'static_errors': sum(f['severity'] == 'error' for f in result['findings']),
                         'warnings': sum(f['severity'] == 'warning' for f in result['findings']),
                         'device_installation_test_required': True}
    result['limitations'] = ['CMS/certificate chain, revocation, device membership and trust policy not verified.',
                            'Signed DER entitlements not decoded; only their blob/special-slot hashes are checked.',
                            'Rpath checks are candidate checks, not complete runtime dyld resolution.',
                            'CodeResources direct/nested resource entries are not exhaustively validated; special-slot hash only.',
                            'Unsupported slices/layouts are not passed; no absence of findings proves installability.']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ipa', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--app-root')
    parser.add_argument('--ios-version')
    parser.add_argument('--install-log', type=Path)
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.resolve() in {args.ipa.resolve(), args.install_log.resolve() if args.install_log else None}:
            raise ValueError('Output must be a new file distinct from all inputs')
        report = audit(args.ipa.resolve(strict=True), args.app_root, args.ios_version, args.install_log)
        publish_json(args.output, report)
        print(json.dumps({'report': str(args.output.resolve()), 'summary': report['summary']}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError, zlib.error, zipfile.BadZipFile, struct.error, plistlib.InvalidFileException, ExpatError) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
