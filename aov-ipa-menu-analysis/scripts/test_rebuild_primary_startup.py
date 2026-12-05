#!/usr/bin/env python3
"""Tiny end-to-end fixtures for publishing the IPA and verification report."""

import contextlib
import errno
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

import rebuild_primary_startup as rebuild


def binary_fixture():
    """Map the real branch VAs to tiny file offsets; retain real instructions."""
    data = bytearray(256)
    struct.pack_into('<8I', data, 0, 0xfeedfacf, 0x100000c, 0, 6, 1, 72, 0, 0)
    struct.pack_into('<II16s4Q4I', data, 32, 0x19, 72, b'__TEXT',
                     rebuild.PATCH_VA - 128, len(data), 0, len(data), 7, 5, 0, 0)
    data[124:128] = bytes.fromhex('fd7bc1a8')
    data[128:132] = rebuild.BEFORE
    data[132:136] = bytes.fromhex('f44fbea9')
    return bytes(data)


class RebuildPublicationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='ipa-rebuild-publication-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'source.ipa'
        self.destination = self.root / 'output'
        self.binary = binary_fixture()
        self.modified = self.binary[:128] + rebuild.AFTER + self.binary[132:]
        with zipfile.ZipFile(self.source, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.comment = b'fixture archive'
            archive.writestr(rebuild.MEMBER, self.binary)
            for index in range(605):
                archive.writestr('Payload/Test.app/resource-' + str(index), b'fixture resource')
        self.source_hash = rebuild.sha256_path(self.source)
        patcher = mock.patch.multiple(rebuild, SOURCE_SHA256=self.source_hash,
                                      BINARY_SHA256=hashlib.sha256(self.binary).hexdigest(),
                                      RESULT_BINARY_SHA256=hashlib.sha256(self.modified).hexdigest())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.output = self.destination / 'Aov-primary-startup-resign-required.ipa'
        self.report = self.destination / 'patch-verification.json'
        self.report_partial = self.destination / 'patch-verification.json.partial'

    def build(self):
        with contextlib.redirect_stdout(io.StringIO()):
            rebuild.build(self.source, self.destination)

    def test_success_publishes_verified_ipa_and_report(self):
        with mock.patch.object(rebuild, 'sha256_path', wraps=rebuild.sha256_path) as hashed:
            self.build()
        self.assertEqual(sum(call.args == (self.source,) for call in hashed.call_args_list), 2)
        report = json.loads(self.report.read_text())
        self.assertEqual(report['output']['sha256'], rebuild.sha256_path(self.output))
        self.assertEqual(report['output']['bytes'], self.output.stat().st_size)
        self.assertEqual(report['output']['path'], str(self.output))
        self.assertEqual(report['source']['sha256'], self.source_hash)
        self.assertTrue(report['source']['unchanged_after_build'])
        self.assertEqual(rebuild.sha256_path(self.source), self.source_hash)
        self.assertEqual(report['validation']['entry_count'], 606)
        self.assertEqual(report['validation']['changed_members'], [rebuild.MEMBER])
        self.assertEqual(len(report['member_comparisons']), 606)
        self.assertEqual([item['member'] for item in report['member_comparisons'] if item['content_changed']],
                         [rebuild.MEMBER])
        with zipfile.ZipFile(self.output) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read(rebuild.MEMBER), self.modified)
        self.assertFalse(self.report_partial.exists())
        self.assertFalse(self.output.with_suffix('.ipa.partial').exists())

    def test_report_write_failure_does_not_publish_final_ipa(self):
        with mock.patch.object(rebuild.json, 'dump', side_effect=OSError(errno.ENOSPC, 'fixture disk full')):
            with self.assertRaises(OSError):
                self.build()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.report.exists())
        self.assertTrue(self.output.with_suffix('.ipa.partial').exists())
        self.assertEqual(rebuild.sha256_path(self.source), self.source_hash)

    def test_second_rename_failure_retains_final_ipa_and_complete_partial_report(self):
        original_rename = Path.rename

        def rename(path, target):
            if path == self.report_partial:
                raise OSError(errno.EACCES, 'fixture report rename denied')
            return original_rename(path, target)

        with mock.patch.object(Path, 'rename', rename):
            with self.assertRaises(OSError):
                self.build()
        self.assertTrue(self.output.exists())
        self.assertFalse(self.report.exists())
        report = json.loads(self.report_partial.read_text())
        self.assertEqual(report['output']['sha256'], rebuild.sha256_path(self.output))

    def test_source_recheck_failure_prevents_publication(self):
        original_hash = rebuild.sha256_path
        source_checks = 0

        def hash_path(path):
            nonlocal source_checks
            if path == self.source:
                source_checks += 1
                if source_checks == 2:
                    return '0' * 64
            return original_hash(path)

        with mock.patch.object(rebuild, 'sha256_path', side_effect=hash_path):
            with self.assertRaisesRegex(ValueError, 'Original IPA changed during build'):
                self.build()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.report.exists())

    def test_cli_parse_failures_have_concise_diagnostic(self):
        for error in (struct.error('fixture truncated header'), UnicodeDecodeError('ascii', b'\xff', 0, 1, 'fixture bad segment name')):
            with self.subTest(error=type(error).__name__):
                arguments = ['rebuild_primary_startup.py', '--ipa', str(self.source),
                             '--output-dir', str(self.destination)]
                stderr = io.StringIO()
                with mock.patch.object(sys, 'argv', arguments), mock.patch.object(rebuild, 'build', side_effect=error):
                    with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as stopped:
                        rebuild.main()
                self.assertEqual(stopped.exception.code, 1)
                self.assertTrue(stderr.getvalue().startswith('Build stopped: '))
                self.assertNotIn('Traceback', stderr.getvalue())


if __name__ == '__main__':
    unittest.main()
