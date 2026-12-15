# SPDX-License-Identifier: GPL-3.0-or-later
"""S30-diag: reproducible build, only gate wrapper changed inside S24, spawner = S29, decoder.

Native kernel/FAT behaviour: reports/diag-s30-native-mutate.json (diag_task_probe.py).
"""
from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b
import build_diag_s20 as s20
import build_diag_s30 as s30
import read_diag_s30

SAVED = ROOT/'output/diag-s30/EG1630SZ.BIN'


class DiagS30(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.report = s30.build(s30.SOURCE.read_bytes())

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())

    def test_only_gate_wrapper_changed_inside_s24(self):
        s24 = s30.SOURCE.read_bytes()
        diff = [i+b.BASE for i in range(len(s24)-2) if self.raw[i] != s24[i]]
        self.assertTrue(all(s20.WRAP_AT <= a < s20.WRAP_AT+s20.WRAP_SIZE for a in diff))

    def test_spawner_matches_s29(self):
        at = int(self.report['layout']['logger'], 16) - b.BASE
        s29 = (ROOT/'output/diag-s29/EG1630SY.BIN').read_bytes()
        self.assertEqual(self.raw[at:at+0x2a], s29[at:at+0x2a])

    def test_layout_fits_native_clean(self):
        self.assertLess(s30.TOTAL, 0x45000)

    def test_decoder(self):
        lay = self.report['log_layout']
        raw = bytearray(lay['total_bytes'])
        struct.pack_into('<8I', raw, 0, 0x34534c57, 0x1010c, 24, 800, lay['snap_bytes'], 0x32, 24, lay['total_bytes'])
        for i in range(24):
            at = 0x40 + i*lay['snap_bytes']
            struct.pack_into('<I', raw, at, i)
            e = at + lay['entries_at'] + 0x20*lay['entry_words']*4
            struct.pack_into('<13I', raw, e, 0x23, 0xf1e37000, 0x3c1c00, 0x1e0e00, 7, 2, 0, 0x68, 0, 0xc2b94220, 0xc2b94238,
                             2 if i < 8 else 0, 0)
            fp = at + lay['fingerprints_at'] + 0x20*2*2*0x10
            raw[fp:fp+16] = bytes([i//2 + 1])*16
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'WGP1.BIN'
            p.write_bytes(raw)
            res = read_diag_s30.decode(p, lay)
        self.assertEqual(res['status'], 'complete')
        self.assertEqual(res['spawn_context']['size'], '1080p')
        row = res['ids'][0]
        self.assertEqual(row['id'], '0x20')
        self.assertEqual(row['in_use_snapshots'], list(range(8)))
        self.assertEqual(row['live_snapshots'], [2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22])


if __name__ == '__main__':
    unittest.main()
