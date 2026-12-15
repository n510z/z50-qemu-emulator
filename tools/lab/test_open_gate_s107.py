"""S107/S108 static edits: preview record, default frame size; LCD, ISP and encoder are not modeled."""
import struct
import unittest
import build_open_gate_s107 as patch
import test_open_gate_s105 as t105
import test_open_gate_s106 as t106

s94=patch.s94
s105=patch.s106.s105
b=patch.b
IMAGE_A=b.ROOT/'output/open-gate-s107/EG1630VF.BIN'
IMAGE_B=b.ROOT/'output/open-gate-s108/EG1630VG.BIN'


def word(image,at):return struct.unpack_from('<H',image,at-b.BASE)[0]


class S107(unittest.TestCase):
    def setUp(self):self.a=IMAGE_A.read_bytes();self.b=IMAGE_B.read_bytes()

    def test_exact_builds(self):
        self.assertEqual(patch.build()[0],self.a);self.assertEqual(patch.build(True)[0],self.b)

    def test_preview_record(self):
        for image in (self.a,self.b):
            r=image[patch.REC-b.BASE:patch.REC-b.BASE+patch.REC_LEN]
            self.assertEqual(struct.unpack_from('<4H',r,0x78),(2,9,1195,2));self.assertEqual(r[0x1c],9);self.assertEqual(r[0x44],9)
            self.assertEqual(sum(r[0x2c:0x35]),128);self.assertEqual(sum(r[0x54:0x5d]),128)

    def test_default_frame(self):
        for site,reg,field in s105.SITES:
            self.assertEqual(t105.run(self.a,site,False)[0][reg],s105.STOCK[field])
            want=3280 if field==s105.WIDTH else 2160
            self.assertEqual(t105.run(self.b,site,False)[0][reg],want)
            self.assertEqual(t105.run(self.b,site,True,3840,0)[0][reg],3840 if field==s105.WIDTH else 2160)

    def test_s108_pasp_and_t1(self):
        s54=s94.S54.read_bytes()
        for a,n in s94.PASP_RUNS:self.assertEqual(self.b[a-b.BASE:a-b.BASE+n],s54[a-b.BASE:a-b.BASE+n])
        self.assertEqual(word(self.b,s94.T1+0x170),3446);self.assertEqual(word(self.a,s94.T1+0x170),4000)
        for row in range(6):self.assertEqual(word(self.b,0x106459cc+row*28),3280)

    def test_window_stub_kept(self):
        for image in (self.a,self.b):
            self.assertEqual(t106.rect(image,t106.HD,1,2),t106.FULL);self.assertEqual(t106.rect(image,t106.HD,1,7),t106.HD)


if __name__=='__main__':unittest.main()
