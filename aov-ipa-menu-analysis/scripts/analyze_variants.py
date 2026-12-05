#!/usr/bin/env python3
"""Read-only IPA discovery and comparison by Mach-O identity and metadata.

Scans magic instead of framework names. Does not patch, execute, sign, extract,
upload, dump arbitrary strings, or inspect the contents of nested archives.
"""

import argparse
import hashlib
import json
import plistlib
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from xml.parsers.expat import ExpatError

import inspect_ipa_menu as inspector
from report_io import publish_json


MAGICS = frozenset(bytes.fromhex(h) for h in (
    'cffaedfe', 'feedfacf', 'cefaedfe', 'feedface',
    'cafebabe', 'bebafeca', 'cafebabf', 'bfbafeca',
))
MAX_BINARY_TOTAL = 1536 * 1024**2
MAX_COMPONENTS = 128
MAX_COMPARISON_PAIRS = 50000
FINGERPRINT_SECTIONS = frozenset({'__text', '__objc_methname', '__objc_classname'})
PUBLIC_KEYS = ('CFBundleName', 'CFBundleDisplayName', 'CFBundleIdentifier',
               'CFBundleExecutable', 'CFBundleShortVersionString',
               'CFBundleVersion', 'MinimumOSVersion')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def roles(classes):
    names = {c['name'] for c in classes}
    result = []
    if {'MenuLoad', 'TDMenuController'} <= names:
        result.append('native_menu_metadata')
    if {'ImGuiDrawView', 'MetalContext'} <= names:
        result.append('imgui_metal_renderer_metadata')
    if 'ASStatusView' in names:
        result.append('auth_status_ui_metadata')
    if names & {'APIClientOverlayWindow', 'APIClientOverlayViewController'}:
        result.append('overlay_ui_metadata')
    if any('menu' in name.lower() for name in names) and not result:
        result.append('other_menu_named_metadata')
    return result


def metadata_complete(metadata):
    """Unknown class/method metadata must not compare as a valid empty list."""
    return (metadata.get('unresolved_class_count', 0) == 0 and
            all('unsupported_method_metadata' not in cls
                for cls in metadata['selected_classes']))


def inspect_component(data):
    result = {'sha256': digest(data), 'bytes': len(data), 'slices': []}
    try:
        slices = inspector.macho_slices(data)
    except (inspector.Unsupported, struct.error) as error:
        result.update(status='unsupported', reason=str(error))
        return result
    for base, size in slices:
        item = {'slice_file_offset': hex(base), 'slice_bytes': size,
                'slice_sha256': digest(memoryview(data)[base:base + size])}
        try:
            macho = inspector.Mach64(data, base, size, parse_functions=False)
            metadata = macho.menu_classes()
            classes = metadata['selected_classes']
            fingerprints = []
            for section in macho.sections:
                if section['file_backed'] and section['name'] in FINGERPRINT_SECTIONS:
                    offset = base + section['offset']
                    fingerprints.append({'segment': section['segment'], 'section': section['name'],
                                         'unslid_vm_address': hex(section['va']),
                                         'file_offset': hex(offset), 'bytes': section['size'],
                                         'sha256': digest(memoryview(data)[offset:offset + section['size']])})
            normalized = sorted(({
                'class': c['name'],
                'instance_selectors': sorted(m['selector'] for m in c.get('instance_methods', [])),
                'class_selectors': sorted(m['selector'] for m in c.get('class_methods', [])),
            } for c in classes), key=lambda c: c['class'])
            item.update(status='parsed', architecture={0x100000c: 'arm64', 0x1000007: 'x86_64'}.get(macho.cpu, 'other-64-bit'),
                        cpu_type=macho.cpu, cpu_subtype=macho.subtype,
                        encryption_commands=macho.encryption, dependencies=macho.dependencies,
                        code_readability='encrypted_marker' if any(e['cryptid'] for e in macho.encryption) else 'no_active_fairplay_marker',
                        section_fingerprints=fingerprints, roles=roles(classes),
                        objc_metadata=metadata,
                        selected_metadata_complete=metadata_complete(metadata),
                        selected_metadata_sha256=(digest(json.dumps(normalized, sort_keys=True).encode())
                                                  if normalized and metadata_complete(metadata) else None),
                        function_starts_status='not_parsed', lc_function_start_count=None,
                        categories_parsed=False, chained_fixups_decoded=False,
                        warnings=macho.warnings)
        except (inspector.Unsupported, struct.error) as error:
            item.update(status='unsupported', reason=str(error))
        result['slices'].append(item)
    result['status'] = 'parsed' if all(s['status'] == 'parsed' for s in result['slices']) else 'partial_or_unsupported'
    return result


def known_sources(manifest):
    primary = manifest['primary_source']
    sources = {primary['ipa_sha256']: 'primary_original',
               manifest['known_related_test_artifact']['ipa_sha256']: 'historical_primary_output'}
    binaries = {primary['binary_sha256']: 'primary_original_binary',
                manifest['known_related_test_artifact']['binary_sha256']: 'historical_primary_output_binary'}
    for source in manifest.get('additional_sources', []):
        sources[source['ipa_sha256']] = source['sample_id']
        for component in source.get('components', []):
            binaries[component['binary_sha256']] = source['sample_id'] + '_component'
    return sources, binaries


def scan(path, manifest, app_root=None):
    source_hash = inspector.file_hash(path)
    source_profiles, binary_profiles = known_sources(manifest)
    result = {'schema_version': 1, 'tool': 'ipa-variant-discovery',
              'source': {'name': path.name, 'bytes': path.stat().st_size,
                         'sha256': source_hash, 'known_profile': source_profiles.get(source_hash)},
              'components': [], 'analysis_only': True,
              'limits': {'no_execution': True, 'no_network': True, 'no_patching': True,
                         'nested_archives_opened': False, 'unrestricted_strings_emitted': False,
                         'function_starts_parsed': False}}
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) > inspector.MAX_ENTRIES or sum(e.file_size for e in entries) > inspector.MAX_TOTAL:
            raise inspector.Unsupported('Archive exceeds entry-count or total-size limits')
        names = [e.filename for e in entries]
        if len(set(names)) != len(names) or any(not inspector.safe_member_name(n) for n in names):
            raise inspector.Unsupported('Duplicate or unsafe archive member paths')
        if any(e.flag_bits & 1 for e in entries):
            raise inspector.Unsupported('Encrypted archive members are unsupported')
        for entry in entries:
            if entry.file_size > inspector.MAX_MEMBER:
                raise inspector.Unsupported('Archive member exceeds bounded analysis limit')
            if entry.file_size > 1024**2 and entry.file_size / max(entry.compress_size, 1) > 1000:
                raise inspector.Unsupported('Archive member exceeds compression-ratio limit')
        roots = [n.rsplit('/', 1)[0] for n in names if len(PurePosixPath(n).parts) == 3
                 and n.startswith('Payload/') and n.endswith('.app/Info.plist')]
        if app_root is None:
            if len(roots) != 1:
                raise inspector.Unsupported('Select one top-level app with --app-root')
            app_root = roots[0]
        if app_root not in roots:
            raise inspector.Unsupported('Selected app root is not a top-level app')
        pl = plistlib.loads(inspector.bounded_zip_read(archive, archive.getinfo(app_root + '/Info.plist'), 1024**2))
        if not isinstance(pl, dict):
            raise inspector.Unsupported('Top-level plist is not a dictionary')
        result['source']['app_root'] = app_root
        result['source']['app_metadata'] = {k: pl[k] for k in PUBLIC_KEYS if isinstance(pl.get(k), (str, int, float, bool))}
        # Streaming CRC validation is separate from magic/metadata recognition.
        bad = archive.testzip()
        if bad is not None:
            raise inspector.Unsupported('Archive CRC validation failed')
        result['archive'] = {'entries': len(entries), 'crc': 'passed', 'duplicate_paths': False}
        consumed = 0
        for entry in entries:
            if entry.is_dir() or not entry.filename.startswith(app_root + '/'):
                continue
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                continue
            with archive.open(entry) as stream:
                magic = stream.read(4)
            if magic not in MAGICS:
                continue
            if len(result['components']) >= MAX_COMPONENTS:
                raise inspector.Unsupported('Mach-O component count exceeds analysis limit')
            consumed += entry.file_size
            if consumed > MAX_BINARY_TOTAL:
                raise inspector.Unsupported('Cumulative Mach-O read budget exceeded')
            component = inspect_component(inspector.bounded_zip_read(archive, entry))
            component.update(member=entry.filename, relative_member=entry.filename[len(app_root) + 1:],
                             component_scope='extension' if '/PlugIns/' in entry.filename else 'main_app',
                             known_binary_profile=binary_profiles.get(component['sha256']))
            result['components'].append(component)
    primary = manifest['primary_source']
    result['candidate_members'] = [c['member'] for c in result['components']
                                   if any(s.get('roles') for s in c['slices'])]
    has_primary_binary = any(c['sha256'] == primary['binary_sha256'] for c in result['components'])
    supported = (source_hash == primary['ipa_sha256'] and
                 any(c['member'] == primary['member'] and c['sha256'] == primary['binary_sha256'] for c in result['components']))
    result['compatibility'] = {'primary_rebuilder_supported_input': supported,
                               'contains_primary_binary': has_primary_binary,
                               'automatic_patch_for_unknown_binary': False,
                               'candidate_selection': 'review_all_candidates' if result['candidate_members'] else 'no_supported_candidate_in_parsed_scope',
                               'next_step': ('Use the exact-primary rebuilder only if modification was requested and authorized.' if supported else
                                             'Review component/slice metadata and current code; the primary rebuilder does not accept this archive.')}
    result['interpretation'] = [
        'Roles are metadata evidence, not proof of executed menu/auth behavior.',
        'No matching class does not prove no menu: stripped/Swift/C++/category-only or encoded pointers may be outside the parsed scope.',
        'Matching section or selector fingerprints does not authorize reusing historical offsets or patches.',
        'No unknown binary is automatically patched; unsupported slices retain explicit status.',
    ]
    return result


def code_identity(slice_report):
    if any(entry.get('cryptid') for entry in slice_report.get('encryption_commands', [])):
        return []
    return sorted((s['segment'], s['section'], s['bytes'], s['sha256'])
                  for s in slice_report.get('section_fingerprints', []) if s['section'] == '__text' and s['bytes'] > 0)


def validate_reference(reference):
    if not isinstance(reference, dict) or reference.get('tool') != 'ipa-variant-discovery' or reference.get('schema_version') != 1:
        raise ValueError('Comparison requires a schema-1 ipa-variant-discovery report')
    def require(condition):
        if not condition:
            raise ValueError('Comparison report has an invalid or oversized structure')

    def hash_value(value):
        return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None

    require(isinstance(reference.get('source'), dict) and hash_value(reference['source'].get('sha256')))
    require(isinstance(reference.get('components'), list) and len(reference['components']) <= MAX_COMPONENTS)
    allowed_roles = {'native_menu_metadata', 'imgui_metal_renderer_metadata', 'auth_status_ui_metadata',
                     'overlay_ui_metadata', 'other_menu_named_metadata'}
    for component in reference['components']:
        require(isinstance(component, dict) and hash_value(component.get('sha256')))
        member = component.get('member')
        require(isinstance(member, str) and len(member) <= 1024 and inspector.safe_member_name(member))
        require(isinstance(component.get('slices'), list) and len(component['slices']) <= 16)
        for item in component['slices']:
            require(isinstance(item, dict) and item.get('status') in {'parsed', 'unsupported'})
            if item['status'] != 'parsed':
                continue
            require(all(isinstance(item.get(k), int) and 0 <= item[k] <= 0xffffffff for k in ('cpu_type', 'cpu_subtype')))
            require(isinstance(item.get('slice_file_offset'), str) and re.fullmatch('0x[0-9a-f]{1,16}', item['slice_file_offset']) is not None)
            require(isinstance(item.get('roles'), list) and len(item['roles']) <= len(allowed_roles) and
                    all(isinstance(role, str) and role in allowed_roles for role in item['roles']))
            require(item.get('selected_metadata_sha256') is None or hash_value(item['selected_metadata_sha256']))
            encryption = item.get('encryption_commands', [])
            require(isinstance(encryption, list) and len(encryption) <= 4096)
            require(all(isinstance(e, dict) and isinstance(e.get('cryptid'), int) and 0 <= e['cryptid'] <= 0xffffffff for e in encryption))
            sections = item.get('section_fingerprints')
            require(isinstance(sections, list) and len(sections) <= 256)
            for section in sections:
                require(isinstance(section, dict) and hash_value(section.get('sha256')))
                require(all(isinstance(section.get(k), str) and len(section[k]) <= 64 and section[k].isprintable() for k in ('section', 'segment')))
                require(isinstance(section.get('bytes'), int) and 0 <= section['bytes'] <= inspector.MAX_MEMBER)
            metadata = item.get('objc_metadata')
            require(isinstance(metadata, dict) and isinstance(metadata.get('selected_classes'), list) and
                    len(metadata['selected_classes']) <= inspector.MAX_CLASSES)
            for cls in metadata['selected_classes']:
                require(isinstance(cls, dict) and isinstance(cls.get('name'), str) and inspector.CLASS_NAME.fullmatch(cls['name']) is not None)
                for kind in ('instance_methods', 'class_methods'):
                    methods = cls.get(kind, [])
                    require(isinstance(methods, list) and len(methods) <= inspector.MAX_METHODS)
                    for method in methods:
                        require(isinstance(method, dict) and isinstance(method.get('selector'), str) and inspector.SELECTOR.fullmatch(method['selector']) is not None)


def compare(reference, current):
    validate_reference(reference)
    matches = []
    pairs = 0
    for old in reference['components']:
        for new in current['components']:
            if old['sha256'] == new['sha256']:
                matches.append({'reference_member': old['member'], 'current_member': new['member'],
                                'evidence': 'exact_binary_sha256',
                                'address_reuse_condition': 'Confirm the reference artifact hash independently before reusing its address records.'})
                continue
            for a in old['slices']:
                for b in new['slices']:
                    pairs += 1
                    if pairs > MAX_COMPARISON_PAIRS:
                        raise inspector.Unsupported('Comparison slice-pair budget exceeded')
                    if a.get('status') != 'parsed' or b.get('status') != 'parsed':
                        continue
                    if (a['cpu_type'], a['cpu_subtype']) != (b['cpu_type'], b['cpu_subtype']):
                        continue
                    code_match = bool(code_identity(a)) and code_identity(a) == code_identity(b)
                    metadata_match = (metadata_complete(a['objc_metadata']) and metadata_complete(b['objc_metadata']) and
                                      bool(a.get('selected_metadata_sha256')) and
                                      a['selected_metadata_sha256'] == b.get('selected_metadata_sha256'))
                    common_roles = sorted(set(a.get('roles', [])) & set(b.get('roles', [])))
                    if not (code_match or metadata_match or common_roles):
                        continue
                    ac = {c['name']: c for c in a['objc_metadata']['selected_classes']}
                    bc = {c['name']: c for c in b['objc_metadata']['selected_classes']}
                    changes = []
                    selector_comparison_verified = metadata_complete(a['objc_metadata']) and metadata_complete(b['objc_metadata'])
                    for name in sorted(ac.keys() & bc.keys()):
                        for kind in ('instance_methods', 'class_methods'):
                            if kind not in ac[name] or kind not in bc[name]:
                                selector_comparison_verified = False
                                changes.append({'class': name, 'kind': kind, 'status': 'not_verified'})
                                continue
                            left = {m['selector'] for m in ac[name][kind]}
                            right = {m['selector'] for m in bc[name][kind]}
                            if left != right:
                                changes.append({'class': name, 'kind': kind, 'removed': sorted(left - right), 'added': sorted(right - left)})
                    matches.append({'reference_member': old['member'], 'current_member': new['member'],
                                    'reference_slice': a['slice_file_offset'], 'current_slice': b['slice_file_offset'],
                                    'evidence': 'matching_code_sections' if code_match else 'matching_selected_metadata' if metadata_match else 'shared_metadata_roles',
                                    'code_sections_equal': code_match, 'selected_metadata_equal': metadata_match,
                                    'shared_roles': common_roles, 'selector_changes': changes,
                                    'selector_comparison_status': 'verified' if selector_comparison_verified else 'not_verified',
                                    'historical_addresses_reusable_for_this_binary_identity': False})
    return {'reference_source_sha256': reference['source']['sha256'], 'matches': matches,
            'reference_artifact_reverified_in_this_command': False,
            'mapping_is_one_to_one': False,
            'interpretation': 'Candidate correspondences may be many-to-many. Section/metadata matches need code and VM/file-offset verification; none is patch approval.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ipa', type=Path, required=True)
    parser.add_argument('--app-root')
    parser.add_argument('--compare', type=Path, help='Earlier discovery JSON; report all supported candidate correspondences')
    parser.add_argument('--output', type=Path, required=True, help='New JSON file; never overwrite')
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.resolve() == args.ipa.resolve():
            raise ValueError('Output must be a new file distinct from the input')
        manifest = json.loads((Path(__file__).resolve().parents[1] / 'references/evidence-manifest.json').read_text())
        report = scan(args.ipa.resolve(strict=True), manifest, args.app_root)
        if args.compare:
            if args.compare.stat().st_size > 16 * 1024**2:
                raise ValueError('Comparison report exceeds size limit')
            report['comparison'] = compare(json.loads(args.compare.read_text()), report)
        publish_json(args.output, report)
        print(json.dumps({'output': str(args.output.resolve()), 'components': len(report['components']),
                          'candidate_members': report['candidate_members'], 'compatibility': report['compatibility']}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zlib.error, zipfile.BadZipFile, plistlib.InvalidFileException, ExpatError, struct.error) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
