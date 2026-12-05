"""Behavior checks against real A64 fixture bytes; no ARM instructions execute."""
import tempfile
import unittest
from pathlib import Path

import inspect_arm64_operands as reader


class OperandTests(unittest.TestCase):
    def inspect(self, data, offset=0, length=None, address=0):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'code.bin'
            path.write_bytes(data)
            before = path.read_bytes()
            result = reader.inspect(path, offset, len(data) if length is None else length, address)
            self.assertEqual(path.read_bytes(), before)
            return result

    def test_shift_and_extend_survive_decoder(self):
        rows = self.inspect(bytes.fromhex('207862f8835865b8'))['instructions']
        self.assertEqual(rows[0]['operands'][1]['memory']['index'], 'x2')
        self.assertEqual(rows[0]['operands'][1]['shift_value'], 3)
        self.assertEqual(rows[1]['operands'][1]['memory']['index'], 'w5')
        self.assertEqual(rows[1]['operands'][1]['shift_value'], 2)
        self.assertNotEqual(rows[1]['operands'][1]['extend'], 0)

    def test_pre_and_post_index_have_distinct_metadata(self):
        rows = self.inspect(bytes.fromhex('e68c40f8288540f8'))['instructions']
        self.assertTrue(all(row['writeback'] for row in rows))
        self.assertEqual(rows[0]['operands'][1]['memory']['displacement'], 8)
        self.assertEqual(rows[1]['operands'][1]['memory']['displacement'], 0)
        self.assertEqual(rows[1]['operands'][2]['immediate'], 8)

    def test_call_is_not_a_callee_effect_model(self):
        row = self.inspect(bytes.fromhex('01000094'))['instructions'][0]
        self.assertTrue(row['call_boundary'])
        self.assertEqual(row['callee_effects'], 'unknown')

    def test_undecodable_word_is_not_silently_skipped(self):
        result = self.inspect(bytes.fromhex('ffffffff'))
        self.assertFalse(result['full_range_decoded'])
        self.assertEqual(result['undecoded_bytes'], 4)

    def test_input_range_and_address_are_bounded(self):
        for offset, length, address in [(0, 8, 0), (0, 3, 0), (-1, 4, 0),
                                        (0, 4, 1), (0, 4, 1 << 64),
                                        (0, reader.MAX_BYTES + 4, 0)]:
            with self.subTest(offset=offset, length=length, address=address):
                with self.assertRaises(ValueError):
                    self.inspect(bytes.fromhex('c0035fd6'), offset, length, address)


if __name__ == '__main__':
    unittest.main()
