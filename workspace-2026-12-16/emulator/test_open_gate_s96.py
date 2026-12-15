"""S96 sensor patch table: native hook run on a fake ch8 context; the sensor itself is not modeled."""
import struct
import unittest
from unicorn import UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s96 as patch
import build_diag_s47 as s47
from z50_native import Context

s84=patch.s84
b=patch.b
IMAGE=b.ROOT/'output/open-gate-s96/EG1630V4.BIN'
CTX=0xc2a00000
BUF=0xc2a00100
WINDOW=[0x81,0,0]+[0]*10+[308&255,308>>8,3174&255,3174>>8]+[0]*7


def run(image,frame,armed=True,entries=()):
    c=Context(image);c.map(s84.P,0x1000);c.write(s84.P,bytes(0x1000));c.map(CTX,0x1000);c.map(0xd0395000,0x1000)
    c.word(s84.P,s84.P_MAGIC if armed else 0)
    c.word(s84.P+patch.COUNT,len(entries))
    for i,e in enumerate(entries):c.write(s84.P+patch.TABLE+8*i,struct.pack('<4H',*e,0))
    c.write(BUF,struct.pack(f'<{len(frame)}H',*frame))
    c.word(CTX+0x1c,s47.SIO_DATA);c.word(CTX+0x28,BUF);c.word(CTX+0x2c,len(frame));c.word(CTX+0x30,0)
    def halt(u,a,size,data):
        if a==s47.SIO_RESUME:u.emu_stop()
    c.u.hook_add(UC_HOOK_CODE,halt)
    c.u.reg_write(rc.UC_ARM_REG_R0,CTX);c.u.reg_write(rc.UC_ARM_REG_SP,0xc2a00f00);c.u.reg_write(rc.UC_ARM_REG_LR,0x11111111)
    c.u.emu_start(s47.SIO_HOOK|1,0,count=6000)
    return c


def sent(c,n):
    p=c.read_word(CTX+0x28)
    return p,list(struct.unpack(f'<{n}H',bytes(c.u.mem_read(p,2*n))))


class SensorPatch(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_empty_table_keeps_s50_rewrite(self):
        for armed in (False,True):
            p,f=sent(run(self.image,WINDOW,armed),len(WINDOW))
            self.assertEqual(f[13:17],[32,0,3728&255,3728>>8])

    def test_window_patch_is_exact_and_buffer_untouched(self):
        e=[(0,13,30),(0,14,0),(0,15,3724&255),(0,16,3724>>8)]
        c=run(self.image,WINDOW,True,e);p,f=sent(c,len(WINDOW))
        self.assertEqual(p,patch.SCRATCH);self.assertEqual(f[13:17],[30,0,3724&255,3724>>8])
        self.assertEqual(c.read_word(s84.P+patch.HITS),1)
        self.assertEqual(struct.unpack('<H',bytes(c.u.mem_read(BUF+26,2)))[0],308&255)

    def test_stock_window_can_be_kept(self):
        e=[(0,13,308&255)]
        self.assertEqual(sent(run(self.image,WINDOW,True,e),len(WINDOW))[1][13:17],WINDOW[13:17])

    def test_other_register_untouched_and_other_patch(self):
        frame=[0x81,0x08,0x00,2,0,0x3b]
        self.assertEqual(sent(run(self.image,frame,True,[(0,13,1)]),6),(BUF,frame))
        self.assertEqual(sent(run(self.image,frame,True,[(0x800,3,3),(0x800,4,1)]),6)[1],[0x81,8,0,3,1,0x3b])

    def test_unarmed_ignores_table(self):
        self.assertEqual(sent(run(self.image,WINDOW,False,[(0,13,30)]),len(WINDOW))[1][13:17],[32,0,3728&255,3728>>8])


if __name__=='__main__':unittest.main()
