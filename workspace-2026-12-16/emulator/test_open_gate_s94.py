"""S94 static edits: bytes, native T1 writer and buffer builder; the ISP and encoder are not modeled."""
import struct
import unittest
from unicorn import UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s94 as patch
from z50_native import Context

b=patch.b
IMAGE=b.ROOT/'output/open-gate-s94/EG1630V2.BIN'
STATE=0xc2a00000


def word(image,at):
    return struct.unpack_from('<H',image,at-b.BASE)[0]


def quarter(image,record,size):
    c=Context(image);c.map(STATE,0x3000);c.map(0xc2b00000,0x1000)
    c.u.mem_write(STATE,bytes([1]));c.word(STATE+4,0)
    c.u.mem_write(STATE+0x490,bytes([0,size,record]))
    c.call(0x10125aa4,(0xc2b00000,STATE))
    return struct.unpack('<H',bytes(c.u.mem_read(0xc2b00002,2)))[0]


class S94(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.src=patch.SOURCE.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_t1_and_t2_widths(self):
        t1=patch.T1
        self.assertEqual(word(self.image,t1+0x170),3446);self.assertEqual(word(self.image,t1+0x172),5600)
        self.assertEqual(self.image[t1+0x176-b.BASE],13)
        self.assertEqual(word(self.image,patch.T2+0x1a),4000)

    def test_encoder_table_width_and_size_table_stock(self):
        for row in range(6):self.assertEqual(word(self.image,0x106459cc+row*28),3280)
        for at in (0x1136b1b4,0x1136b1c0):self.assertEqual(word(self.image,at),3840)

    def test_pasp_runs_equal_s54(self):
        s54=patch.S54.read_bytes()
        for a,n in patch.PASP_RUNS:
            self.assertEqual(self.image[a-b.BASE:a-b.BASE+n],s54[a-b.BASE:a-b.BASE+n])

    def test_native_buffer_width_only_for_4k_record(self):
        self.assertEqual(quarter(self.image,2,2),861)
        self.assertEqual(quarter(self.src,2,2),1000)
        self.assertEqual(quarter(self.image,2,0),quarter(self.src,2,0))
        self.assertEqual(quarter(self.image,0,2),quarter(self.src,0,2))


if __name__=='__main__':unittest.main()
