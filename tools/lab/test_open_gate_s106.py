"""S106: window gate and preview record stubs natively, with setting and size getters replaced; LCD and ISP are not modeled."""
import struct
import unittest
from unicorn import UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s106 as patch
import build_open_gate_s103 as s103
from z50_native import Context

b=patch.b
s84=patch.s84
IMAGE=b.ROOT/'output/open-gate-s106/EG1630VE.BIN'
DATA=0xc2a00000
STACK=0xc2a10000
CALLER=0x10262f87
RET=0x11111110
FULL=struct.pack('<4h',0,0,720,480)
HD=struct.pack('<4h',0,38,720,442)


def rect(image,out,movie,size):
    c=Context(image);c.map(s84.P,0x1000);c.write(s84.P,bytes(0x1000));c.map(DATA,0x1000);c.map(STACK-0x1000,0x2000)
    c.write(DATA,out);c.write(DATA+0x10,HD);c.write(DATA+0x20,struct.pack('<2h',720,480))
    c.write(STACK+0x4c,struct.pack('<9I',1,2,3,4,5,6,7,8,CALLER))
    def code(u,a,n,_):
        if a==patch.dbg.SETTING_GET:u.reg_write(rc.UC_ARM_REG_R0,movie);u.reg_write(rc.UC_ARM_REG_PC,u.reg_read(rc.UC_ARM_REG_LR))
        elif a==patch.SIZE_VALUE:u.reg_write(rc.UC_ARM_REG_R0,size);u.reg_write(rc.UC_ARM_REG_PC,u.reg_read(rc.UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE,code)
    c.u.reg_write(rc.UC_ARM_REG_R4,DATA);c.u.reg_write(rc.UC_ARM_REG_R5,DATA+0x10);c.u.reg_write(rc.UC_ARM_REG_R6,DATA+0x20);c.u.reg_write(rc.UC_ARM_REG_R7,0)
    c.u.reg_write(rc.UC_ARM_REG_SP,STACK)
    c.u.emu_start(s103.HOOK|1,CALLER&~1,count=800)
    return bytes(c.u.mem_read(DATA,8))


def t2(image,armed,enable,type_id=4):
    c=Context(image);c.map(s84.P,0x1000);c.write(s84.P,bytes(0x1000));c.map(STACK-0x1000,0x2000)
    if armed:c.word(s84.P,s84.P_MAGIC)
    c.word(s84.P+patch.ENABLE,enable)
    return c.call(0x10100f24,(type_id,0)),c


class S106(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.src=patch.SOURCE.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_full_screen_only_for_movie_4k(self):
        self.assertEqual(rect(self.image,HD,1,2),FULL);self.assertEqual(rect(self.image,HD,1,0),FULL)
        self.assertEqual(rect(self.image,HD,1,7),HD);self.assertEqual(rect(self.image,HD,0,2),HD)
        other=struct.pack('<4h',58,38,664,442)
        self.assertEqual(rect(self.image,other,1,2),other)

    def test_preview_record_fits(self):
        old=self.src[patch.T2_PREVIEW-b.BASE:patch.T2_PREVIEW-b.BASE+0x94]
        r=patch.preview_record(old)
        self.assertEqual(struct.unpack_from('<4H',r,0x78),(2,9,1195,2));self.assertEqual(len(r),0x94)
        self.assertEqual(sum(r[0x2c:0x2c+r[0x1c]]),128);self.assertEqual(sum(r[0x54:0x54+r[0x44]]),128)
        self.assertEqual(r[:4],old[:4]);self.assertEqual(r[0x16:0x1c],old[0x16:0x1c])

    def test_t2_lookup(self):
        self.assertEqual(t2(self.image,False,1)[0],patch.T2_PREVIEW)
        self.assertEqual(t2(self.image,True,0)[0],patch.T2_PREVIEW)
        r,c=t2(self.image,True,1)
        self.assertEqual(r,s84.P+patch.COPY);self.assertEqual(c.read_word(s84.P+patch.HITS),1)
        self.assertEqual(t2(self.image,True,1,8)[0],t2(self.src,False,0,8)[0])

    def test_journal_capped(self):
        self.assertLessEqual(s103.LOG+32*32,0x1000)


if __name__=='__main__':unittest.main()
