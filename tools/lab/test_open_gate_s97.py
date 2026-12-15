"""S97 window start: native sensor hook run on a fake ch8 context; the sensor itself is not modeled."""
import struct
import unittest
from unicorn import UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s97 as patch
import build_diag_s47 as s47
from z50_native import Context

b=patch.b
IMAGE=b.ROOT/'output/open-gate-s97/EG1630V5.BIN'
CTX=0xc2a00000
BUF=0xc2a00100
WINDOW=[0x81,0,0]+[0]*10+[308&255,308>>8,3174&255,3174>>8]+[0]*7


def run(image,frame):
    c=Context(image);c.map(CTX,0x1000);c.map(0xd0395000,0x1000)
    c.write(BUF,struct.pack(f'<{len(frame)}H',*frame))
    c.word(CTX+0x1c,s47.SIO_DATA);c.word(CTX+0x28,BUF);c.word(CTX+0x2c,len(frame));c.word(CTX+0x30,0)
    def halt(u,a,size,data):
        if a==s47.SIO_RESUME:u.emu_stop()
    c.u.hook_add(UC_HOOK_CODE,halt)
    c.u.reg_write(rc.UC_ARM_REG_R0,CTX);c.u.reg_write(rc.UC_ARM_REG_SP,0xc2a00f00);c.u.reg_write(rc.UC_ARM_REG_LR,0x11111111)
    c.u.emu_start(s47.SIO_HOOK|1,0,count=6000)
    p=c.read_word(CTX+0x28)
    return p,list(struct.unpack(f'<{len(frame)}H',bytes(c.u.mem_read(p,2*len(frame)))))


class S97(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.src=patch.SOURCE.read_bytes()

    def test_exact_build_one_byte(self):
        image=patch.build()[0];self.assertEqual(image,self.image)
        self.assertEqual([i for i in range(len(image)-2) if image[i]!=self.src[i]],[patch.START_AT-b.BASE])

    def test_4k_window_rewritten_to_26(self):
        p,f=run(self.image,WINDOW)
        self.assertNotEqual(p,BUF);self.assertEqual(f[13:17],[26,0,3728&255,3728>>8])
        self.assertEqual(run(self.src,WINDOW)[1][13:17],[32,0,3728&255,3728>>8])

    def test_other_windows_and_registers_untouched(self):
        photo=list(WINDOW);photo[13:17]=[106,0,1132&255,1132>>8]
        self.assertEqual(run(self.image,photo),(BUF,photo))
        frame=[0x81,8,0,2,0,0x3b]
        self.assertEqual(run(self.image,frame),(BUF,frame))


if __name__=='__main__':unittest.main()
