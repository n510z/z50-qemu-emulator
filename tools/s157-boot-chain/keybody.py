"""Find the MCU channel-2 key body (121 B, decoder 0x10245fd6 -> 12 words at 0xc25565e8) that decodes to the
camera's idle frame, by running the firmware decoder in Unicorn: probe every body byte with values 1..4."""
import struct, sys, json
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_UNMAPPED
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

FW = open(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN', 'rb').read()
BASE, OUTA, BODY, STACK, STOP = 0x10020000, 0xc25565e8, 0xd0000000, 0xd0100000, 0x10000100
IDLE = (0x200, 0, 0, 0, 0, 0, 0, 0, 3, 0x10000, 0, 0)

u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
u.mem_map(BASE, (len(FW) + 0xfff) & ~0xfff)
u.mem_write(BASE, FW)
u.mem_map(0x10000000, 0x1000)
u.mem_map(0xc2556000, 0x1000)
u.mem_map(BODY, 0x1000)
u.mem_map(STACK - 0x10000, 0x10000)
u.mem_map(0xc1800000, 0x200000)                  # .data copy (other globals the decoder may touch)
data = FW[0x11d0d614 - BASE:0x11d0d614 - BASE + 0x101a00]
u.mem_write(0xc1800000, data[:0x200000])
touched = set()


def on_unmapped(uc, access, address, size, value, user):
    page = address & ~0xfff
    touched.add(hex(page))
    uc.mem_map(page, 0x1000)
    return True


u.hook_add(UC_HOOK_MEM_UNMAPPED, on_unmapped)


def decode(body):
    u.mem_write(BODY, bytes(body) + bytes(0x100 - len(body)))
    u.mem_write(OUTA, bytes(0x30))
    u.reg_write(UC_ARM_REG_R0, BODY); u.reg_write(UC_ARM_REG_R1, 0x79)
    u.reg_write(UC_ARM_REG_SP, STACK - 0x100); u.reg_write(UC_ARM_REG_LR, STOP | 1)
    u.emu_start(0x10245fd6 | 1, STOP, count=200000)
    return struct.unpack('<12I', u.mem_read(OUTA, 0x30))


zero = decode([0] * 0x79)
print('zero body ->', [hex(w) for w in zero])
effects = {}
for i in range(0x79):
    for v in (1, 2, 3, 4, 0x80, 0xff):
        b = [0] * 0x79; b[i] = v
        out = decode(b)
        d = [(k, hex(out[k] ^ zero[k]), hex(out[k])) for k in range(12) if out[k] != zero[k]]
        if d:
            effects.setdefault(i, []).append((v, d))
for i, e in sorted(effects.items()):
    print(hex(i), e[:3])
json.dump({hex(i): e for i, e in effects.items()}, open(sys.argv[1] if len(sys.argv) > 1 else 'keybody.json', 'w'), indent=1)
