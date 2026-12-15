# SPDX-License-Identifier: GPL-3.0-or-later
"""S29-diag: reproducible build, only gate wrapper + appended block differ from S24, call targets.

Native kernel/FAT behaviour: reports/diag-s29-native-mutate.json (diag_task_probe.py).
"""
from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b
import build_diag_s20 as s20
import build_diag_s29 as s29
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

SAVED = ROOT/'output/diag-s29/EG1630SY.BIN'


class DiagS29(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.report = s29.build(s29.SOURCE.read_bytes())

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())

    def test_only_gate_wrapper_changed_inside_s24(self):
        s24 = s29.SOURCE.read_bytes()
        diff = [i+b.BASE for i in range(len(s24)-2) if self.raw[i] != s24[i]]
        self.assertTrue(diff)
        self.assertTrue(all(s20.WRAP_AT <= a < s20.WRAP_AT+s20.WRAP_SIZE for a in diff))

    def test_call_targets(self):
        lay = self.report['layout']
        at = int(lay['logger'], 16)
        lo = hi = 0
        t = []
        for ins in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(self.raw[at-b.BASE:at-b.BASE+lay['logger_bytes']], at):
            if ins.mnemonic == 'movw' and ins.op_str.startswith('ip,'): lo = int(ins.op_str.split('#')[1], 16)
            if ins.mnemonic == 'movt' and ins.op_str.startswith('ip,'): hi = int(ins.op_str.split('#')[1], 16)
            if ins.mnemonic == 'blx': t.append(hi << 16 | lo)
        for arm in (s29.CRE, s29.STA, s29.DEL, s29.EXD, s29.DLY):
            self.assertIn(arm, t)
        for thumb in (s29.MALLOC, s29.FREE, s29.CACHE_CI, s29.CACHE_CLEAN):
            self.assertIn(thumb | 1, t)
        self.assertNotIn(0x10035e70, t)
        opens = [i for i, x in enumerate(t) if x == 0x102e3646 | 1]
        clean = t.index(s29.CACHE_CLEAN | 1)
        self.assertEqual(len(opens), 2)
        self.assertGreater(opens[1], clean)
        self.assertGreater(clean, max(i for i, x in enumerate(t) if x == s29.CACHE_CI | 1))

    def test_layout(self):
        lay = self.report['log_layout']
        self.assertEqual(len(lay['header_words'])*4, 0x40)
        self.assertEqual(lay['total_bytes'], 0x40 + 560*0x118 + 6*0x4000)
        self.assertLess(lay['total_bytes'], 0x45000)   # native clean stays per-line


if __name__ == '__main__':
    unittest.main()
