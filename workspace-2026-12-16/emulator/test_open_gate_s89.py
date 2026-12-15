"""S89 = S88 + buffers 0x22/0x24 widths from RAM: native builders FUN_10125aa4 / FUN_10125dda run in Unicorn."""
import binascii, struct, unittest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
import unicorn.arm_const as rc
import build_open_gate_s89 as s89
import build_open_gate_s84 as s84
import build_z50 as b

IMAGE = b.ROOT/'output/open-gate-s89/EG1630UW.BIN'
S88 = s89.SOURCE
STACK, DESC, STATE, RET, POOL = 0x30000000, 0x30010000, 0x30020000, 0x30008000, 0x30030000
# (state[0], state[4..7], [0x491], [0x492], [0x490]): 4K record, FHD record, photo
CASES = {'4k': (1, 0, 2, 2, 0), 'fhd': (1, 0, 1, 2, 0), 'photo': (0, 0, 0, 0, 0)}


def machine(path, case, p):
    image = path.read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    for base, size in ((STACK, 0x10000), (DESC, 0x1000), (STATE, 0x1000), (POOL, 0x1000), (s84.P, 0x1000)):
        u.mem_map(base, size)
    u.mem_write(s84.P, p or bytes([0x55])*0x1000)
    st = bytearray(0x1000); st[0] = case[0]; struct.pack_into('<I', st, 4, case[1]); st[0x491], st[0x492], st[0x490] = case[2:]
    u.mem_write(STATE, bytes(st)); u.mem_write(RET, b'\xfe\xe7')
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x8000); u.reg_write(rc.UC_ARM_REG_LR, RET | 1)
    return u


def regs(u):
    return [u.reg_read(getattr(rc, f'UC_ARM_REG_R{n}')) for n in (4, 5, 6, 7, 8, 9, 10, 11)]+[u.reg_read(rc.UC_ARM_REG_SP)]


def run_22(path, case, p=None):
    u = machine(path, case, p)
    u.reg_write(rc.UC_ARM_REG_R0, DESC); u.reg_write(rc.UC_ARM_REG_R1, STATE)
    u.emu_start(0x10125aa4 | 1, RET, count=300)
    return bytes(u.mem_read(DESC, 0x10)), struct.unpack('<I', u.mem_read(s84.P+s89.OFF_HIT, 4))[0], regs(u)


def run_24(path, case, p=None):
    u = machine(path, case, p)
    u.mem_write(POOL, struct.pack('<I', 0x88000000)); u.mem_write(DESC+4, struct.pack('<I', POOL))
    u.reg_write(rc.UC_ARM_REG_R0, DESC); u.reg_write(rc.UC_ARM_REG_R1, STATE)
    def stub(uc, addr, size, data):
        uc.reg_write(rc.UC_ARM_REG_PC, uc.reg_read(rc.UC_ARM_REG_LR) | 1)
    u.hook_add(4, stub, begin=0x10173018, end=0x10173018)     # UC_HOOK_CODE: memset helper
    u.emu_start(0x10125dda | 1, RET, count=600)
    return bytes(u.mem_read(DESC+0x1c, 0x28)), struct.unpack('<I', u.mem_read(s84.P+s89.OFF_HIT, 4))[0], regs(u)


def params(w4=992, w8=496, flag=s89.FLAG_QUARTER, magic=True):
    p = bytearray(0x1000)
    struct.pack_into('<II', p, 0, s84.P_MAGIC if magic else 0, flag)
    struct.pack_into('<HH', p, s89.OFF_WIDTHS, w4, w8)
    return bytes(p)


class S89Buffers(unittest.TestCase):
    def test_s88_4k_values(self):
        d = run_22(S88, CASES['4k'])[0]
        self.assertEqual(struct.unpack_from('<3H', d, 2), (1000, 567, 4512))
        e = run_24(S88, CASES['4k'])[0]
        self.assertEqual(struct.unpack_from('<3H', e, 2), (1000, 567, 4512))
        self.assertEqual(struct.unpack_from('<3H', e, 0x16), (500, 284, 1504))

    def test_unarmed_equals_s88(self):
        for name, case in CASES.items():
            for p in (None, params(magic=False), params(flag=0x7f)):
                with self.subTest(case=name):
                    self.assertEqual(run_22(IMAGE, case, p)[0], run_22(S88, case)[0])
                    self.assertEqual(run_22(IMAGE, case, p)[2], run_22(S88, case)[2])
                    self.assertEqual(run_24(IMAGE, case, p)[0], run_24(S88, case)[0])
                    self.assertEqual(run_24(IMAGE, case, p)[2], run_24(S88, case)[2])

    def test_armed_replaces_only_4k(self):
        d, hit, _ = run_22(IMAGE, CASES['4k'], params())
        self.assertEqual(hit, 1); self.assertEqual(struct.unpack_from('<4H', d, 2), (992, 567, 4464, 992))
        e, hit, _ = run_24(IMAGE, CASES['4k'], params())
        self.assertEqual(hit, 1)
        self.assertEqual(struct.unpack_from('<3H', e, 2), (992, 567, 4464))
        self.assertEqual(struct.unpack_from('<3H', e, 0x16), (496, 284, 1488))
        for name in ('fhd', 'photo'):
            self.assertEqual(run_22(IMAGE, CASES[name], params())[:2], (run_22(S88, CASES[name])[0], 0))
            self.assertEqual(run_24(IMAGE, CASES[name], params())[:2], (run_24(S88, CASES[name])[0], 0))

    def test_exact_rebuild_and_bounded_changes(self):
        image, _ = s89.build()
        self.assertEqual(image, IMAGE.read_bytes()); self.assertEqual(binascii.crc_hqx(image, 0), 0)
        src = S88.read_bytes()
        changed = {b.BASE+i for i in range(len(src)-2) if src[i] != image[i]}
        allowed = set(range(s89.SITE_22, s89.SITE_22+8)) | set(range(s89.SITE_24, s89.SITE_24+10))
        self.assertTrue(changed and changed <= allowed)


if __name__ == '__main__': unittest.main()
