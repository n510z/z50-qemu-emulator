# SPDX-License-Identifier: GPL-3.0-or-later
"""S36-diag: reproducible build, hook site bytes, trampoline replays the displaced code.

QEMU: reports/diag-s36-native.json (equivalence vs S35 + armed dump); photo boot: reports/photo-safety-s36-diag.json.
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b
import build_diag_s36 as s36
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

SAVED = ROOT/'output/diag-s36/EG1630T8.BIN'


class DiagS36(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.report = s36.build(s36.SOURCE.read_bytes())

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())

    def test_hook_site(self):
        site = self.raw[s36.HOOK-b.BASE:s36.HOOK-b.BASE+8]
        tramp = int(self.report['hook']['trampoline'], 16)
        self.assertEqual(site, bytes.fromhex('dff800f0') + (tramp | 1).to_bytes(4, 'little'))

    def test_trampoline_tail_replays_prologue(self):
        tramp = int(self.report['hook']['trampoline'], 16)
        text = [f'{i.mnemonic} {i.op_str}' for i in
                Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(self.raw[tramp-b.BASE:tramp-b.BASE+0x100], tramp)]
        tail = text[text.index('pop.w {r0, r1, r2, r3, r4, r5, ip, lr}')+1:][:7]
        self.assertEqual(tail, ['push {r4, r5, r6, lr}', 'mov r4, r2', 'movw r2, #0x8500', 'movt r2, #0x2006',
                                'ldrh r3, [r1, #2]', 'movw ip, #0x59e1', 'movt ip, #0x1011'])

    def test_scratch_outside_eg_image(self):
        self.assertGreaterEqual(s36.SCRATCH, 0xc0000000)
        self.assertLess(s36.HEAD + s36.ENTRIES*s36.ENTRY, s36.SCRATCH_BYTES)


if __name__ == '__main__':
    unittest.main()
