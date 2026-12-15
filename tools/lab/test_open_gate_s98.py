"""S98 window start: native sensor hook on a fake ch8 context; the sensor itself is not modeled."""
import struct
import unittest
import build_open_gate_s98 as patch
import test_open_gate_s97 as s97

b=patch.b
IMAGE=b.ROOT/'output/open-gate-s98/EG1630V6.BIN'


class S98(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.src=patch.SOURCE.read_bytes()

    def test_exact_build_one_byte(self):
        image=patch.build()[0];self.assertEqual(image,self.image)
        self.assertEqual([i for i in range(len(image)-2) if image[i]!=self.src[i]],[patch.s97.START_AT-b.BASE])

    def test_4k_window_rewritten_to_26(self):
        p,f=s97.run(self.image,s97.WINDOW)
        self.assertNotEqual(p,s97.BUF);self.assertEqual(f[13:17],[26,0,3728&255,3728>>8])

    def test_other_windows_untouched(self):
        photo=list(s97.WINDOW);photo[13:17]=[106,0,1132&255,1132>>8]
        self.assertEqual(s97.run(self.image,photo),(s97.BUF,photo))

    def test_movie_widths_stay_stock(self):
        at=0x1136d14c+0x170-b.BASE
        self.assertEqual(struct.unpack_from('<H',self.image,at)[0],4000)
        self.assertEqual(struct.unpack_from('<H',self.image,0x106459cc-b.BASE)[0],3840)


if __name__=='__main__':unittest.main()
