"""S135: every bypass wrapper against its two references, executed natively in Unicorn.

normal 4K  : S135 with ACT = 'N4K1' must act like S13 (stock 4K path + quality menu), image output/install-safe/EG1630SD.BIN
Open Gate  : S135 with any other ACT must act like S134.
RAM fixtures only (mode words, live-parameter block unarmed, display globals). No picture, no record is modelled.
"""
import random
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import build_z50 as b
import build_open_gate_s134 as s134
import build_open_gate_s135 as s
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from z50_native import Context, RAM, STACK, STOP
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.arm_const import *

S13 = b.ROOT/'output/install-safe/EG1630SD.BIN'
REGS = [UC_ARM_REG_R0 + i for i in range(13)] + [UC_ARM_REG_SP, UC_ARM_REG_LR]
P_BLOCK, OVR = 0xd038c000, 0xd0396000
GLOBALS, PANEL, OBJECT, REQUEST = 0xc1d698fc, 0xc1d6020c, RAM + 0x800, 0xc1d70000


def machine(image, mode, request=5):
    c = Context(image)
    for at, n in ((0xd0380000, 0x20000), (s.SENSOR_REQUEST & ~0xfff, 0x1000), (0x20060000, 0x10000), (0x2c0a0000, 0x1000)):
        c.map(at, n)
    # property tables and other firmware RAM the fixtures do not describe read as zero (same in every image)
    c.u.hook_add(UC_HOOK_MEM_UNMAPPED, lambda u, access, address, size, value, _: c.map(address, size) or True)
    c.word(s.REQ, mode)
    c.word(s.ACT, mode)
    c.write(s.SENSOR_REQUEST, bytes([request]))
    return c


def run(c, start, stops, regs, flags=0, limit=20000):
    """Run from start to the first of stops; return (stop, registers r0-r12/sp/lr, NZCV)."""
    u = c.u
    for r, v in zip(REGS[:13], regs):
        u.reg_write(r, v)
    u.reg_write(UC_ARM_REG_SP, STACK + 0xf0000)
    u.reg_write(UC_ARM_REG_LR, STOP | 1)
    u.reg_write(UC_ARM_REG_CPSR, (u.reg_read(UC_ARM_REG_CPSR) & 0x0fffffff) | flags << 28)
    hit = []

    def code(u, address, size, _):
        if address in stops:
            hit.append(address)
            u.emu_stop()
    h = u.hook_add(UC_HOOK_CODE, code)
    u.emu_start(start | 1, STOP, count=limit)
    u.hook_del(h)
    assert hit, f'no stop reached, pc {u.reg_read(UC_ARM_REG_PC):#x}'
    return hit[0], [u.reg_read(r) for r in REGS], u.reg_read(UC_ARM_REG_CPSR) >> 28


class Base(unittest.TestCase):
    builder = s
    NORMAL, GATE = s.MAGIC, 0x55555555

    @classmethod
    def setUpClass(cls):
        cls.s13 = S13.read_bytes()
        cls.s134 = cls.builder.SOURCE[0].read_bytes()
        cls.new, cls.manifest = cls.builder.build()
        cls.where = {k: int(v, 16) for k, v in cls.manifest['mode_switch']['stubs'].items()}
        cls.rng = random.Random(135)

    def pairs(self):
        """(reference image, mode word) for both modes."""
        return ((self.s13, self.NORMAL, 'normal'), (self.s134, self.GATE, 'gate'))


class Lookups(Base):
    def record(self, image, mode, function, kind, sub, size):
        c = machine(image, mode)
        at = c.call(function, (kind, sub))
        return at, bytes(c.u.mem_read(at, size)) if at else b''

    def test_t1_t2_records(self):
        for function, size in ((0x10100efa, 0x178), (0x10100f24, 0x94)):
            for kind in range(17):
                for sub in (0, 1, 2, 4):
                    for ref, mode, name in self.pairs():
                        with self.subTest(function=hex(function), kind=kind, sub=sub, mode=name):
                            want = self.record(ref, mode, function, kind, sub, size)
                            have = self.record(self.new, mode, function, kind, sub, size)
                            self.assertEqual(have[1], want[1])
                            if name == 'gate':
                                self.assertEqual(have[0], want[0])

    def test_normal_records_are_the_stock_ones(self):
        stock = s.STOCK.read_bytes()
        for function, key, kind in ((0x10100efa, 't1_4', 4), (0x10100efa, 't1_8', 8), (0x10100f24, 't2_4', 4), (0x10100f24, 't2_8', 8)):
            at, size = s.RECORDS[key]
            got = self.record(self.new, self.NORMAL, function, kind, 0, size)
            self.assertEqual(got[0], self.where['stock_' + key])
            self.assertEqual(got[1], stock[at - b.BASE:at - b.BASE + size])
            self.assertEqual(self.record(self.new, self.GATE, function, kind, 0, size)[0], at)

    def modes(self, image, mode):
        out = []
        for kind in range(12):
            for flag in (0, 1):
                c = machine(image, mode)
                c.write(RAM, bytes([kind]) + bytes(0x200))
                c.word(RAM + 0x8c, flag)
                column = c.call(s.COLUMN, (RAM,))
                out.append(None if column == 0xffff else
                           tuple(image[s.MODE_TABLE - b.BASE + 24*row + column] for row in range(3)))
        return out

    def test_sensor_modes(self):
        for ref, mode, name in self.pairs():
            with self.subTest(mode=name):
                self.assertEqual(self.modes(self.new, mode), self.modes(ref, mode))
        gate, normal = self.modes(self.new, self.GATE), self.modes(self.new, self.NORMAL)
        # request 5 = 4K movie: entries 10 and 11
        self.assertEqual(gate[10:12], [(21, 21, 21), (20, 20, 20)])
        self.assertEqual(normal[10:12], [(13, 13, 13), (12, 12, 12)])
        self.assertEqual(gate[:10] + gate[12:], normal[:10] + normal[12:])

    def test_mode_rows(self):
        widths = {}
        for resolution in range(3):
            for fps in range(7):
                for ref, mode, name in self.pairs():
                    with self.subTest(resolution=resolution, fps=fps, mode=name):
                        rows = []
                        for image in (ref, self.new):
                            c = machine(image, mode)
                            c.write(RAM, bytes([resolution, fps, 0, 0]) + bytes(60))
                            c.write(RAM + 0x100, bytes(64))
                            c.call(b.COPY, (RAM, RAM + 0x100))
                            rows.append(bytes(c.u.mem_read(RAM + 0x100, 28)))
                            if image is self.new:
                                widths.setdefault(mode, set()).add(struct.unpack('<H', rows[-1][:2])[0])
                        self.assertEqual(rows[0], rows[1])
        self.assertEqual(widths[self.NORMAL] & {3216, 3840}, {3840})
        self.assertEqual(widths[self.GATE] & {3216, 3840}, {3216})


class Sites(Base):
    def test_open_gate_hand_off_is_transparent(self):
        """In Open Gate every wrapper reaches the S134 stub with the registers, flags and stack of the hook site."""
        sites = [(0x1006990c, s.CH8[1]), (0x101159d8, s.RAW[1]), (0x10168360, s.RECT[1])] + [(i[2], i[1]) for i in s.ISLANDS]
        for site, old in sites:
            for _ in range(8):
                regs = [self.rng.getrandbits(32) for _ in range(13)]
                flags = self.rng.getrandbits(4)
                c = machine(self.new, self.GATE)
                stop, out, nzcv = run(c, site, {old & ~1}, regs, flags)
                self.assertEqual((out, nzcv), (regs + [STACK + 0xf0000, STOP | 1], flags), hex(site))

    def compare(self, start, stops, setup=None, memory=(), skip=(), rounds=6, only=None):
        for ref, mode, name in self.pairs():
            if only and name != only:
                continue
            for _ in range(rounds):
                regs = [self.rng.getrandbits(32) for _ in range(13)]
                flags = self.rng.getrandbits(4)
                seen = []
                for image in (ref, self.new):
                    c = machine(image, mode)
                    r = list(regs)
                    if setup:
                        setup(c, r)
                    stop, out, nzcv = run(c, start, stops, r, flags)
                    for i in skip:
                        out[i] = 0
                    seen.append((stop, out, nzcv, [bytes(c.u.mem_read(a, n)) for a, n in memory]))
                with self.subTest(site=hex(start), mode=name):
                    self.assertEqual(seen[0], seen[1])

    def test_width_islands(self):
        for _, _, site, reg in s.ISLANDS:
            self.compare(site, {site + 4})
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        for _, _, site, reg in s.ISLANDS:
            for mode, width in ((self.NORMAL, 3840), (self.GATE, 3216)):
                c = machine(self.new, mode)
                _, out, _ = run(c, site, {site + 4}, [0]*13)
                index = {'r0': 0, 'r2': 2, 'r3': 3, 'r6': 6, 'lr': 14}[reg]
                self.assertEqual(out[index], width, (hex(site), mode))

    def frame(self, c, r, start=308, rows=3174):
        frame = [0x81, 0, 0] + [0]*21
        frame[13:17] = [start & 0xff, start >> 8, rows & 0xff, rows >> 8]
        c.write(RAM + 0x400, struct.pack('<24H', *frame))
        ctx = bytearray(0x40)
        struct.pack_into('<I', ctx, 0x1c, 0x2c0a0800)
        struct.pack_into('<3I', ctx, 0x28, RAM + 0x400, 24, 0)
        c.write(RAM, ctx)
        r[0] = RAM

    def test_sensor_window(self):
        self.compare(0x1006990c, {0x10069914}, self.frame, memory=((RAM, 0x40), (RAM + 0x400, 48)), skip=(12,))
        for mode, want in ((self.GATE, (2, 3780)), (self.NORMAL, (308, 3174))):
            c = machine(self.new, mode)
            r = [0]*13
            self.frame(c, r)
            run(c, 0x1006990c, {0x10069914}, r)
            sent = struct.unpack('<24H', c.u.mem_read(c.read_word(RAM + 0x28), 48))
            self.assertEqual((sent[13] | sent[14] << 8, sent[15] | sent[16] << 8), want)

    def test_mode_is_latched_only_outside_4k(self):
        for request, latched in ((5, False), (0, True), (6, True)):
            for word in (self.NORMAL, self.GATE, 0):
                c = machine(self.new, 0x11111111, request)
                c.word(s.REQ, word)
                r = [0]*13
                self.frame(c, r, 100, 1132)
                run(c, 0x1006990c, {0x10069914}, r)
                self.assertEqual(c.read_word(s.ACT), word if latched else 0x11111111)
                self.assertEqual(c.read_word(s.REQ), word)

    def raw(self, c, r):
        c.write(RAM + 2, struct.pack('<4H', 56, 186, 5600, 3174))
        c.write(RAM + 0x100, bytes(0x40))
        r[1], r[2] = RAM + 2, RAM + 0x100

    def test_raw_rows(self):
        for ref, mode, name in self.pairs():
            got = []
            for image in (ref, self.new):
                c = machine(image, mode)
                r = [0x100 + i for i in range(13)]
                self.raw(c, r)
                _, out, _ = run(c, 0x101159d8, {0x101159e0}, r)
                got.append((out[:1] + out[2:12] + out[13:], bytes(c.u.mem_read(out[1], 8))))
            with self.subTest(mode=name):
                self.assertEqual(got[0], got[1])
            self.assertEqual(struct.unpack('<4H', got[1][1])[3], 3174 if name == 'normal' else 3780)

    def rect(self, c, r):
        c.write(RAM, struct.pack('<4h', 0, 38, 720, 442))
        r[4] = RAM

    def test_lcd_rect(self):
        stops = {0x10168368, 0x10168372}
        self.compare(0x10168360, stops, self.rect, memory=((RAM, 8),), skip=(12, 14), only='normal')

        def odd(c, r):
            c.write(RAM, struct.pack('<4h', 1, 37, 721, 443))
            r[4] = RAM
        self.compare(0x10168360, stops, odd, memory=((RAM, 8),), skip=(12, 14), only='normal')
        for mode, want in ((self.NORMAL, (0, 38, 720, 442)),):       # Open Gate: S134 stub, covered by the hand-off test
            c = machine(self.new, mode)
            r = [0]*13
            self.rect(c, r)
            run(c, 0x10168360, stops, r)
            self.assertEqual(struct.unpack('<4h', c.u.mem_read(RAM, 8)), want)


class Hold(Base):
    def context(self, t1, t2, scale):
        c = machine(self.new, self.GATE)
        for at, n in ((0x20140000, 0xc000), (GLOBALS, 0x400), (PANEL, 0x100), (REQUEST, 0x1000), (s134.DISPLAY, 0x40)):
            c.map(at, n)
        c.write(s134.DISPLAY, bytes([0]))
        c.word(s134.DISPLAY + 0x1c, OBJECT)
        c.word(s134.DISPLAY + 0x28, GLOBALS)
        c.write(OBJECT, struct.pack('<2I', 0x143, 0x4000))
        c.word(GLOBALS + 0x23c, 0x300)
        c.write(GLOBALS + 0x240, struct.pack('<4I', 0, s134.FULL, 0, s134.FULL))
        c.word(PANEL + 0xd0, 720)
        c.word(PANEL + 0xd4, 480)
        self.state(c, t1, t2, scale)
        return c

    def state(self, c, t1, t2, scale):
        c.word(s134.T1_REG, t1)
        c.word(s134.T2_REG, t2)
        for i, v in enumerate(scale):
            c.word(0x20144400 + 4*i, v)
        c.word(GLOBALS + 0x244, s134.CROP if scale[0] else s134.FULL)      # what the stock code applied last

    def send(self, c, address):
        r = bytearray(0xe0)
        r[0] = 4
        struct.pack_into('<2I', r, 4, 1, 0x300)
        struct.pack_into('<I', r, 0xa4, address)
        c.write(REQUEST, r)
        c.call(self.where['complete'], (REQUEST,))
        out = bytes(c.u.mem_read(REQUEST, 0xe0))
        source = struct.unpack_from('<3I', out, 0xc)
        scale = struct.unpack_from('<I', out, 0x24)[0], out[0x28:0x2e]
        if source == (1, 0, s134.CROP) and scale == (1, bytes((1, 6, 5, 0, 1, 1))):
            c.call(s134.SCALE_COPY, (1, REQUEST + 0x28, RAM + 0x900))
            self.assertEqual(c.call(s134.VALIDATE, (REQUEST, RAM + 0x900)), 1)      # stock validation accepts it
            return 'crop'
        if source == (1, 0, s134.FULL) and scale[0] == 1 and out[0x28] == 0:
            return 'full'
        self.assertEqual(out, bytes(r))
        return 'untouched'

    ON, OFF = (1, 0x506, 0x101), (0, 0x101, 0x101)
    REC = (s134.T1_RECORD, s134.T2_RECORD)
    PRE = (s.T1_PREVIEW, 0x05780000)

    def test_frozen_record_frame_keeps_the_crop(self):
        c = self.context(*self.REC, self.OFF)
        self.assertEqual(self.send(c, 0x8a000000), 'crop')
        self.state(c, *self.REC, self.ON)
        self.assertEqual(self.send(c, 0x8a100000), 'crop')
        self.state(c, *self.PRE, self.ON)                       # stop: T1 already preview, LCD still on the last record frame
        for _ in range(30):
            self.assertEqual(self.send(c, 0x8a100000), 'crop')
        self.assertEqual(self.send(c, 0x8a200000), 'full')      # first preview frame
        self.state(c, *self.PRE, self.OFF)
        self.assertEqual(self.send(c, 0x8a100000), 'untouched')

    def test_transient_t1_keeps_the_crop_until_preview(self):
        c = self.context(*self.REC, self.ON)
        self.assertEqual(self.send(c, 0x8a000000), 'crop')
        self.state(c, 0, 0, self.ON)
        self.assertEqual(self.send(c, 0x8a200000), 'crop')
        self.state(c, *self.PRE, self.ON)
        self.assertEqual(self.send(c, 0x8a300000), 'full')

    def test_hold_is_bounded(self):
        c = self.context(*self.REC, self.ON)
        self.assertEqual(self.send(c, 0x8a000000), 'crop')
        self.state(c, 0x12345678, 0, self.ON)
        seen = [self.send(c, 0x8a000000) for _ in range(s.HOLD_LIMIT + 2)]
        self.assertEqual(seen[:s.HOLD_LIMIT], ['crop']*s.HOLD_LIMIT)
        self.assertEqual(seen[s.HOLD_LIMIT], 'full')

    def test_idle_requests_are_untouched(self):
        for t in (self.PRE, (0, 0), (0x0fa015e0, 0x0fa00000)):
            c = self.context(*t, self.OFF)
            c.word(s.LAST, 0x8a000000)
            self.assertEqual(self.send(c, 0x8a000000), 'untouched')
        c = self.context(0x0fa015e0, 0x0fa00000, self.OFF)      # stock 4K record registers: never cropped
        self.assertEqual(self.send(c, 0x8a000000), 'untouched')


class Menu(Base):
    CALLS = {s.SET_TEXT: 'text', s.UI_GET: 'get', s.MODE_QUERY: 'query', s.SELECT_CURSOR: 'cursor', s.SELECT_CURRENT: 'current'}

    def ui(self, start, args, quality=1, word=0, buffers=True, filled=None):
        c = machine(self.new, 0)
        c.word(s.REQ, word)
        c.map(s.TEXT_SLOT_TABLE, 0x1000)
        for i, (label, slot, *_) in enumerate(s.MENU):
            if buffers:
                c.word(s.TEXT_SLOT_TABLE + slot*12 + 4, RAM + 0x2000 + 0x40*i)
                c.write(RAM + 0x2000 + 0x40*i, (filled[i] if filled else b'') + bytes(8))
        log = []
        u = c.u

        def code(u, address, size, _):
            name = self.CALLS.get(address)
            if not name:
                return
            r = [u.reg_read(UC_ARM_REG_R0 + i) for i in range(3)]
            if name == 'text':
                log.append((name, bytes(u.mem_read(r[0], 40)).split(b'\0')[0].decode(), r[1], r[2]))
            else:
                log.append((name, *r[:2]) if name in ('cursor', 'current') else (name, r[0]))
            u.reg_write(UC_ARM_REG_R0, quality if name == 'get' else 0)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        h = u.hook_add(UC_HOOK_CODE, code)
        c.call(start, args)
        u.hook_del(h)
        return log

    def test_page_tables(self):
        w = lambda at, n: struct.unpack_from(f'<{n}I', self.new, at - b.BASE)  # noqa: E731
        meta = w(s.METADATA, 6)
        self.assertEqual(meta[:3] + meta[5:], (0x1008, 0x11289770, 0x11180668, 0x20006))
        self.assertEqual((meta[3], meta[4]), (self.where['rows'], self.where['events']))
        self.assertEqual(w(s.VTABLE, 1)[0], self.where['init'] | 1)
        stock = self.new[s.STOCK_TABLE - b.BASE:s.STOCK_TABLE - b.BASE + s.TABLE_LEN]
        for i, (label, slot, row, value, normal) in enumerate(s.MENU):
            self.assertEqual(w(meta[3] + 28*i, 7), (slot, 0xffff, 0xffff, 1, 0x1200, 0xffff, row))
            table = w(meta[4], 6)[i]
            data = self.new[table - b.BASE:table - b.BASE + s.TABLE_LEN]
            diff = {k//16 for k in range(s.TABLE_LEN) if data[k] != stock[k]}
            self.assertEqual(diff, set(s.HANDLERS))
            setter = {struct.unpack_from('<I', data, k*16 + 4)[0] for k in s.HANDLERS}
            self.assertEqual(len(setter), 1)
            # the setter: REQ, then the stock UI_SET(0xb04, value)
            c = machine(self.new, 0)
            c.word(s.REQ, 0x77777777)
            _, out, _ = run(c, setter.pop() & ~1, {s.UI_SET}, [0]*13)
            self.assertEqual((out[0], out[1], out[14]), (s.QUALITY, value, STOP | 1))
            self.assertEqual(c.read_word(s.REQ), s.MAGIC if normal else 0)
            self.assertEqual(c.read_word(s.ACT), 0)
        self.assertEqual(len({m[1] for m in s.MENU}), 6)
        self.assertEqual(len({m[2] for m in s.MENU}), 6)

    def test_init_selects_the_row(self):
        for i, (label, slot, row, value, normal) in enumerate(s.MENU):
            log = self.ui(self.where['init'], (0x1234,), quality=value, word=s.MAGIC if normal else 0x55aa55aa)
            self.assertEqual([x for x in log if x[0] == 'text'], [('text', m[0], m[1], 0) for m in s.MENU])
            self.assertEqual(log[-2:], [('cursor', 0x1234, row), ('current', 0x1234, row)])
            self.assertIn(('get', s.QUALITY), log)

    def test_early_labels(self):
        log = self.ui(s.OLD_ENSURE, ())
        self.assertEqual(log, [('text', m[0], m[1], 0) for m in s.MENU])
        self.assertEqual(self.ui(s.OLD_ENSURE, (), filled=[m[0].encode() for m in s.MENU]), [])
        old = [b'High 4K180 FHD84/48', b'Normal 4K144 FHD28/14', b'Low 4K72 FHD20/10', b'', b'', b'']
        self.assertEqual(len(self.ui(s.OLD_ENSURE, (), filled=old)), 6)
        foreign = old[:3] + [b'Some stock text']*3                              # new slots in use by another page: left alone
        self.assertEqual([x[2] for x in self.ui(s.OLD_ENSURE, (), filled=foreign)], [0x3a, 0x3b, 0x3c])
        self.assertEqual(len([x for x in self.ui(self.where['init'], (1,), filled=foreign) if x[0] == 'text']), 6)
        self.assertEqual(self.ui(s.OLD_ENSURE, (), buffers=False), [])          # no buffer: slot skipped, no call
        self.assertEqual([x for x in self.ui(self.where['init'], (1,), buffers=False) if x[0] == 'text'], [])


class Image(Base):
    def test_only_declared_bytes_changed(self):
        allowed = set()
        for e in self.manifest['edits']:
            at = int(e['address'], 16) - b.BASE
            allowed.update(range(at, at + e['bytes']))
        body = len(self.s134) - 2
        changed = {i for i in range(body) if self.s134[i] != self.new[i]}
        self.assertTrue(changed <= allowed)
        self.assertEqual(len(self.manifest['edits']), 6 + 7 + 1 + 3 + 2 + 3)
        self.assertEqual(self.new[:body][s.MODE_TABLE - b.BASE:s.MODE_TABLE - b.BASE + 72], bytes(range(24))*3)

    def test_no_branch_into_the_replaced_column_prologue(self):
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        at = 0x1011b8f0
        code = self.s134[at - b.BASE:0x1011b9c8 - b.BASE]
        for i in md.disasm(code[0x12:], at + 0x12):               # after the tbb table
            if i.mnemonic.startswith(('b', 'cb')) and '#' in i.op_str:
                target = int(i.op_str.split('#')[-1], 16)
                self.assertFalse(s.COLUMN < target < s.COLUMN_RESUME, hex(i.address))

    def test_preview_record(self):
        image, manifest = s.build(True)
        at, size = s.RECORDS['t2_4']
        r = image[at - b.BASE:at - b.BASE + size]
        old = self.new[at - b.BASE:at - b.BASE + size]
        self.assertEqual(r[4:8], bytes((1, 2, 0, 4)))
        self.assertEqual(struct.unpack_from('<4H', r, 0x78), (2, 19, 1195, 4))
        for taps_at, coef_at, taps in ((0x1c, 0x2c, [10, 9]), (0x44, 0x54, [9, 10])):
            self.assertEqual(list(r[taps_at:taps_at + 8]), taps + [0]*6)
            self.assertEqual(r[taps_at + 8:taps_at + 16], r[taps_at:taps_at + 8])
            k = 0
            for n in taps:
                self.assertEqual(sum(r[coef_at + k:coef_at + k + n]), 128)
                k += n
            self.assertEqual(sum(taps), 19)
            self.assertFalse(any(r[coef_at + k:coef_at + 24]))
        self.assertEqual(r[0x6c:0x78], old[0x6c:0x78])
        self.assertEqual(r[:4] + r[8:0x1c], old[:4] + old[8:0x1c])
        self.assertLessEqual(794*19/4, 3780)
        diff = {i for i in range(len(image) - 2) if image[i] != self.new[i]}
        self.assertTrue(diff <= set(range(at - b.BASE, at - b.BASE + size)))


if __name__ == '__main__':
    unittest.main()
