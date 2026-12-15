"""S102 byte edits: reverted sites equal S13, everything else equals S98; capture and ISP are not modeled."""
import unittest
import build_open_gate_s102 as patch
import test_open_gate_s97 as s97

b=patch.b
IMAGE=b.ROOT/'output/open-gate-s102/EG1630VA.BIN'


class S102(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.src=patch.SOURCE.read_bytes();self.s13=patch.S13.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_only_listed_bytes_differ_from_s98(self):
        sites={a-b.BASE+i for a,n,_ in patch.REVERT for i in range(n)}
        self.assertLessEqual({i for i in range(len(self.src)-2) if self.src[i]!=self.image[i]},sites)

    def test_reverted_equal_s13(self):
        for a,n,_ in patch.REVERT:
            self.assertEqual(self.image[a-b.BASE:a-b.BASE+n],self.s13[a-b.BASE:a-b.BASE+n])

    def test_window_stays_26(self):
        self.assertEqual(s97.run(self.image,s97.WINDOW)[1][13:17],[26,0,3728&255,3728>>8])


if __name__=='__main__':unittest.main()
