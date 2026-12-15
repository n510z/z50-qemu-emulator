# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate the hardware strap with the original firmware GPIO reader."""
import json
import struct
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_PC

ROOT = Path(__file__).resolve().parents[1]


class OrientationVariant(unittest.TestCase):
    def test_native_gpio_reader_matches_camera_variant(self):
        evidence = ROOT / 'hardware-evidence/camera'
        descriptor = bytes.fromhex(json.loads((evidence / 's158-orientation-descriptor.json').read_text())['0xc1803d14'])
        context = bytes.fromhex(json.loads((evidence / 's158-orientation.json').read_text())['0xc1808efc'])
        resource, bit, address = struct.unpack_from('<III', descriptor)
        self.assertEqual((resource, bit, address), (0x77, 10, 0x0428201c))
        self.assertEqual(context[0], 1)
        fw = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
        u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.mem_map(0x10000000, 0x2000000)
        u.mem_write(0x10020000, fw)
        u.mem_map(0xc1803000, 0x1000)
        u.mem_write(0xc1803d14, descriptor)
        u.mem_map(0x04282000, 0x1000)
        # The service-boot bit must not select the orientation variant.
        for pins, expected in ((0, 0), (0x200, 0), (0x400, context[0]), (0x600, context[0])):
            with self.subTest(pins=hex(pins)):
                u.mem_write(address, struct.pack('<I', pins))
                u.reg_write(UC_ARM_REG_R0, 0xc1803d14)
                u.reg_write(UC_ARM_REG_LR, 0x10000101)
                u.emu_start(0x101af0fb, 0x10000100, count=100)
                self.assertEqual(u.reg_read(UC_ARM_REG_PC), 0x10000100)
                self.assertEqual(u.reg_read(UC_ARM_REG_R0), expected)


if __name__ == '__main__':
    unittest.main()
