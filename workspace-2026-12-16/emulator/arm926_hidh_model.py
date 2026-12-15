# SPDX-License-Identifier: GPL-3.0-or-later
"""The ARM926 side of the Bluetooth gamepad in Unicorn: the stock C2.60 ARM926 blob with HIDH926 put in exactly the
way btpad.h does it (image at 0xc1235d00, stack handler table word, 566 log BL sites).

Real stock code that runs here: L2CAP_RegisterPsm 0xc1076a08 (-> 0xc1076be2, its log call goes through a patched
BL site into hidh_log). Fixture (the radio and the parts of the stack that need it): CMGR_RegisterHandler,
CMGR_CreateDataLink, CMGR_GetRemoteDevice, L2CAP_ConnectReq/ConnectRsp/DisconnectReq, OS_LockStack/UnlockStack,
the answer and event senders to the EG. Each fixture keeps the signature read from the stock callers
(docs/research/BT-GAMEPAD-RU.md). This is NOT evidence that the camera's stack connects to a pad.
"""
import struct
import sys
from pathlib import Path

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_INTR
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_hidh926 as hb  # noqa: E402

EG = ROOT/'firmware/extracted/z50-eg-stock.bin'
RUN, END = 0xc1000000, 0xc1246ec0
STACK, RETURN = 0xc1fe0000, 0xc1ffff00
REMOTE = 0xc1f00000                        # BtRemoteDevice of the fixture
FIXTURE = {0xc103b946: 'lock', 0xc103b952: 'unlock', 0xc1054090: 'cmgr_register', 0xc105444c: 'cmgr_link',
           0xc1053c3e: 'cmgr_device', 0xc1076a4a: 'connect', 0xc1076ac6: 'connect_rsp', 0xc1076af6: 'disconnect',
           0xc1096c06: 'answer', 0xc1096c1e: 'event'}


def blob():
    data = EG.read_bytes()
    return data[hb.BLOB_IMAGE - hb.EG_BASE:hb.BLOB_END - hb.EG_BASE]


def patched(stock=None):
    """Stock blob with HIDH926 written in, as btpad.h bp_install does it."""
    stock = bytearray(stock or blob())
    image, info = hb.build(EG)
    stock[hb.BASE - RUN:hb.BASE - RUN + len(image)] = image
    for at, old, new in info['sites']:
        assert struct.unpack_from('<HH', stock, at - RUN) == old
        struct.pack_into('<HH', stock, at - RUN, *new)
    table, old, new = info['table']
    assert struct.unpack_from('<I', stock, table - RUN)[0] == old
    struct.pack_into('<I', stock, table - RUN, new)
    return bytes(stock), info


class Arm926:
    def __init__(self, memory=None, link_result=2, connect_result=2):
        if memory is None:
            memory, self.info = patched()
        else:
            _, self.info = hb.build(EG)
        self.u = u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_926)
        u.mem_map(0xc0000000, 0x2000000)
        u.mem_write(RUN, memory)
        self.sym = self.info['symbols']
        self.calls, self.answers, self.events, self.links, self.cids = [], [], [], [], []
        self.link_result, self.connect_result, self.next_cid = link_result, connect_result, 0x40
        self.cmgr_callback = None
        for at, name in FIXTURE.items():
            u.hook_add(UC_HOOK_CODE, self.fixture, name, begin=at, end=at)
        u.hook_add(UC_HOOK_INTR, self.interrupt)

    def word(self, at, value=None):
        if value is None:
            return struct.unpack('<I', bytes(self.u.mem_read(at, 4)))[0]
        self.u.mem_write(at, struct.pack('<I', value))

    def interrupt(self, u, number, _):
        raise AssertionError(f'exception {number} at {u.reg_read(UC_ARM_REG_PC):#x}')

    def back(self, value):
        u = self.u
        u.reg_write(UC_ARM_REG_R0, value & 0xffffffff)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))     # LR keeps the Thumb bit

    def fixture(self, u, address, size, name):
        r = [u.reg_read(UC_ARM_REG_R0 + i) for i in range(4)]
        sp = u.reg_read(UC_ARM_REG_SP)
        self.calls.append((name, r))
        if name in ('lock', 'unlock'):
            return self.back(0)
        if name == 'cmgr_register':
            self.cmgr_callback = r[1]
            return self.back(0)
        if name == 'cmgr_link':
            self.links.append((r[0], bytes(u.mem_read(r[1], 6))))
            return self.back(self.link_result)
        if name == 'cmgr_device':
            return self.back(REMOTE)
        if name == 'connect':
            cid_at = self.word(sp)
            self.cids.append(dict(psm_struct=r[0], psm=r[1], remote=r[2], settings=r[3], cid_at=cid_at))
            if self.connect_result == 2:
                u.mem_write(cid_at, struct.pack('<H', self.next_cid))
                self.next_cid += 1
            return self.back(self.connect_result)
        if name in ('connect_rsp', 'disconnect'):
            return self.back(2 if name == 'connect_rsp' else 2)
        if name == 'answer':
            words = struct.unpack('<2I', bytes(u.mem_read(r[3], 8)))
            self.answers.append((r[0], r[1], r[2], struct.unpack('<I', bytes(u.mem_read(words[0], 4)))[0], words[1]))
            return self.back(0)
        if name == 'event':
            self.events.append((r[0], r[1], r[2]))
            return self.back(0)

    def call(self, function, *args, count=200000):
        u = self.u
        stack_args = list(args[4:])
        sp = STACK - 4*len(stack_args)
        for i, value in enumerate(stack_args):
            self.word(sp + 4*i, value)
        for i, value in enumerate(args[:4]):
            u.reg_write(UC_ARM_REG_R0 + i, value)
        u.reg_write(UC_ARM_REG_SP, sp)
        u.reg_write(UC_ARM_REG_LR, RETURN)
        u.emu_start(function, RETURN, count=count)
        assert u.reg_read(UC_ARM_REG_PC) == RETURN, hex(u.reg_read(UC_ARM_REG_PC))
        return u.reg_read(UC_ARM_REG_R0)

    # ---- what the EG and the radio do
    def command(self, op, address=b'\0'*6, seq=1, stock_status=0):
        base = hb.BASE
        self.u.mem_write(base + 0x20, struct.pack('<III', 0x434d4448, seq, op) + address + bytes(14))
        body = STACK + 0x100
        self.u.mem_write(body, struct.pack('<II', 0xffffffff if stock_status else 0, op))
        self.call(self.info['command'], 0, body)
        return self.answers[-1]

    def link(self, event=1, status=0):
        handler = self.calls[[n for n, _ in self.calls].index('cmgr_register')][1][0]
        self.call(self.cmgr_callback, handler, event, status)

    def channel(self, cid, event, status=0, data=b''):
        info = STACK + 0x200
        buffer = STACK + 0x300
        self.u.mem_write(buffer, data)
        self.u.mem_write(info, struct.pack('<BxHIIIHxxIII', event, status, REMOTE, 0, 0, len(data), 0, 0, buffer))
        callback = self.word(self.sym['psm'])
        self.call(callback, cid, info)

    def shared(self, offset, length):
        return bytes(self.u.mem_read(hb.BASE + offset, length))

    def status(self):
        names = ('state', 'status', 'result', 'stamp')
        values = struct.unpack('<4I', self.shared(0x40, 16))
        cids = struct.unpack('<HH', self.shared(0x50, 4))
        return dict(zip(names, values), cid_control=cids[0], cid_interrupt=cids[1],
                    reports=struct.unpack('<I', self.shared(0x54, 4))[0])

    def log(self):
        n = struct.unpack('<I', self.shared(0x280, 4))[0]
        out = []
        for i in range(max(0, n - 128), n):
            lr, tag, fmt, *args = struct.unpack('<8I', self.shared(0x2a0 + (i % 128)*32, 32))
            out.append((lr, self.string(tag), self.string(fmt), args))
        return out

    def string(self, at):
        return bytes(self.u.mem_read(at, 120)).split(b'\0')[0].decode('latin1')
