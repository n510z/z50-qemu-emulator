# SPDX-License-Identifier: GPL-3.0-or-later
"""S37: reproducible build, hook site, trampoline gate constants.

QEMU: reports/open-gate-s37-native.json (4K rewrite + 1080p passthrough vs S35);
photo boot: reports/photo-safety-s37.json.
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b
import build_open_gate_s37 as s37
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

SAVED = ROOT/'output/open-gate-s37/EG1630T9.BIN'


class OpenGateS37(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = s37.SOURCE.read_bytes()
        cls.raw, cls.report = s37.build(cls.source)

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())

    def test_only_hook_site_changed_inside_s35(self):
        diff = [i+b.BASE for i in range(len(self.source)-2) if self.raw[i] != self.source[i]]
        self.assertTrue(diff and all(0x101159d8 <= a < 0x101159e0 for a in diff))

    def test_gate_is_exact_mode13_window(self):
        t = int(self.report['trampoline'], 16)
        text = [f'{i.mnemonic} {i.op_str}' for i in
                Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(self.raw[t-b.BASE:t-b.BASE+0x30], t)]
        self.assertIn('cmp r3, #0x38', text)
        self.assertIn('cmp r3, #0xba', text)
        self.assertIn('movw r4, #0x15e0', text)
        self.assertIn('movw r4, #0xc66', text)


if __name__ == '__main__':
    unittest.main()
