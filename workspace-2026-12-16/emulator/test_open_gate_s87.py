"""S87 = S86 + width record of unit 0x2020 from RAM: native selector 0x100baed4 runs in Unicorn."""
import binascii, struct, unittest
from unittest.mock import patch
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
import unicorn.arm_const as rc
import build_open_gate_s87 as s87
import build_open_gate_s84 as s84
import build_z50 as b
import test_open_gate_s84 as t84
import test_open_gate_s85 as t85

IMAGE = b.ROOT/'output/open-gate-s87/EG1630UU.BIN'
S86 = s87.SOURCE
STACK, CTX, PARENT, STATE, RET = 0x30000000, 0x30010000, 0x30011000, 0x30020000, 0x30008000
# (state[0], state[1], [0x492], [0x491]) -> stock record index of FUN_100baed4
CASES = {(1, 0, 2, 2): 2, (1, 0, 0, 2): 5, (1, 0, 1, 2): 5, (1, 0, 4, 1): 4, (0, 0, 0, 0): 0}


def run(path, state, p=None):
    image = path.read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    for base, size in ((STACK, 0x10000), (CTX, 0x2000), (STATE, 0x4000), (s84.P, 0x1000)):
        u.mem_map(base, size)
    u.mem_write(s84.P, p or bytes([0x55])*0x1000)
    u.mem_write(CTX+0x28, struct.pack('<II', PARENT, 0))
    u.mem_write(PARENT+0x138, struct.pack('<I', STATE))
    st = bytearray(0x4000); st[0], st[1], st[0x492], st[0x491] = state
    u.mem_write(STATE, bytes(st)); u.mem_write(RET, b'\xfe\xe7')
    for n in range(3, 12):
        u.reg_write(getattr(rc, f'UC_ARM_REG_R{n}'), 0x1100+n)
    u.reg_write(rc.UC_ARM_REG_R12, 0x110c)
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x8000); u.reg_write(rc.UC_ARM_REG_LR, RET | 1)
    u.reg_write(rc.UC_ARM_REG_R0, CTX)
    u.emu_start(s87.FN | 1, RET, count=400)
    regs = [u.reg_read(getattr(rc, f'UC_ARM_REG_R{n}')) for n in range(4, 12)]+[u.reg_read(rc.UC_ARM_REG_SP)]
    return u.reg_read(rc.UC_ARM_REG_R0), regs, u.reg_read(rc.UC_ARM_REG_R3), struct.unpack('<I', u.mem_read(s84.P+s87.OFF_HIT, 4))[0]


def params(flag=s87.FLAG_UNIT, magic=True):
    p = bytearray(0x1000)
    struct.pack_into('<II', p, 0, s84.P_MAGIC if magic else 0, flag)
    return bytes(p)


class S87Record(unittest.TestCase):
    def test_selector_and_record_2_matches_camera(self):
        image = IMAGE.read_bytes()
        for state, idx in CASES.items():
            got = run(S86, state)[0]
            self.assertEqual(got, s87.TABLE+idx*s87.REC_LEN, state)
        rec = image[s87.STOCK_REC-b.BASE:s87.STOCK_REC-b.BASE+s87.REC_LEN]
        self.assertEqual(struct.unpack_from('<H', rec, 0x18)[0], 4000)
        self.assertEqual(struct.unpack_from('<4I', rec, 4), (0x1400, 0x2249, 0x2249, 0x2249))   # 0x20202050..5c on camera

    def test_unarmed_equals_s86(self):
        for state in CASES:
            want = run(S86, state)
            for p in (None, params(magic=False), params(flag=0xf)):
                with self.subTest(state=state):
                    got = run(IMAGE, state, p)
                    self.assertEqual(got[:2], want[:2]); self.assertEqual(got[2], 0x1103)

    def test_armed_substitutes_only_4k_record(self):
        for state, idx in CASES.items():
            with self.subTest(state=state):
                got = run(IMAGE, state, params())
                if idx == 2:
                    self.assertEqual(got[0], s84.P+s87.OFF_REC); self.assertEqual(got[3], 1)
                else:
                    self.assertEqual(got[0], s87.TABLE+idx*s87.REC_LEN); self.assertEqual(got[3], 0)

    def test_exact_rebuild_and_bounded_changes(self):
        image, _ = s87.build()
        self.assertEqual(image, IMAGE.read_bytes()); self.assertEqual(binascii.crc_hqx(image, 0), 0)
        src = S86.read_bytes()
        changed = {b.BASE+i for i in range(len(src)-2) if src[i] != image[i]}
        self.assertTrue(changed and changed <= set(range(s87.FN, s87.FN+8)))


def on_s87(cls, module):
    class Wrapped(cls):
        def setUp(self):
            p = patch.object(module, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)
            if module is not t84:
                q = patch.object(t84, 'IMAGE', IMAGE); q.start(); self.addCleanup(q.stop)
    Wrapped.__name__ = 'S87' + cls.__name__[3:]
    return Wrapped


S87Split = on_s87(t85.S85Split, t85)
S87Lookups = on_s87(t84.S84Lookups, t84)
S87Buffer = on_s87(t84.S84Buffer, t84)
S87Write = on_s87(t84.S84Write, t84)


if __name__ == '__main__': unittest.main()
