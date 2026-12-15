"""S92 hook at FUN_100c7cce: native equivalence unarmed, journal, and the USB-armed frame-end substitute.

Flag posts are fixtures; this does not model the ISP. Passing says nothing about hardware frame end.
"""
import struct
import unittest
from unicorn import UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s92 as patch
from z50_native import Context

s84=patch.s84
s91=patch.s91
IMAGE=patch.b.ROOT/'output/open-gate-s92/EG1630V0.BIN'
FLAG=0x10172e60
STATUS=0xc2a00000


def run(image,status,armed=False,trigger=0,threshold=0,queued=0,msg=patch.MESSAGE):
    c=Context(image);c.map(s84.P,0x1000);c.write(s84.P,bytes(0x1000));c.map(s91.JOURNAL,0x6000)
    c.word(s84.P,s84.P_MAGIC if armed else 0);c.word(s84.P+patch.TRIGGER,trigger);c.word(s84.P+patch.THRESHOLD,threshold)
    c.map(0xc261d000,0x2000);c.word(patch.QUEUED,queued);c.map(0x20068000,0x1000);c.word(patch.BUSY,0x1ff)
    c.map(0xc18db000,0x1000);c.map(STATUS,0x1000);c.word(STATUS,status)
    flags=[]
    def observe(u,a,size,data):
        if a==FLAG:flags.append(u.reg_read(rc.UC_ARM_REG_R1))
        if a in (FLAG,0x10173180,0x100cabae):
            u.reg_write(rc.UC_ARM_REG_R0,0);u.reg_write(rc.UC_ARM_REG_PC,u.reg_read(rc.UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE,observe)
    c.call(patch.ENTRY,(msg,STATUS))
    return flags,c


class IspHook(unittest.TestCase):
    def test_exact_build(self):
        self.assertEqual(patch.build()[0],IMAGE.read_bytes())

    def test_unarmed_equals_source(self):
        for status in (0,1,0x40,0x41,8,0x10000079):
            self.assertEqual(run(IMAGE.read_bytes(),status)[0],run(patch.SOURCE.read_bytes(),status)[0])
        self.assertEqual(run(IMAGE.read_bytes(),0x40,msg=0x1234)[0],[])

    def test_armed_without_trigger_only_journals(self):
        flags,c=run(IMAGE.read_bytes(),1,armed=True,queued=9)
        self.assertEqual(flags,run(patch.SOURCE.read_bytes(),1)[0])
        self.assertEqual(c.read_word(s91.COUNT),1)
        e=struct.unpack('<4I',bytes(c.u.mem_read(s91.JOURNAL,16)))
        self.assertEqual((e[0]>>28,e[1],e[2],e[3]),(5,1,0x1ff,9))

    def test_substitute_needs_trigger_and_backlog(self):
        want=run(patch.SOURCE.read_bytes(),0x41)[0]
        flags,c=run(IMAGE.read_bytes(),1,armed=True,trigger=1,threshold=3,queued=3)
        self.assertEqual(flags,want);self.assertEqual(c.read_word(STATUS),0x41);self.assertEqual(c.read_word(s84.P+patch.HITS),1)
        flags,c=run(IMAGE.read_bytes(),1,armed=True,trigger=1,threshold=3,queued=2)
        self.assertEqual(c.read_word(STATUS),1);self.assertEqual(c.read_word(s84.P+patch.HITS),0)
        flags,c=run(IMAGE.read_bytes(),8,armed=True,trigger=1,threshold=3,queued=9)
        self.assertEqual(c.read_word(STATUS),8)


if __name__=='__main__':unittest.main()
