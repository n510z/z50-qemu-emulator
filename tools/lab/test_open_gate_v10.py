# SPDX-License-Identifier: GPL-3.0-or-later
"""TZ v10 device acceptance: resizer (width, b) gate, IMP0/IMP1 model, encoder bridge.

Firmware functions below are executed natively (Unicorn, real EG bytes, A) and
their register effects are compared with live camera USB dumps (S70R/S71/S76, B).
The compiled C models then process the same register state through the same
inline code the QEMU device uses. Nothing here claims recording, MOV output,
IMP pixel transforms or the hardware error path (D until the S77 journal).
"""
import ctypes
import contextlib
import os
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'emulator')]
import build_z50 as b  # noqa: E402
from blind_check_lab import load_c_models_lib  # noqa: E402
from pipeline_v9 import inspect_firmware  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,  # noqa: E402
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR)

S13 = ROOT/'output/install-safe/EG1630SD.BIN'
S45 = ROOT/'output/open-gate-s45/EG1630TI.BIN'
S70R = ROOT/'output/usb-debug-s70r/EG1630UC.BIN'
S77 = ROOT/'output/open-gate-s77/EG1630UJ.BIN'
S114 = ROOT/'output/open-gate-s114/EG1630VL.BIN'   # standing camera build (3248x2160)
STACK, RET, CTX, REC = 0x30000000, 0x30008000, 0x30010000, 0x30020000
T2_TYPE8 = 0x1136e0c8
T1_TYPE8 = 0x1136d14c


@contextlib.contextmanager
def patch_env(env):
    """Temporarily replace os.environ (the C model reads getenv at alloc)."""
    saved = dict(os.environ)
    os.environ.clear()
    os.environ.update(env)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def machine(image):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff)
    u.mem_write(b.BASE, image)
    u.mem_map(STACK, 0x10000)
    u.mem_map(CTX & ~0xfff, 0x2000)
    u.mem_map(REC & ~0xfff, 0x1000)
    u.mem_map(0x20380000, 0x1000)
    u.mem_map(0x203c0000, 0x1000)
    u.mem_write(RET, b'\xfe\xe7')
    u.reg_write(UC_ARM_REG_SP, STACK+0x4000)
    u.reg_write(UC_ARM_REG_LR, RET | 1)
    return u


def imp_mmio_spy(u):
    writes = []
    def hook(uc, access, addr, size, value, data):
        if 0x20380000 <= addr < 0x20400000:
            writes.append((addr, value))
    u.hook_add(UC_HOOK_MEM_WRITE, hook, begin=0x20380000, end=0x203fffff)
    return writes


def run_tile_split(image, width, dual, desc_type=2):
    """Native 0x100bc20a(desc{type,+4 W}, dual, out{first,mid,last,overlap,n})."""
    u = machine(image)
    u.mem_write(CTX, bytes([desc_type]) + bytes(3))
    u.mem_write(CTX+4, struct.pack('<H', width))
    u.reg_write(UC_ARM_REG_R0, CTX)
    u.reg_write(UC_ARM_REG_R1, dual)
    u.reg_write(UC_ARM_REG_R2, REC)
    u.emu_start(0x100bc20a | 1, RET, count=2000)
    first, mid, last, overlap = struct.unpack_from('<4H', u.mem_read(REC, 8))
    n = u.mem_read(REC+8, 1)[0]
    return first, mid, last, overlap, n


def run_imp_size_writer(image, unit, width, height):
    """Native 0x10111050(ctx{byte+4=unit}, msg{u16 0,u16 0,u16 W,u16 H}).

    The service message carries the size pair at +4; ror16 packs W<<16|H
    into +0x48 exactly as the S70R/S71 camera dumps show."""
    u = machine(image)
    spy = imp_mmio_spy(u)
    u.mem_write(CTX, bytes(4) + bytes([unit]) + bytes(3))
    u.mem_write(REC, struct.pack('<4H', 0, 0, width, height))
    u.reg_write(UC_ARM_REG_R0, CTX)
    u.reg_write(UC_ARM_REG_R1, REC)
    u.emu_start(0x10111050 | 1, RET, count=5000)
    return dict(spy)


def run_imp_tile_writer(image, unit, overlap, first, mid, last, n, flags=1):
    """Native 0x10111126(ctx, rec{b0,b1,hw2=overlap,hw4=first,hw6=mid,hw8=last,bA=n})."""
    u = machine(image)
    spy = imp_mmio_spy(u)
    u.mem_write(CTX, bytes(4) + bytes([unit]) + bytes(3))
    rec = struct.pack('<2B3H', flags, 0, overlap, first, mid) + \
          struct.pack('<H', last) + struct.pack('<B', n) + bytes(1)
    u.mem_write(REC, rec)
    u.reg_write(UC_ARM_REG_R0, CTX)
    u.reg_write(UC_ARM_REG_R1, REC)
    u.emu_start(0x10111126 | 1, RET, count=5000)
    return dict(spy)


def run_size_getter(image, code):
    """Native 0x101e6118(code): returns a pointer to the (W, H) row of table 0x1136b184."""
    u = machine(image)
    u.reg_write(UC_ARM_REG_R0, code)
    u.emu_start(0x101e6118 | 1, 0x101e6120, count=200)
    row = u.reg_read(UC_ARM_REG_R0)
    return struct.unpack('<2H', u.mem_read(row, 4))


class ResizerBPairs(unittest.TestCase):
    """Firmware records drive the model; verdicts mirror camera outcomes."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.images = {n: p.read_bytes() for n, p in
                      (('s13', S13), ('s45', S45), ('s70r', S70R), ('s77', S77))}

    def inspect(self, name, mode='4k_record', patch=()):
        image = bytearray(self.images[name])
        for off, data in patch:
            image[off-b.BASE:off-b.BASE+len(data)] = data
        return inspect_firmware(bytes(image), mode)

    def test_stock_and_verified_builds_transfer_frames(self):
        for name in ('s13', 's45', 's70r'):
            result = self.inspect(name)
            self.assertEqual(result['isp_failure'], 0, name)
            self.assertEqual(result['producer_size'], [4000, 2268], name)
            self.assertEqual(result['prediction'], 'no_stall_in_executed_stages', name)

    def test_s77_width_3446_with_b_492_refuses_like_camera(self):
        result = self.inspect('s77')
        self.assertEqual(result['isp_failure'], 5)
        self.assertTrue(any(c['code'] == 'width_b_pair_refused'
                            for c in result['contracts']))
        self.assertEqual(result['prediction'], 'stall_risk')

    def test_s77_with_camera_b_738_override_transfers_frames(self):
        # S73..S76 armed b=738 over USB at runtime; patching the record bytes
        # is the static equivalent for the model input. The resizer then moves
        # full frames again (camera: line counter 2268) while the downstream
        # 0x1b consumer still demands the stock width - exactly the S73..S76
        # camera state where recording later failed at the IMP stage.
        result = self.inspect('s77', patch=[(T2_TYPE8 + 0x7c, struct.pack('<H', 738))])
        self.assertEqual(result['isp_failure'], 0)
        self.assertEqual(result['producer_size'], [3446, 2268])
        codes = [c['code'] for c in result['contracts']]
        self.assertIn('consumer_exceeds_producer', codes)
        self.assertNotIn('width_b_pair_refused', codes)
        self.assertEqual(result['prediction'], 'stall_risk')

    def test_fhd_record_paths_stay_accepted(self):
        for name in ('s13', 's45', 's70r', 's77'):
            result = self.inspect(name, 'fhd_record')
            self.assertEqual(result['isp_failure'], 0, name)


class ResizerBPredictedS115(unittest.TestCase):
    """S115 П2 plan: T1 out == encoder width 3248 (in 5278 at 13/8), b on the
    camera-fit 4/9 line. The rule b = round(492 + (4000-W)*4/9) reproduces the
    four camera line points exactly (492/506/738/741); acceptance of the
    3248 point (826) is an opt-in hypothesis until the camera run."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.images = {'s114': S114.read_bytes()}

    def inspect(self, patch=(), predicted=False):
        image = bytearray(self.images['s114'])
        for off, data in patch:
            image[off-b.BASE:off-b.BASE+len(data)] = data
        return inspect_firmware(bytes(image), '4k_record',
                                resizer_b_predicted=predicted)

    def plan3248(self, b=826):
        # T1 +0x170 out W, +0x172 in W; T2 +0x1a out W, +0x7c b.
        return [(T1_TYPE8 + 0x170, struct.pack('<H', 3248)),
                (T1_TYPE8 + 0x172, struct.pack('<H', 5278)),
                (T2_TYPE8 + 0x1a, struct.pack('<H', 3248)),
                (T2_TYPE8 + 0x7c, struct.pack('<H', b))]

    def test_standing_s114_split_stage_t1_3446_t2_4000_b_492_is_accepted_like_camera(self):
        # Camera S94/S108/S114-r1/s118-live-fix: T1 out 3446 + T2 out 4000 + b=492
        # runs cleanly and finalizes MOV. Only narrowing T2 +0x1a to 3446 with b=492
        # triggers the camera S63..S72 8-line resizer refusal.
        result = self.inspect()
        self.assertEqual(result['isp_failure'], 0)
        self.assertEqual(result['producer_size'], [3446, 2268])
        self.assertEqual(result['stage_producer_size'], [4000, 2268])
        self.assertEqual(result['contracts'], [])
        self.assertEqual(result['prediction'], 'no_stall_in_executed_stages')
        narrow_t2 = self.inspect(patch=[(T2_TYPE8 + 0x1a, struct.pack('<H', 3446))])
        self.assertEqual(narrow_t2['isp_failure'], 5)
        self.assertTrue(any(c['code'] == 'width_b_pair_refused'
                            for c in narrow_t2['contracts']))

    def test_narrow_t2_3446_with_camera_b_738_transfers_frames_but_loses_bit6(self):
        result = self.inspect(patch=[(T2_TYPE8 + 0x1a, struct.pack('<H', 3446)),
                                     (T2_TYPE8 + 0x7c, struct.pack('<H', 738))])
        self.assertEqual(result['isp_failure'], 0)
        self.assertEqual(result['producer_size'], [3446, 2268])
        codes = [c['code'] for c in result['contracts']]
        self.assertIn('isp_bit6_lost_finalize_hang', codes)
        self.assertEqual(result['prediction'], 'stall_risk')

    def test_width_3248_narrow_t2_transfers_resizer_lines_but_flags_isp_bit6_hang(self):
        # S117/S118 camera hang dump (2026-11-08): resizer transfers full 2268 lines
        # at (3248, 826), then recording/stop hangs because T2 +0x1a != 4000 loses
        # ISP frame-end bit 6 (0x40).
        result = self.inspect(patch=self.plan3248(826))
        self.assertEqual(result['isp_failure'], 0)
        self.assertEqual(result['producer_size'], [3248, 2268])
        codes = [c['code'] for c in result['contracts']]
        self.assertNotIn('width_b_pair_refused', codes)
        self.assertNotIn('width_b_pair_unknown', codes)
        self.assertIn('isp_bit6_lost_finalize_hang', codes)
        self.assertEqual(result['prediction'], 'stall_risk')

    def test_unvisited_line_points_still_need_the_optin(self):
        # A future 3200-class width (full 5600-column field at 7/4 needs its
        # own filter; this only exercises the gate): on the 4/9 line
        # (b(3200) = 848) but not yet seen on hardware - predicted-only
        # acceptance stays an explicit opt-in.
        patch = [(T1_TYPE8 + 0x170, struct.pack('<H', 3200)),
                 (T1_TYPE8 + 0x172, struct.pack('<H', 5200)),
                 (T2_TYPE8 + 0x1a, struct.pack('<H', 3200)),
                 (T2_TYPE8 + 0x7c, struct.pack('<H', 848))]
        self.assertEqual((20432 - 4*3200)//9, 848)
        result = self.inspect(patch=patch)
        self.assertEqual(result['isp_failure'], 6)
        result = self.inspect(patch=patch, predicted=True)
        self.assertEqual(result['isp_failure'], 0)

    def test_off_line_b_stays_unknown_even_with_optin(self):
        for b in (492, 825, 827, 1392):
            result = self.inspect(patch=self.plan3248(b), predicted=True)
            self.assertEqual(result['isp_failure'], 6, b)


class ImpNativeWriters(unittest.TestCase):
    """Native IMP writers reproduce live camera register values."""

    @classmethod
    def setUpClass(cls):
        cls.image = S70R.read_bytes()

    def test_tile_split_matches_camera_dumps(self):
        # (width, dual) -> (first, mid, last, overlap, n); camera sources:
        # 4000 dual 6x736/720 (S70R 4K record), 3446 dual 4x928/902 (S71/S76),
        # 1866 single 992/954 (S70R FHD record), 1400 single 768/712 (preview).
        cases = (
            (4000, 1, (736, 736, 720, 40, 6)),
            (3446, 1, (928, 928, 902, 40, 4)),
            (1866, 0, (992, 0, 954, 40, 2)),
            (1400, 0, (768, 0, 712, 40, 2)),
        )
        for width, dual, expected in cases:
            self.assertEqual(run_tile_split(self.image, width, dual), expected, (width, dual))

    def test_size_writer_packs_width_height(self):
        for unit, width, height, word in (
                (0, 4000, 2268, 0x0fa008dc), (0, 3446, 2268, 0x0d7608dc),
                (0, 1866, 1058, 0x074a0422), (1, 4000, 2268, 0x0fa008dc)):
            writes = run_imp_size_writer(self.image, unit, width, height)
            base = 0x20380000 + unit*0x40000
            self.assertEqual(writes.get(base+0x48), word, (unit, width, height))
            self.assertEqual(writes.get(base+0x44), 0)

    def test_tile_writer_matches_camera_registers(self):
        for unit, (first, mid, last, n) in ((0, (736, 736, 720, 6)), (0, (928, 928, 902, 4))):
            writes = run_imp_tile_writer(self.image, unit, 40, first, mid, last, n)
            base = 0x20380000 + unit*0x40000
            self.assertEqual(writes.get(base+0xb8), 1)
            self.assertEqual(writes.get(base+0xbc), n)
            self.assertEqual(writes.get(base+0xc0), 40)
            self.assertEqual(writes.get(base+0xc4), first)
            self.assertEqual(writes.get(base+0xc8), mid)
            self.assertEqual(writes.get(base+0xcc), last)


class ImpDeviceModel(unittest.TestCase):
    """The compiled model mirrors S70R/S71/S76 dump behavior."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()

    def model(self):
        m = self.lib.z50_v6_alloc()
        # Explicit C experiment: register storage alone must never complete IMP.
        self.lib.z50_v6_imp_bridge_enable(m, 1)
        return m

    def test_register_model_does_not_imply_pixel_completion(self):
        m = self.lib.z50_v6_alloc()
        try:
            self.configure(m, 0, 0x0fa008dc, 6, 40, 736, 736, 720)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m, 0), 0)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'imp0_frames'), 0)
        finally:
            self.lib.z50_v6_free(m)

    def configure(self, m, unit, size_word, tiles, overlap, first, mid, last, stride=6000):
        base = 0x20380000 + unit*0x40000
        w = self.lib.z50_v6_mmio_write
        for off, val in ((0x08, 1), (0x0c, 1), (0x10, 1), (0x48, size_word),
                         (0x18, 0), (0xb4, 0x1d1f), (0xbc, tiles), (0xc0, overlap),
                         (0x400, size_word & 0xffff), (0x40c, size_word & 0xffff0000),
                         (0xc4, first), (0xc8, mid), (0xcc, last), (0x30c, stride),
                         (0x218, 0x84b50000), (0x220, 0x82800000)):
            w(m, base+off, 4, val)

    def test_frame_updates_progress_and_returns_done_bits(self):
        m = self.model()
        try:
            self.configure(m, 0, 0x0fa008dc, 6, 40, 736, 736, 720)
            get = lambda f: self.lib.z50_v6_get_u32(m, f)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m, 0), 0x014a0000)
            self.assertEqual(get(b'imp0_18'), 0)
            self.assertEqual(get(b'imp0_360'), (2268 << 16) | 720)
            self.assertEqual(get(b'imp0_frames'), 1)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m, 0), 0x014a0000)
            self.assertEqual(get(b'imp0_18'), 0)
            self.assertEqual(get(b'imp0_frames'), 2)
            self.assertEqual(get(b'imp0_10000000'), 0)
            self.assertEqual(get(b'imp0_not_a_register'), 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_unconfigured_imp1_reports_nothing(self):
        # S70R FHD / preview and S71 failed state: IMP1 all zeros, no done bits.
        m = self.model()
        try:
            self.configure(m, 0, 0x074a0422, 2, 40, 992, 0, 954, stride=2799)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m, 0), 0x014a0000)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m, 1), 0)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'imp1_360'), 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_rectangle_overflow_replaces_exact_configuration_replay(self):
        # S88 isolated the cause: output x=10,w=3980 exceeds narrower inputs.
        # Changing tile count/stride cannot repair the output rectangle.
        m = self.model()
        try:
            self.configure(m, 0, 0x0d7608dc, 4, 40, 928, 928, 902, stride=5184)
            self.lib.z50_v6_mmio_write(m, 0x203800d0, 4, 1)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m, 1), 0)  # IMP1 configured separately on camera
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'imp_b_refusals'), 0)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'imp_observed_error_flag'), 0)
            self.configure(m, 1, 0x0d7608dc, 4, 40, 928, 928, 902, stride=5184)
            for base in (0x20380000, 0x203c0000):
                self.lib.z50_v6_mmio_write(m, base+0x400, 4, 0x000e08c0)
                self.lib.z50_v6_mmio_write(m, base+0x40c, 4, 0x0f8c000a)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'imp_observed_error_flag'), 0x100)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m, 0), 0)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m, 1), 0)
            self.lib.z50_v6_mmio_write(m, 0x203c00c0, 4, 32)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'imp_observed_error_flag'), 0x100)
            for base in (0x20380000, 0x203c0000):
                self.lib.z50_v6_mmio_write(m, base+0x40c, 4, (3446-20)<<16 | 10)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'imp_observed_error_flag'), 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_unknown_rectangle_does_not_complete_and_vertical_overflow_blocks(self):
        m=self.model()
        try:
            self.configure(m,0,0x0fa008dc,6,40,736,736,720)
            self.lib.z50_v6_mmio_write(m,0x2038040c,4,0)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m,0),0)
            self.lib.z50_v6_mmio_write(m,0x2038040c,4,0x0f8c000a)
            self.lib.z50_v6_mmio_write(m,0x20380400,4,(40<<16)|2240)
            self.assertEqual(self.lib.z50_v6_get_u32(m,b'imp_observed_error_flag'),0x100)
            self.assertEqual(self.lib.z50_v6_imp_frame_export(m,0),0)
            self.assertEqual(self.lib.z50_v6_mmio_read(m,0x20380400,4),(40<<16)|2240)
        finally:
            self.lib.z50_v6_free(m)

    def test_register_file_readback_and_dual_word(self):
        m = self.model()
        try:
            self.lib.z50_v6_mmio_write(m, 0x20380020, 4, 0x3fffbfff)
            self.lib.z50_v6_mmio_write(m, 0x203c0048, 4, 0x0d7608dc)
            self.assertEqual(self.lib.z50_v6_mmio_read(m, 0x20380020, 4), 0x3fffbfff)
            self.assertEqual(self.lib.z50_v6_mmio_read(m, 0x203c0048, 4), 0x0d7608dc)
            self.assertEqual(self.lib.z50_v6_mmio_read(m, 0x20380048, 4), 0)
        finally:
            self.lib.z50_v6_free(m)


class EncoderGeometryBridge(unittest.TestCase):
    """Native size table feeds the encoder register model (TZ v10 item 3)."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.sizes = {name: run_size_getter(path.read_bytes(), 2)
                     for name, path in (('s70r', S70R), ('s77', S77))}

    def test_native_size_table(self):
        # S70R stock code 2 -> 3840x2160; S77 carries the S61 table edit -> 3328.
        self.assertEqual(self.sizes['s70r'], (3840, 2160))
        self.assertEqual(self.sizes['s77'], (3328, 2160))

    def test_bridge_writes_encoder_registers(self):
        for name, (w, h, mb) in (('s70r', (3840, 2160, 240*135)),
                                 ('s77', (3328, 2160, 208*135))):
            width, height = self.sizes[name]
            m = self.lib.z50_v6_alloc()
            try:
                self.assertEqual(self.lib.z50_v6_encoder_set_geometry_export(
                    m, width, height), 1)
                read = self.lib.z50_v6_mmio_read
                self.assertEqual(read(m, 0x24070e00, 4), 0x8000 | w)
                self.assertEqual(read(m, 0x24070c80, 4), mb)
            finally:
                self.lib.z50_v6_free(m)

    def test_unaligned_geometry_is_refused(self):
        m = self.lib.z50_v6_alloc()
        try:
            self.assertEqual(self.lib.z50_v6_encoder_set_geometry_export(m, 3331, 2160), 0)
            self.assertEqual(self.lib.z50_v6_encoder_set_geometry_export(m, 0x8000, 2160), 0)
            self.assertEqual(self.lib.z50_v6_encoder_set_geometry_export(m, 5568, 3712), 0)
            self.assertEqual(self.lib.z50_v6_mmio_read(m, 0x24070e00, 4), 0)
        finally:
            self.lib.z50_v6_free(m)


if __name__ == '__main__':
    unittest.main()
