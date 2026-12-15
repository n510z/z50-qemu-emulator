"""S99 reference build: stock bytes restored and the sensor hook keeps the stock window; the sensor itself is not modeled."""
import unittest
import build_open_gate_s99 as patch
import test_open_gate_s96 as s96

b=patch.b
IMAGE=b.ROOT/'output/open-gate-s99/EG1630V7.BIN'


class S99(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.s13=patch.S13.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_chain_bytes_equal_s13(self):
        for a,n in patch.REVERT:
            self.assertEqual(self.image[a-b.BASE:a-b.BASE+n],self.s13[a-b.BASE:a-b.BASE+n],hex(a))

    def test_4k_window_stays_stock(self):
        p,f=s96.sent(s96.run(self.image,s96.WINDOW,False),len(s96.WINDOW))
        self.assertEqual(f[13:17],[308&255,308>>8,3174&255,3174>>8])


if __name__=='__main__':unittest.main()
