# SPDX-License-Identifier: GPL-3.0-or-later
"""S32-diag build, wrapper/spawner identity with hardware-run S31, photo gate, rate decoder.

Native kernel/FAT: reports/diag-s32-native-mutate.json; photo boot: reports/photo-safety-s32.json.
"""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
sys.path.insert(0, str(ROOT/'emulator'))
import build_z50 as b
import build_diag_s20 as s20
import build_diag_s32 as s32
import read_diag_s32
from photo_safety_probe import static_check

SAVED = ROOT/'output/diag-s32/EG1630T1.BIN'


class DiagS32(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.report = s32.build(s32.SOURCE.read_bytes())

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())

    def test_wrapper_and_spawner_equal_hardware_run_s31(self):
        s31 = (ROOT/'output/diag-s31/EG1630T0.BIN').read_bytes()
        w = s20.WRAP_AT - b.BASE
        self.assertEqual(self.raw[w:w+s20.WRAP_SIZE], s31[w:w+s20.WRAP_SIZE])
        at = int(self.report['layout']['logger'], 16) - b.BASE
        self.assertEqual(self.raw[at:at+0x2a], s31[at:at+0x2a])

    def test_photo_static_gate(self):
        st = static_check(self.raw, self.report)
        self.assertEqual(st['changed_outside_wrapper'], [])
        self.assertTrue(st['gate_before_logger'])

    def test_layout_fits_native_clean(self):
        self.assertLess(s32.TOTAL, 0x45000)

    def test_rate_decoder(self):
        lay = self.report['log_layout']
        raw = bytearray(lay['total_bytes'])
        struct.pack_into('<8I', raw, 0, 0x36534c57, 0x1010c, 240, 33, lay['record_bytes'], 16, 240, lay['total_bytes'])
        j11 = lay['pools'].index('0x11')
        j1b = lay['pools'].index('0x1b')
        for i in range(240):
            at = 0x40 + i*lay['record_bytes']
            struct.pack_into('<I', raw, at, i)
            fp = at + lay['fingerprints_at']
            # 0x11: every sample until 120, then silent; 0x1b: every 6th sample until 120
            raw[fp+(j11*4)*16:fp+(j11*4)*16+16] = bytes([min(i, 120) % 256 or 1])*16
            raw[fp+(j1b*4)*16:fp+(j1b*4)*16+16] = bytes([min(i, 120)//6 + 1])*16
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'WRP1.BIN'
            p.write_bytes(raw)
            res = read_diag_s32.decode(p, lay)
        pools = {x['id']: x for x in res['pools']}
        self.assertEqual(pools['0x11']['median_gap_samples'], 1)
        self.assertEqual(pools['0x11']['last'], 120)
        self.assertEqual(pools['0x1b']['median_gap_samples'], 6)
        self.assertEqual(pools['0x1b']['longest_silence_samples'], 239-120)


if __name__ == '__main__':
    unittest.main()
