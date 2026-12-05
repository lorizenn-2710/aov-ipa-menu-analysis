import errno
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import report_io


class ReportPublicationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='ipa-report-publication-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.target = self.root / 'report.json'

    def test_complete_report_published_without_staging_files(self):
        document = {'message': 'Kiểm tra', 'status': 'partial'}
        report_io.publish_json(self.target, document)
        self.assertEqual(json.loads(self.target.read_text()), document)
        self.assertEqual(list(self.root.iterdir()), [self.target])

    def test_existing_report_not_replaced(self):
        self.target.write_text('original')
        with self.assertRaises(FileExistsError):
            report_io.publish_json(self.target, {'new': True})
        self.assertEqual(self.target.read_text(), 'original')

    def test_disk_full_after_partial_write_has_no_final_report(self):
        def interrupted(document, stream, **kwargs):
            stream.write('{"unfinished":')
            raise OSError(errno.ENOSPC, 'fixture disk full')
        with mock.patch.object(report_io.json, 'dump', side_effect=interrupted):
            with self.assertRaises(OSError):
                report_io.publish_json(self.target, {'x': 1})
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_nonfinite_json_not_published(self):
        with self.assertRaises(ValueError):
            report_io.publish_json(self.target, {'value': float('nan')})
        self.assertFalse(self.target.exists())

    def test_racing_writer_is_preserved(self):
        def raced(*args):
            self.target.write_text('other writer')
            raise FileExistsError('fixture race')
        with mock.patch.object(report_io.os, 'link', side_effect=raced):
            with self.assertRaises(FileExistsError):
                report_io.publish_json(self.target, {'new': True})
        self.assertEqual(self.target.read_text(), 'other writer')

    def test_dangling_symlink_is_not_overwritten(self):
        self.target.symlink_to(self.root / 'absent')
        with self.assertRaises(FileExistsError):
            report_io.publish_json(self.target, {})
        self.assertTrue(self.target.is_symlink())

    def test_unsupported_link_filesystem_does_not_publish(self):
        with mock.patch.object(report_io.os, 'link', side_effect=OSError(errno.EOPNOTSUPP, 'fixture unsupported')):
            with self.assertRaises(OSError):
                report_io.publish_json(self.target, {})
        self.assertFalse(self.target.exists())


if __name__ == '__main__':
    unittest.main()
