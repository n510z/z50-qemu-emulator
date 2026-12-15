# SPDX-License-Identifier: GPL-3.0-or-later
"""Resizer stage selectors vs an independent oracle (sibling-project contract).

The firewere sibling tree (C:\\Users\\admin\\Desktop\\firewere, personal
archive, Nikon-derived decompile; see docs/research/FIREWERE-SIBLING-RU.md)
documents the stage-record selectors and proved its reconstruction
byte-equivalent over 90+90 cases. We adopt the CONTRACT, not the code: this
test runs the STOCK native functions and requires them to match an oracle
derived here from the {base,count} area tables read out of the stock image
plus the claimed TBB mode-filter semantics:

  filter(area, mode): area 0/3/0xf: mode==4 -> 1;
                      area 2/7/0xb/0xd/0xe/0x10: -> 0 always;
                      area 4/5/6/8/9/0xa/0xc: mode==2 -> 0; else mode;
                      area >= 0x11: unchanged.
  t1_select(area, mode) = 0 if count<=m else base + m*0x178   (0x10100efa)
  t2_select(area, mode) = 0 if count<=m else base + m*0x94    (0x10100f24)

P4 relevance (their statics, our spot-checks): a mode>=count selection
returns 0 = stage gate closed, which is the playback-wide failure shape.
The S118 image must behave identically (its edits touch neither the
selectors nor the area tables).
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools')]
import build_z50 as b  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB  # noqa: E402
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR  # noqa: E402

STOCK = ROOT/'firmware/extracted/z50-eg-stock.bin'
S117 = ROOT/'output/open-gate-s117/EG1630VO.BIN'
S118 = ROOT/'output/open-gate-s118/EG1630VP.BIN'
T1_AREAS, T2_AREAS = 0x1136e4dc, 0x1136e564
T1_SELECT, T2_SELECT = 0x10100efa, 0x10100f24
STACK, RET = 0x30000000, 0x30008000


def machine(image):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff)
    u.mem_write(b.BASE, image)
    u.mem_map(STACK, 0x10000)
    # The S84+ lineage hooks the selectors themselves (live T1/T2 record
    # override): even unarmed they read the PRM1 block. Zeroed = passthrough.
    u.mem_map(0xd038c000, 0x24000)
    u.reg_write(UC_ARM_REG_SP, STACK+0x4000)
    u.reg_write(UC_ARM_REG_LR, RET | 1)
    return u


def call(u, fn, area, mode):
    # LR points at mapped-but-unwritten stack: the selector pops {r4,pc}
    # there, the count cap stops the walk, and R0 keeps the result.
    u.reg_write(UC_ARM_REG_LR, RET | 1)
    u.reg_write(UC_ARM_REG_SP, STACK+0x4000)
    u.reg_write(UC_ARM_REG_R0, area)
    u.reg_write(UC_ARM_REG_R1, mode)
    u.emu_start(fn | 1, RET, count=200)
    return u.reg_read(UC_ARM_REG_R0)


def oracle(image, areas_at, stride, area, mode):
    m = filter_mode(area, mode)
    base, count = struct.unpack_from('<2I', image, areas_at-b.BASE+8*area)
    return 0 if count <= m else base + m*stride


def filter_mode(area, mode):
    if area >= 0x11:
        return mode
    if area in (0, 3, 0xf):
        return 1 if mode == 4 else mode
    if area in (2, 7, 0xb, 0xd, 0xe, 0x10):
        return 0
    if area in (4, 5, 6, 8, 9, 0xa, 0xc):
        return 0 if mode == 2 else mode
    return mode


class SelectorContracts(unittest.TestCase):

    def test_stock_selectors_match_oracle(self):
        image = STOCK.read_bytes()
        u = machine(image)
        checked = 0
        for area in range(0, 0x13):
            for mode in range(0, 8):
                for fn, areas_at, stride in ((T1_SELECT, T1_AREAS, 0x178),
                                             (T2_SELECT, T2_AREAS, 0x94)):
                    want = oracle(image, areas_at, stride, area, mode)
                    got = call(u, fn, area, mode)
                    self.assertEqual(got, want,
                                     f'{fn:#x}(area={area:#x}, mode={mode})')
                    checked += 1
        self.assertGreater(checked, 300)

    def test_s118_selectors_unchanged(self):
        # The S118 edits (rect rows 0x11369494.., unit 0x11304f00, size
        # table, T1/T2 records, ring stubs) must not disturb the selectors
        # or the area tables: same answers as stock for a probe grid.
        stock, s118 = STOCK.read_bytes(), S118.read_bytes()
        self.assertEqual(stock[T1_AREAS-b.BASE:T2_AREAS-b.BASE+0x90],
                         s118[T1_AREAS-b.BASE:T2_AREAS-b.BASE+0x90],
                         'area tables moved')
        u = machine(s118)
        for area, mode in ((0, 0), (0, 4), (3, 1), (8, 0), (8, 2), (9, 3),
                           (0x10, 5), (0x11, 7), (2, 4)):
            for fn, areas_at, stride in ((T1_SELECT, T1_AREAS, 0x178),
                                         (T2_SELECT, T2_AREAS, 0x94)):
                self.assertEqual(
                    call(u, fn, area, mode),
                    oracle(stock, areas_at, stride, area, mode),
                    f'S118 {fn:#x}(area={area:#x}, mode={mode})')

    def test_p4_gate_shape(self):
        # The P4 playback mechanic claimed by the sibling statics, corrected
        # by native behaviour: the mode filter REMAPS modes (area 2/7/0xb/
        # 0xd/0xe/0x10 always record 0; areas 4..0xc mode 2 -> record 0);
        # the gate CLOSES only when the FILTERED mode >= count (record
        # pointer 0, registers keep the player's 0x0E900000 fill).
        image = STOCK.read_bytes()
        u = machine(image)
        for area in (2, 7, 0xb, 0xd, 0xe, 0x10):
            base, count = struct.unpack_from('<2I', image, T1_AREAS-b.BASE+8*area)
            if count:
                for mode in (0, 3, 5):
                    self.assertEqual(call(u, T1_SELECT, area, mode), base, hex(area))
        for areas_at, stride, fn in ((T1_AREAS, 0x178, T1_SELECT),
                                     (T2_AREAS, 0x94, T2_SELECT)):
            for area in range(0, 0x11):
                _, count = struct.unpack_from('<2I', image, areas_at-b.BASE+8*area)
                if not count:
                    continue
                for mode in range(0, 8):
                    m = filter_mode(area, mode)
                    got = call(u, fn, area, mode)
                    if m >= count:
                        self.assertEqual(got, 0,
                                         f'area {area:#x} mode={mode} (filtered {m}) must close')
                    else:
                        base = struct.unpack_from('<I', image, areas_at-b.BASE+8*area)[0]
                        self.assertEqual(got, base + m*stride,
                                         f'area {area:#x} mode={mode} (filtered {m})')


class ImpCouplingPrediction(unittest.TestCase):
    """The emulator must predict the S75/S117 freeze class from image bytes:
    rect rows / unit record left at stock 4000 against a narrower stage."""

    @classmethod
    def setUpClass(cls):
        import pipeline_v9
        cls.hazards = {name: pipeline_v9.imp_coupling_hazards(path.read_bytes())
                       for name, path in (('stock', STOCK), ('s117', S117),
                                          ('s118', S118))}

    def test_s117_flagged_with_the_camera_proven_codes(self):
        codes = {h['code'] for h in self.hazards['s117']['hazards']}
        self.assertIn('imp_rect_exceeds_frame', codes)
        self.assertIn('unit_width_mismatch', codes)
        self.assertEqual(self.hazards['s117']['stage_w'], 3248)

    def test_s118_and_stock_clean(self):
        for name in ('s118', 'stock'):
            self.assertEqual(self.hazards[name]['hazards'], [], name)
        self.assertEqual(self.hazards['s118']['rect_rows'], [3228]*5)
        self.assertEqual(self.hazards['s118']['unit_w'], 3248)


if __name__ == '__main__':
    unittest.main()
