"""Structural-exporter regressions using synthetic Mach-O bytes; never executes code."""

import json
from pathlib import Path
import plistlib
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

import export_menu_model as models
import inspect_ipa_menu as inspector


MEMBER = 'Payload/Test.app/Frameworks/UI.framework/UI'


def fixture(*, relative=False, indirect_selector=False, class_name='MenuPanel',
            types='v24@0:8@16', category_owner=700, function_starts=True,
            data_in_code=False, bad_type_pointer=False, bad_methods=False,
            category=True):
    data = bytearray(4096)
    commands = 312 + (16 if function_starts else 0) + (16 if data_in_code else 0)
    struct.pack_into('<8I', data, 0, 0xfeedfacf, 0x100000c, 0, 6,
                     1 + int(function_starts) + int(data_in_code), commands, 0, 0)
    struct.pack_into('<II16s4Q4I', data, 32, 0x19, 312, b'__TEXT', 0, len(data), 0, len(data), 7, 5, 3, 0)
    for at, name, address, size, flags in (
            (104, b'__text', 512, 32, 0x80000400),
            (184, b'__objc_classlist', 600, 8, 0),
            (264, b'__objc_catlist', 608, 8 if category else 0, 0)):
        struct.pack_into('<16s16sQQ8I', data, at, name, b'__TEXT', address, size, address, 2, 0, 0, flags, 0, 0, 0)
    cursor = 344
    if function_starts:
        struct.pack_into('<4I', data, cursor, 0x26, 16, 3900, 4)
        data[3900:3904] = b'\x80\x04\x10\0'  # 512, 528
        cursor += 16
    if data_in_code:
        struct.pack_into('<4I', data, cursor, 0x29, 16, 4000, 8)
        struct.pack_into('<IHH', data, 4000, 520, 4, 1)
    struct.pack_into('<4I', data, 512, 0x94000004, 0x17ffffff, 0x94000002, 0xd65f03c0)
    struct.pack_into('<Q', data, 600, 700)
    struct.pack_into('<Q', data, 608, 820)
    struct.pack_into('<5Q', data, 700, 740, 780, 0, 0, 896)
    struct.pack_into('<5Q', data, 740, 740, 0, 0, 0, 1000)
    struct.pack_into('<5Q', data, 780, 740, 0, 0, 0, 1096)
    next_string = 1500

    def string(value):
        nonlocal next_string
        start = next_string
        encoded = value.encode('utf-8') + b'\0'
        data[start:start + len(encoded)] = encoded
        next_string += len(encoded)
        return start

    name, super_name = string(class_name), string('NSObject')
    struct.pack_into('<6Q', data, 920, name, 1300, 0, 1440, 0, 1400)
    struct.pack_into('<6Q', data, 1024, name, 0, 0, 0, 0, 0)
    struct.pack_into('<6Q', data, 1120, super_name, 0, 0, 0, 0, 0)
    selector, encoding = string('setEnabled:'), string(types)
    if relative:
        flags = 0x8000000c if indirect_selector else 0xc000000c
        struct.pack_into('<II', data, 1300, flags, 1)
        if indirect_selector:
            struct.pack_into('<Q', data, 1380, selector)
            selector = 1380
        struct.pack_into('<iii', data, 1308, selector - 1308, encoding - 1312, 512 - 1316)
    else:
        struct.pack_into('<II', data, 1300, 0 if bad_methods else 24, 1)
        struct.pack_into('<3Q', data, 1308, selector, 99999 if bad_type_pointer else encoding, 512)
    property_name, attrs = string('enabled'), string('TB,N,V_enabled')
    struct.pack_into('<IIQQ', data, 1400, 16, 1, property_name, attrs)
    ivar_name, ivar_type = string('_enabled'), string('B')
    struct.pack_into('<IIQQQII', data, 1440, 32, 1, 1490, ivar_name, ivar_type, 0, 1)
    struct.pack_into('<i', data, 1490, 16)
    category_name, category_selector = string('MenuExtras'), string('refresh')
    category_type = string('v16@0:8')
    struct.pack_into('<6Q', data, 820, category_name, category_owner, 1344, 0, 0, 0)
    struct.pack_into('<II3Q', data, 1344, 24, 1, category_selector, category_type, 528)
    return bytes(data)


def archive(path, binary):
    with zipfile.ZipFile(path, 'x') as z:
        z.writestr('Payload/Test.app/Info.plist', plistlib.dumps({'CFBundleIdentifier': 'test.local', 'CFBundleExecutable': 'Test'}))
        z.writestr(MEMBER, binary)


class ModelTests(unittest.TestCase):
    def reader(self, **kwargs):
        data = fixture(**kwargs)
        return models.ModelReader(data, 0, len(data))

    def test_absolute_methods_types_superclass_properties_and_ivars(self):
        r = self.reader().report()
        self.assertEqual(r['status'], 'parsed')
        cls = r['classes'][0]
        self.assertEqual(cls['superclass'], 'NSObject')
        method = cls['instance_methods'][0]
        self.assertEqual(method['selector'], 'setEnabled:')
        self.assertEqual(method['type_encoding'], 'v24@0:8@16')
        self.assertEqual(cls['properties'][0]['type_encoding'], 'B')
        self.assertEqual(cls['ivars'][0]['offset'], 16)
        self.assertEqual(cls['ivars'][0]['name'], '_enabled')

    def test_relative_methods_direct_and_indirect_selector(self):
        for indirect in (False, True):
            r = self.reader(relative=True, indirect_selector=indirect).report()
            method = r['classes'][0]['instance_methods'][0]
            self.assertEqual(method['selector'], 'setEnabled:')
            self.assertEqual(method['type_encoding'], 'v24@0:8@16')
            self.assertEqual(method['implementation']['unslid_vm_address'], '0x200')

    def test_explicit_class_can_select_unfamiliar_ui_family(self):
        data = fixture(class_name='DifferentPanel', category=False)
        default = models.ModelReader(data, 0, len(data)).report()
        selected = models.ModelReader(data, 0, len(data), classes=['DifferentPanel']).report()
        self.assertEqual(default['selected_class_count'], 0)
        self.assertEqual(default['resolved_class_inventory'][0]['name'], 'DifferentPanel')
        self.assertFalse(default['resolved_class_inventory'][0]['selected'])
        self.assertEqual(selected['selected_class_count'], 1)
        self.assertEqual(selected['selection']['prefixes'], [])

    def test_zero_superclass_is_not_assumed_root_without_ro_root_flag(self):
        data = bytearray(fixture())
        struct.pack_into('<Q', data, 708, 0)
        unresolved = models.ModelReader(data, 0, len(data)).report()['classes'][0]
        self.assertEqual(unresolved['superclass_status'], 'zero_pointer_unresolved')
        struct.pack_into('<I', data, 896, 2)
        root = models.ModelReader(data, 0, len(data)).report()['classes'][0]
        self.assertEqual(root['superclass_status'], 'root_class')

    def test_category_association_requires_local_class_pointer(self):
        r = self.reader().report()
        self.assertEqual(r['categories']['entries'][0]['class_name'], 'MenuPanel')
        unknown = self.reader(category_owner=99999).report()
        self.assertEqual(unknown['categories']['status'], 'partial')
        self.assertEqual(unknown['categories']['entries'], [])
        self.assertEqual(len(unknown['categories']['unresolved']), 1)

    def test_interval_hash_and_signed_direct_branch_candidates(self):
        report = self.reader().report()
        method = report['classes'][0]['instance_methods'][0]
        interval = method['code_interval']
        self.assertEqual(interval['status'], 'fingerprinted')
        self.assertEqual(interval['bytes'], 16)
        edges = report['unique_code_intervals'][method['code_interval_key']]['direct_branch_candidates']
        self.assertEqual(edges[0], {'site': '0x200', 'kind': 'BL', 'target': '0x210'})
        self.assertEqual(edges[1], {'site': '0x204', 'kind': 'B', 'target': '0x200'})
        self.assertNotIn('code_bytes', interval)

    def test_data_in_code_excluded_and_command_iteration_remains_valid(self):
        data = bytearray(fixture(data_in_code=True))
        # LC_DATA_IN_CODE precedes another command; payload entry length must
        # not accidentally become the load-command iteration stride.
        data[344:360], data[360:376] = data[360:376], data[344:360]
        reader = models.ModelReader(data, 0, len(data))
        self.assertEqual(reader.data_in_code, [(520, 524)])
        interval = reader.report()['unique_code_intervals']['0x200']
        self.assertEqual([e['site'] for e in interval['direct_branch_candidates']], ['0x200', '0x204'])

    def test_unknown_extent_is_not_fixed_length_guessed(self):
        no_starts = self.reader(function_starts=False).report()['classes'][0]['instance_methods'][0]['code_interval']
        self.assertEqual(no_starts['status'], 'unverified')
        self.assertIsNone(no_starts['sha256'])
        last = self.reader().report()['categories']['entries'][0]['instance_methods'][0]['code_interval']
        self.assertEqual(last['reason'], 'no_following_function_start')

    def test_unreadable_type_pointer_keeps_other_metadata(self):
        r = self.reader(bad_type_pointer=True).report()
        method = r['classes'][0]['instance_methods'][0]
        self.assertEqual(r['status'], 'partial')
        self.assertEqual(method['selector'], 'setEnabled:')
        self.assertIsNone(method['type_encoding'])
        self.assertEqual(method['type_status'], 'unverified')

    def test_bad_method_layout_kept_partial(self):
        r = self.reader(bad_methods=True).report()
        self.assertEqual(r['status'], 'partial')
        self.assertIsNone(r['classes'][0]['instance_methods'])
        self.assertEqual(r['classes'][0]['ivars'][0]['name'], '_enabled')

    def test_category_property_failure_is_not_hidden_in_summary(self):
        data = bytearray(fixture())
        struct.pack_into('<Q', data, 860, 3700)  # independent category property list
        property_name = struct.unpack_from('<Q', data, 1408)[0]
        struct.pack_into('<IIQQ', data, 3700, 16, 1, property_name, 3750)
        data[3750:3753] = b'Tx\0'
        report = models.ModelReader(data, 0, len(data)).report()
        self.assertEqual(report['status'], 'partial')
        self.assertEqual(report['classes'][0]['properties'][0]['status'], 'parsed')
        self.assertEqual(report['categories']['entries'][0]['properties'][0]['status'], 'partial')

    def test_valid_nested_types_and_invalid_text(self):
        for value in ('v16@0:8', '@"UIView"', '^{CGRect={CGPoint=dd}{CGSize=dd}}', '[4f]', '{Foo="field"i}', '@?', 'b12'):
            self.assertEqual(models.valid_type(value), value)
        for value in ('https://private.invalid/token', '{unterminated', '@"contains spaces"', 'arbitrary_secret', '^' * 40 + 'v'):
            with self.subTest(value=value), self.assertRaises(inspector.Unsupported):
                models.valid_type(value)

    def test_non_file_backed_class_pointer_not_sanitized_into_address(self):
        data = bytearray(fixture())
        struct.pack_into('<Q', data, 600, 0xabcd0000000002bc)
        r = models.ModelReader(data, 0, len(data)).report()
        self.assertEqual(r['selected_class_count'], 0)
        self.assertEqual(len(r['unresolved_classes']), 1)
        self.assertEqual(r['status'], 'partial')

    def test_encryption_marker_prevents_clear_code_fingerprint(self):
        reader = self.reader()
        reader.macho.encryption = [{'cryptid': 1, 'cryptoff': 512, 'cryptsize': 32}]
        r = reader.report()
        interval = r['classes'][0]['instance_methods'][0]['code_interval']
        self.assertEqual(interval['reason'], 'active_encryption_marker')
        self.assertIsNone(interval['sha256'])

    def test_selected_metadata_budgets_preserve_partial_state(self):
        with mock.patch.object(models, 'MAX_TOTAL_METHODS', 0):
            r = self.reader().report()
        self.assertEqual(r['status'], 'partial')
        self.assertIsNone(r['classes'][0]['instance_methods'])
        self.assertIn('budget', r['classes'][0]['instance_methods_error'])

    def test_direct_branch_budget_truncation_is_explicit(self):
        with mock.patch.object(models, 'MAX_TOTAL_EDGES', 1):
            r = self.reader().report()
        interval = r['unique_code_intervals']['0x200']
        self.assertEqual(len(interval['direct_branch_candidates']), 1)
        self.assertTrue(interval['branch_candidates_truncated'])

    def test_mixed_fat_keeps_unsupported_slice(self):
        binary = fixture()
        whole = bytearray(48 + len(binary) + 32)
        struct.pack_into('>II', whole, 0, 0xcafebabe, 2)
        struct.pack_into('>5I', whole, 8, 0x100000c, 0, 48, len(binary), 0)
        struct.pack_into('>5I', whole, 28, 12, 0, 48 + len(binary), 32, 0)
        whole[48:48 + len(binary)] = binary
        struct.pack_into('<8I', whole, 48 + len(binary), 0xfeedface, 12, 0, 6, 0, 0, 0, 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fat.ipa'
            archive(path, whole)
            r = models.export(path, MEMBER)
        self.assertEqual(len(r['slices']), 2)
        self.assertEqual(r['slices'][0]['status'], 'parsed')
        self.assertEqual(r['slices'][1]['status'], 'unsupported')

    def test_source_change_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.ipa'
            archive(path, fixture())
            with mock.patch.object(inspector, 'file_hash', side_effect=['a' * 64, 'b' * 64]):
                with self.assertRaisesRegex(ValueError, 'changed during export'):
                    models.export(path, MEMBER)

    def test_cli_report_no_overwrite_and_source_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path, report = root / 'source.ipa', root / 'model.json'
            archive(path, fixture())
            before = path.read_bytes()
            command = [sys.executable, '-B', str(Path(models.__file__)), '--ipa', str(path),
                       '--member', MEMBER, '--output', str(report)]
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            parsed = json.loads(report.read_text())
            self.assertFalse(parsed['actions']['ipa_modified'])
            initial_report = report.read_bytes()
            second = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(second.returncode, 2)
            self.assertEqual(report.read_bytes(), initial_report)
            self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
