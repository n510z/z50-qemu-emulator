# SPDX-License-Identifier: GPL-3.0-or-later
"""Key map of the Z50 from the stock key codec 0x10245fd6 (family 2 frame -> decoded state), run in Unicorn.

One body byte is set at a time; the output is the bit it raises in the decoded state (0x30 bytes at the
address the codec itself clears). Frame offset (docs/KEYMAP-Z50-RU.md, from 0xc1d6c9a4) = codec offset + 8.
Static evidence: bits known from the camera (arrows, OK, MENU) must come out the same.
"""
import json
import struct
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_UNMAPPED, UC_PROT_ALL
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_LR, UC_ARM_REG_SP

BASE, CODEC, STOP = 0x10020000, 0x10245fd6, 0x0ff00000
RAW = {0x0f: 'SHUTTER_HALF', 0x10: 'SHUTTER_FULL', 0x11: 'REC', 0x1d: 'EXP_COMP', 0x1e: 'ISO', 0x24: 'AEL_AFL',
       0x2a: 'RIGHT', 0x2b: 'LEFT', 0x2c: 'UP', 0x2d: 'DOWN', 0x43: 'FN1', 0x44: 'FN2', 0x4b: 'MENU',
       0x4d: 'DELETE', 0x50: 'I', 0x52: 'OK', 0x0c: 'subtype (always 1)'}
image = open(sys.argv[1], 'rb').read()


def run(body):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(BASE, (len(image) + 0xfff) & ~0xfff)
    u.mem_write(BASE, image)
    u.mem_map(STOP, 0x1000)
    u.mem_map(0x0fe00000, 0x10000)                       # stack + body
    mapped = {}

    def unmapped(uc, access, address, size, value, data):
        page = address & ~0xfff
        uc.mem_map(page, 0x1000, UC_PROT_ALL)
        mapped[page] = 1
        return True
    u.hook_add(UC_HOOK_MEM_UNMAPPED, unmapped)
    u.mem_write(0x0fe08000, bytes(body))
    u.reg_write(UC_ARM_REG_R0, 0x0fe08000)
    u.reg_write(UC_ARM_REG_R1, 0x79)
    u.reg_write(UC_ARM_REG_SP, 0x0fe07000)
    u.reg_write(UC_ARM_REG_LR, STOP | 1)
    u.emu_start(CODEC | 1, STOP, count=200000)
    return {page: bytes(u.mem_read(page, 0x1000)) for page in mapped}


idle = run(bytearray(0x79))
rows = []
for i in range(0x79):
    body = bytearray(0x79)
    body[i] = 1
    out = run(body)
    for page, data in out.items():
        for off in range(0, 0x1000, 4):
            a, b = struct.unpack_from('<I', idle.get(page, bytes(0x1000)), off)[0], struct.unpack_from('<I', data, off)[0]
            if a != b:
                rows.append(dict(codec_offset=hex(i), frame_offset=hex(i + 8), address=hex(page + off), bits=hex(a ^ b),
                                 name=RAW.get(i + 8)))
print(json.dumps(rows, indent=1))
