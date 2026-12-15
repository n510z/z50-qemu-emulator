"""S105 size sites: each runs from the patched site through island and stub to its resume; pipeline and encoder are not modeled."""
import struct
import unittest
import unicorn.arm_const as rc
import build_open_gate_s105 as patch
from z50_native import Context

b=patch.b
s84=patch.s84
IMAGE=b.ROOT/'output/open-gate-s105/EG1630VD.BIN'
STACK=0xc2a10000
REG=dict(r0=rc.UC_ARM_REG_R0,r1=rc.UC_ARM_REG_R1,r2=rc.UC_ARM_REG_R2,r3=rc.UC_ARM_REG_R3,r4=rc.UC_ARM_REG_R4,r5=rc.UC_ARM_REG_R5,r6=rc.UC_ARM_REG_R6,r7=rc.UC_ARM_REG_R7,
         r8=rc.UC_ARM_REG_R8,r9=rc.UC_ARM_REG_R9,r10=rc.UC_ARM_REG_R10,r11=rc.UC_ARM_REG_R11,r12=rc.UC_ARM_REG_R12,lr=rc.UC_ARM_REG_LR)


def run(image,site,armed,width=0,height=0,cpsr_bits=0x60000000):
    c=Context(image);c.map(s84.P,0x1000);c.write(s84.P,bytes(0x1000));c.map(STACK-0x1000,0x2000)
    if armed:c.word(s84.P,s84.P_MAGIC)
    c.word(s84.P+patch.WIDTH,width);c.word(s84.P+patch.HEIGHT,height)
    for i,(n,r) in enumerate(REG.items()):c.u.reg_write(r,0x1000+i)
    c.u.reg_write(rc.UC_ARM_REG_SP,STACK)
    c.u.reg_write(rc.UC_ARM_REG_CPSR,(c.u.reg_read(rc.UC_ARM_REG_CPSR)&0x0fffffff)|cpsr_bits)
    c.u.emu_start(site|1,site+4,count=200)
    return {n:c.u.reg_read(r) for n,r in REG.items()},c.u.reg_read(rc.UC_ARM_REG_SP),c.u.reg_read(rc.UC_ARM_REG_CPSR)&0xf0000000


class S105(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.src=patch.SOURCE.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_every_site_stock_and_live(self):
        for site,reg,field in patch.SITES:
            stock=patch.STOCK[field]
            for armed,w,h,want in ((False,3280,2560,stock),(True,0,0,stock),(True,3280,2560,3280 if field==patch.WIDTH else 2560)):
                with self.subTest(site=hex(site),armed=armed,w=w):
                    regs,sp,flags=run(self.image,site,armed,w,h)
                    self.assertEqual(regs[reg],want);self.assertEqual(sp,STACK);self.assertEqual(flags,0x60000000)
                    for i,(n,_) in enumerate(REG.items()):
                        if n not in (reg,'r12'):self.assertEqual(regs[n],0x1000+i,n)

    def test_site_equals_stock_movw_when_unarmed(self):
        for site,reg,field in patch.SITES:
            self.assertEqual(run(self.src,site,False)[0][reg],patch.STOCK[field])

    def test_island_inside_dead_body(self):
        self.assertLessEqual(patch.ISLAND+8*len(patch.SITES),patch.ISLAND_END)


if __name__=='__main__':unittest.main()
