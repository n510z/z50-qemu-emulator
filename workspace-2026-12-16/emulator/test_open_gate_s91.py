"""S91 journal hooks: native equivalence with S90-r1 and logging only while armed.

Locks and later callback code are fixtures; this does not execute the capture service on hardware.
"""
import struct
import unittest
from unicorn import UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s91 as patch
from z50_native import Context

b=patch.b
s84=patch.s84
ORIGINAL=b.ROOT/'output/open-gate-s91/EG1630UY.BIN'
IMAGE=b.ROOT/'output/open-gate-s91-r1/EG1630UZ.BIN'
LOCKS=(0x10172f5a,0x10172f3e)
REC=0xc2a00000


def setup(image,armed,count=0):
    c=Context(image);c.map(s84.P,0x1000);c.write(s84.P,bytes(0x1000))
    c.word(s84.P,s84.P_MAGIC if armed else 0);c.word(patch.COUNT,count)
    c.map(patch.JOURNAL,0x6000);c.map(0xc18c0000,0x1000);c.map(0xc2a00000,0x1000)
    c.word(REC,77);c.u.mem_write(REC+12,bytes([3]))
    def observe(u,a,size,data):
        if a in LOCKS:u.reg_write(rc.UC_ARM_REG_PC,u.reg_read(rc.UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE,observe)
    return c


def journal(c,n):
    return [struct.unpack_from('<4I',bytes(c.u.mem_read(patch.JOURNAL+16*i,16))) for i in range(n)]


class Journal(unittest.TestCase):
    def test_exact_build(self):
        self.assertEqual(patch.build()[0],ORIGINAL.read_bytes())
        self.assertEqual(patch.build(True)[0],IMAGE.read_bytes())

    def test_revision_has_no_exclusive_access(self):
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
        code=patch.logger_plain(0x11e16000)
        names=[i.mnemonic for i in Cs(CS_ARCH_ARM,CS_MODE_THUMB).disasm(code,0x11e16000)]
        self.assertFalse([n for n in names if 'ex' in n])

    def test_mask_functions_equal_source_armed_or_not(self):
        for fn,bits,want in ((patch.CLEAR,1,2),(patch.SET,4,7)):
            for armed in (False,True):
                old=setup(patch.SOURCE.read_bytes(),False);new=setup(IMAGE.read_bytes(),armed)
                r0=old.call(fn,(REC,bits));r1=new.call(fn,(REC,bits))
                self.assertEqual(new.u.mem_read(REC+12,1)[0],want);self.assertEqual(old.u.mem_read(REC+12,1)[0],want)
                if fn==patch.CLEAR:self.assertEqual(r0,r1)

    def test_decrement_equal(self):
        for armed in (False,True):
            old=setup(patch.SOURCE.read_bytes(),False);new=setup(IMAGE.read_bytes(),armed)
            old.word(0xc18c0650,9);new.word(0xc18c0650,9)
            self.assertEqual(old.call(patch.DEC),8);self.assertEqual(new.call(patch.DEC),8)
            self.assertEqual(new.read_word(0xc18c0650),8)

    def test_journal_only_when_armed_and_below_cap(self):
        c=setup(IMAGE.read_bytes(),False);c.call(patch.CLEAR,(REC,1));self.assertEqual(c.read_word(patch.COUNT),0)
        c=setup(IMAGE.read_bytes(),True,patch.CAP);c.call(patch.CLEAR,(REC,1));self.assertEqual(c.read_word(patch.COUNT),patch.CAP)
        c=setup(IMAGE.read_bytes(),True);c.call(patch.CLEAR,(REC,1));c.call(patch.SET,(REC,8));c.call(patch.DEC)
        self.assertEqual(c.read_word(patch.COUNT),3)
        e=journal(c,3)
        self.assertEqual([x[0]>>28 for x in e],[3,2,4])
        self.assertEqual(e[0][1:],(REC,1,77|(3<<24)))
        self.assertEqual(e[1][1:],(REC,8,77|(2<<24)))

    def test_callback_prologue_equal_and_rec_decoded(self):
        stop=0x1014234e
        def run(image,armed,msg,param):
            c=setup(image,armed)
            def halt(u,a,size,data):
                if a==stop:u.emu_stop()
            c.u.hook_add(UC_HOOK_CODE,halt)
            c.u.reg_write(rc.UC_ARM_REG_R0,msg);c.u.reg_write(rc.UC_ARM_REG_R1,param)
            c.u.reg_write(rc.UC_ARM_REG_SP,0xc18c0f00);c.map(0xc18c0000,0x1000)
            sp=c.u.reg_read(rc.UC_ARM_REG_SP)
            c.u.reg_write(rc.UC_ARM_REG_LR,0x11111111)
            c.u.emu_start(patch.MSG|1,0,count=4000)
            regs=[c.u.reg_read(getattr(rc,f'UC_ARM_REG_{r}')) for r in ('R0','R1','R3','R8')]
            return regs,sp-c.u.reg_read(rc.UC_ARM_REG_SP),c
        for msg,param in ((0x41a0040,REC),(0x1234,0),(0x4190008,REC+0x100)):
            a=run(patch.SOURCE.read_bytes(),False,msg,param);d=run(IMAGE.read_bytes(),True,msg,param)
            self.assertEqual(a[:2],d[:2])
        c=setup(IMAGE.read_bytes(),True)
        d=run(IMAGE.read_bytes(),True,0x41a0040,REC)[2]
        self.assertEqual(journal(d,1)[0][1:],(0x41a0040,REC,77|(3<<24)))


if __name__=='__main__':unittest.main()
