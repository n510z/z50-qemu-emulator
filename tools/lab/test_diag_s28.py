# SPDX-License-Identifier: GPL-3.0-or-later
"""S28-diag: reproducible build, unchanged S27 prefix, call targets and WS decoder.

Native kernel/FAT behaviour is checked by diag_task_probe.py (reports/diag-s28-native-*.json);
these tests do not execute the OS or file APIs.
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
import build_diag_s28 as s28
import read_diag_s28
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

SAVED = ROOT/'output/diag-s28/EG1630SX.BIN'


class DiagS28(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.report = s28.build(s28.SOURCE.read_bytes())

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())
        saved = json.loads(SAVED.with_suffix('.json').read_text(encoding='utf-8'))
        self.assertEqual(saved['sha256'], b.sha(self.raw))

    def test_rejects_other_source(self):
        with self.assertRaises(ValueError):
            s28.build((ROOT/'output/diag-s27/EG1630SW.BIN').read_bytes())

    def test_prefix_equals_s27(self):
        logger = int(self.report['layout']['logger'], 16) - b.BASE
        s27 = (ROOT/'output/diag-s27/EG1630SW.BIN').read_bytes()
        self.assertEqual(self.raw[:logger], s27[:logger])

    def targets(self):
        lay = self.report['layout']
        at = int(lay['logger'], 16)
        lo = hi = 0
        out = []
        for ins in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(self.raw[at-b.BASE:at-b.BASE+lay['logger_bytes']], at):
            if ins.mnemonic == 'movw' and ins.op_str.startswith('ip,'): lo = int(ins.op_str.split('#')[1], 16)
            if ins.mnemonic == 'movt' and ins.op_str.startswith('ip,'): hi = int(ins.op_str.split('#')[1], 16)
            if ins.mnemonic == 'blx': out.append(hi << 16 | lo)
        return out

    def test_call_targets_and_modes(self):
        t = self.targets()
        # ARM kernel wrappers are called with bit 0 clear, Thumb helpers with bit 0 set.
        for arm in (s28.CRE, s28.STA, s28.DEL, s28.EXD, s28.DLY):
            self.assertIn(arm, t)
            self.assertNotIn(arm | 1, t)
        for thumb in (s28.MALLOC, s28.FREE, s28.CACHE_CI):
            self.assertIn(thumb | 1, t)
        # The old S26 mistake must not reappear.
        self.assertNotIn(0x10035e70, t)
        # No file API before the sampling loop finishes: first OPEN after the last cache call.
        last_cache = max(i for i, x in enumerate(t) if x == s28.CACHE_CI | 1)
        opens = [i for i, x in enumerate(t) if x == 0x102e3646 | 1]
        # one OPEN in the malloc-failure branch (before the loop), one after the loop
        self.assertEqual(len(opens), 2)
        self.assertGreater(opens[1], last_cache)

    def test_fixed_task_name(self):
        self.assertIn(b'WLSAMP\0\0', self.raw[-0x100:])
        self.assertEqual(self.report['task']['name'], 'WLSAMP')

    def test_decoder_on_synthetic_series(self):
        lay = self.report['log_layout']
        raw = bytearray(lay['total_bytes'])
        struct.pack_into('<15I', raw, 0, 0x33534c57, 12, 128, 33, lay['record_bytes'], 7,
                         0xefc2c000, 0x1105800, 0xf1e37000, 0x1e0e00, 30, 90, 0x4000, 128, lay['total_bytes'])
        for i in range(128):
            r = lay['header_bytes'] + i*lay['record_bytes']
            struct.pack_into('<I', raw, r, i)
            for f in range(12):
                # slot 0 of 0x1b changes every 6th sample until 60, everything else static
                v = min(i//6, 9) if f < 3 else 0x55
                raw[r+lay['fingerprints_at']+f*32:r+lay['fingerprints_at']+(f+1)*32] = bytes([v])*32
        for w in range(4):
            at = lay['windows_at'] + w*lay['window_bytes']
            row = bytes((x*7) & 255 for x in range(1392))
            raw[at:at+lay['window_bytes']] = (row*12)[:lay['window_bytes']]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'WSC.BIN'
            p.write_bytes(raw)
            res = read_diag_s28.decode(p, lay)
        self.assertEqual(res['status'], 'complete')
        fp = res['fingerprints'][0]
        self.assertEqual(fp['last_change'], 54)
        self.assertEqual(fp['cadence']['median_gap_samples'], 6.0)
        self.assertEqual(res['fingerprints'][3]['changes'], 0)
        self.assertEqual(res['windows'][0]['stride'][0]['stride'], 1392)

    def test_decoder_failure_and_truncation(self):
        lay = self.report['log_layout']
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'WSD.BIN'
            p.write_bytes(struct.pack('<3I', 0x46534c57, 13, lay['total_bytes']) + bytes(20))
            self.assertEqual(read_diag_s28.decode(p, lay)['status'], 'malloc_failed')
            p.write_bytes(b'WLS3' + bytes(0x100))
            self.assertEqual(read_diag_s28.decode(p, lay)['status'], 'truncated')


if __name__ == '__main__':
    unittest.main()
