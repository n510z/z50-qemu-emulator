"""S84 universal live-parameter build, executed in Unicorn: every hook is stock while unarmed and reads the
RAM parameter block P when armed; FEE5 writes only P and the ISP row RAM copy; S82c behaviour is kept."""
import binascii, json, struct, unittest
from unittest.mock import patch
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s84 as s84
import build_open_gate_s73 as s73
import build_z50 as b
import test_open_gate_s59 as t59
import test_open_gate_s73 as t73
import test_open_gate_s76 as t76
import test_open_gate_s79 as t79
import test_open_gate_s81 as t81
import test_open_gate_s82 as t82

IMAGE = b.ROOT/'output/open-gate-s84/EG1630UR.BIN'
S82C = s84.SOURCE
STACK, RET, DESC, STATE = 0x30000000, 0x30008000, 0x30010000, 0x30020000
PRESERVED = [rc.UC_ARM_REG_R3] + [getattr(rc, f'UC_ARM_REG_R{n}') for n in range(4, 12)] + [rc.UC_ARM_REG_SP]


def machine(path, params=None):
    image = path.read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    for base, size in ((STACK, 0x10000), (DESC, 0x2000), (STATE, 0x4000), (s84.P, 0x1000),
                       (s73.OVR & ~0xfff, 0x1000), (0xc18fa000, 0x1000), (0x20069000, 0x1000)):
        u.mem_map(base, size)
    u.mem_write(s84.P, bytes([0x55])*0x1000)
    if params:
        u.mem_write(s84.P, params)
    u.mem_write(RET, b'\xfe\xe7')
    for n in range(13):
        u.reg_write(getattr(rc, f'UC_ARM_REG_R{n}'), 0x1110+n)
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x8000); u.reg_write(rc.UC_ARM_REG_LR, RET | 1)
    return u


def params(flags, magic=True, stride=5168, width=3440, height=2268):
    p = bytearray([0]*0x500)
    struct.pack_into('<II', p, 0, s84.P_MAGIC if magic else 0, flags)
    struct.pack_into('<3H', p, 8, stride, width, height)
    struct.pack_into('<2H', p, s84.OFF['size1'], 3440, 2160); struct.pack_into('<2H', p, s84.OFF['size2'], 3440, 2160)
    return bytes(p)


def call(path, fn, r0, r1=0, p=None):
    u = machine(path, p)
    u.reg_write(rc.UC_ARM_REG_R0, r0); u.reg_write(rc.UC_ARM_REG_R1, r1)
    u.emu_start(fn | 1, RET, count=500)
    return u.reg_read(rc.UC_ARM_REG_R0), [u.reg_read(r) for r in PRESERVED], u


def hits(u, name):
    return struct.unpack('<I', u.mem_read(s84.P+s84.OFF[name], 4))[0]


class S84Lookups(unittest.TestCase):
    CASES = [(t, v) for t in range(0, 12) for v in range(0, 6)]

    def test_unarmed_equals_s82c_and_registers_kept(self):
        for fn in (s84.T1_FN, s84.T2_FN):
            for t, v in self.CASES:
                for p in (None, params(0xf, magic=False), params(0)):
                    with self.subTest(fn=hex(fn), type=t, variant=v):
                        want = call(S82C, fn, t, v)[0]; got, regs, _ = call(IMAGE, fn, t, v, p)
                        self.assertEqual(got, want)
                        self.assertEqual(regs[1:], call(S82C, fn, t, v)[1][1:])   # r4-r11, sp
                        self.assertEqual(regs[0], 0x1113)                          # r3 preserved too

    def test_stock_4k_record_reachable_and_substituted(self):
        for fn, stock, flag, shadow, hit in ((s84.T1_FN, s84.T1_STOCK, s84.FLAG_T1, 't1', 'hit_t1'),
                                             (s84.T2_FN, s84.T2_STOCK, s84.FLAG_T2, 't2', 'hit_t2')):
            found = [(t, v) for t, v in self.CASES if call(S82C, fn, t, v)[0] == stock]
            self.assertTrue(found, hex(stock))
            for t, v in self.CASES:
                with self.subTest(fn=hex(fn), type=t, variant=v):
                    want = call(S82C, fn, t, v)[0]
                    got, _, u = call(IMAGE, fn, t, v, params(flag))
                    self.assertEqual(got, s84.P+s84.OFF[shadow] if want == stock else want)
                    self.assertEqual(hits(u, hit), 1 if want == stock else 0)
                    other = s84.FLAG_T2 if flag == s84.FLAG_T1 else s84.FLAG_T1
                    self.assertEqual(call(IMAGE, fn, t, v, params(other))[0], want)


class S84SizeTable(unittest.TestCase):
    def test_accessors(self):
        for fn, key in ((s84.SIZE1, 'size1'), (s84.SIZE2, 'size2')):
            for code in range(5):
                with self.subTest(fn=hex(fn), code=code):
                    want, wregs, _ = call(S82C, fn, code)
                    for p in (None, params(0xb), params(0xf, magic=False)):
                        got, regs, _ = call(IMAGE, fn, code, 0, p)
                        self.assertEqual(got, want)
                    got, regs, u = call(IMAGE, fn, code, 0, params(s84.FLAG_SIZE))
                    self.assertEqual(got, s84.P+s84.OFF[key] if code == 2 else want)
                    self.assertEqual(hits(u, 'hit_size'), 1 if code == 2 else 0)
                    self.assertEqual(regs[:-1], wregs[:-1])   # r3-r11 untouched (r2 pushed too)
        u = machine(IMAGE)
        self.assertEqual(struct.unpack('<2H', u.mem_read(call(S82C, s84.SIZE1, 2)[0], 4)), (3840, 2160))


class S84Buffer(unittest.TestCase):
    def desc(self, path, p=None):
        u = machine(path, p)
        st = bytearray(0x4000); st[0] = 1; st[0x491] = 2; st[0x492] = 2
        u.mem_write(STATE, bytes(st))
        u.reg_write(rc.UC_ARM_REG_R0, DESC); u.reg_write(rc.UC_ARM_REG_R1, STATE)
        u.emu_start(0x101244aa | 1, RET, count=2000)
        return struct.unpack('<5H', u.mem_read(DESC+2, 10)), u

    def test_stock_and_override(self):
        want, _ = self.desc(S82C)
        self.assertEqual(want[:3], (6000, 4000, 2268))
        for p in (None, params(7), params(0xf, magic=False)):
            self.assertEqual(self.desc(IMAGE, p)[0], want)
        got, u = self.desc(IMAGE, params(s84.FLAG_BUF))
        self.assertEqual(got, (5168, 3440, 2268, 3440, 2268))   # +8/+0xa copy W/H as stock does
        self.assertEqual(hits(u, 'hit_buf'), 1)


class S84Write(unittest.TestCase):
    def run_fd(self, prm, gate):
        u = machine(IMAGE)
        u.mem_write(s73.OVR, bytes(0x40)); u.mem_write(0xc18fa7b0, bytes(0xc0))
        ctx = STACK+0x200
        u.mem_write(ctx, struct.pack('<8I', 32, 0, 0, prm[0], *prm[1:5]))
        sent = []

        def code(uc, address, size, _):
            if address == s73.dbg.SETTING_GET:
                uc.reg_write(rc.UC_ARM_REG_R0, gate); uc.reg_write(rc.UC_ARM_REG_PC, uc.reg_read(rc.UC_ARM_REG_LR))
            elif address == s73.dbg.SEND_RESP:
                p = uc.reg_read(rc.UC_ARM_REG_R3)
                sent.append(struct.unpack('<5I', uc.mem_read(p, 20)))
                uc.reg_write(rc.UC_ARM_REG_R0, 0); uc.reg_write(rc.UC_ARM_REG_PC, uc.reg_read(rc.UC_ARM_REG_LR))
            elif address == s73.S70R_DISPATCH_FD:
                sent.append('s70r'); uc.reg_write(rc.UC_ARM_REG_PC, RET | 1)
        u.hook_add(UC_HOOK_CODE, code)
        entry = struct.unpack_from('<I', IMAGE.read_bytes(), s84.OP_FD_BEGIN-b.BASE)[0]
        u.reg_write(rc.UC_ARM_REG_R1, ctx)
        u.emu_start(entry, RET, count=8000)
        return sent, u

    def test_writes_p_and_isp_rows(self):
        for addr in (s84.P, s84.P+0xffc, s84.ISP_ROWS, s84.ISP_ROWS+0xbc):
            with self.subTest(addr=hex(addr)):
                sent, u = self.run_fd((0xfee5, addr, 0x12345678, 0, 0), 1)
                self.assertEqual(sent, [(s73.dbg.OK, addr, 0x12345678, 0, 0)])
                self.assertEqual(struct.unpack('<I', u.mem_read(addr, 4))[0], 0x12345678)

    def test_refusals(self):
        for prm, gate, status in (((0xfee5, s84.P, 1, 0, 0), 0, s73.dbg.ERR_GATE),
                                  ((0xfee5, s84.P+2, 1, 0, 0), 1, s73.dbg.ERR_PARAM),
                                  ((0xfee5, s84.P+0x1000, 1, 0, 0), 1, s73.dbg.ERR_PARAM),
                                  ((0xfee5, s84.P-4, 1, 0, 0), 1, s73.dbg.ERR_PARAM),
                                  ((0xfee5, s84.ISP_ROWS+0xc0, 1, 0, 0), 1, s73.dbg.ERR_PARAM),
                                  ((0xfee5, 0x10020000, 1, 0, 0), 1, s73.dbg.ERR_PARAM)):
            with self.subTest(prm=[hex(x) for x in prm], gate=gate):
                sent, u = self.run_fd(prm, gate)
                self.assertEqual(sent[0][0], status)
                self.assertEqual(bytes(u.mem_read(s84.P, 8)), bytes([0x55])*8)

    def test_fee3_and_others_still_dispatched(self):
        sent, u = self.run_fd((0xfee3, 8, 0x01ec0008, 0, 0), 1)
        self.assertEqual(sent, [(s73.dbg.OK, 8, 0x01ec0008, 0, 0)])
        self.assertEqual(self.run_fd((0xfee2, 0x20069000, 0, 0, 0), 1)[0], ['s70r'])


class S84Bytes(unittest.TestCase):
    def test_exact_rebuild_and_bounded_changes(self):
        image, report = s84.build()
        self.assertEqual(image, IMAGE.read_bytes()); self.assertEqual(binascii.crc_hqx(image, 0), 0)
        src = S82C.read_bytes()
        changed = {b.BASE+i for i in range(len(src)-2) if src[i] != image[i]}
        sites = {s84.T1_FN: 10, s84.T2_FN: 8, s84.SIZE1: 8, s84.SIZE2: 10, s84.BUF_AT: 10, 0x100ac084: 8, s84.OP_FD_BEGIN: 4}
        self.assertTrue(changed <= {a+i for a, n in sites.items() for i in range(n)})
        self.assertEqual(image[0x11e13a30-b.BASE:len(src)-2], src[0x11e13a30-b.BASE:len(src)-2])


# Inherited behaviour on S84: S82 journal, S81 single IMP decision, S79 prestart, S73 b hook, S76 snapshot.
class S84Journal(t82.S82Journal):
    test_exact_rebuild_and_bounded_changes = None
    def setUp(self):
        p = patch.dict(t82.IMAGES, {'s84': IMAGE}, clear=True); p.start(); self.addCleanup(p.stop)


class S84Decision(t81.S81Decision):
    def setUp(self):
        p = patch.object(t81, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)
        q = patch.object(t81.s81, 'SOURCE', S82C); q.start(); self.addCleanup(q.stop)


class S84Prestart(t79.S79PrestartTests):
    test_exact_rebuild_and_bounded_changes = None
    def setUp(self):
        p = patch.object(t79, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)


class S84Filter(t73.S73Hook):
    def setUp(self):
        p = patch.object(t73, 'S73', IMAGE); p.start(); self.addCleanup(p.stop)
        q = patch.object(t73, 'S72', b.ROOT/'output/usb-debug-s70r/EG1630UC.BIN'); q.start(); self.addCleanup(q.stop)


class S84Release(t76.S76Snapshot):
    def setUp(self):
        p = patch.object(t76, 'S76', IMAGE); p.start(); self.addCleanup(p.stop)


if __name__ == '__main__': unittest.main()
