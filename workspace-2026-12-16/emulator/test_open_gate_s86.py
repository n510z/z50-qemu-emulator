"""S86 = S85 + extended FEE2 MMIO whitelist: the real S70R FEE2 handler runs in Unicorn through the 94FD
dispatcher chain; new pipeline blocks read, excluded blocks refuse, old ranges unchanged; S85 kept."""
import binascii, struct, unittest
from unittest.mock import patch
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s86 as s86
import build_open_gate_s84 as s84
import build_open_gate_s73 as s73
import build_z50 as b
import test_open_gate_s84 as t84
import test_open_gate_s85 as t85

IMAGE = b.ROOT/'output/open-gate-s86/EG1630UT.BIN'
S85 = s86.SOURCE
STACK, RET = 0x30000000, 0x30008000
PAGES = (0x20160000, 0x20200000, 0x24070000, 0x2a200000, 0x2b200000, 0x2c0a0000, 0x04280000, 0x20069000, 0x20380000)


def fee2(path, address, gate=1):
    image = path.read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    u.mem_map(STACK, 0x10000); u.mem_map(s84.P, 0x1000); u.mem_map(s73.OVR & ~0xfff, 0x1000)
    for page in PAGES:
        u.mem_map(page, 0x1000)
        u.mem_write(page, struct.pack('<1024I', *[page + 4*i for i in range(1024)]))
    u.mem_write(RET, b'\xfe\xe7')
    ctx = STACK+0x200
    u.mem_write(ctx, struct.pack('<8I', 32, 0, 0, 0xfee2, address, 0, 0, 0))
    sent = []

    def code(uc, at, size, _):
        if at == s73.dbg.SETTING_GET:
            uc.reg_write(rc.UC_ARM_REG_R0, gate); uc.reg_write(rc.UC_ARM_REG_PC, uc.reg_read(rc.UC_ARM_REG_LR))
        elif at == s73.dbg.SEND_RESP:
            p = uc.reg_read(rc.UC_ARM_REG_R3)
            sent.append(struct.unpack('<5I', uc.mem_read(p, 20)))
            uc.reg_write(rc.UC_ARM_REG_R0, 0); uc.reg_write(rc.UC_ARM_REG_PC, uc.reg_read(rc.UC_ARM_REG_LR))
    u.hook_add(UC_HOOK_CODE, code)
    entry = struct.unpack_from('<I', image, s84.OP_FD_BEGIN-b.BASE)[0]
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x8000); u.reg_write(rc.UC_ARM_REG_LR, RET | 1)
    u.reg_write(rc.UC_ARM_REG_R1, ctx)
    u.emu_start(entry, RET, count=20000)
    return sent


class S86Whitelist(unittest.TestCase):
    def test_new_blocks_read(self):
        for page in (0x20160000, 0x20200000, 0x24070000, 0x2a200000, 0x2b200000):
            with self.subTest(page=hex(page)):
                sent = fee2(IMAGE, page+0x40)
                self.assertEqual(sent, [(s73.dbg.OK, page+0x40, page+0x44, page+0x48, page+0x4c)])
                self.assertEqual(fee2(S85, page+0x40)[0][0], s73.dbg.ERR_PARAM)   # S85 refused these

    def test_old_ranges_and_exclusions(self):
        for page in (0x20069000, 0x20380000):
            self.assertEqual(fee2(IMAGE, page)[0], fee2(S85, page)[0])
            self.assertEqual(fee2(IMAGE, page)[0][0], s73.dbg.OK)
        for page in (0x2c0a0000, 0x04280000):
            with self.subTest(page=hex(page)):
                self.assertEqual(fee2(IMAGE, page)[0][0], s73.dbg.ERR_PARAM)
        self.assertEqual(fee2(IMAGE, 0x20160000, gate=0)[0][0], s73.dbg.ERR_GATE)   # photo mode refused
        self.assertEqual(fee2(IMAGE, 0x2001fff8)[0][0], s73.dbg.ERR_PARAM)           # straddles block end

    def test_exact_rebuild_and_bounded_changes(self):
        image, report = s86.build()
        self.assertEqual(image, IMAGE.read_bytes()); self.assertEqual(binascii.crc_hqx(image, 0), 0)
        src = S85.read_bytes()
        changed = {b.BASE+i for i in range(len(src)-2) if src[i] != image[i]}
        self.assertTrue(changed and changed <= set(range(s86.REF, s86.REF+8)))


def on_s86(cls, module):
    class Wrapped(cls):
        def setUp(self):
            p = patch.object(module, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)
            if module is t85:
                q = patch.object(t84, 'IMAGE', IMAGE); q.start(); self.addCleanup(q.stop)
    Wrapped.__name__ = 'S86' + cls.__name__[3:]
    return Wrapped


S86Split = on_s86(t85.S85Split, t85)
S86Lookups = on_s86(t84.S84Lookups, t84)
S86Buffer = on_s86(t84.S84Buffer, t84)
S86Write = on_s86(t84.S84Write, t84)


if __name__ == '__main__': unittest.main()
