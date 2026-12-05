#!/usr/bin/env python3
"""Read-only, bounded IPA/Mach-O menu metadata inspector (Python stdlib only).

Inputs are never extracted, executed, patched, signed, or uploaded. Reports contain
selected metadata and exact allowlisted labels, rather than unrestricted strings.
"""

import argparse
import bisect
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import struct
import sys
import zipfile
import zlib
import plistlib
from xml.parsers.expat import ExpatError


MAX_SOURCE = 4 * 1024**3
MAX_MEMBER = 512 * 1024**2
MAX_TOTAL = 2 * 1024**3
MAX_ENTRIES = 20000
MAX_CLASSES = 4096
MAX_METHODS = 2048
MAX_FUNCTIONS = 200000
DEFAULT_LABELS = (
    'MAIN', 'AIMBOT', 'MODSKIN', 'AUTO', 'MACRO', 'FPS', 'HIDE HACK',
    'HIDE HACK: ON', 'HIDE HACK: OFF', 'ON', 'OFF', 'TUMADAM',
    'Success', 'Loading', 'Error', 'OK', 'Tap to close',
)
SELECTOR = re.compile(r'(?:[A-Za-z_$][A-Za-z0-9_$:]{0,255}|\.cxx_(?:construct|destruct))\Z')
CLASS_NAME = re.compile(r'[A-Za-z_$][A-Za-z0-9_$.]{0,255}\Z')
RESEARCH_CLASSES = frozenset({
    'ASStatusView', 'APIClientOverlayViewController', 'APIClientOverlayWindow',
    'ImGuiDrawView', 'MetalContext', 'ASRealtimeSocket', 'ASTime',
})


class Unsupported(ValueError):
    pass


def checked_region(data, offset, length):
    if offset < 0 or length < 0 or offset > len(data) or length > len(data) - offset:
        raise Unsupported('Requested region lies outside the input slice')
    return data[offset:offset + length]


def file_hash(path):
    if path.stat().st_size > MAX_SOURCE:
        raise Unsupported('Source exceeds the 4 GiB inspection limit')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def safe_member_name(name):
    path = PurePosixPath(name)
    return not (path.is_absolute() or '..' in path.parts or '\\' in name or '\x00' in name)


def bounded_zip_read(archive, entry, limit=MAX_MEMBER):
    if entry.flag_bits & 1:
        raise Unsupported('Requested archive member is encrypted')
    if entry.file_size > limit:
        raise Unsupported('Requested archive member exceeds the read limit')
    if entry.file_size > 1024**2 and entry.file_size / max(entry.compress_size, 1) > 1000:
        raise Unsupported('Requested archive member exceeds the compression-ratio limit')
    with archive.open(entry) as stream:
        data = stream.read(limit + 1)
    if len(data) > limit or len(data) != entry.file_size:
        raise Unsupported('Archive member length is inconsistent or exceeds its limit')
    return data


def load_input(args):
    path = (args.ipa or args.binary).resolve()
    report = {'source_name': path.name, 'source_bytes': path.stat().st_size,
              'source_sha256': file_hash(path), 'kind': 'ipa' if args.ipa else 'binary'}
    if args.binary:
        if path.stat().st_size > MAX_MEMBER:
            raise Unsupported('Binary exceeds the 512 MiB read limit')
        return path.read_bytes(), report
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_ENTRIES or sum(e.file_size for e in entries) > MAX_TOTAL:
            raise Unsupported('Archive exceeds entry-count or total-size limits')
        names = [e.filename for e in entries]
        if len(set(names)) != len(names):
            raise Unsupported('Duplicate ZIP member names make selection ambiguous')
        if any(not safe_member_name(n) for n in names):
            raise Unsupported('Archive contains an unsafe or ambiguous member path')
        members = {e.filename: e for e in entries}
        report.update(archive_entry_count=len(entries),
                      archive_uncompressed_bytes=sum(e.file_size for e in entries))
        metadata = []
        executable_candidates = []
        for entry in entries:
            parts = PurePosixPath(entry.filename).parts
            if len(parts) == 3 and parts[0] == 'Payload' and parts[1].endswith('.app') and parts[2] == 'Info.plist':
                value = plistlib.loads(bounded_zip_read(archive, entry, 1024**2))
                if not isinstance(value, dict):
                    raise Unsupported('Top-level Info.plist is not a dictionary')
                public_keys = ('CFBundleName', 'CFBundleDisplayName', 'CFBundleIdentifier',
                               'CFBundleExecutable', 'CFBundleShortVersionString',
                               'CFBundleVersion', 'MinimumOSVersion')
                metadata.append({k: value[k] for k in public_keys
                                 if isinstance(value.get(k), (str, int, float, bool))})
                executable = value.get('CFBundleExecutable')
                if isinstance(executable, str) and '/' not in executable and '\\' not in executable:
                    executable_candidates.append('/'.join(parts[:2]) + '/' + executable)
        report['app_metadata'] = metadata
        if args.member:
            chosen = args.member
        else:
            preferred = [n for n in names if n.endswith('/AWSCognito.framework/AWSCognito')]
            if len(preferred) == 1:
                chosen = preferred[0]
            elif len(executable_candidates) == 1:
                chosen = executable_candidates[0]
            else:
                raise Unsupported('Select an unambiguous Mach-O member with --member')
        if chosen not in members or not safe_member_name(chosen):
            raise Unsupported('Selected binary member does not exist or has an unsafe path')
        entry = members[chosen]
        if (entry.external_attr >> 16) & 0o170000 == 0o120000:
            raise Unsupported('Selected member is a symbolic link')
        report['selected_member'] = chosen
        return bounded_zip_read(archive, entry), report


def macho_slices(data):
    if data[:4] in (b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf'):
        return [(0, len(data))]
    fat_types = {b'\xca\xfe\xba\xbe': ('>', False), b'\xbe\xba\xfe\xca': ('<', False),
                 b'\xca\xfe\xba\xbf': ('>', True), b'\xbf\xba\xfe\xca': ('<', True)}
    if data[:4] not in fat_types:
        raise Unsupported('Input is not a supported 64-bit Mach-O or fat container')
    endian, fat64 = fat_types[data[:4]]
    count = struct.unpack(endian + 'I', checked_region(data, 4, 4))[0]
    if not 1 <= count <= 16:
        raise Unsupported('Unsupported fat-slice count')
    stride = 32 if fat64 else 20
    checked_region(data, 8, count * stride)
    result = []
    for i in range(count):
        record = checked_region(data, 8 + i * stride, stride)
        values = struct.unpack(endian + ('IIQQII' if fat64 else 'IIIII'), record)
        offset, size = values[2:4]
        checked_region(data, offset, size)
        if offset < 8 + count * stride or size < 32:
            raise Unsupported('Invalid fat-slice boundary')
        if any(offset < old + length and old < offset + size for old, length in result):
            raise Unsupported('Overlapping fat slices are unsupported')
        result.append((offset, size))
    return result


class Mach64:
    def __init__(self, whole, base, size, *, parse_functions=True):
        self.data = memoryview(whole)[base:base + size]
        self.base = base
        magic = bytes(self.data[:4])
        if magic not in (b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf'):
            raise Unsupported('This fat slice is not a supported 64-bit Mach-O')
        self.endian = '<' if magic == b'\xcf\xfa\xed\xfe' else '>'
        _, self.cpu, self.subtype, self.filetype, count, command_bytes, _, _ = self.unpack('8I', 0)
        if count > 4096:
            raise Unsupported('Load-command count exceeds its limit')
        checked_region(self.data, 32, command_bytes)
        self.segments, self.sections, self.dependencies, self.encryption = [], [], [], []
        self.function_starts = []
        self.function_info = None
        self.sym_count = None
        self.warnings = []
        position = 32
        for _ in range(count):
            command, length = self.unpack('II', position)
            if length < 8 or length % 4 or position + length > 32 + command_bytes:
                raise Unsupported('Malformed load-command boundary')
            if command == 0x19:
                if length < 72:
                    raise Unsupported('Truncated segment command')
                name, va, vsize, offset, fsize, _, _, nsects, _ = self.unpack('16s4Q4I', position + 8)
                if nsects > 4096 or 72 + nsects * 80 > length:
                    raise Unsupported('Invalid segment section count')
                checked_region(self.data, offset, fsize)
                segment = {'name': name.rstrip(b'\0').decode('ascii', 'replace'),
                           'va': va, 'vsize': vsize, 'offset': offset, 'filesize': fsize}
                self.segments.append(segment)
                for j in range(nsects):
                    values = self.unpack('16s16sQQ8I', position + 72 + j * 80)
                    section = {'name': values[0].rstrip(b'\0').decode('ascii', 'replace'),
                               'segment': values[1].rstrip(b'\0').decode('ascii', 'replace'),
                               'va': values[2], 'size': values[3], 'offset': values[4],
                               'flags': values[8]}
                    section['file_backed'] = section['flags'] & 0xff not in (1, 0xc, 0x12)
                    if section['file_backed']:
                        checked_region(self.data, section['offset'], section['size'])
                    self.sections.append(section)
            elif command in (0xc, 0x80000018, 0x8000001f, 0x20, 0x80000023):
                if length < 24:
                    raise Unsupported('Truncated dylib load command')
                name_offset, = self.unpack('I', position + 8)
                if not 24 <= name_offset < length:
                    raise Unsupported('Invalid dylib-name offset')
                name = self.cstring(position + name_offset, min(512, length - name_offset))
                self.dependencies.append(name)
            elif command in (0x21, 0x2c):
                if length < (24 if command == 0x2c else 20):
                    raise Unsupported('Truncated encryption command')
                offset, enc_size, cryptid = self.unpack('3I', position + 8)
                checked_region(self.data, offset, enc_size)
                self.encryption.append({'cryptoff': offset, 'cryptsize': enc_size, 'cryptid': cryptid})
            elif command == 0x26:
                if length < 16:
                    raise Unsupported('Truncated function-start command')
                self.function_info = self.unpack('II', position + 8)
            elif command == 2:
                if length < 24:
                    raise Unsupported('Truncated symbol-table command')
                _, self.sym_count, _, _ = self.unpack('4I', position + 8)
            elif command == 0x80000034:
                self.warnings.append('Chained fixups detected: authenticated/encoded ObjC pointers are not decoded')
            position += length
        if position != 32 + command_bytes:
            self.warnings.append('Load-command bytes contain trailing data')
        self.function_parse_status = 'not_parsed'
        self.function_parse_error = None
        if parse_functions:
            try:
                self.read_function_starts()
                self.function_parse_status = 'parsed' if self.function_info else 'absent'
            except Unsupported as error:
                self.function_starts = []
                self.function_parse_status = 'unsupported'
                self.function_parse_error = str(error)
                self.warnings.append('Function-start parsing unsupported; header/metadata inspection continues')

    def unpack(self, fmt, offset):
        return struct.unpack(self.endian + fmt,
                             checked_region(self.data, offset, struct.calcsize(self.endian + fmt)))

    def cstring(self, offset, limit=4096):
        raw = bytes(checked_region(self.data, offset, min(limit, len(self.data) - offset)))
        end = raw.find(b'\0')
        if end < 0:
            raise Unsupported('Unterminated metadata string')
        return raw[:end].decode('utf-8', 'replace')

    def va_offset(self, address, length=1):
        for segment in self.segments:
            delta = address - segment['va']
            if delta >= 0 and delta <= segment['filesize'] and length <= segment['filesize'] - delta:
                offset = segment['offset'] + delta
                checked_region(self.data, offset, length)
                return offset
        raise Unsupported('Virtual address is not backed by file bytes; encoded pointers are unsupported')

    def va_unpack(self, fmt, address):
        return self.unpack(fmt, self.va_offset(address, struct.calcsize(self.endian + fmt)))

    def read_function_starts(self):
        if not self.function_info:
            return
        offset, size = self.function_info
        stream = checked_region(self.data, offset, size)
        text = next((s for s in self.segments if s['name'] == '__TEXT'), None)
        if not text:
            raise Unsupported('Function-start data has no __TEXT segment base')
        terminated = False
        position, address = 0, text['va']
        while position < len(stream):
            delta, shift = 0, 0
            for _ in range(10):
                if position >= len(stream):
                    raise Unsupported('Truncated function-start ULEB128')
                byte = stream[position]
                position += 1
                delta |= (byte & 127) << shift
                shift += 7
                if not byte & 128:
                    break
            else:
                raise Unsupported('Oversized function-start ULEB128')
            if delta == 0:
                terminated = True
                break
            address += delta
            self.va_offset(address)
            self.function_starts.append(address)
            if len(self.function_starts) > MAX_FUNCTIONS:
                raise Unsupported('Function-start count exceeds its limit')
        if not terminated:
            raise Unsupported('Function-start stream has no terminating zero')

    def address_record(self, address):
        result = {'unslid_vm_address': hex(address)}
        try:
            result['file_offset'] = hex(self.base + self.va_offset(address))
        except Unsupported:
            result['file_offset'] = None
        if self.function_parse_status != 'parsed':
            result['listed_in_lc_function_starts'] = None
            return result
        index = bisect.bisect_left(self.function_starts, address)
        exact = index < len(self.function_starts) and self.function_starts[index] == address
        result['listed_in_lc_function_starts'] = exact
        if exact and index + 1 < len(self.function_starts):
            result['size_until_next_lc_function_start'] = self.function_starts[index + 1] - address
        return result

    def methods(self, address):
        if not address:
            return []
        flags, count = self.va_unpack('II', address)
        relative = bool(flags & 0x80000000)
        direct_selector = bool(flags & 0x40000000)
        stride = flags & 0xfffc
        minimum = 12 if relative else 24
        if count > MAX_METHODS or not minimum <= stride <= 256:
            raise Unsupported('Unsupported ObjC method-list count or entry size')
        self.va_offset(address, 8 + count * stride)
        result = []
        for i in range(count):
            entry = address + 8 + i * stride
            if relative:
                name_delta, _, imp_delta = self.va_unpack('iii', entry)
                name_ptr = entry + name_delta
                if not direct_selector:
                    name_ptr, = self.va_unpack('Q', name_ptr)
                implementation = entry + 8 + imp_delta
            else:
                name_ptr, _, implementation = self.va_unpack('3Q', entry)
            selector = self.cstring(self.va_offset(name_ptr), 256)
            if not SELECTOR.fullmatch(selector):
                raise Unsupported('Unexpected selector encoding; no raw metadata string emitted')
            result.append({'selector': selector, 'implementation': self.address_record(implementation),
                           'method_metadata_file_offset': hex(self.base + self.va_offset(entry)),
                           'evidence': 'Objective-C method metadata; not proof of runtime execution'})
        return result

    def class_record(self, address):
        isa, _, _, _, data_bits = self.va_unpack('5Q', address)
        ro = data_bits & ~7
        self.va_offset(ro, 72)
        name_ptr, method_ptr = self.va_unpack('QQ', ro + 24)
        name = self.cstring(self.va_offset(name_ptr), 256)
        if not CLASS_NAME.fullmatch(name):
            raise Unsupported('Unexpected class-name encoding')
        return name, isa, method_ptr

    def menu_classes(self):
        section = next((s for s in self.sections if s['name'] == '__objc_classlist'), None)
        if not section:
            return {'class_pointer_count': 0, 'selected_classes': [], 'unresolved_class_count': 0}
        if section['size'] % 8 or section['size'] // 8 > MAX_CLASSES:
            raise Unsupported('Unsupported ObjC class-list size')
        result, unresolved = [], 0
        for i in range(section['size'] // 8):
            try:
                address, = self.va_unpack('Q', section['va'] + i * 8)
                name, isa, methods = self.class_record(address)
                if 'menu' not in name.lower() and name not in RESEARCH_CLASSES:
                    continue
                item = {'name': name, 'class_metadata': self.address_record(address)}
                try:
                    item['instance_methods'] = self.methods(methods)
                    _, _, meta_methods = self.class_record(isa)
                    item['class_methods'] = self.methods(meta_methods)
                except Unsupported as error:
                    item['unsupported_method_metadata'] = str(error)
                result.append(item)
            except Unsupported:
                unresolved += 1
        return {'class_pointer_count': section['size'] // 8, 'selected_classes': result,
                'unresolved_class_count': unresolved,
                'scope': 'Class names containing menu, plus selected status/overlay/renderer classes; categories are not parsed'}

    def labels(self, allowed):
        result = []
        for section in self.sections:
            if not section['file_backed'] or section['name'] not in ('__cstring', '__ustring'):
                continue
            raw = bytes(checked_region(self.data, section['offset'], section['size']))
            for label in allowed:
                for codec, width in (('utf-8', 1), ('utf-16le' if self.endian == '<' else 'utf-16be', 2)):
                    needle = label.encode(codec) + b'\0' * width
                    position, found = 0, 0
                    while found < 32:
                        offset = raw.find(needle, position)
                        if offset < 0:
                            break
                        position = offset + width
                        if width == 2 and offset % 2:
                            continue
                        if offset and raw[max(0, offset - width):offset] != b'\0' * width:
                            continue
                        result.append({'label': label, 'encoding': codec, 'section': section['name'],
                                       'unslid_vm_address': hex(section['va'] + offset),
                                       'file_offset': hex(self.base + section['offset'] + offset),
                                       'evidence': 'Exact allowlisted string; does not establish feature behavior'})
                        found += 1
        return result

    def report(self, labels):
        arch = {0x100000c: 'arm64', 0x1000007: 'x86_64'}.get(self.cpu, 'other-64-bit')
        return {'architecture': arch, 'cpu_type': self.cpu, 'cpu_subtype': self.subtype,
                'slice_file_offset': hex(self.base), 'slice_bytes': len(self.data),
                'byte_order': 'little' if self.endian == '<' else 'big',
                'filetype': self.filetype, 'dependencies': self.dependencies,
                'encryption_commands': self.encryption,
                'fairplay_note': 'cryptid=0 means no active marker in that command; it does not exclude custom protection',
                'section_count': len(self.sections), 'symbol_record_count': self.sym_count,
                'lc_function_start_count': len(self.function_starts) if self.function_parse_status == 'parsed' else None,
                'function_starts_status': self.function_parse_status,
                'function_starts_error': self.function_parse_error,
                'objc_menu_metadata': self.menu_classes(), 'allowlisted_labels': self.labels(labels),
                'warnings': self.warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument('--ipa', type=Path)
    sources.add_argument('--binary', type=Path)
    parser.add_argument('--member', help='Explicit ZIP member to inspect; only valid with --ipa')
    parser.add_argument('--label', action='append', default=[], help='Additional exact public UI label, at most 80 characters')
    parser.add_argument('--expect-binary-sha256', help='Compare with a caller-supplied hash; does not establish historical catalog applicability')
    parser.add_argument('--output', type=Path, help='New JSON report; an existing file is never overwritten')
    args = parser.parse_args()
    if args.member and not args.ipa:
        parser.error('--member requires --ipa')
    if args.expect_binary_sha256 and not re.fullmatch('[0-9a-fA-F]{64}', args.expect_binary_sha256):
        parser.error('Expected SHA256 must contain exactly 64 hexadecimal characters')
    labels = list(dict.fromkeys(DEFAULT_LABELS + tuple(args.label)))
    if len(labels) > 100 or any(not 1 <= len(s) <= 80 or not s.isprintable() or '://' in s for s in labels):
        parser.error('Labels must be short, printable public text, with at most 100 labels total')
    if args.output and (args.output.exists() or args.output.resolve() == (args.ipa or args.binary).resolve()):
        parser.error('Output must be a new file distinct from the input')
    try:
        data, source = load_input(args)
        binary_hash = hashlib.sha256(data).hexdigest()
        expected = args.expect_binary_sha256.lower() if args.expect_binary_sha256 else None
        report = {'schema_version': 1, 'tool': 'read-only-ipa-menu-inspector', 'source': source,
                  'binary_sha256': binary_hash, 'expected_binary_sha256': expected,
                  'historical_hash_scope_matches': binary_hash == expected if expected else None,
                  'expected_binary_hash_matches': binary_hash == expected if expected else None,
                  'historical_hash_scope_field_is_legacy_expected_hash_alias': True,
                  'case_reference_eligibility': 'not_assessed',
                  'address_convention': 'unslid VM addresses are slice virtual addresses; file offsets include the fat-slice base',
                  'slices': [],
                  'limits': {'no_extraction': True, 'no_network': True, 'no_execution': True,
                             'no_patching': True, 'no_unrestricted_string_dump': True},
                  'interpretation': 'Metadata and selected static strings do not prove runtime execution, feature operation, or account/server state'}
        for base, size in macho_slices(data):
            try:
                report['slices'].append(Mach64(data, base, size).report(labels))
            except Unsupported as error:
                report['slices'].append({'slice_file_offset': hex(base), 'slice_bytes': size,
                                         'unsupported': str(error)})
        if args.output:
            from report_io import publish_json
            publish_json(args.output, report)
        else:
            sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
        return 0
    except (OSError, ValueError, RuntimeError, zlib.error, zipfile.BadZipFile, plistlib.InvalidFileException, ExpatError, struct.error) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
