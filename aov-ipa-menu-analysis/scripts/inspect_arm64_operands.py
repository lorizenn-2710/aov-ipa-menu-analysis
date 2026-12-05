#!/usr/bin/env python3
"""Read a bounded ARM64 byte range and report typed Capstone operands.

No instructions are executed. Caller must establish file/VM mapping and code
boundaries. Register access metadata does not model callee effects or ABI state.
"""
import argparse
import hashlib
import json
from pathlib import Path

import capstone
from capstone.arm64 import ARM64_OP_REG, ARM64_OP_IMM, ARM64_OP_MEM

MAX_BYTES = 16 * 1024
MAX_ADDRESS = (1 << 64) - 1


def inspect(path, offset, length, address):
    if not path.is_file() or path.is_symlink():
        raise ValueError('Input must be a regular, non-symlink file')
    if (type(offset) is not int or type(length) is not int or type(address) is not int
            or offset < 0 or not 0 < length <= MAX_BYTES
            or length % 4 or address < 0 or address % 4
            or address > MAX_ADDRESS - length):
        raise ValueError('Invalid bounded ARM64 range/address')
    if offset + length > path.stat().st_size:
        raise ValueError('Requested range extends beyond the file')
    with path.open('rb') as stream:
        stream.seek(offset)
        data = stream.read(length)
    if len(data) != length:
        raise ValueError('Short input read')
    decoder = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    decoder.detail = True
    decoder.skipdata = False
    rows = []
    consumed = 0
    for ins in decoder.disasm(data, address):
        operands = []
        for operand in ins.operands:
            row = dict(type=operand.type, access=operand.access,
                       shift_type=operand.shift.type, shift_value=operand.shift.value,
                       extend=operand.ext)
            if operand.type == ARM64_OP_REG:
                row['register'] = ins.reg_name(operand.reg)
            elif operand.type == ARM64_OP_IMM:
                row['immediate'] = operand.imm
            elif operand.type == ARM64_OP_MEM:
                row['memory'] = dict(base=ins.reg_name(operand.mem.base),
                                     index=ins.reg_name(operand.mem.index),
                                     displacement=operand.mem.disp)
            else:
                row['unsupported_operand_type'] = True
            operands.append(row)
        read, write = ins.regs_access()
        is_call = capstone.CS_GRP_CALL in ins.groups
        rows.append(dict(address=ins.address, file_offset=offset + consumed,
                         bytes=ins.bytes.hex(), mnemonic=ins.mnemonic,
                         operand_text=ins.op_str, operands=operands,
                         writeback=ins.writeback,
                         decoder_registers_read=[ins.reg_name(r) for r in read],
                         decoder_registers_written=[ins.reg_name(r) for r in write],
                         call_boundary=is_call,
                         callee_effects='unknown' if is_call else 'not_applicable'))
        consumed += ins.size
    return dict(schema_version=1, tool='inspect_arm64_operands',
                capstone_version=capstone.__version__,
                source=dict(path=str(path), file_offset=offset, bytes=length,
                            address=address, range_sha256=hashlib.sha256(data).hexdigest()),
                decoded_bytes=consumed, undecoded_bytes=length - consumed,
                full_range_decoded=consumed == length, instructions=rows,
                limitations=['Linear decode is not a control-flow graph or code/data classifier.',
                             'Register metadata is not an emulator or an ABI/callee effect model.',
                             'Addresses and code boundaries are caller-established.'],
                target_code_executed=False, input_modified=False)


def number(value):
    return int(value, 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--file', type=Path, required=True)
    parser.add_argument('--offset', type=number, required=True)
    parser.add_argument('--length', type=number, required=True)
    parser.add_argument('--address', type=number, required=True)
    args = parser.parse_args()
    try:
        result = inspect(args.file, args.offset, args.length, args.address)
    except (OSError, ValueError, capstone.CsError) as error:
        parser.exit(1, f'Operand inspection failed: {error}\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['full_range_decoded'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
