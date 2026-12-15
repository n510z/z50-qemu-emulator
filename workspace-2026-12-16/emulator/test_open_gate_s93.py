"""S93 stop substitute at the capture callback: native dispatch only when armed; the ISP is not modeled."""
import unittest
from unicorn import UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s93 as patch
from z50_native import Context

s84=patch.s84
s91=patch.s91
IMAGE=patch.b.ROOT/'output/open-gate-s93/EG1630V1.BIN'
RESUME=0x1014234e


def run(image,msg,armed=True,status=0x2240):
    c=Context(image);c.map(s84.P,0x1000);c.write(s84.P,bytes(0x1000));c.map(s91.JOURNAL,0x6000)
    c.word(s84.P,s84.P_MAGIC if armed else 0);c.word(s84.P+patch.STATUS,status)
    c.word(s91.COUNT,s91.CAP)
    c.map(0xc18c0000,0x1000)
    calls=[]
    def observe(u,a,size,data):
        if a==patch.DISPATCH:
            r1=u.reg_read(rc.UC_ARM_REG_R1)
            calls.append((u.reg_read(rc.UC_ARM_REG_R0),bytes(u.mem_read(r1,32))))
            u.reg_write(rc.UC_ARM_REG_PC,u.reg_read(rc.UC_ARM_REG_LR))
        if a==RESUME:u.emu_stop()
    c.u.hook_add(UC_HOOK_CODE,observe)
    c.u.reg_write(rc.UC_ARM_REG_R0,msg);c.u.reg_write(rc.UC_ARM_REG_R1,0);c.u.reg_write(rc.UC_ARM_REG_SP,0xc18c0f00)
    c.u.reg_write(rc.UC_ARM_REG_LR,0x11111111)
    c.u.emu_start(0x10142342|1,0,count=5000)
    return calls,c.u.reg_read(rc.UC_ARM_REG_R0),c.u.reg_read(rc.UC_ARM_REG_SP),c


class StopSubstitute(unittest.TestCase):
    def test_exact_build(self):
        self.assertEqual(patch.build()[0],IMAGE.read_bytes())

    def test_armed_stop_message_dispatches_status(self):
        calls,r0,sp,c=run(IMAGE.read_bytes(),patch.STOP_MSG)
        self.assertEqual(len(calls),1);self.assertEqual(calls[0][0],patch.s92.MESSAGE)
        self.assertEqual(calls[0][1],(0x2240).to_bytes(4,'little')+bytes(28))
        self.assertEqual(c.read_word(s84.P+patch.STOP_HITS),1);self.assertEqual(r0,patch.STOP_MSG)

    def test_no_dispatch_otherwise(self):
        self.assertEqual(run(IMAGE.read_bytes(),0x41a0040)[0],[])
        self.assertEqual(run(IMAGE.read_bytes(),patch.STOP_MSG,armed=False)[0],[])
        self.assertEqual(run(IMAGE.read_bytes(),patch.STOP_MSG,status=0)[0],[])

    def test_resume_state_equals_s92(self):
        a=run(patch.SOURCE.read_bytes(),patch.STOP_MSG);d=run(IMAGE.read_bytes(),patch.STOP_MSG)
        self.assertEqual(a[1:3],d[1:3])


if __name__=='__main__':unittest.main()
