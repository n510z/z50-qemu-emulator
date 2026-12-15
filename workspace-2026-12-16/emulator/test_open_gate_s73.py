# SPDX-License-Identifier: GPL-3.0-or-later
"""S73 live filter override: run the selected EG bytes in Unicorn.

Native vertical resizer writer 0x10115704 with the stock T2 type-8 record pointer: unarmed
S73 must store exactly the S72 register sequence; armed it must store the patched b and count
one hit. FEE3 handler/dispatcher run with the gate getter and response sender replaced by
recorded stubs (these two are fixtures, not camera behaviour).
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'python-libs')]
import build_z50 as b  # noqa: E402
import build_open_gate_s73 as s73  # noqa: E402
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,  # noqa: E402
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

S72 = ROOT/'output/open-gate-s72/EG1630UE.BIN'
S73 = ROOT/'output/open-gate-s73/EG1630UF.BIN'
STACK, RET = 0x30000000, 0x30008000
REC = s73.RECORD_4K


def machine(image):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    u.mem_map(0x20069000, 0x1000)
    u.mem_map(s73.OVR & ~0xfff, 0x1000)
    u.mem_map(STACK, 0x10000)
    u.mem_write(RET, b'\xfe\xe7')
    u.reg_write(UC_ARM_REG_SP, STACK+0x4000); u.reg_write(UC_ARM_REG_LR, RET | 1)
    return u


def resizer_writes(image, ovr=None):
    u = machine(image)
    if ovr:
        u.mem_write(s73.OVR, ovr)
    writes = []
    u.hook_add(UC_HOOK_MEM_WRITE, lambda uc, acc, addr, size, val, ud: writes.append((addr, val)),
               begin=0x20069000, end=0x20069fff)
    u.reg_write(UC_ARM_REG_R1, STACK+0x100); u.reg_write(UC_ARM_REG_R2, REC)
    u.emu_start(0x10115704 | 1, RET, count=20000)
    return writes, u


def override(patches, a_num=None, b_den=None, magic=s73.OVR_MAGIC):
    image = S72.read_bytes()
    a_num = struct.unpack_from('<I', image, REC+0x64-b.BASE)[0] if a_num is None else a_num
    b_den = struct.unpack_from('<I', image, REC+0x68-b.BASE)[0] if b_den is None else b_den
    data = struct.pack('<4I', magic, a_num, b_den, len(patches))
    data += b''.join(struct.pack('<2H', o, v) for o, v in patches)
    return data + bytes(s73.OVR_LEN - len(data))


class S73Hook(unittest.TestCase):
    def test_unarmed_equals_s72(self):
        w72, _ = resizer_writes(S72.read_bytes())
        w73, u = resizer_writes(S73.read_bytes())
        self.assertTrue(w72)
        self.assertEqual(w73, w72)

    def test_wrong_identity_or_magic_is_stock(self):
        w72, _ = resizer_writes(S72.read_bytes())
        for ovr in (override([(0x68, 738)], magic=0), override([(0x68, 738)], b_den=0x12345678)):
            w73, u = resizer_writes(S73.read_bytes(), ovr)
            self.assertEqual(w73, w72)
            self.assertEqual(struct.unpack('<I', u.mem_read(s73.OVR+0x3c, 4))[0], 0)

    def test_armed_patches_b_only(self):
        w72, _ = resizer_writes(S72.read_bytes())
        w73, u = resizer_writes(S73.read_bytes(), override([(0x68, 738)]))
        eec = 0x20069e70 + 0x7c
        d72, d73 = dict(w72), dict(w73)
        self.assertEqual(d72[eec] >> 16, 492)
        self.assertEqual(d73[eec], (738 << 16) | (d72[eec] & 0xffff))
        self.assertEqual({k: v for k, v in d73.items() if k != eec}, {k: v for k, v in d72.items() if k != eec})
        self.assertEqual(struct.unpack('<I', u.mem_read(s73.OVR+0x3c, 4))[0], 1)
        image = S73.read_bytes()
        self.assertEqual(struct.unpack_from('<H', image, REC+0x68-b.BASE)[0], 492)   # EG untouched

    def test_too_many_patches_is_stock(self):
        w72, _ = resizer_writes(S72.read_bytes())
        ovr = bytearray(override([(0x68, 738)])); struct.pack_into('<I', ovr, 0xc, s73.MAX_PATCHES+1)
        w73, u = resizer_writes(S73.read_bytes(), bytes(ovr))
        self.assertEqual(w73, w72)


class S73Write(unittest.TestCase):
    def run_fd(self, params, gate):
        image = S73.read_bytes()
        u = machine(image)
        ctx = STACK+0x200
        u.mem_write(ctx, struct.pack('<8I', 32, 0, 0, params[0], *params[1:5]))
        sent = []

        def code(uc, address, size, _):
            if address == dbg_getter:
                uc.reg_write(UC_ARM_REG_R0, gate); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
            elif address == dbg_send:
                p = uc.reg_read(UC_ARM_REG_R3)
                sent.append(struct.unpack('<5I', uc.mem_read(p, 20)))
                uc.reg_write(UC_ARM_REG_R0, 0); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
            elif address == s73.S70R_DISPATCH_FD:
                sent.append('s70r'); uc.reg_write(UC_ARM_REG_PC, RET | 1)
        dbg_getter, dbg_send = s73.dbg.SETTING_GET, s73.dbg.SEND_RESP
        u.hook_add(UC_HOOK_CODE, code)
        layout = __import__('json').loads(S73.with_suffix('.json').read_text(encoding='utf-8'))['debug_layout']
        u.reg_write(UC_ARM_REG_R1, ctx)
        u.emu_start(int(layout['s73_dispatch_fd'], 16) | 1, RET, count=5000)
        return sent, bytes(u.mem_read(s73.OVR, s73.OVR_LEN))

    def test_write_in_movie(self):
        sent, ovr = self.run_fd((0xfee3, 8, 0x01ec0008, 0, 0), gate=1)
        self.assertEqual(sent, [(s73.dbg.OK, 8, 0x01ec0008, 0, 0)])
        self.assertEqual(struct.unpack_from('<I', ovr, 8)[0], 0x01ec0008)

    def test_refused_photo_and_bounds(self):
        for params, gate, status in (((0xfee3, 8, 5, 0, 0), 0, s73.dbg.ERR_GATE),
                                     ((0xfee3, 0x40, 5, 0, 0), 1, s73.dbg.ERR_PARAM),
                                     ((0xfee3, 6, 5, 0, 0), 1, s73.dbg.ERR_PARAM)):
            sent, ovr = self.run_fd(params, gate)
            self.assertEqual(sent[0][0], status)
            self.assertEqual(ovr, bytes(s73.OVR_LEN))

    def test_other_codes_fall_back(self):
        sent, ovr = self.run_fd((0xfee2, 0x20069000, 0, 0, 0), gate=1)
        self.assertEqual(sent, ['s70r'])


if __name__ == '__main__':
    unittest.main()
