"""Drain instrumentation equivalence; OS/service calls are explicit fixtures."""
import unittest
import unicorn.arm_const as rc
from unicorn import UC_HOOK_CODE
from z50_native import Context
import build_open_gate_s90r1 as patch
import test_open_gate_s90 as old

IMAGE=patch.b.ROOT/'output/open-gate-s90-r1/EG1630UX.BIN'
CALLS=(0x1026e27c,0x102558a2,0x101c3cd0,0x1026e07a)


def run(image,armed,block=None):
    c=Context(image);c.map(patch.s90.s84.P,0x1000);c.write(patch.s90.s84.P,bytes(0x1000))
    c.word(patch.s90.s84.P,patch.s90.s84.P_MAGIC if armed else 0)
    c.map(0xc288f000,0x2000);c.word(0xc288ff4c,0xffffffff)
    calls=[]
    def observe(u,a,size,data):
        if a not in CALLS:return
        calls.append((a,u.reg_read(rc.UC_ARM_REG_R0)))
        if a==block:u.emu_stop();return
        u.reg_write(rc.UC_ARM_REG_R0,7)
        u.reg_write(rc.UC_ARM_REG_PC,u.reg_read(rc.UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE,observe)
    if block:
        with unittest.TestCase().assertRaises(AssertionError):c.call(patch.DRAIN)
    else:c.call(patch.DRAIN)
    return calls,c.read_word(0xc288ff4c),c.read_word(patch.s90.TRACE+4)


class DrainTrace(unittest.TestCase):
    def test_equivalent_native_calls_and_wait_arguments(self):
        for armed in (False,True):
            want=run(patch.SOURCE.read_bytes(),False)
            got=run(IMAGE.read_bytes(),armed)
            self.assertEqual(got[:2],want[:2])
            self.assertEqual(got[0][2][1],0xc288fc28)
            self.assertEqual(got[1],7)
            self.assertEqual(got[2],32 if armed else 0)

    def test_every_blocked_boundary_remains_blocked(self):
        for fn,stage in zip(CALLS,(25,27,29,31)):
            calls,count,last=run(IMAGE.read_bytes(),True,fn)
            self.assertEqual(last,stage);self.assertEqual(count,0xffffffff)
            self.assertEqual(calls[-1][0],fn)

    def test_exact_build_and_inherited_finish(self):
        self.assertEqual(patch.build()[0],IMAGE.read_bytes())
        self.assertEqual(old.run(IMAGE.read_bytes(),True)[:3],old.run(patch.SOURCE.read_bytes(),True)[:3])


if __name__=='__main__':unittest.main()
