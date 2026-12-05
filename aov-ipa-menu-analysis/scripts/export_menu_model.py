#!/usr/bin/env python3
"""Export bounded Objective-C structure and code fingerprints, never source/code blobs.

Read-only IPA input; an explicit Mach-O member is required. This is a structural
research model, not a ready-to-run menu, decompiler, patcher, or feature adapter.
"""

import argparse
import bisect
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
from types import SimpleNamespace
import zipfile
import zlib
from xml.parsers.expat import ExpatError

import inspect_ipa_menu as inspector
from report_io import publish_json


MAX_FIELDS = 2048
MAX_TOTAL_METHODS = 32768
MAX_TOTAL_FIELDS = 32768
MAX_TOTAL_EDGES = 32768
MAX_CODE_INTERVAL = 1024 * 1024
MAX_EDGES = 2048
DEFAULT_PREFIXES = ('Menu', 'TD', 'MERMenu')
DEFAULT_CLASSES = ('ImGuiDrawView', 'MetalContext')
IDENTIFIER = re.compile(r'[A-Za-z_$][A-Za-z0-9_$.]{0,255}\Z')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked_identifier(value):
    if not IDENTIFIER.fullmatch(value):
        raise inspector.Unsupported('Unsupported metadata identifier encoding')
    return value


def valid_type(value):
    """Recognize common ObjC encodings; reject unknown layouts instead of dumping text."""
    if not value or len(value) > 1024 or not value.isascii():
        raise inspector.Unsupported('Unsupported type encoding')
    pos = 0

    def quoted():
        nonlocal pos
        end = value.find('"', pos + 1)
        if end < 0 or not re.fullmatch(r'[A-Za-z0-9_$.<>?]*', value[pos + 1:end]):
            raise inspector.Unsupported('Unsupported quoted type identifier')
        pos = end + 1

    def one(depth=0):
        nonlocal pos
        if depth > 32 or pos >= len(value):
            raise inspector.Unsupported('Truncated or deeply nested type encoding')
        while pos < len(value) and value[pos] in 'rnNoORV':
            pos += 1
        if pos >= len(value):
            raise inspector.Unsupported('Truncated type qualifier')
        kind = value[pos]
        pos += 1
        if kind == '^':
            one(depth + 1)
        elif kind == '@':
            if pos < len(value) and value[pos] == '?':
                pos += 1
            elif pos < len(value) and value[pos] == '"':
                quoted()
        elif kind == 'b':
            start = pos
            while pos < len(value) and value[pos].isdigit():
                pos += 1
            if start == pos:
                raise inspector.Unsupported('Missing bitfield size')
        elif kind == '[':
            start = pos
            while pos < len(value) and value[pos].isdigit():
                pos += 1
            if start == pos:
                raise inspector.Unsupported('Missing array count')
            one(depth + 1)
            if pos >= len(value) or value[pos] != ']':
                raise inspector.Unsupported('Unterminated array type')
            pos += 1
        elif kind in '{(':
            close = '}' if kind == '{' else ')'
            start = pos
            while pos < len(value) and value[pos] not in '=' + close:
                pos += 1
            name = value[start:pos]
            if not name or (name != '?' and not IDENTIFIER.fullmatch(name)):
                raise inspector.Unsupported('Unsupported aggregate name')
            if pos < len(value) and value[pos] == '=':
                pos += 1
                while pos < len(value) and value[pos] != close:
                    if value[pos] == '"':
                        quoted()
                    one(depth + 1)
            if pos >= len(value) or value[pos] != close:
                raise inspector.Unsupported('Unterminated aggregate type')
            pos += 1
        elif kind not in 'cislqCISLQfdDBv*#:?':
            raise inspector.Unsupported('Unrecognized type encoding')

    while pos < len(value):
        one()
        if pos < len(value) and value[pos] in '+-':
            pos += 1
        while pos < len(value) and value[pos].isdigit():
            pos += 1
    return value


class ModelReader:
    def __init__(self, image, base, size, *, classes=(), prefixes=()):
        self.macho = inspector.Mach64(image, base, size)
        self.classes = set(classes or DEFAULT_CLASSES) if not prefixes else set(classes)
        self.prefixes = tuple(prefixes or (() if classes else DEFAULT_PREFIXES))
        self.total_methods = 0
        self.total_fields = 0
        self.total_edges = 0
        self.interval_cache = {}
        self.class_index = {}
        self.data_in_code, self.data_in_code_status = self.read_data_in_code()
        self.data_in_code_starts = [first for first, _ in self.data_in_code]

    def selected(self, name):
        return name in self.classes or any(name.startswith(prefix) for prefix in self.prefixes)

    def string(self, pointer, *, type_encoding=False):
        value = self.macho.cstring(self.macho.va_offset(pointer), 1024 if type_encoding else 256)
        return valid_type(value) if type_encoding else checked_identifier(value)

    def list_header(self, address, minimum, maximum=MAX_FIELDS):
        stride, count = self.macho.va_unpack('II', address)
        if not minimum <= stride <= 256 or count > maximum:
            raise inspector.Unsupported('Unsupported metadata list count/stride')
        self.total_fields += count
        if self.total_fields > MAX_TOTAL_FIELDS:
            raise inspector.Unsupported('Total field metadata budget exceeded')
        self.macho.va_offset(address, 8 + count * stride)
        return stride, count

    def read_data_in_code(self):
        ranges = []
        cursor = 32
        try:
            for _ in range(self.macho.unpack('I', 16)[0]):
                command, command_length = self.macho.unpack('II', cursor)
                if command == 0x29:
                    if command_length < 16:
                        raise inspector.Unsupported('Truncated LC_DATA_IN_CODE')
                    offset, size = self.macho.unpack('II', cursor + 8)
                    if size % 8 or size // 8 > 65536:
                        raise inspector.Unsupported('Unsupported data-in-code table')
                    inspector.checked_region(self.macho.data, offset, size)
                    for at in range(offset, offset + size, 8):
                        start, length, _ = self.macho.unpack('IHH', at)
                        inspector.checked_region(self.macho.data, start, length)
                        ranges.append((start, start + length))
                cursor += command_length
        except inspector.Unsupported:
            return [], 'unsupported'
        merged = []
        for first, last in sorted(ranges):
            if first == last:
                continue
            if merged and first <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(last, merged[-1][1]))
            else:
                merged.append((first, last))
        return merged, 'parsed' if ranges else 'absent_or_empty'

    def code_interval(self, address):
        if address in self.interval_cache:
            return self.interval_cache[address]
        m = self.macho
        result = {'status': 'unverified', 'sha256': None,
                  'scope': 'Interval between adjacent LC_FUNCTION_STARTS; not proven complete function/CFG'}
        if any(e['cryptid'] for e in m.encryption):
            result['reason'] = 'active_encryption_marker'
        elif m.function_parse_status != 'parsed':
            result['reason'] = 'function_starts_' + m.function_parse_status
        else:
            i = bisect.bisect_left(m.function_starts, address)
            if i >= len(m.function_starts) or m.function_starts[i] != address:
                result['reason'] = 'implementation_not_listed_as_function_start'
            elif i + 1 == len(m.function_starts):
                result['reason'] = 'no_following_function_start'
            else:
                end = m.function_starts[i + 1]
                section = next((s for s in m.sections if s['file_backed'] and
                                s['flags'] & 0x80000400 and s['va'] <= address < end <= s['va'] + s['size']), None)
                if not section:
                    result['reason'] = 'interval_not_inside_one_instruction_section'
                elif end - address > MAX_CODE_INTERVAL:
                    result['reason'] = 'interval_exceeds_limit'
                else:
                    offset = m.va_offset(address, end - address)
                    raw = m.data[offset:offset + end - address]
                    result.update(status='fingerprinted', sha256=digest(raw), bytes=len(raw),
                                  start_unslid_vm_address=hex(address), end_exclusive_unslid_vm_address=hex(end),
                                  file_offset=hex(m.base + offset), section=section['name'],
                                  data_in_code_status=self.data_in_code_status)
                    if m.cpu == 0x100000c and m.endian == '<' and not address % 4 and len(raw) % 4 == 0 and self.data_in_code_status != 'unsupported':
                        edges = []
                        truncated = False
                        for at in range(0, len(raw), 4):
                            range_index = bisect.bisect_right(self.data_in_code_starts, offset + at + 3) - 1
                            if range_index >= 0 and self.data_in_code[range_index][1] > offset + at:
                                continue
                            word = int.from_bytes(raw[at:at + 4], 'little')
                            if word & 0x7c000000 == 0x14000000:
                                if len(edges) >= MAX_EDGES or self.total_edges >= MAX_TOTAL_EDGES:
                                    truncated = True
                                    break
                                immediate = word & 0x3ffffff
                                if immediate & 0x2000000:
                                    immediate -= 0x4000000
                                edges.append({'site': hex(address + at), 'kind': 'BL' if word & 0x80000000 else 'B',
                                              'target': hex(address + at + 4 * immediate)})
                                self.total_edges += 1
                        result.update(direct_branch_candidates=edges,
                                      branch_candidates_truncated=truncated,
                                      branch_scope='Lexical ARM64 B/BL candidates, excludes declared data-in-code; reachability, imports and indirect dispatch unresolved')
                    else:
                        result['branch_candidates_status'] = 'unsupported_architecture_alignment_or_data_in_code'
        self.interval_cache[address] = result
        return result

    def methods(self, address):
        if not address:
            return []
        m = self.macho
        flags, count = m.va_unpack('II', address)
        relative, direct = bool(flags & 0x80000000), bool(flags & 0x40000000)
        stride = flags & 0xfffc
        if count > inspector.MAX_METHODS or not (12 if relative else 24) <= stride <= 256:
            raise inspector.Unsupported('Unsupported ObjC method-list layout')
        self.total_methods += count
        if self.total_methods > MAX_TOTAL_METHODS:
            raise inspector.Unsupported('Total selected method budget exceeded')
        m.va_offset(address, 8 + count * stride)
        result = []
        for i in range(count):
            entry = address + 8 + i * stride
            if relative:
                nd, td, imp = m.va_unpack('iii', entry)
                name_pointer = entry + nd
                if not direct:
                    name_pointer, = m.va_unpack('Q', name_pointer)
                type_pointer, implementation = entry + 4 + td, entry + 8 + imp
            else:
                name_pointer, type_pointer, implementation = m.va_unpack('3Q', entry)
            selector = m.cstring(m.va_offset(name_pointer), 256)
            if not inspector.SELECTOR.fullmatch(selector):
                raise inspector.Unsupported('Unsupported selector encoding')
            item = {'selector': selector, 'implementation': m.address_record(implementation),
                    'method_metadata_file_offset': hex(m.base + m.va_offset(entry)),
                    'type_encoding': None, 'type_status': 'unverified',
                    'code_interval_key': hex(implementation),
                    'code_interval': {key: value for key, value in self.code_interval(implementation).items()
                                      if key not in ('direct_branch_candidates', 'branch_candidates_truncated', 'branch_scope')}}
            try:
                item.update(type_encoding=self.string(type_pointer, type_encoding=True), type_status='parsed')
            except inspector.Unsupported as error:
                item['type_error'] = str(error)
            result.append(item)
        return result

    def properties(self, address):
        if not address:
            return []
        stride, count = self.list_header(address, 16)
        result = []
        for i in range(count):
            name, attributes = self.macho.va_unpack('QQ', address + 8 + i * stride)
            item = {'name': self.string(name), 'type_encoding': None, 'attributes': [], 'status': 'parsed'}
            raw = self.macho.cstring(self.macho.va_offset(attributes), 2048)
            try:
                for token in raw.split(','):
                    if token.startswith('T'):
                        item['type_encoding'] = valid_type(token[1:])
                    elif token in ('R', 'C', '&', 'N', 'D', 'W', 'P'):
                        item['attributes'].append(token)
                    elif token.startswith(('V', 'G', 'S')):
                        value = token[1:]
                        if not (inspector.SELECTOR.fullmatch(value) if token[0] in 'GS' else IDENTIFIER.fullmatch(value)):
                            raise inspector.Unsupported('Unsupported property attribute')
                        item['attributes'].append({'kind': token[0], 'name': value})
                    else:
                        raise inspector.Unsupported('Unrecognized property attribute')
                if item['type_encoding'] is None:
                    raise inspector.Unsupported('Property type not supplied')
            except inspector.Unsupported as error:
                item.update(status='partial', reason=str(error))
            result.append(item)
        return result

    def ivars(self, address):
        if not address:
            return []
        stride, count = self.list_header(address, 32)
        result = []
        for i in range(count):
            offset_pointer, name, type_pointer, alignment, size = self.macho.va_unpack('QQQII', address + 8 + i * stride)
            item = {'name': self.string(name), 'type_encoding': None, 'type_status': 'unverified',
                    'offset': None, 'offset_status': 'unverified', 'alignment_log2': alignment, 'bytes': size}
            try:
                item.update(type_encoding=self.string(type_pointer, type_encoding=True), type_status='parsed')
            except inspector.Unsupported as error:
                item['type_error'] = str(error)
            try:
                offset, = self.macho.va_unpack('i', offset_pointer)
                item.update(offset=offset, offset_status='parsed')
            except inspector.Unsupported:
                item['offset_reason'] = 'offset_pointer_not_file_backed'
            result.append(item)
        return result

    def class_info(self, address):
        isa, superclass, _, _, data_bits = self.macho.va_unpack('5Q', address)
        ro = data_bits & ~7  # Only the documented low flags; encoded/PAC pointers remain unsupported.
        self.macho.va_offset(ro, 72)
        flags, _, instance_size, _ = self.macho.va_unpack('4I', ro)
        name, methods, _, ivars, _, properties = self.macho.va_unpack('6Q', ro + 24)
        return {'name': self.string(name), 'address': address, 'isa': isa, 'superclass': superclass,
                'ro_flags': flags, 'instance_size': instance_size,
                'methods_pointer': methods, 'ivars_pointer': ivars, 'properties_pointer': properties}

    def class_report(self, info):
        item = {'name': info['name'], 'class_metadata': self.macho.address_record(info['address']),
                'superclass': None,
                'superclass_status': ('root_class' if info['ro_flags'] & 2 else 'zero_pointer_unresolved') if not info['superclass'] else 'unresolved',
                'ro_flags': hex(info['ro_flags']), 'declared_instance_size': info['instance_size'],
                'status': 'parsed'}
        if not info['superclass'] and not info['ro_flags'] & 2:
            item['superclass_reason'] = 'Zero may be an external binding slot; RO_ROOT is not set'
        if info['superclass']:
            try:
                item.update(superclass=self.class_info(info['superclass'])['name'], superclass_status='resolved_local_metadata')
            except inspector.Unsupported:
                item['superclass_reason'] = 'External/encoded superclass pointer not resolved from raw bytes'
        for field, operation, pointer in (
                ('instance_methods', self.methods, info['methods_pointer']),
                ('properties', self.properties, info['properties_pointer']),
                ('ivars', self.ivars, info['ivars_pointer'])):
            try:
                item[field] = operation(pointer)
            except inspector.Unsupported as error:
                item[field] = None
                item[field + '_error'] = str(error)
                item['status'] = 'partial'
        try:
            meta = self.class_info(info['isa'])
            item['class_methods'] = self.methods(meta['methods_pointer'])
        except inspector.Unsupported as error:
            item.update(class_methods=None, class_methods_error=str(error), status='partial')
        return item

    def categories(self):
        section = next((s for s in self.macho.sections if s['name'] == '__objc_catlist'), None)
        if not section:
            return {'status': 'absent', 'entries': [], 'unresolved': []}
        if section['size'] % 8 or section['size'] // 8 > inspector.MAX_CLASSES:
            return {'status': 'unsupported', 'entries': [], 'unresolved': [], 'reason': 'Category list exceeds layout/budget'}
        entries, unresolved = [], []
        for i in range(section['size'] // 8):
            at = section['va'] + i * 8
            try:
                pointer, = self.macho.va_unpack('Q', at)
                name, owner, instance, methods, _, properties = self.macho.va_unpack('6Q', pointer)
                category = {'name': self.string(name), 'metadata': self.macho.address_record(pointer)}
                if owner not in self.class_index:
                    category.update(reason='Target class not resolved locally; no name-based association guessed')
                    unresolved.append(category)
                    continue
                owner_name = self.class_index[owner]['name']
                if not self.selected(owner_name):
                    continue
                category.update(class_name=owner_name, instance_methods=self.methods(instance),
                                class_methods=self.methods(methods), properties=self.properties(properties),
                                scope='Raw six-pointer category prefix; protocols and optional class properties not parsed')
                entries.append(category)
            except inspector.Unsupported as error:
                unresolved.append({'category_pointer_slot': hex(at), 'reason': str(error)})
        return {'status': 'partial' if unresolved else 'parsed', 'entries': entries, 'unresolved': unresolved}

    def report(self):
        m = self.macho
        section = next((s for s in m.sections if s['name'] == '__objc_classlist'), None)
        unresolved, selected = [], []
        total = 0
        if section:
            if section['size'] % 8 or section['size'] // 8 > inspector.MAX_CLASSES:
                raise inspector.Unsupported('Unsupported class-list size')
            total = section['size'] // 8
            for i in range(total):
                at = section['va'] + 8 * i
                try:
                    pointer, = m.va_unpack('Q', at)
                    info = self.class_info(pointer)
                    self.class_index[pointer] = info
                    if self.selected(info['name']):
                        selected.append(info)
                except inspector.Unsupported as error:
                    unresolved.append({'class_pointer_slot': hex(at), 'reason': str(error)})
        classes = [self.class_report(info) for info in selected]
        categories = self.categories()
        methods = [method for cls in classes for key in ('instance_methods', 'class_methods') for method in cls.get(key) or []]
        for category in categories['entries']:
            methods.extend(category['instance_methods'] + category['class_methods'])
        field_partial = any(p['status'] != 'parsed' for cls in classes for p in cls.get('properties') or [])
        field_partial |= any(p['status'] != 'parsed' for category in categories['entries'] for p in category['properties'])
        field_partial |= any(v['type_status'] != 'parsed' or v['offset_status'] != 'parsed' for cls in classes for v in cls.get('ivars') or [])
        field_partial |= any(v['type_status'] != 'parsed' for v in methods)
        field_partial |= any(c['superclass_status'] in ('unresolved', 'zero_pointer_unresolved') for c in classes)
        return {'status': 'partial' if unresolved or field_partial or any(c['status'] != 'parsed' for c in classes) or categories['status'] in ('partial', 'unsupported') else 'parsed',
                'architecture': {0x100000c: 'arm64', 0x1000007: 'x86_64'}.get(m.cpu, 'other_64_bit'),
                'cpu_type': m.cpu, 'cpu_subtype': m.subtype, 'slice_file_offset': hex(m.base),
                'slice_bytes': len(m.data), 'slice_sha256': digest(m.data),
                'selection': {'exact_classes': sorted(self.classes), 'prefixes': list(self.prefixes)},
                'class_pointer_count': total, 'selected_class_count': len(classes),
                'resolved_class_inventory': [{'name': info['name'], 'class_metadata': m.address_record(address),
                                              'selected': self.selected(info['name'])}
                                             for address, info in sorted(self.class_index.items())],
                'unresolved_classes': unresolved, 'classes': classes, 'categories': categories,
                'method_count': len(methods),
                'method_type_encodings_parsed': sum(v['type_status'] == 'parsed' for v in methods),
                'fingerprinted_code_intervals': sum(v['code_interval']['status'] == 'fingerprinted' for v in methods),
                'unique_code_intervals': {hex(address): interval for address, interval in sorted(self.interval_cache.items())},
                'function_starts_status': m.function_parse_status, 'encryption_commands': m.encryption,
                'warnings': m.warnings}


def export(path, member, *, classes=(), prefixes=()):
    if not member:
        raise ValueError('An explicit --member is required after variant discovery')
    for value in (*classes, *prefixes):
        checked_identifier(value)
    image, source = inspector.load_input(SimpleNamespace(ipa=Path(path), binary=None, member=member))
    slices = []
    for base, size in inspector.macho_slices(image):
        try:
            slices.append(ModelReader(image, base, size, classes=classes, prefixes=prefixes).report())
        except (inspector.Unsupported, struct.error) as error:
            slices.append({'status': 'unsupported', 'slice_file_offset': hex(base),
                           'slice_bytes': size, 'slice_sha256': digest(memoryview(image)[base:base + size]),
                           'reason': str(error)})
    if inspector.file_hash(Path(path)) != source['source_sha256']:
        raise ValueError('Source IPA changed during export')
    return {'schema_version': 1, 'tool': 'ipa-menu-structural-exporter', 'source': source,
            'binary_sha256': digest(image), 'slices': slices,
            'actions': {'ipa_modified': False, 'code_blobs_exported': False, 'app_executed': False},
            'limits': ['This structural model is not recovered source or an independently runnable menu.',
                       'Properties, ivars and method names/types establish metadata, not feature behavior.',
                       'External bindings, chained fixups, PAC and shared-cache pointers are not decoded.',
                       'Code intervals/fingerprints and lexical direct branches do not resolve control flow, indirect calls, callbacks or runtime state.',
                       'No general Swift/C++/IL2CPP decompilation, dynamic provider reconstruction, signing, injection or iOS execution is performed.',
                       'Only the selected ZIP member is read with CRC verification; whole-archive CRC is not tested here.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ipa', type=Path, required=True)
    parser.add_argument('--member', required=True)
    parser.add_argument('--class', dest='classes', action='append', default=[], help='Exact ObjC class name, repeatable')
    parser.add_argument('--class-prefix', dest='prefixes', action='append', default=[], help='Literal class prefix, repeatable; no regex evaluation')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise FileExistsError('Report destination already exists')
        report = export(args.ipa.resolve(strict=True), args.member, classes=args.classes, prefixes=args.prefixes)
        publish_json(args.output, report)
        print(json.dumps({'report': str(args.output.resolve()), 'slices': len(report['slices']),
                          'selected_classes': sum(s.get('selected_class_count', 0) for s in report['slices']),
                          'methods': sum(s.get('method_count', 0) for s in report['slices'])}))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, struct.error, zipfile.BadZipFile, zlib.error, ExpatError) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
