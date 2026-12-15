"""S81: RAM-gated single-IMP decision and dual-or-single IRQ wrappers, executed in Unicorn."""
import binascii, struct, unittest
from unittest.mock import patch
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
import unicorn.arm_const as rc
import build_open_gate_s81 as s81
import build_open_gate_s73 as s73
import build_open_gate_s77 as s77
import build_z50 as b
import test_open_gate_s73 as t73
import test_open_gate_s76 as t76
import test_open_gate_s79 as t79

IMAGE = b.ROOT/'output/open-gate-s81/EG1630UN.BIN'
CTX, STATE, STACK, RET = 0x30000000, 0x30010000, 0x30020000, 0x30028000


def machine(path, ovr=None):
    image = path.read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    for base in (CTX, STATE, STACK):
        u.mem_map(base, 0x10000)
    u.mem_map(s73.OVR & ~0xfff, 0x1000); u.mem_write(s73.OVR & ~0xfff, bytes([0x55])*0x1000)
    u.mem_map(0xc180a000, 0x1000); u.mem_map(0x20380000, 0x1000); u.mem_map(0x203c0000, 0x1000)
    u.mem_write(0x20380360, struct.pack('<I', 0x08dc03a0)); u.mem_write(0x203c0360, struct.pack('<I', 0x08dc0386))
    if ovr:
        u.mem_write(s73.OVR, ovr)
    u.mem_write(RET, b'\xfe\xe7')
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x8000); u.reg_write(rc.UC_ARM_REG_LR, RET | 1)
    return u


def ovr(magic=True, sing=True, count=0):
    data = bytearray(0x40)
    struct.pack_into('<I', data, 0, s73.OVR_MAGIC if magic else 0)
    struct.pack_into('<I', data, 0xc, 1)
    struct.pack_into('<I', data, s81.SING_OFFSET, s81.SING if sing else 0)
    struct.pack_into('<I', data, s77.COUNT_OFFSET, count)
    return bytes(data)


def decide(path, byte_d, state0, a491, a492, w4, o=None):
    u = machine(path, o)
    u.mem_write(CTX+0xd, bytes([byte_d])); u.mem_write(CTX+0x138, struct.pack('<I', STATE))
    st = bytearray(0x1000); st[0] = state0; st[0x491] = a491; st[0x492] = a492; struct.pack_into('<I', st, 4, w4)
    u.mem_write(STATE, bytes(st))
    u.reg_write(rc.UC_ARM_REG_R0, CTX)
    u.emu_start(s81.DECIDE | 1, RET, count=200)
    return u.reg_read(rc.UC_ARM_REG_R0)


CASES = [(0x1a, 0, 0, 9, 1), (0x05, 1, 2, 2, 0), (0x05, 1, 2, 2, 1), (0x05, 1, 1, 4, 0),
         (0x05, 1, 0, 0, 0), (0x05, 0, 2, 2, 0), (0x1d, 1, 2, 4, 5), (0x05, 1, 2, 1, 7)]


class S81Decision(unittest.TestCase):
    def test_unarmed_and_wrong_flag_equal_s79(self):
        for case in CASES:
            want = decide(s81.SOURCE, *case)
            for o in (None, ovr(sing=False), ovr(magic=False)):
                with self.subTest(case=case, armed=o is not None):
                    self.assertEqual(decide(IMAGE, *case, o=o), want)
        self.assertEqual(decide(s81.SOURCE, 0x05, 1, 2, 2, 0), 1)   # 4K record is dual natively

    def test_armed_single_forces_zero(self):
        for case in CASES:
            with self.subTest(case=case):
                self.assertEqual(decide(IMAGE, *case, o=ovr()), 0)


def wrapper(literal, r0, r1, dual, o):
    u = machine(IMAGE, o)
    u.mem_write(0xc180afec, struct.pack('<I', dual))
    target = struct.unpack_from('<I', IMAGE.read_bytes(), literal-b.BASE)[0]
    original = s77.LITERALS[literal][0] & ~1
    u.reg_write(rc.UC_ARM_REG_R0, r0); u.reg_write(rc.UC_ARM_REG_R1, r1)
    u.emu_start(target, original, count=400)
    regs = (u.reg_read(rc.UC_ARM_REG_R0), u.reg_read(rc.UC_ARM_REG_R1), u.reg_read(rc.UC_ARM_REG_PC))
    count = struct.unpack('<I', u.mem_read(s73.OVR+s77.COUNT_OFFSET, 4))[0]
    return regs, count, bytes(u.mem_read(s77.LOG, 16)), original


class S81Wrappers(unittest.TestCase):
    def test_logs_dual_or_forced_single_and_reaches_original(self):
        for literal, (_, tag) in s77.LITERALS.items():
            for dual, sing, logged in ((1, False, True), (0, True, True), (0, False, False)):
                with self.subTest(literal=hex(literal), dual=dual, sing=sing):
                    regs, count, entry, original = wrapper(literal, 1, 0x2000, dual, ovr(sing=sing))
                    self.assertEqual(regs, (1, 0x2000, original))
                    self.assertEqual(count, 1 if logged else 0)
                    if logged:
                        self.assertEqual(struct.unpack('<4I', entry), (tag << 24 | 1, 0x2000, 0x08dc03a0, 0x08dc0386))

    def test_group0_unarmed_and_full_log_untouched(self):
        for literal in s77.LITERALS:
            for r0, o in ((0, ovr()), (1, None), (1, ovr(count=s77.LOG_MAX))):
                with self.subTest(literal=hex(literal), r0=r0):
                    regs, count, entry, original = wrapper(literal, r0, 0x2000, 0, o)
                    self.assertEqual(regs[2], original)
                    self.assertEqual(count, s77.LOG_MAX if o and r0 == 1 else (0 if o else 0x55555555))


class S81Bytes(unittest.TestCase):
    def test_exact_rebuild_and_bounded_changes(self):
        image, report = s81.build()
        self.assertEqual(image, IMAGE.read_bytes()); self.assertEqual(binascii.crc_hqx(image, 0), 0)
        src = s81.SOURCE.read_bytes()
        changed = {b.BASE+i for i in range(len(src)-2) if src[i] != image[i]}
        allowed = set(range(s81.DECIDE, s81.DECIDE+8)) | {l+i for l in s77.LITERALS for i in range(4)}
        self.assertTrue(changed <= allowed)
        # Appended S70R-S79 debugger code is kept byte for byte.
        self.assertEqual(image[0x11e13a30-b.BASE:len(src)-2], src[0x11e13a30-b.BASE:len(src)-2])


class S81Prestart(t79.S79PrestartTests):
    test_exact_rebuild_and_bounded_changes = None

    def setUp(self):
        p = patch.object(t79, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)


class S81Filter(t73.S73Hook):
    def setUp(self):
        p = patch.object(t73, 'S73', IMAGE); p.start(); self.addCleanup(p.stop)


class S81Commands(t73.S73Write):
    def setUp(self):
        p = patch.object(t73, 'S73', IMAGE); p.start(); self.addCleanup(p.stop)


class S81ReleaseSnapshot(t76.S76Snapshot):
    def setUp(self):
        p = patch.object(t76, 'S76', IMAGE); p.start(); self.addCleanup(p.stop)


if __name__ == '__main__': unittest.main()
