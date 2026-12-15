"""S104 static edits on S103: widths, pasp and the S103 rectangle stub; ISP and encoder are not modeled."""
import struct
import unittest
import build_open_gate_s103 as s103
import build_open_gate_s104 as patch
import test_open_gate_s103 as t103

s94=patch.s94
b=patch.b
IMAGE=b.ROOT/'output/open-gate-s104/EG1630VC.BIN'


def word(image,at):return struct.unpack_from('<H',image,at-b.BASE)[0]


class S104(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.s54=s94.S54.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_widths(self):
        self.assertEqual(word(self.image,s94.T1+0x170),3446);self.assertEqual(word(self.image,s94.T1+0x172),5600)
        self.assertEqual(self.image[s94.T1+0x176-b.BASE],13);self.assertEqual(word(self.image,s94.T2+0x1a),4000)
        for row in range(6):self.assertEqual(word(self.image,0x106459cc+row*28),3280)
        for at in (0x1136b1b4,0x1136b1c0):self.assertEqual(word(self.image,at),3840)
        self.assertEqual(word(self.image,s94.TABLE_22),861);self.assertEqual(word(self.image,s94.TABLE_24),430)

    def test_pasp_off(self):
        for a,n in s94.PASP_RUNS:
            self.assertEqual(self.image[a-b.BASE:a-b.BASE+n],self.s54[a-b.BASE:a-b.BASE+n])

    def test_s103_debug_and_window_kept(self):
        self.assertEqual(self.image[s103.s97.START_AT-b.BASE],26)
        c,out=t103.run(self.image,True,s103.HOOK)
        self.assertEqual(c.read_word(s103.s84.P+s103.COUNT),1)


if __name__=='__main__':unittest.main()
