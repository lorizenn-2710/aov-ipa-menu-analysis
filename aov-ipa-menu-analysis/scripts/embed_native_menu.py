#!/usr/bin/env python3
"""Embed an original visible UIKit framework in a pinned, unencrypted ARM64 IPA.

Only app header zero-padding and (if required) its minimum-OS declaration change.
Existing auth/game/framework code is preserved. Output is separate and requires
proper nested signing; static packaging is not proof of iOS execution.
"""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import plistlib
import re
import stat
import struct
import sys
import unicodedata
import zipfile
import zlib
from xml.parsers.expat import ExpatError

import audit_installation as auditor
import inspect_ipa_menu as inspector
from report_io import publish_json


FRAMEWORK = 'NativeMenuKit.framework'
EXECUTABLE = 'NativeMenuKit'
INSTALL_NAME = '@rpath/NativeMenuKit.framework/NativeMenuKit'
LOAD_NAME = '@executable_path/Frameworks/NativeMenuKit.framework/NativeMenuKit'
MAX_FRAMEWORK_FILES = 256
MAX_FRAMEWORK_FILE = 32 * 1024**2
MAX_FRAMEWORK_TOTAL = 64 * 1024**2
DYLIB_COMMANDS = {0xc, 0x80000018, 0x8000001f, 0x20, 0x80000023}
LINKEDIT_COMMANDS = {0x1d, 0x1e, 0x26, 0x29, 0x2b, 0x2e, 0x80000033, 0x80000034}
HEADER_ONLY_COMMANDS = {0xd, 0xe, 0xf, 0x10, 0x12, 0x13, 0x14, 0x15,
                        0x17, 0x1a, 0x1b, 0x24, 0x25, 0x27, 0x2a, 0x2d,
                        0x2f, 0x30, 0x32, 0x8000001c, 0x4, 0x5}


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalized(name):
    return unicodedata.normalize('NFC', name.rstrip('/')).casefold()


def clean_name(name):
    path = PurePosixPath(name)
    expected = path.as_posix() + ('/' if name.endswith('/') else '')
    return bool(name) and inspector.safe_member_name(name) and expected == name and path.as_posix() != '.'


def inspect_image(image, *, filetype):
    """Validate only an explicitly supported device binary and protected ranges."""
    require(image[:4] == b'\xcf\xfa\xed\xfe', 'Only thin little-endian Mach-O 64 is supported')
    m, signatures, _, platforms = auditor.commands(image)
    require(m.cpu == 0x100000c, 'Only ARM64 device binaries are supported')
    require(m.filetype == filetype, 'Unexpected Mach-O filetype')
    require(not any(e['cryptid'] for e in m.encryption), 'Active FairPlay encryption marker is unsupported')
    require(platforms and all(p['platform'] == 2 for p in platforms), 'A verified iOS device platform is required')
    minimum = max(auditor.version(p['minimum_os']) for p in platforms)
    count, command_bytes = m.unpack('II', 16)
    end = 32 + command_bytes
    cursor, commands, protected = 32, [], []
    install_names = []

    def region(offset, size, label):
        inspector.checked_region(m.data, offset, size)
        if size:
            require(offset >= end, label + ' overlaps Mach-O headers')
            protected.append((offset, offset + size, label))

    for _ in range(count):
        kind, size = m.unpack('II', cursor)
        require(size % 8 == 0, 'ARM64 load command is not 8-byte aligned')
        commands.append((kind, cursor, size))
        if kind in LINKEDIT_COMMANDS:
            require(size >= 16, 'Truncated linkedit command')
            offset, length = m.unpack('II', cursor + 8)
            region(offset, length, 'linkedit payload')
        elif kind == 2:
            require(size >= 24, 'Truncated symbol table')
            symbol_offset, symbol_count, string_offset, string_size = m.unpack('4I', cursor + 8)
            region(symbol_offset, symbol_count * 16, 'symbol table')
            region(string_offset, string_size, 'string table')
        elif kind == 0xb:
            require(size >= 80, 'Truncated dynamic symbol table')
            values = m.unpack('18I', cursor + 8)
            for index, width in ((6, 8), (8, 56), (10, 4), (12, 4), (14, 8), (16, 8)):
                region(values[index], values[index + 1] * width, 'dynamic symbol table payload')
        elif kind in (0x22, 0x80000022):
            require(size >= 48, 'Truncated dyld info')
            values = m.unpack('10I', cursor + 8)
            for i in range(0, 10, 2):
                region(values[i], values[i + 1], 'dyld info payload')
        elif kind == 0x16:
            require(size >= 16, 'Truncated two-level hints')
            offset, length = m.unpack('II', cursor + 8)
            region(offset, length * 4, 'two-level hints')
        elif kind == 0x31:
            require(size >= 40, 'Truncated note command')
            offset, length = m.unpack('QQ', cursor + 24)
            region(offset, length, 'note payload')
        elif kind in DYLIB_COMMANDS or kind == 0xd:
            require(size >= 24, 'Truncated dylib command')
            offset, timestamp, current, compatibility = m.unpack('4I', cursor + 8)
            require(24 <= offset < size, 'Invalid dylib name offset')
            value = m.cstring(cursor + offset, size - offset)
            if kind == 0xd:
                install_names.append({'name': value, 'current_version': current,
                                      'compatibility_version': compatibility})
        elif kind == 0x80000028:
            require(size >= 24, 'Truncated entry-point command')
            offset, _ = m.unpack('QQ', cursor + 8)
            if offset:
                region(offset, 1, 'entry point')
        elif kind not in HEADER_ONLY_COMMANDS | {0x19, 0x21, 0x2c}:
            raise ValueError('Unsupported load-command kind: ' + hex(kind))
        cursor += size
    require(cursor == end, 'Load-command bytes are not exactly accounted for')

    file_sections, vm_sections = [], []
    for section in m.sections:
        if not section['size']:
            continue
        segments = [s for s in m.segments if s['name'] == section['segment'] and
                    s['va'] <= section['va'] and section['va'] + section['size'] <= s['va'] + s['vsize']]
        require(len(segments) == 1, 'Section does not have one containing segment')
        segment = segments[0]
        vm_sections.append((section['va'], section['va'] + section['size']))
        if section['file_backed']:
            require(section['offset'] == segment['offset'] + section['va'] - segment['va'], 'Section VM/file mapping is inconsistent')
            require(section['offset'] + section['size'] <= segment['offset'] + segment['filesize'], 'Section exceeds segment file range')
            region(section['offset'], section['size'], 'section ' + section['name'])
            file_sections.append((section['offset'], section['offset'] + section['size']))
    for ranges, label in ((file_sections, 'file'), (vm_sections, 'VM')):
        ordered = sorted(ranges)
        require(all(left[1] <= right[0] for left, right in zip(ordered, ordered[1:])), 'Overlapping section ' + label + ' ranges')
    segment_ranges = sorted((s['offset'], s['offset'] + s['filesize']) for s in m.segments if s['filesize'])
    require(all(left[1] <= right[0] for left, right in zip(segment_ranges, segment_ranges[1:])), 'Overlapping segment file ranges')
    require(file_sections, 'Cannot prove header padding without file-backed sections')
    boundary = min(first for first, _, _ in protected)
    return {'macho': m, 'commands': commands, 'header_end': end, 'padding_end': boundary,
            'minimum_os': minimum, 'install_names': install_names, 'signature_commands': signatures}


def append_load_command(image, framework_info):
    info = inspect_image(image, filetype=2)
    m = info['macho']
    require(m.subtype == framework_info['macho'].subtype, 'Framework CPU subtype does not match app executable')
    require(not any(name == LOAD_NAME or name.endswith('/' + FRAMEWORK + '/' + EXECUTABLE) for name in m.dependencies), 'NativeMenuKit is already loaded')
    require(m.unpack('I', 16)[0] < 4096, 'Load-command count has no supported headroom')
    name = LOAD_NAME.encode('ascii') + b'\0'
    size = (24 + len(name) + 7) & ~7
    first, last = info['header_end'], info['padding_end']
    require(last - first >= size, 'Insufficient existing Mach-O header padding')
    require(not any(image[first:last]), 'Header padding contains nonzero bytes; no relocation is attempted')
    install = framework_info['install_names'][0]
    command = struct.pack('<6I', 0xc, size, 24, 0, install['current_version'], install['compatibility_version']) + name
    command += b'\0' * (size - len(command))
    modified = bytearray(image)
    count, command_bytes = m.unpack('II', 16)
    struct.pack_into('<II', modified, 16, count + 1, command_bytes + size)
    modified[first:first + size] = command
    require(len(modified) == len(image), 'Executable length unexpectedly changed')
    require(modified[32:first] == image[32:first], 'An existing load command changed')
    require(modified[:16] == image[:16] and modified[24:first] == image[24:first] and modified[first + size:] == image[first + size:], 'Modification escaped the allowed header ranges')
    checked = inspect_image(modified, filetype=2)
    require(checked['macho'].dependencies == m.dependencies + [LOAD_NAME], 'Dependency order/ordinals changed')
    return bytes(modified), {'existing_command_count': count, 'added_command_index': count,
                            'existing_dependency_count': len(m.dependencies), 'existing_dependency_ordinals_preserved': True,
                            'load_name': LOAD_NAME, 'load_command_file_offset': first,
                            'load_command_bytes': size, 'available_zero_padding_bytes': last - first,
                            'file_size_unchanged': True, 'other_executable_bytes_unchanged': True,
                            'minimum_os': info['minimum_os']}


def framework_snapshot(directory):
    directory = Path(directory)
    require(directory.name == FRAMEWORK and directory.is_dir() and not directory.is_symlink(), 'Expected a regular NativeMenuKit.framework directory')
    contents = {}
    for path in sorted(directory.rglob('*')):
        require(not path.is_symlink(), 'Framework symlinks are unsupported')
        if path.is_dir():
            continue
        require(path.is_file(), 'Framework contains a non-regular entry')
        relative = path.relative_to(directory).as_posix()
        require(clean_name(relative), 'Unsafe framework path')
        require(len(contents) < MAX_FRAMEWORK_FILES and path.stat().st_size <= MAX_FRAMEWORK_FILE, 'Framework file budget exceeded')
        with os.fdopen(os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)), 'rb') as stream:
            require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), 'Framework entry is not a regular file')
            data = stream.read(MAX_FRAMEWORK_FILE + 1)
        require(len(data) <= MAX_FRAMEWORK_FILE, 'Framework file grew beyond its read limit')
        contents[relative] = data
        require(sum(len(value) for value in contents.values()) <= MAX_FRAMEWORK_TOTAL, 'Framework total-size budget exceeded')
    require('Info.plist' in contents and EXECUTABLE in contents, 'Framework plist/executable missing')
    require(len(contents['Info.plist']) <= 1024**2, 'Framework plist exceeds limit')
    require(len({normalized(name) for name in contents}) == len(contents), 'Ambiguous framework paths after case/Unicode normalization')
    pl = plistlib.loads(contents['Info.plist'])
    require(isinstance(pl, dict), 'Framework plist is not a dictionary')
    require(pl.get('CFBundleExecutable') == EXECUTABLE and pl.get('CFBundlePackageType') == 'FMWK', 'Framework executable/package type mismatch')
    require(isinstance(pl.get('CFBundleIdentifier'), str) and re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+', pl['CFBundleIdentifier']), 'Invalid framework bundle identifier')
    require(pl.get('DTPlatformName', 'iphoneos') == 'iphoneos', 'Framework plist is not for iPhoneOS')
    require(pl.get('CFBundleSupportedPlatforms', ['iPhoneOS']) == ['iPhoneOS'], 'Framework supported-platform declaration is not iPhoneOS')
    declared_minimum = auditor.version(pl.get('MinimumOSVersion'))
    require(declared_minimum is not None, 'Framework MinimumOSVersion missing or invalid')
    info = inspect_image(contents[EXECUTABLE], filetype=6)
    require(len(info['install_names']) == 1 and info['install_names'][0]['name'] == INSTALL_NAME, 'Framework install name must be ' + INSTALL_NAME)
    info['minimum_os'] = max(info['minimum_os'], declared_minimum)
    info['bundle_identifier'] = pl['CFBundleIdentifier']
    for name, data in contents.items():
        if name != EXECUTABLE:
            require(data[:4] not in (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca', b'\xfe\xed\xfa\xcf', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xce'), 'Additional executable/framework payload is unsupported')
    return contents, info


def check_archive(archive, app_root=None):
    infos = archive.infolist()
    require(len(infos) <= inspector.MAX_ENTRIES and sum(i.file_size for i in infos) <= inspector.MAX_TOTAL, 'Source archive exceeds limits')
    names = [i.filename for i in infos]
    require(len(set(names)) == len(names) and all(clean_name(name) for name in names), 'Duplicate or unsafe archive paths')
    require(len({normalized(name) for name in names}) == len(names), 'Case/Unicode-normalized archive path collision')
    for item in infos:
        require(not item.flag_bits & 1, 'Encrypted ZIP entries are unsupported')
        require((item.external_attr >> 16) & 0o170000 in (0, stat.S_IFREG, stat.S_IFDIR), 'Source archive symlink/special entry is unsupported')
        require(item.file_size <= inspector.MAX_MEMBER, 'Source member exceeds limit')
        require(item.file_size <= 1024**2 or item.file_size / max(item.compress_size, 1) <= 1000, 'Source compression ratio exceeds limit')
    roots = [name.rsplit('/', 1)[0] for name in names if len(PurePosixPath(name).parts) == 3 and
             name.startswith('Payload/') and name.endswith('.app/Info.plist')]
    if app_root is None:
        require(len(roots) == 1, 'Select one app with --app-root')
        app_root = roots[0]
    require(app_root in roots, 'Selected app root is not a top-level app')
    require(archive.testzip() is None, 'Source ZIP CRC failure')
    return infos, app_root


def member_hash(archive, info):
    with archive.open(info) as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fsync_file(path):
    with path.open('rb') as stream:
        os.fsync(stream.fileno())


def build(source, framework_dir, destination, *, expected_source_sha256, app_root=None):
    source, framework_dir, destination = Path(source), Path(framework_dir), Path(destination)
    require(not destination.exists() and not destination.is_symlink(), 'Output directory exists; choose a new directory')
    require(isinstance(expected_source_sha256, str) and re.fullmatch('[0-9a-fA-F]{64}', expected_source_sha256), 'An explicit source SHA-256 pin is required')
    source_hash = inspector.file_hash(source)
    require(source_hash == expected_source_sha256.lower(), 'Source SHA-256 does not match the requested target')
    files, framework_info = framework_snapshot(framework_dir)
    with zipfile.ZipFile(source) as original:
        infos, app_root = check_archive(original, app_root)
        names = [i.filename for i in infos]
        plist_member = app_root + '/Info.plist'
        original_plist = inspector.bounded_zip_read(original, original.getinfo(plist_member), 1024**2)
        pl = plistlib.loads(original_plist)
        require(isinstance(pl, dict), 'App plist is not a dictionary')
        executable = pl.get('CFBundleExecutable')
        require(isinstance(executable, str) and bool(executable) and executable not in ('.', '..') and '/' not in executable and '\\' not in executable and '\0' not in executable, 'Invalid app executable declaration')
        main_member = app_root + '/' + executable
        require(main_member in names, 'App main executable is missing')
        prefix = app_root + '/Frameworks/' + FRAMEWORK + '/'
        collision_prefix = normalized(prefix)
        require(not any(normalized(name) == collision_prefix or normalized(name).startswith(collision_prefix + '/') for name in names), 'NativeMenuKit framework path already exists')
        require(len(infos) + len(files) <= inspector.MAX_ENTRIES and sum(i.file_size for i in infos) + sum(map(len, files.values())) <= inspector.MAX_TOTAL, 'Embedded archive would exceed limits')
        original_binary = inspector.bounded_zip_read(original, original.getinfo(main_member))
        modified, header_change = append_load_command(original_binary, framework_info)
        app_minimum = auditor.version(pl.get('MinimumOSVersion'))
        require(app_minimum is not None, 'App MinimumOSVersion missing or invalid')
        new_minimum = max(app_minimum, framework_info['minimum_os'])
        replacements = {main_member: modified}
        if new_minimum > app_minimum:
            pl['MinimumOSVersion'] = '.'.join(map(str, new_minimum))
            replacements[plist_member] = plistlib.dumps(pl, fmt=plistlib.FMT_BINARY if original_plist.startswith(b'bplist00') else plistlib.FMT_XML, sort_keys=False)
        destination.mkdir(parents=True, exist_ok=False)
        partial = destination / 'NativeMenuKit-embedded-resign-required.ipa.partial'
        output = destination / 'NativeMenuKit-embedded-resign-required.ipa'
        report_path = destination / 'embedding-verification.json'
        with zipfile.ZipFile(partial, 'x', allowZip64=True) as rebuilt:
            rebuilt.comment = original.comment
            for info in infos:
                copied = copy.copy(info)
                if info.filename in replacements:
                    rebuilt.writestr(copied, replacements[info.filename])
                else:
                    with original.open(info) as reader, rebuilt.open(copied, 'w') as writer:
                        while block := reader.read(1024**2):
                            writer.write(block)
            for name, data in sorted(files.items()):
                entry = zipfile.ZipInfo(prefix + name, date_time=(2026, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = (stat.S_IFREG | (0o755 if name == EXECUTABLE else 0o644)) << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                rebuilt.writestr(entry, data)
        fsync_file(partial)
        comparisons = []
        with zipfile.ZipFile(partial) as rebuilt:
            require(rebuilt.testzip() is None, 'Output ZIP CRC failure')
            require(rebuilt.namelist() == names + [prefix + name for name in sorted(files)], 'Unexpected output member names/order')
            require(rebuilt.comment == original.comment, 'Archive comment changed')
            for before, after in zip(infos, rebuilt.infolist()):
                old_hash, new_hash = member_hash(original, before), member_hash(rebuilt, after)
                require((old_hash != new_hash) == (before.filename in replacements), 'Unexpected existing-member content difference')
                for field in ('date_time', 'compress_type', 'external_attr', 'internal_attr', 'comment', 'extra'):
                    require(getattr(before, field) == getattr(after, field), 'Existing member metadata changed: ' + field)
                comparisons.append({'member': before.filename, 'original_sha256': old_hash,
                                    'output_sha256': new_hash, 'content_changed': old_hash != new_hash})
            for name, data in sorted(files.items()):
                require(member_hash(rebuilt, rebuilt.getinfo(prefix + name)) == digest(data), 'Embedded framework member mismatch')
            reparsed, _ = append_load_command_check(rebuilt.read(main_member), header_change['existing_dependency_count'])
        audit = auditor.audit(partial, app_root=app_root)
        require(inspector.file_hash(source) == source_hash, 'Source IPA changed during embedding')
        current_files, _ = framework_snapshot(framework_dir)
        require(current_files == files, 'Framework source changed during embedding')
    report = {'schema_version': 1, 'tool': 'native-menu-framework-embedder',
              'source': {'path': str(source.resolve()), 'sha256': source_hash, 'app_root': app_root, 'unchanged_after_build': True},
              'output': {'path': str(output.resolve()), 'sha256': inspector.file_hash(partial), 'bytes': partial.stat().st_size},
              'integration': {'main_executable': main_member, 'header_change': header_change,
                              'loader_dependency_present': reparsed, 'framework_member_prefix': prefix,
                              'framework_binary_sha256': digest(files[EXECUTABLE]),
                              'framework_source_unchanged': True,
                              'minimum_os_before': '.'.join(map(str, app_minimum)),
                              'minimum_os_after': '.'.join(map(str, new_minimum)),
                              'minimum_os_raised': new_minimum > app_minimum},
              'changed_existing_members': sorted(replacements),
              'added_members': [{'member': prefix + name, 'bytes': len(data), 'sha256': digest(data)} for name, data in sorted(files.items())],
              'member_comparisons': comparisons, 'post_packaging_audit': audit,
              'validation': {'source_zip_crc': 'passed', 'output_zip_crc': 'passed', 'all_member_hashes_checked': True,
                             'existing_dependency_ordinals_preserved': True, 'auth_game_existing_framework_code_changed': False,
                             'codesign_valid_after_modification': False, 'resigning_required': True,
                             'ios_runtime_tested': False, 'menu_visible_on_current_device': 'unverified'},
              'limits': ['Only existing zero header padding was used; no offsets, sections, symbols or dependency ordinals were shifted.',
                         'The original signatures are retained as bytes but invalidated for changed sealed material. Framework and enclosing app need proper signing.',
                         'A loader command and valid archive do not prove successful dyld initialization, UIKit presentation or behavior on a real device.',
                         'No auth/license gate, game code, game hooks, original frameworks, anti-cheat or system security settings were altered.',
                         'Report and IPA publication are separate exclusive operations; COMPLETE.json is the final success marker, not a multi-file transaction.']}
    # Publish a complete report before making the IPA final. Failures retain
    # inspectable staging files; a missing completion marker is never success.
    publish_json(report_path, report)
    os.link(partial, output)
    partial.unlink()
    publish_json(destination / 'COMPLETE.json', {'schema_version': 1, 'status': 'complete_static_packaging',
                                               'ipa': output.name, 'ipa_sha256': report['output']['sha256'],
                                               'report': report_path.name, 'signing_required': True,
                                               'ios_runtime_verified': False})
    return report


def append_load_command_check(image, old_dependency_count):
    info = inspect_image(image, filetype=2)
    dependencies = info['macho'].dependencies
    require(len(dependencies) == old_dependency_count + 1 and dependencies[-1] == LOAD_NAME, 'Final executable does not load the embedded framework')
    return True, info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ipa', type=Path, required=True)
    parser.add_argument('--framework-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--expected-source-sha256', required=True)
    parser.add_argument('--app-root')
    args = parser.parse_args()
    try:
        report = build(args.ipa, args.framework_dir, args.output_dir,
                       expected_source_sha256=args.expected_source_sha256, app_root=args.app_root)
        print(json.dumps({'ipa': report['output']['path'], 'sha256': report['output']['sha256'],
                          'report': str((args.output_dir / 'embedding-verification.json').resolve()), 'signing_required': True}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, struct.error, zipfile.BadZipFile, zlib.error, ExpatError) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
