# SPDX-License-Identifier: GPL-3.0-or-later
"""S26-diag: background T-Kernel logger task, run with an observed kernel/file API.

Kernel wrappers (tk_cre_tsk, tk_sta_tsk, tk_dly_tsk, tk_ext_tsk) and the four
file functions are recording fixtures declared here; everything else is native
S26 code. Checks the hook only spawns a task (no file I/O in the capture
configuration path) and the task body's delays, file layout and exit.
Proves nothing about the camera's kernel or card service.
"""
import json
import struct
import unittest

from recording_lab import ROOT, RAM, Context, load_image
from readout_geometry_lab import selector_state
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3)

S19 = ROOT/'output/open-gate-s19/EG1630SL.BIN'
S26 = ROOT/'output/diag-s26/EG1630SV.BIN'
REPORT = ROOT/'output/diag-s26/EG1630SV.json'
CRE, STA, EXT, DLY = 0x10035fdc, 0x10035e70, 0x100360e4, 0x10036094
PATH_SET, OPEN, WRITE, CLOSE = 0x102e3642, 0x102e3646, 0x102924fa, 0x102e36d2
POOL, SLOTS = 0xc1f1dbe4, 0x70000000
STATE, OBJ, HOLDER = RAM + 0x10000, RAM + 0x8000, RAM + 0x7000


class Fixture:
    def __init__(self, c):
        self.c, self.calls = c, []
        for a in (CRE, STA, EXT, DLY, PATH_SET, OPEN, WRITE, CLOSE):
            c.u.hook_add(UC_HOOK_CODE, self._hook, begin=a, end=a)

    def _hook(self, u, address, size, data):
        r = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        result = 0
        if address == CRE:
            self.calls.append(('cre', bytes(u.mem_read(r[0], 0x38))))
            result = 0x55
        elif address == STA:
            self.calls.append(('sta', r[0], r[1]))
        elif address == DLY:
            self.calls.append(('dly', r[0]))
        elif address == EXT:
            self.calls.append(('ext',))
            u.emu_stop()
            return
        elif address == PATH_SET:
            self.calls.append(('path', bytes(u.mem_read(r[1], 16)).split(b'\0')[0].decode()))
        elif address == OPEN:
            self.calls.append(('open', r[1]))
            result = 0x04390080
            u.mem_write(r[0] + 8, struct.pack('<I', 0x77))
        elif address == WRITE:
            self.calls.append(('write', bytes(u.mem_read(r[1], r[2]))))
            u.mem_write(r[3], struct.pack('<I', r[2]))
        else:
            self.calls.append(('close',))
            result = 0x04390080
        u.reg_write(UC_ARM_REG_R0, result)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))


def state_bytes(fields, area, kind):
    s = bytearray(selector_state(**fields))
    s[0x490], s[0x1402] = area, kind
    return bytes(s)


def descriptor(image, fields, area, kind, bid, base):
    c = Context(image)
    f = Fixture(c)
    c.write(STATE, state_bytes(fields, area, kind))
    c.write(OBJ, bytes(0x80))
    c.write(HOLDER, struct.pack('<I', base))
    c.word(OBJ + 4, HOLDER)
    c.call(0x10126074, (OBJ, STATE, bid))
    return bytes(c.u.mem_read(OBJ, 0x80)), f.calls


class DiagS26(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s19, cls.s26 = load_image(S19), load_image(S26)
        cls.layout = json.loads(REPORT.read_text(encoding='utf-8'))['layout']

    def test_hook_only_spawns_task(self):
        cases = [('fhd_record', dict(mode=1, size=1), 2, 3), ('fhd_preview', dict(mode=1, size=1, f4=1), 2, 5),
                 ('4k_record', dict(mode=1, size=2), 2, 8), ('photo', dict(mode=0), 2, 3)]
        for name, fields, area, kind in cases:
            for bid in (0x1b, 0x20, 0x2c):
                got, calls = descriptor(self.s26, fields, area, kind, bid, 0xefc2c000)
                want, _ = descriptor(self.s19, fields, area, kind, bid, 0xefc2c000)
                self.assertEqual(got, want, (name, hex(bid)))
                if name != 'fhd_record' or bid != 0x1b:
                    self.assertEqual(calls, [], (name, hex(bid)))
                    continue
                self.assertEqual([x[0] for x in calls], ['cre', 'sta'])
                ctsk = calls[0][1]
                exinf, attr, entry, pri, stk = struct.unpack_from('<5I', ctsk)
                self.assertEqual((exinf, attr, pri, stk), (0, 0x41, 0x26, 0x2000))
                self.assertTrue(entry & 1)
                self.assertEqual(ctsk[0x30:0x38], b'WLDIAG\0\0')
                self.assertEqual(calls[1][1:], (0x55, (0xefc2c000 >> 20) & 0xf))
                self.entry = entry

    def test_task_body(self):
        _, calls = descriptor(self.s26, dict(mode=1, size=1), 2, 3, 0x1b, 0xf0d31800)
        entry = struct.unpack_from('<I', calls[0][1], 8)[0]
        c = Context(self.s26)
        for page in range(POOL & ~0xfff, POOL + 0x32 * 0x68 + 0x1000, 0x1000):
            try:
                c.u.mem_map(page, 0x1000)
            except Exception:
                pass
        pool = bytearray(0x32 * 0x68)
        struct.pack_into('<4I', pool, 0x1b * 0x68, 0x20, SLOTS, 0x400000, 0x200000)
        struct.pack_into('<I', pool, 0x1b * 0x68 + 9 * 4, RAM + 0x2000)
        c.write(POOL, bytes(pool))
        c.write(RAM + 0x2000, bytes(range(0x80)))
        c.u.mem_map(SLOTS, 0x400000)
        c.u.mem_write(SLOTS, bytes((i * 3) & 0xff for i in range(0x400000)))
        f = Fixture(c)
        with self.assertRaisesRegex(AssertionError, 'No return: 0x100360e4'):
            c.call(entry & ~1, (0xd, 0))
        kinds = [x[0] for x in f.calls]
        self.assertEqual(f.calls[0], ('dly', 3000))
        self.assertIn(('dly', 1000), f.calls)
        self.assertEqual(f.calls[-1], ('ext',))
        self.assertIn(('path', 'A:\\WTD.BIN'), f.calls)
        writes = [x[1] for x in f.calls if x[0] == 'write']
        self.assertEqual(len(writes), 1 + 1 + 10 + 8)
        hdr = struct.unpack('<4s7I', writes[0])
        self.assertEqual(hdr[:4], (b'WLT1', 0xd, SLOTS, 0x200000))
        self.assertEqual(writes[1], bytes(pool))
        self.assertEqual(writes[2], bytes(range(0x80)))       # 0x1b pool[9] descriptor
        self.assertEqual(len(writes[3]), 0x80)                 # null pointer -> table bytes
        img = bytes((i * 3) & 0xff for i in range(0x400000))
        win = lambda off: img[off:off + 0x10000]
        want = [win(0), win(0x200000), win(0xa0000), win(0x2a0000)]
        self.assertEqual(writes[12:16], want)
        self.assertEqual(writes[16:20], want)
        self.assertEqual(kinds.count('close'), 1)


if __name__ == '__main__':
    unittest.main()
