# SPDX-License-Identifier: GPL-2.0-or-later
"""Execute the stock battery decoder; compare with independent camera RAM capture.

This proves the reconstructed MCU frame, not full boot/display acceptance.
"""
import json
import struct
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

import z50_input

ROOT = Path(__file__).resolve().parents[1]


class BatteryBootFrame(unittest.TestCase):
    def test_native_decoder_matches_camera(self):
        fw = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
        camera = json.loads((ROOT / 'hardware-evidence/camera/s158-battery-info.json').read_text())
        expected = bytes.fromhex(camera['0xc2554458'])
        self.assertEqual(len(expected), 0x48)
        self.assertEqual(expected.hex(), camera['0xc1d896d4'])
        self.assertEqual(expected.hex(), camera['0xc2358338'])
        u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        base, body, stack, stop = 0x10020000, 0xd0000000, 0xd0010000, 0x10000100
        u.mem_map(base, (len(fw) + 0xfff) & ~0xfff)
        u.mem_write(base, fw)
        u.mem_map(0x10000000, 0x1000)
        u.mem_map(0xc1800000, 0x200000)
        u.mem_map(0xc2554000, 0x1000)
        u.mem_map(body, 0x20000)
        u.mem_write(0xc1800000, fw[0x11d0d614-base:0x11d0d614-base+0x101a00])
        u.mem_write(body, z50_input.battery_info_body())
        # Poison the output to ensure the decoder actually fills every compared field.
        # Padding is pre-zeroed by firmware initialization; only actual fields are poisoned.
        for offset in (0, 4, 7, 0xc, 0x24, 0x40, 0x44, 0x45):
            u.mem_write(0xc2554458+offset, b'\xaa')
        for reg, value in ((UC_ARM_REG_R0, body), (UC_ARM_REG_R1, 0x28),
                           (UC_ARM_REG_R2, body+0x100), (UC_ARM_REG_SP, stack),
                           (UC_ARM_REG_LR, stop | 1)):
            u.reg_write(reg, value)
        # Use the dispatch entry, so wire type 3 and its selected decoder are checked together.
        u.emu_start(0x102427e5, stop, count=200000)
        self.assertEqual(u.reg_read(UC_ARM_REG_PC), stop)
        self.assertEqual(u.reg_read(UC_ARM_REG_R0), 1)
        message = struct.unpack('<I', u.mem_read(body+0x100, 4))[0]
        self.assertEqual(u.mem_read(message, 1), b'\x0c')
        decoded = struct.unpack('<I', u.mem_read(message+4, 4))[0]
        self.assertEqual(bytes(u.mem_read(decoded, 0x48)), expected)

    def test_profile_includes_battery_before_periodic_status(self):
        frames = z50_input.boot_frames_env().split(';')
        kinds = [(int(f.split(':')[1]), bytes.fromhex(f.split(':')[3])[0]) for f in frames]
        self.assertEqual(kinds, [(16, 1), (4, 0x13), (4, 3), (4, 0x13), (2, 1)])
        self.assertEqual(sum(int(f.split(':')[0]) for f in frames), 3000)


if __name__ == '__main__':
    unittest.main()
