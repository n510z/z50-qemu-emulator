# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute the stock read helper to verify wire opcode and RX turnaround.

The GPIO/serial service calls are explicit observation/response fixtures. This
tests the native helper's contract, not autonomous sensor initialization.
"""
import struct
import unittest
from recording_lab import Context, ROOT, RAM, load_image
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_PC, UC_ARM_REG_LR


class SensorReadContractTests(unittest.TestCase):
    def test_native_82_header_and_three_word_turnaround(self):
        c = Context(load_image(ROOT/'firmware/extracted/z50-eg-stock.bin'))
        for literal in (0x1018bc24,0x1018bc30,0x1018bc38):
            c.map(c.read_word(literal),0x1000)
        c.write(RAM,b'\x08\x00')
        expected = bytes.fromhex('02003b01580008')
        pins, transactions = [],[]
        def boundary(u,address,size,data):
            if address == 0x101af0d4:
                pins.append(u.reg_read(UC_ARM_REG_R1))
            else:
                descriptor = u.reg_read(UC_ARM_REG_R1)
                tx,rx,n,rn = struct.unpack('<4I',u.mem_read(descriptor,16))
                words = struct.unpack('<'+'H'*n,u.mem_read(tx,n*2))
                transactions.append((words[:3],n,rn))
                # Deliberately nonzero header responses: native code must skip
                # exactly three words, not return these as payload/status.
                c.write(rx,b''.join(v.to_bytes(2,'little') for v in b'xyz'+expected))
            u.reg_write(UC_ARM_REG_R0,0)
            u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
        hooks = [c.u.hook_add(UC_HOOK_CODE,boundary,begin=a,end=a)
                 for a in (0x101af0d4,0x101c2f92)]
        try:
            self.assertEqual(c.call(0x1018bb82,(RAM,RAM+0x100,len(expected))),0)
        finally:
            for h in hooks:
                c.u.hook_del(h)
        self.assertEqual(pins,[0,1])
        self.assertEqual(transactions,[((0x82,8,0),10,10)])
        self.assertEqual(bytes(c.u.mem_read(RAM+0x100,len(expected))),expected)
        # Initialized GPIO object from the stock scatter data. Exercise the
        # actual pin writer, independently of the observation sink above.
        self.assertEqual(c.read_word(0xc18028bc+4),11)
        self.assertEqual(c.read_word(0xc18028bc+8),0x04282004)
        c.map(0x04282000,0x1000)
        c.call(0x101af0d4,(0xc18028bc,0))
        self.assertEqual(c.read_word(0x04282004),0x08000000)
        c.call(0x101af0d4,(0xc18028bc,1))
        self.assertEqual(c.read_word(0x04282004),0x08000800)


if __name__=='__main__':
    unittest.main()
