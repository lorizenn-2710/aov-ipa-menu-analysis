#!/usr/bin/env python3
"""Synthetic signature/package tests. Does not sign or execute application code."""

import json
import plistlib
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

import audit_installation as auditor
import signature_checks as signatures


def image(cpu=0x100000c, rpath=None, dependencies=(), entitlements=None,
          external=None, gap=0, hash_type=2, code_limit=512,
          build_version=None, legacy_minimum_os=None):
    """Build test data with a CodeDirectory hash, not a trusted CMS signature."""
    hash_size = 32
    extra_blobs = {}
    if entitlements is not None:
        payload = plistlib.dumps(entitlements)
        extra_blobs[5] = struct.pack('>II', 0xfade7171, 8 + len(payload)) + payload
    special_count = 7
    hash_offset = 44 + 8 + special_count * hash_size
    directory_size = hash_offset + hash_size
    count = 1 + len(extra_blobs)
    signature_size = 12 + 8 * count + directory_size + sum(len(b) for b in extra_blobs.values())
    signature_offset = 512 + gap
    full_size = signature_offset + signature_size
    load_commands = [struct.pack('<II16s4Q4I', 0x19, 72, b'__TEXT', 0, full_size, 0, full_size, 7, 5, 0, 0),
                     struct.pack('<4I', 0x1d, 16, signature_offset, signature_size)]
    if build_version is not None:
        platform, minimum = build_version
        load_commands.append(struct.pack('<6I', 0x32, 24, platform, minimum, 0, 0))
    if legacy_minimum_os is not None:
        load_commands.append(struct.pack('<4I', 0x25, 16, legacy_minimum_os, 0))
    for kind, value in ([(0x8000001c, rpath)] if rpath else []) + [(0xc, d) for d in dependencies]:
        text = value.encode() + b'\0'
        head = 12 if kind == 0x8000001c else 24
        length = (head + len(text) + 7) & ~7
        command = bytearray(length)
        struct.pack_into('<3I', command, 0, kind, length, head)
        command[head:head + len(text)] = text
        load_commands.append(bytes(command))
    prefix = bytearray(signature_offset)
    struct.pack_into('<8I', prefix, 0, 0xfeedfacf, cpu, 0, 6, len(load_commands), sum(len(c) for c in load_commands), 0, 0)
    cursor = 32
    for command in load_commands:
        prefix[cursor:cursor + len(command)] = command
        cursor += len(command)
    assert cursor < 512
    directory = bytearray(directory_size)
    struct.pack_into('>9I', directory, 0, 0xfade0c02, directory_size, 0x20000, 2,
                     hash_offset, 44, special_count, 1, code_limit)
    struct.pack_into('4B', directory, 36, hash_size, hash_type, 0, 12)
    directory[44:52] = b'fixture\0'
    hashing = signatures.hash_function(2, hash_size)
    directory[hash_offset:hash_offset + hash_size] = hashing(prefix[:code_limit])
    for slot, content in {**(external or {}), **extra_blobs}.items():
        directory[hash_offset - slot * hash_size:hash_offset - (slot - 1) * hash_size] = hashing(content)
    blob_map = {0: bytes(directory), **extra_blobs}
    signature = bytearray(struct.pack('>3I', 0xfade0cc0, signature_size, count) + b'\0' * (8 * count))
    for index, (slot, blob) in enumerate(blob_map.items()):
        struct.pack_into('>2I', signature, 12 + index * 8, slot, len(signature))
        signature += blob
    return bytes(prefix + signature), signature_offset, signature_size


def fat(images):
    offset = 4096
    result = bytearray(offset)
    struct.pack_into('>2I', result, 0, 0xcafebabe, len(images))
    for index, data in enumerate(images):
        cpu, = struct.unpack_from('<I', data, 4)
        struct.pack_into('>5I', result, 8 + index * 20, cpu, 0, offset, len(data), 0)
        result += data
        offset += len(data)
    return bytes(result)


class InstallationAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ipa-install-test-')
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def ipa(self, members=None, info=None):
        path = self.root / ('test-' + str(len(list(self.root.iterdir()))) + '.ipa')
        with zipfile.ZipFile(path, 'x') as z:
            z.writestr('Payload/Test.app/Info.plist', plistlib.dumps(info or {'CFBundleIdentifier': 'test.local', 'CFBundleExecutable': 'Test'}))
            for name, content in (members or {}).items():
                z.writestr(name, content)
        return path

    def signature(self, data=None, **kwargs):
        raw, offset, size = image(**kwargs) if data is None else data
        return signatures.inspect_signature(raw, offset, size, kwargs.get('external'))[0]

    def test_matching_hash_does_not_claim_trust(self):
        report = self.signature()
        self.assertEqual(report['code_directories'][0]['page_hash_status'], 'matched')
        self.assertFalse(report['cms_trust_verified'])

    def test_changed_code_page_is_detected(self):
        data, offset, size = image()
        altered = bytearray(data);altered[400] ^= 1
        report, _ = signatures.inspect_signature(bytes(altered), offset, size)
        self.assertEqual(report['code_directories'][0]['mismatch_count'], 1)

    def test_external_special_slot_hash_is_checked(self):
        external = {1: b'original info'}
        data, offset, size = image(external=external)
        report, _ = signatures.inspect_signature(data, offset, size, {1: b'changed info'})
        self.assertIn({'slot': 1, 'status': 'mismatch'}, report['code_directories'][0]['special_slots'])

    def test_empty_signed_range_not_claimed_valid(self):
        report = self.signature(code_limit=0)
        self.assertEqual(report['code_directories'][0]['status'], 'unsupported')

    def test_coverage_gap_is_visible(self):
        report = self.signature(gap=64)
        cd = report['code_directories'][0]
        self.assertEqual(cd['page_hash_status'], 'matched')
        self.assertEqual(cd['unsigned_pre_signature_bytes'], 64)

    def test_unknown_hash_type_preserved_as_unsupported(self):
        report = self.signature(hash_type=99)
        self.assertEqual(report['code_directories'][0]['status'], 'unsupported')

    def test_encrypted_code_hash_not_misreported(self):
        data, offset, size = image()
        altered = bytearray(data);altered[400] ^= 1
        report, _ = signatures.inspect_signature(altered, offset, size, encrypted=True)
        self.assertEqual(report['code_directories'][0]['page_hash_status'], 'not_verified_encrypted_code')

    def test_signature_index_bounds(self):
        data, offset, size = image()
        altered = bytearray(data)
        struct.pack_into('>I', altered, offset + 16, 0xffffff00)
        with self.assertRaises(ValueError):
            signatures.inspect_signature(altered, offset, size)

    def test_missing_main_and_minimum_os(self):
        path = self.ipa(info={'CFBundleExecutable': 'Missing', 'MinimumOSVersion': '17.2'})
        report = auditor.audit(path, ios_version='16.0')
        codes = {f['code'] for f in report['findings']}
        self.assertTrue({'minimum_os_exceeds_target', 'main_executable_missing'} <= codes)
        self.assertEqual(report['installation_acceptance'], 'not_determined')

    def test_legacy_binary_minimum_os_exceeds_target(self):
        data, _, _ = image(legacy_minimum_os=(17 << 16) | (2 << 8))
        report = auditor.audit(self.ipa({'Payload/Test.app/Test': data},
                               info={'CFBundleExecutable': 'Test', 'MinimumOSVersion': '12.0'}), ios_version='16.0')
        self.assertIn('binary_minimum_os_exceeds_target', {f['code'] for f in report['findings']})
        self.assertEqual(report['components'][0]['slices'][0]['platforms'], [
            {'platform': 2, 'minimum_os': '17.2.0', 'source_load_command': 'LC_VERSION_MIN_IPHONEOS'}])

    def test_macos_platform_is_not_an_iphone_device_build(self):
        data, _, _ = image(build_version=(1, 13 << 16))
        report = auditor.audit(self.ipa({'Payload/Test.app/Test': data}), ios_version='16.0')
        self.assertIn('non_device_build_platform', {f['code'] for f in report['findings']})

    def test_ios_platform_with_compatible_minimum_is_retained(self):
        data, _, _ = image(build_version=(2, 15 << 16))
        report = auditor.audit(self.ipa({'Payload/Test.app/Test': data}), ios_version='16.0')
        codes = {f['code'] for f in report['findings']}
        self.assertNotIn('non_device_build_platform', codes)
        self.assertNotIn('binary_minimum_os_exceeds_target', codes)

    def test_signed_app_identifier_is_checked_against_bundle_with_or_without_profile(self):
        signed = {'application-identifier': 'PRIVATE_TEAM.test.other'}
        data, _, _ = image(entitlements=signed)
        for with_profile in (False, True):
            members = {'Payload/Test.app/Test': data}
            if with_profile:
                members['Payload/Test.app/embedded.mobileprovision'] = plistlib.dumps(
                    {'Entitlements': {'application-identifier': 'PRIVATE_TEAM.test.*'}})
            report = auditor.audit(self.ipa(members))
            self.assertIn('signed_app_identifier_bundle_mismatch', {f['code'] for f in report['findings']})
            checks = report['provisioning']['signed_entitlements_checks_by_slice'][0]
            self.assertFalse(checks['signed_app_identifier_matches_bundle'])
            if with_profile:
                self.assertTrue(checks['entitlement_checks']['application-identifier']['matches'])
            self.assertNotIn('PRIVATE_TEAM', json.dumps(report))

    def test_case_collisions_rejected(self):
        path = self.ipa({'Payload/Test.app/A': b'a', 'Payload/Test.app/a': b'b'})
        with self.assertRaises(ValueError):
            auditor.audit(path)

    def test_log_hints_do_not_dump_user_log(self):
        text = 'PRIVATE_UDID Network error EXC_BAD_ACCESS 0xe8008016'
        hints = auditor.log_hints(text)
        self.assertEqual({h['stage'] for h in hints}, {'installation', 'runtime'})
        self.assertNotIn('PRIVATE_UDID', json.dumps(hints))
        self.assertTrue(all(not h['root_cause_proven'] for h in hints))

    def test_missing_sealed_resources_get_finding(self):
        data, _, _ = image(external={3: b'missing resources'})
        report = auditor.audit(self.ipa({'Payload/Test.app/Test': data}))
        self.assertTrue(any('sealed' in f['code'] and 'missing' in f['code'] for f in report['findings']))

    def test_profile_and_entitlement_values_redacted(self):
        signed = {'application-identifier': 'PRIVATE_TEAM.test.local', 'get-task-allow': False}
        profile = {'Entitlements': signed, 'ProvisionedDevices': ['PRIVATE_UDID'], 'DeveloperCertificates': [b'PRIVATE_CERT']}
        data, _, _ = image(entitlements=signed)
        path = self.ipa({'Payload/Test.app/Test': data, 'Payload/Test.app/embedded.mobileprovision': plistlib.dumps(profile)})
        report = auditor.audit(path)
        rendered = json.dumps(report)
        for secret in ['PRIVATE_TEAM', 'PRIVATE_UDID', 'PRIVATE_CERT']:
            self.assertNotIn(secret, rendered)
        self.assertFalse(report['cryptographic_cms_trust_verified'])

    def test_rpaths_do_not_leak_across_architectures(self):
        arm, _, _ = image(rpath='@executable_path/ArmOnly')
        intel, _, _ = image(cpu=0x1000007, rpath='@executable_path/IntelOnly')
        library, _, _ = image(cpu=0x1000007, dependencies=['@rpath/Dep'])
        path = self.ipa({'Payload/Test.app/Test': fat([arm, intel]),
                         'Payload/Test.app/F.framework/F': library, 'Payload/Test.app/ArmOnly/Dep': b'data'})
        report = auditor.audit(path)
        component = next(c for c in report['components'] if c['member'].endswith('/F.framework/F'))
        self.assertEqual(component['slices'][0]['dependencies'][0]['status'], 'unresolved_rpath')

    def test_extension_uses_own_executable_root(self):
        data, _, _ = image()
        extension, _, _ = image(dependencies=['@executable_path/Frameworks/Dep'])
        root = 'Payload/Test.app/PlugIns/Widget.appex'
        path = self.ipa({'Payload/Test.app/Test': data,
                         root + '/Info.plist': plistlib.dumps({'CFBundleIdentifier': 'test.widget', 'CFBundleExecutable': 'Widget'}),
                         root + '/Widget': extension, root + '/Frameworks/Dep': b'data'})
        report = auditor.audit(path)
        component = next(c for c in report['components'] if c['member'].endswith('/Widget'))
        self.assertEqual(component['slices'][0]['dependencies'][0]['status'], 'present')

    def test_entitlements_of_all_main_slices_are_retained(self):
        arm, _, _ = image(entitlements={'application-identifier': 'TEAM.test.local'})
        intel, _, _ = image(cpu=0x1000007, entitlements={'application-identifier': 'TEAM.different'})
        profile = {'Entitlements': {'application-identifier': 'TEAM.test.local'}}
        path = self.ipa({'Payload/Test.app/Test': fat([arm, intel]),
                         'Payload/Test.app/embedded.mobileprovision': plistlib.dumps(profile)})
        report = auditor.audit(path)
        self.assertEqual(report['provisioning']['signed_entitlements_comparison'], 'conflict')
        checks = report['provisioning']['signed_entitlements_checks_by_slice']
        self.assertEqual(len(checks), 2)
        statuses = {c['entitlement_checks']['application-identifier']['status'] for c in checks}
        self.assertEqual(statuses, {'match', 'mismatch'})
        self.assertNotIn('TEAM.different', json.dumps(report))


if __name__ == '__main__':
    unittest.main()
