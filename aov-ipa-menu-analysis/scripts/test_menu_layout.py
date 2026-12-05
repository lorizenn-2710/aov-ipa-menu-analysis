"""Layout-evidence regressions; fixture instructions are decoded, never executed."""

import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import export_menu_model as models
import inspect_menu_layout as layout
from test_menu_model import archive, fixture, MEMBER


CAPSTONE = layout.capstone_module()
ROOT = Path(__file__).resolve().parent


def layout_fixture(words=None, *, function_starts=True, data_in_code=False, encrypted=False):
    data = bytearray(fixture(category=False, function_starts=function_starts,
                             data_in_code=data_in_code))
    # Turn the unused category section into a real selector-reference section.
    struct.pack_into('<16s16sQQ8I', data, 264, b'__objc_selrefs', b'__TEXT',
                     1800, 8, 1800, 3, 0, 0, 0, 0, 0, 0)
    struct.pack_into('<Q', data, 1800, 1900)
    selector = b'setCornerRadius:\0'
    data[1900:1900 + len(selector)] = selector
    if function_starts:
        data[3900:3904] = b'\x80\x04\x20\0'  # Intervals 512..544.
    words = words or [
        0x1e659000,  # fmov d0, #14.0
        0x90000008,  # adrp x8, #0
        0xf9400001 | ((1800 // 8) << 10) | (8 << 5),  # ldr x1, [x8,#1800]
        0x94000000 | ((4096 - 524) // 4),  # bl synthetic objc_msgSend stub
        0xd65f03c0,
    ]
    for index in range(8):
        struct.pack_into('<I', data, 512 + index * 4,
                         words[index] if index < len(words) else 0xd503201f)
    if encrypted:
        count, size = struct.unpack_from('<II', data, 16)
        struct.pack_into('<6I', data, 32 + size, 0x2c, 24, 512, 32, 1, 0)
        struct.pack_into('<II', data, 16, count + 1, size + 24)
    return bytes(data)


class MetadataLayoutTests(unittest.TestCase):
    def inspect(self, data, **kwargs):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.ipa'
            archive(path, data)
            return layout.inspect(path, MEMBER, classes=('MenuPanel',),
                                  selectors=('setEnabled:',), **kwargs)

    def test_stdlib_path_keeps_hash_boundary_without_disassembly_claim(self):
        report = self.inspect(layout_fixture())
        method = report['slices'][0]['methods'][0]
        self.assertEqual(method['code_interval']['bytes'], 32)
        self.assertEqual(method['code_interval']['start_unslid_vm_address'], '0x200')
        self.assertEqual(method['disassembly']['status'], 'not_requested')
        self.assertTrue(report['source_unchanged_after_analysis'])

    def test_absent_capstone_is_explicit_and_metadata_is_preserved(self):
        with mock.patch.object(layout, 'capstone_module', return_value=None):
            report = self.inspect(layout_fixture(), disassemble=True)
        method = report['slices'][0]['methods'][0]
        self.assertEqual(method['disassembly']['status'], 'capstone_unavailable')
        self.assertEqual(method['code_interval']['status'], 'fingerprinted')

    def test_missing_function_bounds_are_not_replaced_by_fixed_window(self):
        method = self.inspect(layout_fixture(function_starts=False))['slices'][0]['methods'][0]
        self.assertEqual(method['code_interval']['status'], 'unverified')
        self.assertIsNone(method['code_interval']['sha256'])

    def test_active_encryption_never_produces_instruction_constants(self):
        report = self.inspect(layout_fixture(encrypted=True), disassemble=True)
        method = report['slices'][0]['methods'][0]
        self.assertEqual(method['code_interval']['reason'], 'active_encryption_marker')
        self.assertNotEqual(method['disassembly']['status'], 'scanned')

    def test_unknown_selected_class_is_unknown_scope_not_no_menu(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.ipa'
            archive(path, layout_fixture())
            report = layout.inspect(path, MEMBER, classes=('OtherPanel',), selectors=('loadView',))
        row = report['slices'][0]
        self.assertEqual(row['methods'], [])
        self.assertEqual(row['missing_methods'][0]['status'], 'not_found_in_parsed_scope')

    def test_source_change_stops_report(self):
        with mock.patch.object(layout.inspector, 'file_hash', side_effect=['a' * 64, 'b' * 64]):
            with self.assertRaisesRegex(ValueError, 'changed during'):
                self.inspect(layout_fixture())

    def test_budget_and_label_validation(self):
        for kwargs in ({'max_bytes': 3}, {'max_bytes': 65540}, {'labels': ('https://private.invalid',)}):
            with self.assertRaises(ValueError):
                self.inspect(layout_fixture(), **kwargs)

    def test_cli_refuses_existing_report_without_clobber(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.ipa'
            output = Path(directory) / 'report.json'
            archive(path, layout_fixture())
            output.write_bytes(b'keep existing output')
            cp = subprocess.run([sys.executable, '-B', str(ROOT / 'inspect_menu_layout.py'),
                                 '--ipa', str(path), '--member', MEMBER, '--output', str(output)],
                                capture_output=True, text=True)
            self.assertEqual(cp.returncode, 2)
            self.assertIn('new file', json.loads(cp.stderr)['message'])
            self.assertEqual(output.read_bytes(), b'keep existing output')

    def test_cli_bad_archive_produces_json_not_traceback(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bad.ipa'
            path.write_bytes(b'not a zip')
            output = Path(directory) / 'report.json'
            cp = subprocess.run([sys.executable, '-B', str(ROOT / 'inspect_menu_layout.py'),
                                 '--ipa', str(path), '--member', MEMBER, '--output', str(output)],
                                capture_output=True, text=True)
            self.assertEqual(cp.returncode, 2)
            self.assertIsInstance(json.loads(cp.stderr)['error_type'], str)
            self.assertFalse(output.exists())


@unittest.skipUnless(CAPSTONE, 'Optional Capstone not installed on Python search path')
class Arm64ArgumentTests(unittest.TestCase):
    def scan(self, words=None, *, limit=32, data_in_code=False):
        data = layout_fixture(words, data_in_code=data_in_code)
        reader = models.ModelReader(data, 0, len(data), classes=('MenuPanel',))
        worker = object.__new__(layout.WindowReader)
        worker.reader, worker.macho, worker.cs = reader, reader.macho, CAPSTONE
        worker.labels, worker.stubs = set(), {4096: '_objc_msgSend'}
        return worker.inspect(reader.code_interval(512), limit)

    def test_actual_arm64_fmov_and_selector_resolve_call_argument(self):
        report = self.scan()
        call = report['ui_call_arguments'][0]
        self.assertEqual(call['selector'], 'setCornerRadius:')
        self.assertEqual(call['arguments']['radius']['value'], 14)
        self.assertEqual(call['receiver_class'], 'unresolved')
        self.assertEqual(report['instructions'][0]['site'], '0x200')
        self.assertEqual(report['instructions'][0]['mnemonic'], 'fmov')
        self.assertNotIn('bytes', report['instructions'][0])

    def test_gp_bit_pattern_is_reinterpreted_as_double_not_numeric_cast(self):
        words = [0xd2e80589, 0x9e670120, 0x90000008,
                 0xf9400001 | ((1800 // 8) << 10) | (8 << 5),
                 0x94000000 | ((4096 - 528) // 4), 0xd65f03c0]
        call = self.scan(words)['ui_call_arguments'][0]
        self.assertEqual(call['arguments']['radius']['value'], 14)

    def test_unknown_call_invalidates_volatile_fp_argument(self):
        words = [0x1e659000, 0x94000000 | ((8192 - 516) // 4), 0x90000008,
                 0xf9400001 | ((1800 // 8) << 10) | (8 << 5),
                 0x94000000 | ((4096 - 528) // 4), 0xd65f03c0]
        call = self.scan(words)['ui_call_arguments'][0]
        self.assertEqual(call['arguments']['radius']['status'], 'unknown')
        self.assertIsNone(call['arguments']['radius']['value'])

    def test_data_in_code_cannot_supply_a_selector_argument(self):
        report = self.scan(data_in_code=True)
        self.assertEqual(report['decoded_bytes'], 28)
        self.assertEqual(report['ui_call_arguments'], [])
        self.assertNotIn('0x208', [i['site'] for i in report['instructions']])

    def test_truncation_does_not_claim_complete_interval(self):
        report = self.scan(limit=4)
        self.assertTrue(report['interval_truncated'])
        self.assertEqual(report['scanned_window_bytes'], 4)
        self.assertEqual(report['ui_call_arguments'], [])


if __name__ == '__main__':
    unittest.main()
