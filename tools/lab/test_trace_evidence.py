# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression controls for corrupted callbacks and misleading trace acceptance."""
import tempfile
from pathlib import Path
import unittest

from capture_mmio_trace import FIXTURES
from mmio_evidence import compare_observations, summarize_observations


def row(value=1, seq=1, ns=100, op='R', rejected=0):
    return (f'Z50_CAPTURE_OBSERVE {op} 0x2006123c size=4 value=0x{value:08x} '
            f'pc=0x10172fc0 lr=0x100531bd cpu=0 seq={seq} ns={ns} rejected={rejected}\n')


class TraceEvidence(unittest.TestCase):
    def test_stage_slots_contain_the_native_thumb_receiver(self):
        slots = {0xc23874fc + n*4 for n in (10, 0x1f, 0x23, 4, 5, 6, 7, 8, 9)}
        seen = set()
        for call, _ in FIXTURES:
            parts = call.split(':')
            if len(parts) == 3 and parts[0] == 'ramwrite' and int(parts[1], 0) in slots:
                seen.add(int(parts[1], 0))
                self.assertEqual(int.from_bytes(bytes.fromhex(parts[2]), 'little'), 0x101fcd41)
        self.assertEqual(seen, slots)

    def compare(self, left, right):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder)/'a.log', Path(folder)/'b.log'
            a.write_text(left)
            b.write_text(right)
            return compare_observations(a, b)

    def test_actual_read_change_is_not_hidden_by_equal_write_counts(self):
        result = self.compare(row(1) + row(9, op='W'), row(2) + row(9, op='W'))
        self.assertFalse(result['equal'])
        self.assertEqual(result['first_difference'], 1)
        self.assertEqual(result['right']['value'], 2)

    def test_timestamp_differences_do_not_change_transaction_semantics(self):
        self.assertTrue(self.compare(row(ns=10), row(ns=20))['equal'])

    def test_missing_truncated_or_reordered_stream_is_not_a_pass(self):
        for a, b in (('', ''), (row(), ''), (row(1)+row(2), row(2)+row(1)),
                     (row()+'Z50_CAPTURE_OBSERVER_TRUNCATED limit=1\n', row())):
            with self.subTest(left=a, right=b):
                self.assertFalse(self.compare(a, b)['equal'])

    def test_debug_rejection_remains_visible(self):
        self.assertFalse(self.compare(row(), row(rejected=1))['equal'])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'log'
            path.write_text(row(rejected=1))
            self.assertEqual(summarize_observations(path)['rejected'], 1)


if __name__ == '__main__':
    unittest.main()
