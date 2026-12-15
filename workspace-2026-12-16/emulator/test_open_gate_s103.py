"""S103 rectangle stub: native tail of FUN_101681f4 from the hook to the common return; LCD and callers are not modeled."""
import struct
import unittest
import unicorn.arm_const as rc
import build_open_gate_s103 as patch
from z50_native import Context

b=patch.b
s84=patch.s84
IMAGE=b.ROOT/'output/open-gate-s103/EG1630VB.BIN'
DATA=0xc2a00000
STACK=0xc2a10000
CALLER=0x10262f87


def rect(l,t,r,bottom):return struct.pack('<4h',l,t,r,bottom)


def run(image,armed,start,out=rect(0,36,720,442),match=None):
    c=Context(image);c.map(s84.P,0x1000);c.write(s84.P,bytes(0x1000));c.map(DATA,0x1000);c.map(STACK-0x1000,0x2000)
    if armed:c.word(s84.P,s84.P_MAGIC)
    if match:
        for off,word in zip((patch.MATCH_TL,patch.MATCH_BR,patch.NEW_TL,patch.NEW_BR),match):c.word(s84.P+off,word)
    c.write(DATA,out);c.write(DATA+0x10,rect(0,0,5568,3128));c.write(DATA+0x20,struct.pack('<2h',720,480))
    c.write(STACK+0x4c,struct.pack('<9I',1,2,3,4,5,6,7,8,CALLER))
    c.u.reg_write(rc.UC_ARM_REG_R4,DATA);c.u.reg_write(rc.UC_ARM_REG_R5,DATA+0x10);c.u.reg_write(rc.UC_ARM_REG_R6,DATA+0x20)
    c.u.reg_write(rc.UC_ARM_REG_R7,2);c.u.reg_write(rc.UC_ARM_REG_SP,STACK)
    c.u.emu_start(start|1,CALLER&~1,count=400)
    return c,bytes(c.u.mem_read(DATA,8))


class S103(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.src=patch.SOURCE.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_unarmed_tail_equals_stock(self):
        for top in (36,37):
            out=rect(0,top,720,442)
            self.assertEqual(run(self.image,False,patch.HOOK,out)[1],run(self.src,False,patch.HOOK,out)[1])

    def test_armed_journal_no_change(self):
        c,out=run(self.image,True,patch.HOOK)
        self.assertEqual(out,rect(0,36,720,442));self.assertEqual(c.read_word(s84.P+patch.COUNT),1)
        e=struct.unpack('<8I',bytes(c.u.mem_read(s84.P+patch.LOG,32)))
        self.assertEqual(e[0],2);self.assertEqual(e[6],CALLER)
        self.assertEqual(struct.pack('<2I',e[4],e[5]),rect(0,36,720,442))

    def test_override_only_on_match(self):
        tl,br=struct.unpack('<2I',rect(0,36,720,442));new=struct.unpack('<2I',rect(0,0,720,480))
        c,out=run(self.image,True,patch.HOOK,match=(tl,br,*new))
        self.assertEqual(out,rect(0,0,720,480));self.assertEqual(c.read_word(s84.P+patch.HITS),1)
        c,out=run(self.image,True,patch.HOOK,rect(10,36,720,442),match=(tl,br,*new))
        self.assertEqual(out,rect(10,36,720,442))

    def test_picture_bytes(self):
        self.assertEqual(self.image[patch.s97.START_AT-b.BASE],26) if hasattr(patch,'s97') else None
        for a,n,_ in patch.s102.REVERT:
            self.assertEqual(self.image[a-b.BASE:a-b.BASE+n],patch.s102.S13.read_bytes()[a-b.BASE:a-b.BASE+n])


if __name__=='__main__':unittest.main()
