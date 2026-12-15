"""S95 static edits: T1/T2 8/5 records and native T1 register writer; ISP, encoder and playback are not modeled."""
import struct
import unittest
import unicorn.arm_const as rc
import build_open_gate_s95 as patch
from z50_native import Context

s94=patch.s94
b=patch.b
IMAGE=b.ROOT/'output/open-gate-s95/EG1630V3.BIN'


def word(image,at):
    return struct.unpack_from('<H',image,at-b.BASE)[0]


class S95(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_t1_output_consumes_whole_line(self):
        out=word(self.image,s94.T1+0x170);self.assertEqual(out,3500);self.assertEqual(out*8/5,5600)
        self.assertEqual(self.image[s94.T1+0x176-b.BASE],16)

    def test_t1_filter_matches_t2_and_sums(self):
        r=self.image[s94.T1-b.BASE:s94.T1-b.BASE+s94.T1_LEN]
        for at,end in ((0xd0,0x120),(0x120,0x170)):
            masks=struct.unpack_from('<7I',r,at);coef=r[at+56:at+80]
            slots=0
            for m in [x for x in masks if x]:
                bits=[i for i in range(24) if m>>i&1]
                self.assertEqual(bits,list(range(slots,slots+len(bits))))
                self.assertEqual(sum(coef[i] for i in bits),128);slots+=len(bits)
            self.assertEqual(slots,16)

    def test_widths(self):
        self.assertEqual(word(self.image,s94.T2+0x1a),4000)
        for row in range(6):self.assertEqual(word(self.image,0x106459cc+row*28),3328)
        self.assertEqual(3328%128,0)
        for row in range(5):
            self.assertEqual(word(self.image,s94.TABLE_22+4*row),875)
            self.assertEqual(word(self.image,s94.TABLE_24+4*row),437)


if __name__=='__main__':unittest.main()
