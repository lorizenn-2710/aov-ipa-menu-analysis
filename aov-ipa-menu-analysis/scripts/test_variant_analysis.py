#!/usr/bin/env python3
"""Stdlib regression tests; uses tiny synthetic binaries, never executes an app."""

import copy
import json
import plistlib
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import analyze_variants as variants
import inspect_ipa_menu as inspector
import validate_package


def macho(segment='__TEXT', functions=None, trailer=b''):
    """Minimal arm64 dylib with one code section and optional function stream."""
    commands = 152 + (16 if functions is not None else 0)
    data = bytearray(512)
    struct.pack_into('<8I', data, 0, 0xfeedfacf, 0x100000c, 0, 6,
                     2 if functions is not None else 1, commands, 0, 0)
    struct.pack_into('<II16s4Q4I', data, 32, 0x19, 152, segment.encode(),
                     0, 512, 0, 512, 7, 5, 1, 0)
    struct.pack_into('<16s16sQQ8I', data, 104, b'__text', segment.encode(),
                     256, 4, 256, 2, 0, 0, 0x80000400, 0, 0, 0)
    data[256:260] = bytes.fromhex('c0035fd6')  # RET, data only; never executed.
    if functions is not None:
        struct.pack_into('<4I', data, 184, 0x26, 16, 300, len(functions))
        data[300:300 + len(functions)] = functions
    return bytes(data) + trailer


def archive(path, binary, member='Payload/Test.app/Frameworks/Unusual.framework/Unusual', second_app=False):
    with zipfile.ZipFile(path, 'x') as z:
        z.writestr('Payload/Test.app/Info.plist', plistlib.dumps({'CFBundleIdentifier': 'test.local', 'CFBundleExecutable': 'Test'}))
        z.writestr(member, binary)
        if second_app:
            z.writestr('Payload/Other.app/Info.plist', plistlib.dumps({'CFBundleIdentifier': 'other.local'}))


def objc_macho(*, unsupported_methods=False, unresolved_class=False, code=b'AAAA', selector=None):
    """One menu class, with either known-empty or unreadable method metadata."""
    data = bytearray(1200)
    struct.pack_into('<8I', data, 0, 0xfeedfacf, 0x100000c, 0, 6, 1, 232, 0, 0)
    struct.pack_into('<II16s4Q4I', data, 32, 0x19, 232, b'__TEXT',
                     0, len(data), 0, len(data), 7, 5, 2, 0)
    struct.pack_into('<16s16sQQ8I', data, 104, b'__text', b'__TEXT',
                     512, 4, 512, 2, 0, 0, 0x80000400, 0, 0, 0)
    struct.pack_into('<16s16sQQ8I', data, 184, b'__objc_classlist', b'__TEXT',
                     520, 8, 520, 3, 0, 0, 0, 0, 0, 0)
    data[512:516] = code
    struct.pack_into('<Q', data, 520, 9999 if unresolved_class else 600)
    struct.pack_into('<5Q', data, 600, 640, 0, 0, 0, 720)
    struct.pack_into('<5Q', data, 640, 640, 0, 0, 0, 800)
    struct.pack_into('<QQ', data, 744, 900, 1000)
    struct.pack_into('<QQ', data, 824, 900, 0)
    data[900:908] = b'MenuFoo\0'
    struct.pack_into('<II', data, 1000, 0 if unsupported_methods else 24,
                     1 if unsupported_methods or selector is not None else 0)
    if selector is not None:
        struct.pack_into('<3Q', data, 1008, 1100, 0, 512)
        encoded = selector.encode() + b'\0'
        data[1100:1100 + len(encoded)] = encoded
    return bytes(data)


class VariantTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='ipa-variant-regression-')
        self.root = Path(self.temporary.name)
        self.binary = macho()
        self.manifest = {'primary_source': {'ipa_sha256': '0' * 64, 'binary_sha256': variants.digest(self.binary),
                                           'member': 'Payload/Test.app/Frameworks/Original/Original'},
                         'known_related_test_artifact': {'ipa_sha256': '1' * 64, 'binary_sha256': '2' * 64}}

    def tearDown(self):
        self.temporary.cleanup()

    def test_supplied_expected_hash_does_not_establish_historical_catalog_scope(self):
        source = self.root / 'unrelated-macho'
        source.write_bytes(self.binary)
        result = subprocess.run([sys.executable, str(Path(inspector.__file__)), '--binary', str(source),
                                 '--expect-binary-sha256', variants.digest(self.binary)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        report = json.loads(result.stdout)
        self.assertTrue(report['expected_binary_hash_matches'])
        self.assertEqual(report['case_reference_eligibility'], 'not_assessed')
        self.assertTrue(report['historical_hash_scope_field_is_legacy_expected_hash_alias'])

    def scan(self, name='sample.ipa', binary=None, **kwargs):
        path = self.root / name
        archive(path, self.binary if binary is None else binary, **kwargs)
        return variants.scan(path, self.manifest)

    def test_renamed_member_detected_by_magic_and_identity(self):
        r = self.scan(member='Payload/Test.app/moved.bin')
        self.assertEqual(len(r['components']), 1)
        self.assertEqual(r['components'][0]['known_binary_profile'], 'primary_original_binary')
        self.assertTrue(r['compatibility']['contains_primary_binary'])
        self.assertFalse(r['compatibility']['primary_rebuilder_supported_input'])

    def test_empty_metadata_is_not_claimed_to_prove_no_menu(self):
        r = self.scan()
        self.assertEqual(r['compatibility']['candidate_selection'], 'no_supported_candidate_in_parsed_scope')
        self.assertFalse(r['compatibility']['automatic_patch_for_unknown_binary'])

    def test_same_code_different_container_not_equal_binary(self):
        a = self.scan('a.ipa')
        b = self.scan('b.ipa', binary=macho(trailer=b'different-signature-region'))
        r = variants.compare(a, b)
        self.assertEqual(r['matches'][0]['evidence'], 'matching_code_sections')
        self.assertFalse(r['matches'][0]['historical_addresses_reusable_for_this_binary_identity'])
        self.assertFalse(r['reference_artifact_reverified_in_this_command'])

    def test_metadata_role_combines_renderer_markers(self):
        self.assertNotIn('imgui_metal_renderer_metadata', variants.roles([{'name': 'MERMenuSettings85'}]))
        self.assertIn('imgui_metal_renderer_metadata', variants.roles([{'name': 'ImGuiDrawView'}, {'name': 'MetalContext'}]))

    def test_empty_metadata_does_not_match_different_code(self):
        a = self.scan('original.ipa')
        changed = bytearray(self.binary)
        changed[256:260] = bytes.fromhex('1f2003d5')
        b = self.scan('different.ipa', binary=bytes(changed))
        self.assertEqual(variants.compare(a, b)['matches'], [])

    def test_zero_length_text_is_not_code_evidence(self):
        first = bytearray(self.binary)
        struct.pack_into('<Q', first, 104 + 40, 0)  # section_64.size
        second = bytearray(first)
        second[256:260] = b'BBBB'
        a = self.scan('empty-text-a.ipa', binary=bytes(first))
        b = self.scan('empty-text-b.ipa', binary=bytes(second))
        self.assertEqual(variants.compare(a, b)['matches'], [])

    def test_unknown_methods_do_not_equal_known_empty_methods(self):
        a = self.scan('unknown-methods.ipa', binary=objc_macho(unsupported_methods=True))
        b = self.scan('empty-methods.ipa', binary=objc_macho(code=b'BBBB'))
        left = a['components'][0]['slices'][0]
        right = b['components'][0]['slices'][0]
        self.assertFalse(left['selected_metadata_complete'])
        self.assertIsNone(left['selected_metadata_sha256'])
        self.assertTrue(right['selected_metadata_complete'])
        match = variants.compare(a, b)['matches'][0]
        self.assertEqual(match['evidence'], 'shared_metadata_roles')
        self.assertFalse(match['selected_metadata_equal'])
        # Earlier schema-1 reports hashed incomplete metadata. Do not trust that
        # hash when the same report also records an unsupported method list.
        left['selected_metadata_sha256'] = right['selected_metadata_sha256']
        self.assertFalse(variants.compare(a, b)['matches'][0]['selected_metadata_equal'])

    def test_unresolved_classes_disable_metadata_fingerprint(self):
        component = variants.inspect_component(objc_macho(unresolved_class=True))
        item = component['slices'][0]
        self.assertEqual(item['objc_metadata']['unresolved_class_count'], 1)
        self.assertFalse(item['selected_metadata_complete'])
        self.assertIsNone(item['selected_metadata_sha256'])

    def test_unknown_method_lists_do_not_invent_added_or_removed_selectors(self):
        unknown = self.scan('unknown-list.ipa', binary=objc_macho(unsupported_methods=True))
        known = self.scan('known-list.ipa', binary=objc_macho(code=b'BBBB', selector='foo'))
        for reference, current in ((unknown, known), (known, unknown)):
            match = variants.compare(reference, current)['matches'][0]
            self.assertEqual(match['selector_comparison_status'], 'not_verified')
            instance = next(c for c in match['selector_changes'] if c['kind'] == 'instance_methods')
            self.assertEqual(instance['status'], 'not_verified')
            self.assertNotIn('added', instance)
            self.assertNotIn('removed', instance)

    def test_known_empty_method_list_still_reports_added_selector(self):
        empty = self.scan('empty-list.ipa', binary=objc_macho())
        known = self.scan('populated-list.ipa', binary=objc_macho(code=b'BBBB', selector='foo'))
        match = variants.compare(empty, known)['matches'][0]
        self.assertEqual(match['selector_comparison_status'], 'verified')
        self.assertEqual(match['selector_changes'], [
            {'class': 'MenuFoo', 'kind': 'instance_methods', 'removed': [], 'added': ['foo']}])

    def test_encrypted_marker_does_not_claim_clear_code_equality(self):
        a = self.scan('encrypted-reference.ipa')
        b = self.scan('encrypted-current.ipa', binary=macho(trailer=b'changed'))
        for report in (a, b):
            report['components'][0]['slices'][0]['encryption_commands'] = [{'cryptid': 1}]
        self.assertEqual(variants.compare(a, b)['matches'], [])

    def test_comparison_budget_stops_before_large_output(self):
        a = self.scan('first.ipa')
        b = self.scan('second.ipa', binary=macho(trailer=b'new'))
        previous = variants.MAX_COMPARISON_PAIRS
        try:
            variants.MAX_COMPARISON_PAIRS = 0
            with self.assertRaises(inspector.Unsupported):
                variants.compare(a, b)
        finally:
            variants.MAX_COMPARISON_PAIRS = previous

    def test_function_limit_preserves_header_and_unknown_membership(self):
        data = macho(functions=bytes([1, 1, 0]))
        previous = inspector.MAX_FUNCTIONS
        try:
            inspector.MAX_FUNCTIONS = 1
            obj = inspector.Mach64(data, 0, len(data))
        finally:
            inspector.MAX_FUNCTIONS = previous
        self.assertEqual(obj.cpu, 0x100000c)
        self.assertEqual(obj.function_parse_status, 'unsupported')
        self.assertIsNone(obj.address_record(1)['listed_in_lc_function_starts'])
        self.assertIsNone(obj.report([])['lc_function_start_count'])

    def test_missing_text_base_not_claimed_as_zero_parsed_functions(self):
        data = macho(segment='__DATA', functions=b'\0')
        obj = inspector.Mach64(data, 0, len(data))
        self.assertEqual(obj.function_parse_status, 'unsupported')
        self.assertIsNone(obj.report([])['lc_function_start_count'])

    def test_unterminated_function_stream_unsupported(self):
        data = macho(functions=b'\x01')
        obj = inspector.Mach64(data, 0, len(data))
        self.assertEqual(obj.function_parse_status, 'unsupported')

    def test_mixed_fat_does_not_drop_unsupported_slice(self):
        arm32 = struct.pack('<7I', 0xfeedface, 12, 0, 6, 0, 0, 0) + b'\0' * 4
        fat = bytearray(4096 + len(self.binary) + len(arm32))
        struct.pack_into('>2I', fat, 0, 0xcafebabe, 2)
        struct.pack_into('>5I', fat, 8, 0x100000c, 0, 4096, len(self.binary), 0)
        struct.pack_into('>5I', fat, 28, 12, 0, 4096 + len(self.binary), len(arm32), 0)
        fat[4096:4096 + len(self.binary)] = self.binary
        fat[4096 + len(self.binary):] = arm32
        result = variants.inspect_component(bytes(fat))
        self.assertEqual([s['status'] for s in result['slices']], ['parsed', 'unsupported'])

    def test_multiple_apps_require_explicit_selection(self):
        path = self.root / 'multi.ipa'
        archive(path, self.binary, second_app=True)
        with self.assertRaises(inspector.Unsupported):
            variants.scan(path, self.manifest)
        self.assertEqual(variants.scan(path, self.manifest, 'Payload/Test.app')['source']['app_root'], 'Payload/Test.app')

    def test_unsafe_zip_path_rejected(self):
        path = self.root / 'unsafe.ipa'
        archive(path, self.binary, member='../outside')
        with self.assertRaises(inspector.Unsupported):
            variants.scan(path, self.manifest)

    def test_raw_payload_strings_not_dumped(self):
        marker = 'PRIVATE_TEST_MARKER_DO_NOT_EMIT'
        r = self.scan(binary=macho(trailer=marker.encode()))
        self.assertNotIn(marker, json.dumps(r))

    def test_malformed_reference_rejected_before_comparison(self):
        valid = self.scan()
        for bad in ([], {}, {'tool': 'ipa-variant-discovery', 'schema_version': 1},
                    dict(valid, components=['bad'])):
            with self.subTest(bad=type(bad).__name__), self.assertRaises(ValueError):
                variants.compare(bad, valid)

    def test_invalid_reference_selector_rejected(self):
        valid = self.scan()
        bad = copy.deepcopy(valid)
        bad['components'][0]['slices'][0]['objc_metadata']['selected_classes'] = [
            {'name': 'MenuLoad', 'instance_methods': [{'selector': 'not a selector'}]}]
        with self.assertRaises(ValueError):
            variants.compare(bad, valid)

    def test_cli_malformed_plist_returns_json_error(self):
        source = self.root / 'plist.ipa'
        with zipfile.ZipFile(source, 'x') as z:
            z.writestr('Payload/Test.app/Info.plist', b'<?xml version="1.0"?><plist><dict>')
        output = self.root / 'out.json'
        r = subprocess.run([sys.executable, str(Path(variants.__file__)), '--ipa', str(source), '--output', str(output)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn('error_type', json.loads(r.stderr))
        self.assertFalse(output.exists())

    def test_cli_bad_zip_compression_returns_json_without_report(self):
        member = 'Payload/Test.app/Test'
        for damage in ('deflate', 'unsupported_method'):
            source = self.root / (damage + '.ipa')
            with zipfile.ZipFile(source, 'x', compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr('Payload/Test.app/Info.plist', plistlib.dumps({'CFBundleExecutable': 'Test'}))
                z.writestr(member, self.binary)
            with zipfile.ZipFile(source) as z:
                entry = z.getinfo(member)
            data = bytearray(source.read_bytes())
            if damage == 'deflate':
                offset = entry.header_offset + 30 + len(member.encode()) + len(entry.extra)
                data[offset] = 0xff  # invalid deflate block type
            else:
                struct.pack_into('<H', data, entry.header_offset + 8, 99)
                central = data.find(b'PK\x01\x02')
                while central >= 0:
                    name_length, extra_length, comment_length = struct.unpack_from('<3H', data, central + 28)
                    name = data[central + 46:central + 46 + name_length].decode()
                    if name == member:
                        struct.pack_into('<H', data, central + 10, 99)
                        break
                    central = data.find(b'PK\x01\x02', central + 46 + name_length + extra_length + comment_length)
                self.assertGreaterEqual(central, 0)
            source.write_bytes(data)
            for module in (inspector, variants):
                with self.subTest(damage=damage, tool=module.__name__):
                    output = self.root / (damage + '-' + module.__name__ + '.json')
                    result = subprocess.run([sys.executable, module.__file__, '--ipa', str(source),
                                             '--output', str(output)], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn('error_type', json.loads(result.stderr))
                    self.assertFalse(output.exists())

    def test_manifest_rejects_unlisted_symlink_directory(self):
        package = self.root / 'package'
        (package / 'references').mkdir(parents=True)
        (package / 'references/evidence-manifest.json').write_text(
            json.dumps({'files_except_this_manifest': {}}))
        (package / 'unlisted').symlink_to(self.root, target_is_directory=True)
        result = validate_package.verify(package)
        self.assertFalse(result['valid'])
        self.assertIn({'file': 'unlisted', 'reason': 'symlink_not_allowed'}, result['failures'])


if __name__ == '__main__':
    unittest.main()
