#!/usr/bin/env python3
"""Read bounded UI layout evidence from explicit Objective-C methods in an IPA.

The stdlib path exports metadata/function-interval provenance. --disassemble
opts into an existing Capstone installation; no dependency is downloaded.
Numeric candidates and selected UIKit call arguments are static evidence,
not recovered source, pixel measurements, a complete CFG, or runtime results.
"""

import argparse
from collections import deque
import hashlib
import importlib
import json
import math
from pathlib import Path
import plistlib
import struct
import sys
from types import SimpleNamespace
import zipfile
import zlib
from xml.parsers.expat import ExpatError

import export_menu_model as models
import inspect_ipa_menu as inspector
from report_io import publish_json


DEFAULT_SELECTORS = (
    'loadView', 'layoutMenu', 'row:key:frame:', 'slider:key:min:max:frame:',
    'choice:kind:key:frame:', 'dragBubble:', 'dragMenu:', 'buildPage',
    'buildPickerWithTitle:remote:', 'layoutPicker', 'setMenuVisible:', 'selectTab:',
)
DEFAULT_LABELS = ('MAIN', 'AIMBOT', 'MODSKIN', 'AUTO', 'MACRO', 'TUMADAM')
MAX_WINDOW = 65536
MAX_TOTAL_CODE = 2 * 1024**2
MAX_METHODS = 64
MAX_RECORDS = 1024
# Registers follow ARM64 Objective-C/HFA allocation, not selector-colon index.
CALL_SCALARS = {
    'colorWithRed:green:blue:alpha:': [('red', 'd0'), ('green', 'd1'), ('blue', 'd2'), ('alpha', 'd3')],
    'colorWithWhite:alpha:': [('white', 'd0'), ('alpha', 'd1')],
    'systemFontOfSize:weight:': [('point_size', 'd0'), ('weight', 'd1')],
    'monospacedSystemFontOfSize:weight:': [('point_size', 'd0'), ('weight', 'd1')],
    'systemFontOfSize:': [('point_size', 'd0')],
    'setCornerRadius:': [('radius', 'd0')], 'setBorderWidth:': [('width', 'd0')],
    'setAlpha:': [('alpha', 'd0')], 'setMinimumScaleFactor:': [('scale', 'd0')],
    'setMinimumPressDuration:': [('seconds', 'd0')],
    'setAllowableMovement:': [('points', 'd0')],
    'setFrame:': [('x', 'd0'), ('y', 'd1'), ('width', 'd2'), ('height', 'd3')],
    'initWithFrame:': [('x', 'd0'), ('y', 'd1'), ('width', 'd2'), ('height', 'd3')],
    'setCenter:': [('x', 'd0'), ('y', 'd1')],
    'setContentSize:': [('width', 'd0'), ('height', 'd1')],
    'row:key:frame:': [('x', 'd0'), ('y', 'd1'), ('width', 'd2'), ('height', 'd3')],
    'choice:kind:key:frame:': [('x', 'd0'), ('y', 'd1'), ('width', 'd2'), ('height', 'd3')],
    'slider:key:min:max:frame:': [('minimum', 's0'), ('maximum', 's1'), ('x', 'd2'), ('y', 'd3'), ('width', 'd4'), ('height', 'd5')],
    'animateWithDuration:delay:options:animations:completion:': [('seconds', 'd0'), ('delay', 'd1'), ('options', 'x2')],
    'setRowHeight:': [('points', 'd0')],
}


def capstone_module(module_dir=None):
    """Use only an installed package, with an optional explicit search directory."""
    if module_dir is None:
        try:
            return importlib.import_module('capstone')
        except ImportError:
            return None
    directory = Path(module_dir).resolve(strict=True)
    if not directory.is_dir():
        raise ValueError('Capstone module directory must be a directory')
    sys.path.insert(0, str(directory))
    try:
        return importlib.import_module('capstone')
    except ImportError:
        return None
    finally:
        sys.path.remove(str(directory))


def dispatch_stubs(macho):
    symtab, indirect, sections = None, None, []
    at = 32
    for _ in range(macho.unpack('I', 16)[0]):
        cmd, size = macho.unpack('II', at)
        if cmd == 2:
            symtab = macho.unpack('4I', at + 8)
        elif cmd == 0xb:
            if size < 80:
                raise inspector.Unsupported('Truncated dynamic symbol command')
            indirect = macho.unpack('18I', at + 8)[12:14]
        elif cmd == 0x19:
            for i in range(macho.unpack('I', at + 64)[0]):
                fields = macho.unpack('16s16sQQ8I', at + 72 + i * 80)
                if fields[8] & 255 == 8:
                    sections.append((fields[2], fields[3], fields[9], fields[10]))
        at += size
    if not symtab or not indirect:
        return {}
    off, count, stroff, strsize = symtab
    if count > 1000000 or strsize > 64 * 1024**2 or indirect[1] > 1000000:
        raise inspector.Unsupported('Symbol/stub table exceeds layout research budget')
    inspector.checked_region(macho.data, off, count * 16)
    strings = bytes(inspector.checked_region(macho.data, stroff, strsize))
    inspector.checked_region(macho.data, indirect[0], indirect[1] * 4)
    names = {}
    allowed = {'_objc_msgSend', '_objc_msgSendSuper2', '_objc_retain',
               '_objc_retainAutoreleasedReturnValue', '_objc_retainAutoreleaseReturnValue'}
    for i in range(count):
        index, = macho.unpack('I', off + i * 16)
        if index >= len(strings):
            continue
        end = strings.find(b'\0', index, min(index + 128, len(strings)))
        if end < 0:
            continue
        name = strings[index:end].decode('ascii', 'replace')
        if name in allowed:
            names[i] = name
    result = {}
    for address, size, first, stride in sections:
        if not stride or size % stride or first + size // stride > indirect[1]:
            raise inspector.Unsupported('Invalid import-stub indirect-symbol range')
        for i in range(size // stride):
            index, = macho.unpack('I', indirect[0] + 4 * (first + i))
            if index in names:
                result[address + i * stride] = names[index]
    return result


def number(kind, value, bits, sources):
    if kind == 'float' and (not math.isfinite(value)):
        return None
    return kind, value, bits, tuple(sorted(set(sources)))


def as_float(value, bits):
    if not value:
        return None
    if value[0] == 'zero_vector':
        return number('float', 0.0, bits, value[3])
    return value if value[0] == 'float' and value[2] == bits else None


def scalar_record(value):
    if not value or value[0] not in {'integer', 'float'}:
        return {'status': 'unknown', 'value': None}
    return {'status': 'resolved_constant', 'value': value[1], 'storage_kind': value[0],
            'bits': value[2], 'provenance': list(value[3])}


class WindowReader:
    def __init__(self, reader, capstone, labels):
        self.reader, self.macho, self.cs = reader, reader.macho, capstone
        self.labels = set(labels)
        self.stubs = dispatch_stubs(self.macho)

    @staticmethod
    def register(instruction, register):
        name = instruction.reg_name(register)
        if name in {'wzr', 'xzr'}:
            return 'xzr'
        if name.startswith('w') and name[1:].isdigit():
            return 'x' + name[1:]
        if name[:1] in {'s', 'd', 'q', 'v'} and name[1:].split('.')[0].isdigit():
            return 'v' + name[1:].split('.')[0]
        return name

    def label(self, address):
        sec = next((s for s in self.macho.sections if s['name'] == '__cfstring'
                    and s['va'] <= address < s['va'] + s['size']), None)
        if not sec or (address - sec['va']) % 32:
            return None
        try:
            flags, ptr, length = self.macho.va_unpack('3Q', address + 8)
            if length > 80:
                return None
            width = 2 if flags & 16 else 1
            raw = bytes(inspector.checked_region(self.macho.data,
                        self.macho.va_offset(ptr, length * width), length * width))
            text = raw.decode('utf-16-le' if width == 2 else 'utf-8')
            return text if text in self.labels else None
        except (ValueError, UnicodeError):
            return None

    def load(self, address, register, site):
        sec = next((s for s in self.macho.sections if s['file_backed']
                    and s['va'] <= address < s['va'] + s['size']), None)
        if not sec:
            return None
        if sec['name'] == '__objc_selrefs':
            pointer, = self.macho.va_unpack('Q', address)
            text = self.macho.cstring(self.macho.va_offset(pointer), 256)
            if inspector.SELECTOR.fullmatch(text):
                return 'selector', text, 64, (hex(site),)
        if register[:1] in {'s', 'd'} and sec['segment'] in {'__TEXT', '__DATA_CONST'} and sec['name'] in {'__const', '__literal4', '__literal8'}:
            bits = 32 if register[0] == 's' else 64
            offset = self.macho.va_offset(address, bits // 8)
            value, = self.macho.unpack('f' if bits == 32 else 'd', offset)
            return number('float', value, bits, [hex(site), 'file:' + hex(self.macho.base + offset)])
        return None

    def transfer(self, ins, incoming):
        # Capstone ARM64 operand constants: REG=1, IMM=2, MEM=3, FP=4.
        ops, state = ins.operands, dict(incoming)
        dest = self.register(ins, ops[0].reg) if ops and ops[0].type == 1 else None
        raw_dest = ins.reg_name(ops[0].reg) if dest else ''
        bits = 32 if raw_dest[:1] in {'w', 's'} else 64
        source = [hex(ins.address)]
        value = None
        if dest:
            if ins.mnemonic in {'adr', 'adrp'} and len(ops) == 2 and ops[1].type == 2:
                value = 'address', ops[1].imm, 64, tuple(source)
            elif ins.mnemonic == 'mov' and len(ops) == 2:
                if ops[1].type == 2:
                    value = number('integer', ops[1].imm & ((1 << bits) - 1), bits, source)
                elif ops[1].type == 1:
                    value = incoming.get(self.register(ins, ops[1].reg))
            elif ins.mnemonic == 'movk' and len(ops) == 2 and ops[1].type == 2:
                old = incoming.get(dest)
                if old and old[0] == 'integer':
                    shift = ops[1].shift.value
                    n = (old[1] & ~(65535 << shift)) | (ops[1].imm << shift)
                    value = number('integer', n & ((1 << bits) - 1), bits, old[3] + tuple(source))
            elif ins.mnemonic in {'add', 'sub'} and len(ops) == 3 and ops[1].type == 1 and ops[2].type == 2:
                old = incoming.get(self.register(ins, ops[1].reg))
                if old and old[0] in {'address', 'integer'}:
                    delta = ops[2].imm << ops[2].shift.value
                    n = old[1] + delta * (-1 if ins.mnemonic == 'sub' else 1)
                    value = old[0], n & ((1 << bits) - 1), bits, tuple(sorted(set(old[3] + tuple(source))))
                    label = self.label(value[1]) if value[0] == 'address' else None
                    if label:
                        value = 'label', label, 64, value[3]
            elif ins.mnemonic == 'fmov' and len(ops) == 2:
                if ops[1].type == 4:
                    value = number('float', ops[1].fp, bits, source)
                elif ops[1].type == 1:
                    old = incoming.get(self.register(ins, ops[1].reg))
                    if raw_dest[:1] in {'s', 'd'}:
                        if old and old[0] == 'integer':
                            data = (old[1] & ((1 << bits) - 1)).to_bytes(bits // 8, 'little')
                            value = number('float', struct.unpack('<f' if bits == 32 else '<d', data)[0], bits, old[3] + tuple(source))
                        else:
                            value = as_float(old, bits)
                    elif old and old[0] == 'float':
                        packed = struct.pack('<f' if old[2] == 32 else '<d', old[1])
                        value = number('integer', int.from_bytes(packed, 'little'), bits, old[3] + tuple(source))
            elif ins.mnemonic == 'movi' and len(ops) == 2 and ops[1].type == 2 and ops[1].imm == 0:
                value = 'zero_vector', 0, 128, tuple(source)
            elif ins.mnemonic in {'fcvt', 'scvtf', 'ucvtf'} and len(ops) == 2 and ops[1].type == 1:
                old = incoming.get(self.register(ins, ops[1].reg))
                if old and old[0] in {'integer', 'float'}:
                    n = old[1]
                    if ins.mnemonic == 'scvtf' and old[0] == 'integer' and n & (1 << (old[2] - 1)):
                        n -= 1 << old[2]
                    try:
                        n = struct.unpack('<f', struct.pack('<f', n))[0] if bits == 32 else float(n)
                        value = number('float', n, bits, old[3] + tuple(source))
                    except (OverflowError, struct.error):
                        pass
            elif ins.mnemonic in {'fadd', 'fsub', 'fmul', 'fdiv', 'fmin', 'fmax', 'fminnm', 'fmaxnm'} and len(ops) == 3:
                left = as_float(incoming.get(self.register(ins, ops[1].reg)), bits)
                right = as_float(incoming.get(self.register(ins, ops[2].reg)), bits)
                if left and right:
                    a, b = left[1], right[1]
                    try:
                        n = {'fadd': lambda: a + b, 'fsub': lambda: a - b, 'fmul': lambda: a * b,
                             'fdiv': lambda: a / b, 'fmin': lambda: min(a, b), 'fmax': lambda: max(a, b),
                             'fminnm': lambda: min(a, b), 'fmaxnm': lambda: max(a, b)}[ins.mnemonic]()
                        if bits == 32:
                            n = struct.unpack('<f', struct.pack('<f', n))[0]
                        value = number('float', n, bits, left[3] + right[3] + tuple(source))
                    except (ArithmeticError, struct.error):
                        pass
            elif ins.mnemonic == 'ldr' and len(ops) == 2:
                if ops[1].type == 3 and not ops[1].mem.index:
                    old = incoming.get(self.register(ins, ops[1].mem.base))
                    if old and old[0] == 'address':
                        value = self.load(old[1] + ops[1].mem.disp, raw_dest, ins.address)
                elif ops[1].type == 2:
                    value = self.load(ops[1].imm, raw_dest, ins.address)
        _, written = ins.regs_access()
        if ins.mnemonic not in {'cmp', 'cmn', 'tst', 'fcmp', 'fcmpe', 'ccmp', 'ccmn'}:
            for reg in written:
                state.pop(self.register(ins, reg), None)
        if value is not None and dest:
            state[dest] = value
        if ins.mnemonic in {'bl', 'blr'}:
            symbol = self.stubs.get(ops[0].imm) if ops[0].type == 2 else None
            retained = incoming.get('x0') if symbol and symbol.startswith('_objc_retain') else None
            for i in range(19):
                state.pop('x' + str(i), None)
            for i in list(range(8)) + list(range(16, 32)):
                state.pop('v' + str(i), None)
            if retained:
                state['x0'] = retained
        return state

    def inspect(self, interval, limit):
        m = self.macho
        start = int(interval['start_unslid_vm_address'], 16)
        end = min(int(interval['end_exclusive_unslid_vm_address'], 16), start + limit)
        md = self.cs.Cs(self.cs.CS_ARCH_ARM64, self.cs.CS_MODE_LITTLE_ENDIAN)
        md.detail = True
        spans, excluded = [], []
        cursor = m.va_offset(start)
        last = cursor + end - start
        for lo, hi in self.reader.data_in_code:
            if hi <= cursor or lo >= last:
                continue
            if lo > cursor:
                spans.append((cursor, lo))
            excluded.append([hex(max(cursor, lo) + start - m.va_offset(start)), hex(min(last, hi) + start - m.va_offset(start))])
            cursor = max(cursor, hi)
        if cursor < last:
            spans.append((cursor, last))
        instructions = []
        for lo, hi in spans:
            if lo % 4 or hi % 4:
                raise inspector.Unsupported('Instruction window/data-in-code split is not ARM64 aligned')
            instructions.extend(md.disasm(bytes(m.data[lo:hi]), start + lo - m.va_offset(start)))
        indexed = {i.address: i for i in instructions}
        states = {start: {'xzr': number('integer', 0, 64, [])}}
        pending, iterations = deque([start]), 0
        while pending:
            site = pending.popleft()
            ins = indexed.get(site)
            if ins is None:
                continue
            result = self.transfer(ins, states[site])
            ops = ins.operands
            if ins.mnemonic == 'b':
                targets = [ops[0].imm] if ops and ops[0].type == 2 else []
            elif ins.mnemonic.startswith('b.') or ins.mnemonic in {'cbz', 'cbnz', 'tbz', 'tbnz'}:
                targets = [site + 4, ops[-1].imm]
            elif ins.mnemonic in {'ret', 'br'}:
                targets = []
            else:
                targets = [site + 4]
            for target in targets:
                if target not in indexed:
                    continue
                old = states.get(target)
                merged = result if old is None else {k: v for k, v in old.items() if result.get(k) == v}
                if old is None or old != merged:
                    states[target] = dict(merged)
                    pending.append(target)
            iterations += 1
            if iterations > 100000:
                raise inspector.Unsupported('Layout CFG iteration budget exceeded')
        constants, calls, references = [], [], []
        record_limit = False
        for ins in instructions:
            state = states.get(ins.address)
            if state is None:
                continue
            out = self.transfer(ins, state)
            if ins.operands and ins.operands[0].type == 1:
                reg = self.register(ins, ins.operands[0].reg)
                value = out.get(reg)
                if value and value != state.get(reg) and value[0] in {'float', 'integer'}:
                    if len(constants) < MAX_RECORDS:
                        constants.append({'site': hex(ins.address), 'register': ins.reg_name(ins.operands[0].reg),
                                          'instruction': ins.mnemonic, **scalar_record(value),
                                          'interpretation': 'Machine scalar candidate; semantic use is not established by this record alone.'})
                    else:
                        record_limit = True
                if value and value[0] == 'selector' and value != state.get(reg) and len(references) < MAX_RECORDS:
                    references.append({'site': hex(ins.address), 'selector': value[1]})
            if ins.mnemonic not in {'bl', 'b'} or not ins.operands or ins.operands[0].type != 2:
                continue
            symbol = self.stubs.get(ins.operands[0].imm)
            selector = state.get('x1')
            if symbol not in {'_objc_msgSend', '_objc_msgSendSuper2'} or not selector or selector[0] != 'selector':
                continue
            name = selector[1]
            args = {}
            for label, register in CALL_SCALARS.get(name, []):
                value = state.get('v' + register[1:]) if register[:1] in {'s', 'd'} else state.get(register)
                if register[:1] in {'s', 'd'}:
                    value = as_float(value, 32 if register[0] == 's' else 64)
                args[label] = scalar_record(value)
            labels = {register: value[1] for register, value in state.items()
                      if register in {'x2', 'x3', 'x4'} and value[0] == 'label'}
            if args or labels:
                if len(calls) < MAX_RECORDS:
                    calls.append({'site': hex(ins.address), 'selector': name, 'dispatch': symbol,
                                  'arguments': args, 'allowlisted_label_arguments': labels,
                                  'receiver_class': 'unresolved',
                                  'confidence': 'static normal-CFG argument evidence, not runtime execution'})
                else:
                    record_limit = True
        return {'status': 'scanned', 'window_start': hex(start), 'window_end': hex(end),
                'scanned_window_bytes': end - start, 'window_sha256': models.digest(m.data[m.va_offset(start):m.va_offset(start) + end - start]),
                'interval_truncated': end < int(interval['end_exclusive_unslid_vm_address'], 16),
                'excluded_data_in_code_vm_ranges': excluded,
                'decoded_instruction_count': len(instructions), 'decoded_bytes': sum(i.size for i in instructions),
                'normal_cfg_visited_instructions': len(states), 'normal_cfg_iterations': iterations,
                'candidate_record_limit_reached': record_limit, 'scalar_candidates': constants,
                'selector_references': references, 'ui_call_arguments': calls,
                'instruction_listing_scope': 'Decoded selected interval only; lexical listing and normal-CFG candidates, never executed or recovered source.',
                'instructions': [{'site': hex(i.address), 'mnemonic': i.mnemonic, 'operands': i.op_str,
                                  'normal_cfg_candidate_reachable': i.address in states}
                                 for i in instructions]}


def inspect(path, member, *, classes=('TDMenuController',), selectors=DEFAULT_SELECTORS,
            labels=DEFAULT_LABELS, disassemble=False, module_dir=None, max_bytes=32768):
    if not 4 <= max_bytes <= MAX_WINDOW or max_bytes % 4:
        raise ValueError('Method byte budget must be a multiple of four within 4..65536')
    if not 1 <= len(classes) <= 8 or not 1 <= len(selectors) <= 32:
        raise ValueError('Select 1..8 classes and 1..32 selectors')
    if any(not inspector.CLASS_NAME.fullmatch(c) for c in classes) or any(not inspector.SELECTOR.fullmatch(s) for s in selectors):
        raise ValueError('Invalid class/selector syntax')
    if len(labels) > 100 or any(not 1 <= len(x) <= 80 or not x.isprintable() or '://' in x for x in labels):
        raise ValueError('UI labels must be short printable text, without URLs')
    data, source = inspector.load_input(SimpleNamespace(ipa=path, binary=None, member=member))
    cs = capstone_module(module_dir) if disassemble else None
    result = {'schema_version': 1, 'tool': 'bounded-menu-layout-inspector', 'source': source,
              'binary_sha256': models.digest(data), 'selection': {'classes': list(classes), 'selectors': list(selectors)},
              'toolchain': {'capstone_requested': disassemble, 'capstone_version': cs.__version__ if cs else None},
              'slices': [], 'source_unchanged_after_analysis': None,
              'limits': ['Numeric candidates are not layout measurements, defaults or feature semantics.',
                         'Known UIKit argument maps assume the named API contract; receiver classes remain unresolved.',
                         'No complete interprocedural CFG, block/exception graph, stack spill reconstruction or screenshot comparison.',
                         'Selected methods only; no authentication, arbitrary string dump, source recovery, IPA changes or app execution.']}
    total = 0
    for base, size in inspector.macho_slices(data):
        try:
            reader = models.ModelReader(data, base, size, classes=classes)
            metadata = reader.report()
            row = {'slice_file_offset': hex(base), 'slice_bytes': size,
                   'slice_sha256': models.digest(memoryview(data)[base:base + size]),
                   'architecture': metadata['architecture'], 'metadata_status': metadata['status'],
                   'data_in_code_status': reader.data_in_code_status, 'methods': [], 'missing_methods': []}
            worker = WindowReader(reader, cs, labels) if cs and reader.macho.cpu == 0x100000c and reader.macho.endian == '<' else None
            for cls in classes:
                found = next((c for c in metadata['classes'] if c['name'] == cls), None)
                methods = [] if found is None else found.get('instance_methods', []) + found.get('class_methods', [])
                for selector in selectors:
                    matches = [m for m in methods if m['selector'] == selector]
                    if not matches:
                        row['missing_methods'].append({'class': cls, 'selector': selector, 'status': 'not_found_in_parsed_scope'})
                    for method in matches:
                        if len(row['methods']) >= MAX_METHODS:
                            raise inspector.Unsupported('Selected method count exceeds layout budget')
                        start = int(method['implementation']['unslid_vm_address'], 16)
                        interval = reader.code_interval(start)
                        record = {'class': cls, 'selector': selector, 'implementation': method['implementation'],
                                  'type_encoding': method.get('type_encoding'), 'code_interval': interval,
                                  'disassembly': {'status': 'not_requested' if not disassemble else 'capstone_unavailable' if not cs else 'unverified_interval'}}
                        if worker and interval['status'] == 'fingerprinted' and reader.data_in_code_status != 'unsupported':
                            amount = min(interval['bytes'], max_bytes)
                            total += amount
                            if total > MAX_TOTAL_CODE:
                                raise inspector.Unsupported('Total selected code byte budget exceeded')
                            record['disassembly'] = worker.inspect(interval, max_bytes)
                        row['methods'].append(record)
            result['slices'].append(row)
        except (ValueError, struct.error) as error:
            result['slices'].append({'slice_file_offset': hex(base), 'slice_bytes': size, 'status': 'unsupported', 'reason': str(error)})
    result['source_unchanged_after_analysis'] = inspector.file_hash(path) == source['source_sha256']
    if not result['source_unchanged_after_analysis']:
        raise ValueError('Source IPA changed during layout inspection')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ipa', type=Path, required=True)
    parser.add_argument('--member', required=True, help='Explicit Mach-O ZIP member; never auto-select a framework by name')
    parser.add_argument('--class', dest='classes', action='append', help='Exact class, repeatable; default TDMenuController')
    parser.add_argument('--selector', action='append', help='Exact method selector, repeatable; defaults to selected native UI methods')
    parser.add_argument('--label', action='append', default=[], help='Additional exact public UI text allowlist entry')
    parser.add_argument('--disassemble', action='store_true', help='Opt into an existing Capstone installation')
    parser.add_argument('--capstone-module-dir', type=Path, help='Explicit installed Python package directory; requires --disassemble')
    parser.add_argument('--max-bytes-per-method', type=int, default=32768)
    parser.add_argument('--output', type=Path, required=True, help='New JSON report; never overwrite')
    args = parser.parse_args()
    if args.capstone_module_dir and not args.disassemble:
        parser.error('--capstone-module-dir requires --disassemble')
    try:
        if args.output.exists() or args.output.is_symlink() or args.output.resolve() == args.ipa.resolve():
            raise ValueError('Output must be a new file distinct from the IPA')
        report = inspect(args.ipa.resolve(strict=True), args.member,
                         classes=tuple(args.classes or ['TDMenuController']), selectors=tuple(args.selector or DEFAULT_SELECTORS),
                         labels=tuple(dict.fromkeys(DEFAULT_LABELS + tuple(args.label))), disassemble=args.disassemble,
                         module_dir=args.capstone_module_dir, max_bytes=args.max_bytes_per_method)
        publish_json(args.output, report)
        methods = [m for s in report['slices'] for m in s.get('methods', [])]
        print(json.dumps({'report': str(args.output.resolve()), 'methods': len(methods),
                          'methods_scanned': sum(m['disassembly']['status'] == 'scanned' for m in methods),
                          'ui_call_argument_records': sum(len(m['disassembly'].get('ui_call_arguments', [])) for m in methods),
                          'runtime_verified': False}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError, zlib.error, zipfile.BadZipFile,
            plistlib.InvalidFileException, ExpatError, struct.error) as error:
        print(json.dumps({'error_type': type(error).__name__, 'message': str(error)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
