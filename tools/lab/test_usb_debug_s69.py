# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute the S69-dbg service-channel additions natively and check them against S57.

Unicorn runs the selected EG bytes: the stock table getter/lookup (0x10328534/0x10328538)
over the relocated table, and the appended chk/probe/words/read handlers. Three firmware
calls are replaced by stubs that record their arguments: the setting query 0x10172412
(returns the gate value under test), the PTP data sender 0x104198fc and the response
sender 0x1041998a. So this checks what the handlers decide and pass on, not the USB
transfer itself, and not which value setting 0x2100 has on the camera.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'python-libs')]
import build_z50 as b  # noqa: E402
import build_usb_debug_s69 as s69  # noqa: E402
from video_profiles_lab import assemble  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,  # noqa: E402
                               UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
                               UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
                               UC_ARM_REG_SP, UC_ARM_REG_LR)

S69 = ROOT/'output/usb-debug-s69/EG1630UB.BIN'
S57 = s69.SOURCE
RAM, CTX, DATA, STACK_TOP = 0xc0000000, 0xc0100000, 0xc0001000, 0xc0180000
MMIO = 0x20060000
STOP = 0x30000000
ARGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
         UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)
DATA_WORDS = (0x11223344, 0x55667788, 0x99aabbcc, 0xddeeff00)
MMIO_WORDS = (0x0e9015e0, 0x00be0038, 0x000000be, 0x0fa015e0)


class Rig:
    def __init__(self, image, gate=1, send_ok=1):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        img = bytearray(image)
        for at, src in ((s69.SETTING_GET, f'movw r0,#{gate};bx lr'), (s69.SEND_RESP, 'bx lr'),
                        (s69.SEND_DATA, f'movs r0,#{send_ok};bx lr')):
            stub = assemble(src, at)
            img[at - b.BASE:at - b.BASE + len(stub)] = stub
        u.mem_map(b.BASE, (len(img) + 0xfff) & ~0xfff)
        u.mem_write(b.BASE, bytes(img))
        u.mem_map(RAM, 0x200000)
        u.mem_map(MMIO, 0x10000)
        u.mem_map(STOP, 0x1000)
        u.mem_write(DATA, struct.pack('<4I', *DATA_WORDS))
        u.mem_write(MMIO, struct.pack('<4I', *MMIO_WORDS))
        self.calls, self.mmio_reads = [], []
        for at, name in ((s69.SETTING_GET, 'setting'), (s69.SEND_RESP, 'resp'), (s69.SEND_DATA, 'data')):
            u.hook_add(UC_HOOK_CODE, self._record(name), begin=at, end=at)
        u.hook_add(UC_HOOK_MEM_READ, lambda uc, access, addr, size, value, user:
                   self.mmio_reads.append((addr, size)), begin=MMIO, end=MMIO + 0xffff)

    def _record(self, name):
        def hook(uc, address, size, user):
            regs = [uc.reg_read(r) for r in ARGS]
            sp = uc.reg_read(UC_ARM_REG_SP)
            entry = dict(name=name, regs=regs, sp=sp)
            if name == 'resp':
                entry['params'] = list(struct.unpack('<5I', uc.mem_read(regs[3], 20)))
                entry['mode'] = struct.unpack('<I', uc.mem_read(sp, 4))[0]
            self.calls.append(entry)
        return hook

    def call(self, func, *args, code=None, p2=0, p3=0):
        u = self.u
        u.mem_write(CTX, (32).to_bytes(4,'little') + bytes(0x1c))
        if code is not None:
            u.mem_write(CTX + 0xc, struct.pack('<4I', code, p2, p3, 0))
        for reg, value in zip(ARGS, args):
            u.reg_write(reg, value)
        sentinels = [0xa0a0a000 + i for i in range(len(SAVED))]
        for reg, value in zip(SAVED, sentinels):
            u.reg_write(reg, value)
        u.reg_write(UC_ARM_REG_SP, STACK_TOP)
        u.reg_write(UC_ARM_REG_LR, STOP | 1)
        u.emu_start(func | 1, STOP, count=20000)
        self.saved_ok = [u.reg_read(r) for r in SAVED] == sentinels
        self.sp_ok = u.reg_read(UC_ARM_REG_SP) == STACK_TOP
        return u.reg_read(UC_ARM_REG_R0)

    def responses(self):
        return [c for c in self.calls if c['name'] == 'resp']


class S69Static(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s57, cls.s69 = S57.read_bytes(), S69.read_bytes()
        cls.manifest_layout = s69.build(cls.s57)[1]['debug_layout']

    def test_rebuild_is_identical(self):
        image, report = s69.build(self.s57)
        self.assertEqual(image, self.s69)
        self.assertEqual(report['sha256'], b.sha(self.s69))

    def test_only_table_pointer_changes_in_s57_body(self):
        body = len(self.s57) - 2
        diff = [i + b.BASE for i in range(body) if self.s57[i] != self.s69[i]]
        self.assertTrue(diff)
        self.assertTrue(all(s69.TABLE_PTR <= a < s69.TABLE_PTR + 4 for a in diff), [hex(a) for a in diff])

    def test_relocated_table_reproduces_stock_records(self):
        table = int(self.manifest_layout['table'], 16)
        n = 161*s69.REC
        self.assertEqual(self.s69[table - b.BASE:table - b.BASE + n],
                         self.s57[s69.TABLE - b.BASE:s69.TABLE - b.BASE + n])
        terminator = table + (161 + 3)*s69.REC
        self.assertEqual(self.s69[terminator - b.BASE:terminator - b.BASE + s69.REC], bytes(s69.REC))


class S69Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = S69.read_bytes()
        cls.layout = {k: int(v, 16) for k, v in s69.build(S57.read_bytes())[1]['debug_layout'].items()}

    def rig(self, **kw):
        return Rig(self.image, **kw)

    def assertClean(self, r):
        self.assertTrue(r.saved_ok, 'callee-saved registers changed')
        self.assertTrue(r.sp_ok, 'stack pointer not restored')
        for c in r.calls:
            if c['name'] != 'setting':
                self.assertEqual(c['sp'] % 8, 0, f"{c['name']} called with misaligned stack")

    # ---- lookup through the stock code over the relocated table --------------------
    def test_stock_getter_returns_relocated_table(self):
        r = self.rig()
        self.assertEqual(r.call(0x10328534), self.layout['table'])

    def test_lookup_finds_stock_and_new_codes(self):
        r, table = self.rig(), self.layout['table']
        stock = {c: table + i*s69.REC for i, c in enumerate(
            struct.unpack_from('<H', self.image, table - b.BASE + i*s69.REC)[0] for i in range(161))}
        for code in (0xF001, 0xF02D, 0xF02E, 0xA001, 0xC001):
            self.assertEqual(r.call(0x10328538, table, code), stock[code], hex(code))
        for n, code in enumerate((s69.CODE_READ, s69.CODE_PROBE, s69.CODE_WORDS)):
            self.assertEqual(r.call(0x10328538, table, code), table + (161 + n)*s69.REC, hex(code))
        self.assertEqual(r.call(0x10328538, table, 0xFD01), 0)   # unknown stays unknown

    def test_new_records_point_at_handlers(self):
        t, L = self.layout['table'], self.layout
        rec = lambda n: struct.unpack_from('<7I', self.image, t - b.BASE + (161 + n)*s69.REC)
        end = s69.END_HANDLER | 1
        self.assertEqual(rec(0), (s69.CODE_READ, 1, 0, 0, L['read_begin'] | 1, L['read_data'] | 1, end))
        self.assertEqual(rec(1), (s69.CODE_PROBE, 0, 0, L['probe'] | 1, 0, 0, end))
        self.assertEqual(rec(2), (s69.CODE_WORDS, 0, 0, L['words'] | 1, 0, 0, end))

    # ---- chk ---------------------------------------------------------------------------
    def test_chk_ranges(self):
        r, chk = self.rig(), self.layout['chk']
        words, ram = self.layout['word_ranges'], self.layout['ram_ranges']
        cases = [(0xc0001000, 0x10, words, 1), (0x20060000, 0x10, words, 1), (0x2006fff0, 0x10, words, 1),
                 (0x2006fff4, 0x10, words, 0), (0x20070000, 4, words, 0), (0x24070000, 4, words, 0),
                 (0x00000000, 4, words, 0), (0xfffffff0, 0x20, words, 0), (0xd0ffffff, 2, words, 0),
                 (0x20060000, 0x10, ram, 0), (0x80000000, 0x8000, ram, 1), (0x10020000, 0x10, ram, 1)]
        for addr, n, table, want in cases:
            self.assertEqual(r.call(chk, addr, n, table), want, f'{addr:#x}+{n:#x}')

    # ---- 0xFEE1 probe ------------------------------------------------------------------
    def test_probe_reports_identity_and_gate_without_gating(self):
        for gate in (0, 1, 2):
            r = self.rig(gate=gate)
            r.call(self.layout['probe'], 0, CTX, code=s69.CODE_PROBE)
            (resp,) = r.responses()
            self.assertEqual(resp['regs'][:3], [CTX, s69.OK, 5])
            self.assertEqual(resp['params'], [s69.OK, s69.MAGIC, gate, 0, 0])
            self.assertEqual(resp['mode'], 0)
            self.assertClean(r)

    # ---- 0xFEE2 words ------------------------------------------------------------------
    def test_words_ram_and_mmio_when_gate_open(self):
        for addr, words in ((DATA, DATA_WORDS), (MMIO, MMIO_WORDS)):
            r = self.rig(gate=1)
            r.call(self.layout['words'], 0, CTX, code=s69.CODE_WORDS, p2=addr)
            (resp,) = r.responses()
            self.assertEqual(resp['params'], [s69.OK, *words], hex(addr))
            self.assertClean(r)
        self.assertEqual(r.mmio_reads, [(MMIO + 4*i, 4) for i in range(4)])   # word reads only

    def test_words_refused_when_gate_closed(self):
        for gate in (0, 2):
            r = self.rig(gate=gate)
            r.call(self.layout['words'], 0, CTX, code=s69.CODE_WORDS, p2=MMIO)
            (resp,) = r.responses()
            self.assertEqual(resp['params'][:3], [s69.ERR_GATE, gate, MMIO])
            self.assertEqual(r.mmio_reads, [])
            self.assertClean(r)

    def test_words_refuses_unaligned_and_outside(self):
        for addr in (DATA + 2, 0x24070000, 0x00000000, 0x20070000):
            r = self.rig(gate=1)
            r.call(self.layout['words'], 0, CTX, code=s69.CODE_WORDS, p2=addr)
            (resp,) = r.responses()
            self.assertEqual(resp['params'][:2], [s69.ERR_PARAM, addr], hex(addr))
            self.assertClean(r)

    # ---- 0xFEE0 bulk read --------------------------------------------------------------
    def test_read_begin_accepts_ram_without_answering(self):
        r = self.rig(gate=1)
        self.assertEqual(r.call(self.layout['read_begin'], 0, CTX, code=s69.CODE_READ, p2=DATA, p3=0x100), 1)
        self.assertEqual(r.responses(), [])
        self.assertClean(r)

    def test_read_begin_refusals(self):
        cases = [(1, MMIO, 0x10, s69.ERR_PARAM), (1, DATA, 0, s69.ERR_PARAM),
                 (1, DATA, s69.MAX_LEN + 1, s69.ERR_PARAM), (1, 0xfffffff0, 0x20, s69.ERR_PARAM),
                 (0, DATA, 0x10, s69.ERR_GATE), (2, DATA, 0x10, s69.ERR_GATE)]
        for gate, addr, n, err in cases:
            r = self.rig(gate=gate)
            self.assertEqual(r.call(self.layout['read_begin'], 0, CTX, code=s69.CODE_READ, p2=addr, p3=n), 0)
            (resp,) = r.responses()
            self.assertEqual(resp['params'][0], err, (gate, hex(addr), n))
            self.assertEqual(resp['mode'], 0)
            self.assertClean(r)

    def test_read_data_sends_and_answers(self):
        for ok, status, mode in ((1, s69.OK, 0), (0, s69.ERR_SEND, 1)):
            r = self.rig(gate=1, send_ok=ok)
            self.assertEqual(r.call(self.layout['read_data'], 0, CTX, code=s69.CODE_READ, p2=DATA, p3=0x100), ok)
            sends = [c for c in r.calls if c['name'] == 'data']
            self.assertEqual([c['regs'] for c in sends], [[CTX, DATA, 0x100, 5000]])
            (resp,) = r.responses()
            self.assertEqual((resp['params'][0], resp['mode']), (status, mode))
            self.assertClean(r)


if __name__ == '__main__':
    unittest.main()
