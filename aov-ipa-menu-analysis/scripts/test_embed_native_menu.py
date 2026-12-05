"""Synthetic packaging checks. None of these tests runs an executable."""

import errno
import json
import os
from pathlib import Path
import plistlib
import stat
import struct
import tempfile
import unittest
from unittest import mock
import zipfile

import embed_native_menu as embed


def version(major, minor=0, patch=0):
    return major << 16 | minor << 8 | patch


def dylib_command(kind, name):
    raw = name.encode() + b'\0'
    size = (24 + len(raw) + 7) & ~7
    return struct.pack('<6I', kind, size, 24, 0, version(1), version(1)) + raw + b'\0' * (size - 24 - len(raw))


def image(*, filetype=2, minimum=12, platform=2, subtype=0,
          dependencies=('/usr/lib/libSystem.B.dylib',), first_section=None,
          encrypted=False, nonzero_padding=False, overlap=False,
          install_name=embed.INSTALL_NAME):
    extra = [struct.pack('<6I', 0x32, 24, platform, version(minimum), version(minimum), 0)]
    extra.extend(dylib_command(0xc, name) for name in dependencies)
    if filetype == 6:
        extra.append(dylib_command(0xd, install_name))
    nsects = 2 if overlap else 1
    segment_size = 72 + 80 * nsects
    if encrypted:
        extra.append(struct.pack('<6I', 0x2c, 24, 512, 16, 1, 0))
    command_bytes = segment_size + sum(map(len, extra))
    header_end = 32 + command_bytes
    if first_section is None:
        first_section = max(512, header_end + 128)
    data = bytearray(max(2048, first_section + 32))
    struct.pack_into('<8I', data, 0, 0xfeedfacf, 0x100000c, subtype, filetype, 1 + len(extra), command_bytes, 0, 0)
    struct.pack_into('<II16s4Q4I', data, 32, 0x19, segment_size, b'__TEXT', 0, len(data), 0, len(data), 7, 5, nsects, 0)
    struct.pack_into('<16s16sQQ8I', data, 104, b'__text', b'__TEXT', first_section, 16, first_section, 2, 0, 0, 0x80000400, 0, 0, 0)
    if overlap:
        struct.pack_into('<16s16sQQ8I', data, 184, b'__other', b'__TEXT', first_section + 8, 16, first_section + 8, 2, 0, 0, 0x80000400, 0, 0, 0)
    cursor = 32 + segment_size
    for command in extra:
        data[cursor:cursor + len(command)] = command
        cursor += len(command)
    data[first_section:first_section + 16] = bytes.fromhex('c0035fd6') * 4
    if nonzero_padding:
        data[header_end] = 1
    return bytes(data)


def make_framework(root, *, minimum=14, binary=None):
    framework = root / embed.FRAMEWORK
    framework.mkdir()
    pl = {'CFBundleExecutable': embed.EXECUTABLE, 'CFBundleIdentifier': 'org.example.NativeMenuKit',
          'CFBundlePackageType': 'FMWK', 'MinimumOSVersion': str(minimum),
          'CFBundleSupportedPlatforms': ['iPhoneOS']}
    (framework / 'Info.plist').write_bytes(plistlib.dumps(pl))
    (framework / embed.EXECUTABLE).write_bytes(image(filetype=6, minimum=minimum) if binary is None else binary)
    (framework / 'menu.json').write_text('{"schema":1,"tabs":[]}\n')
    return framework


def make_ipa(path, *, minimum=12, binary=None, extra=None):
    pl = {'CFBundleExecutable': 'Test', 'CFBundleIdentifier': 'org.example.Test', 'MinimumOSVersion': str(minimum)}
    with zipfile.ZipFile(path, 'x') as archive:
        archive.comment = b'unchanged-test-comment'
        archive.writestr('Payload/Test.app/Info.plist', plistlib.dumps(pl))
        archive.writestr('Payload/Test.app/Test', image(minimum=minimum) if binary is None else binary)
        archive.writestr('Payload/Test.app/Frameworks/Original.framework/Original', b'ORIGINAL_AUTH_GAME_BYTES')
        archive.writestr('Payload/Test.app/_CodeSignature/CodeResources', b'ORIGINAL_SIGNATURE_BYTES')
        for name, data in (extra or {}).items():
            archive.writestr(name, data)


class EmbedTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='native-menu-embed-tests-')
        self.root = Path(self.temporary.name)
        self.framework = make_framework(self.root)
        self.source = self.root / 'source.ipa'
        make_ipa(self.source)
        self.pin = embed.inspector.file_hash(self.source)
        self.destination = self.root / 'output'

    def tearDown(self):
        self.temporary.cleanup()

    def build(self):
        return embed.build(self.source, self.framework, self.destination, expected_source_sha256=self.pin)

    def test_append_preserves_original_commands_dependency_ordinals_and_code(self):
        original = image(dependencies=('/usr/lib/A.dylib', '/usr/lib/B.dylib'))
        info = embed.inspect_image((self.framework / embed.EXECUTABLE).read_bytes(), filetype=6)
        modified, change = embed.append_load_command(original, info)
        before = embed.inspect_image(original, filetype=2)
        after = embed.inspect_image(modified, filetype=2)
        self.assertEqual(after['macho'].dependencies, before['macho'].dependencies + [embed.LOAD_NAME])
        self.assertEqual(original[32:before['header_end']], modified[32:before['header_end']])
        self.assertEqual(original[512:], modified[512:])
        self.assertEqual(len(modified), len(original))
        self.assertTrue(change['existing_dependency_ordinals_preserved'])

    def test_embedding_changes_only_main_plist_and_new_framework(self):
        source_bytes = self.source.read_bytes()
        report = self.build()
        output = Path(report['output']['path'])
        self.assertTrue(output.is_file())
        self.assertTrue((self.destination / 'COMPLETE.json').is_file())
        self.assertTrue(report['validation']['resigning_required'])
        self.assertFalse(report['validation']['ios_runtime_tested'])
        self.assertEqual(report['changed_existing_members'], ['Payload/Test.app/Info.plist', 'Payload/Test.app/Test'])
        self.assertEqual(self.source.read_bytes(), source_bytes)
        with zipfile.ZipFile(output) as rebuilt:
            self.assertIsNone(rebuilt.testzip())
            pl = plistlib.loads(rebuilt.read('Payload/Test.app/Info.plist'))
            self.assertEqual(pl['MinimumOSVersion'], '14.0.0')
            self.assertEqual(rebuilt.read('Payload/Test.app/Frameworks/Original.framework/Original'), b'ORIGINAL_AUTH_GAME_BYTES')
            self.assertEqual(rebuilt.read('Payload/Test.app/_CodeSignature/CodeResources'), b'ORIGINAL_SIGNATURE_BYTES')
            self.assertEqual(rebuilt.read('Payload/Test.app/Frameworks/NativeMenuKit.framework/NativeMenuKit'), (self.framework / embed.EXECUTABLE).read_bytes())
        saved = json.loads((self.destination / 'embedding-verification.json').read_text())
        self.assertEqual(saved['output']['sha256'], embed.inspector.file_hash(output))

    def test_does_not_lower_app_minimum_or_rewrite_unneeded_plist(self):
        self.source = self.root / 'newer-source.ipa'
        make_ipa(self.source, minimum=16)
        self.pin = embed.inspector.file_hash(self.source)
        report = self.build()
        self.assertEqual(report['changed_existing_members'], ['Payload/Test.app/Test'])
        self.assertFalse(report['integration']['minimum_os_raised'])
        self.assertEqual(report['integration']['minimum_os_after'], '16.0.0')

    def test_source_hash_pin_checked_before_creating_output(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            embed.build(self.source, self.framework, self.destination, expected_source_sha256='a' * 64)
        self.assertFalse(self.destination.exists())

    def test_existing_output_is_not_overwritten(self):
        self.destination.mkdir()
        sentinel = self.destination / 'sentinel'
        sentinel.write_text('preserve')
        with self.assertRaisesRegex(ValueError, 'Output directory exists'):
            self.build()
        self.assertEqual(sentinel.read_text(), 'preserve')

    def test_insufficient_padding_nonzero_and_header_section_overlap(self):
        info = embed.inspect_image((self.framework / embed.EXECUTABLE).read_bytes(), filetype=6)
        original = image()
        header_end = embed.inspect_image(original, filetype=2)['header_end']
        header_overlap = bytearray(original)
        struct.pack_into('<Q', header_overlap, 136, header_end - 8)
        struct.pack_into('<I', header_overlap, 152, header_end - 8)
        for binary, message in ((image(first_section=header_end + 16), 'Insufficient'),
                                (image(nonzero_padding=True), 'nonzero'),
                                (header_overlap, 'overlaps')):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                embed.append_load_command(binary, info)

    def test_fat_encryption_wrong_platform_and_overlapping_sections_rejected(self):
        for binary in (b'\xca\xfe\xba\xbe' + image()[4:], image(encrypted=True), image(platform=7), image(overlap=True)):
            with self.subTest(binary=binary[:4]), self.assertRaises(ValueError):
                embed.inspect_image(binary, filetype=2)

    def test_malformed_load_command_rejected(self):
        binary = bytearray(image())
        struct.pack_into('<I', binary, 36, 7)
        with self.assertRaises(ValueError):
            embed.inspect_image(binary, filetype=2)

    def test_zero_linkedit_payload_is_not_mistaken_for_header_padding(self):
        binary = bytearray(image())
        count, command_bytes = struct.unpack_from('<II', binary, 16)
        old_end = 32 + command_bytes
        struct.pack_into('<4I', binary, old_end, 0x29, 16, old_end + 32, 8)
        struct.pack_into('<II', binary, 16, count + 1, command_bytes + 16)
        info = embed.inspect_image((self.framework / embed.EXECUTABLE).read_bytes(), filetype=6)
        with self.assertRaisesRegex(ValueError, 'Insufficient'):
            embed.append_load_command(binary, info)

    def test_framework_wrong_installname_filetype_or_platform_rejected(self):
        for binary in (image(filetype=6, install_name='/tmp/wrong.dylib'), image(filetype=2), image(filetype=6, platform=7)):
            (self.framework / embed.EXECUTABLE).write_bytes(binary)
            with self.assertRaises(ValueError):
                embed.framework_snapshot(self.framework)

    def test_framework_symlink_rejected(self):
        (self.framework / 'link.json').symlink_to(self.framework / 'menu.json')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            self.build()
        self.assertFalse(self.destination.exists())

    def test_cpu_subtype_mismatch_and_already_loaded_rejected(self):
        info = embed.inspect_image((self.framework / embed.EXECUTABLE).read_bytes(), filetype=6)
        with self.assertRaisesRegex(ValueError, 'subtype'):
            embed.append_load_command(image(subtype=2), info)
        with self.assertRaisesRegex(ValueError, 'already loaded'):
            embed.append_load_command(image(dependencies=(embed.LOAD_NAME,)), info)

    def test_existing_framework_path_collision_is_rejected(self):
        self.source = self.root / 'collision.ipa'
        make_ipa(self.source, extra={'Payload/Test.app/Frameworks/nativemenukit.framework/Info.plist': b'conflict'})
        self.pin = embed.inspector.file_hash(self.source)
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.build()
        self.assertFalse(self.destination.exists())

    def test_source_zip_symlink_rejected(self):
        self.source = self.root / 'symlink.ipa'
        make_ipa(self.source)
        with zipfile.ZipFile(self.source, 'a') as archive:
            entry = zipfile.ZipInfo('Payload/Test.app/link')
            entry.create_system = 3
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(entry, 'Test')
        self.pin = embed.inspector.file_hash(self.source)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            self.build()

    def test_report_publication_failure_cannot_publish_final_ipa(self):
        with mock.patch.object(embed, 'publish_json', side_effect=OSError(errno.ENOSPC, 'synthetic disk full')):
            with self.assertRaises(OSError):
                self.build()
        self.assertFalse((self.destination / 'NativeMenuKit-embedded-resign-required.ipa').exists())
        self.assertFalse((self.destination / 'COMPLETE.json').exists())

    def test_ipa_publication_failure_leaves_complete_report_no_success_marker(self):
        real_link = os.link

        def fail_ipa(source, destination):
            if str(destination).endswith('resign-required.ipa'):
                raise OSError(errno.ENOSPC, 'synthetic publish failure')
            return real_link(source, destination)

        with mock.patch.object(embed.os, 'link', side_effect=fail_ipa):
            with self.assertRaises(OSError):
                self.build()
        self.assertTrue((self.destination / 'embedding-verification.json').is_file())
        self.assertFalse((self.destination / 'COMPLETE.json').exists())
        self.assertTrue((self.destination / 'NativeMenuKit-embedded-resign-required.ipa.partial').is_file())

    def test_completion_marker_failure_is_not_reported_as_success(self):
        original_publish = embed.publish_json

        def fail_marker(path, value):
            if path.name == 'COMPLETE.json':
                raise OSError(errno.ENOSPC, 'synthetic marker failure')
            return original_publish(path, value)

        with mock.patch.object(embed, 'publish_json', side_effect=fail_marker):
            with self.assertRaises(OSError):
                self.build()
        self.assertTrue((self.destination / 'embedding-verification.json').is_file())
        self.assertTrue((self.destination / 'NativeMenuKit-embedded-resign-required.ipa').is_file())
        self.assertFalse((self.destination / 'COMPLETE.json').exists())

    def test_framework_changed_during_build_rejected_before_publication(self):
        original_snapshot = embed.framework_snapshot
        calls = 0

        def changed_snapshot(directory):
            nonlocal calls
            files, info = original_snapshot(directory)
            calls += 1
            if calls == 2:
                files['menu.json'] = b'CHANGED'
            return files, info

        with mock.patch.object(embed, 'framework_snapshot', side_effect=changed_snapshot):
            with self.assertRaisesRegex(ValueError, 'Framework source changed'):
                self.build()
        self.assertFalse((self.destination / 'COMPLETE.json').exists())
        self.assertFalse((self.destination / 'embedding-verification.json').exists())


if __name__ == '__main__':
    unittest.main()
