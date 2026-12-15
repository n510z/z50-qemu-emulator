"""Native equivalence of finalization with explicitly substituted service boundaries.

These tests do not execute the encoder, metadata service, OS waits or SD.
"""
import struct
import unittest
from unicorn import UC_HOOK_CODE
import unicorn.arm_const as rc
import build_open_gate_s90 as s90
import build_z50 as b
from z50_native import Context, RAM, STOP

IMAGE=b.ROOT/'output/open-gate-s90/EG1630UX.BIN'
CALLS=(0x10255962,0x10257026,0x10256fa4,0x1026e2a2,0x1026ebaa)


def run(image, armed, index=0, count=1, meta_ok=True, block=None):
    c=Context(image);c.map(s90.s84.P,0x1000);c.write(s90.s84.P,bytes(0x1000))
    c.word(s90.s84.P,s90.s84.P_MAGIC if armed else 0)
    c.map(0xc288f000,0x7000);c.word(0xc288ff4c,count);c.word(0xc288ff50,index)
    c.write(0xc2895a84,bytes(range(36)))
    calls=[]
    def observe(u,a,size,data):
        if a not in CALLS:return
        args=[u.reg_read(getattr(rc,f'UC_ARM_REG_R{i}')) for i in range(4)]
        if a==block:
            u.emu_stop();return
        if a==0x10257026:
            calls.append((a,args[0],bytes(u.mem_read(args[1],36))))
            c.word(args[2],0xabcdef00);c.word(args[3],0x1234)
            u.reg_write(rc.UC_ARM_REG_R0,int(meta_ok))
        elif a==0x10256fa4:
            calls.append((a,args[0]));c.word(args[1],0x76543210)
        elif a==0x1026e2a2:calls.append((a,*args))
        else:calls.append((a,args[0]))
        u.reg_write(rc.UC_ARM_REG_PC,u.reg_read(rc.UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE,observe)
    if block:
        with unittest.TestCase().assertRaises(AssertionError):c.call(s90.MAIN)
    else:c.call(s90.MAIN)
    return calls,c.read_word(0xc288ff50),bytes(c.u.mem_read(s90.TRACE,0x300)),c


class FinishTrace(unittest.TestCase):
    def test_equivalent_service_sequence_and_arguments(self):
        for armed in (False,True):
            for index,count in ((0,1),(1,3),(0,0),(10,11)):
                for ok in (True,False):
                    with self.subTest(armed=armed,index=index,count=count,metadata_ok=ok):
                        want=run(s90.SOURCE.read_bytes(),False,index,count,ok)
                        got=run(IMAGE.read_bytes(),armed,index,count,ok)
                        self.assertEqual(got[:2],want[:2])
                        if armed:
                            self.assertEqual(struct.unpack_from('<II',got[2]),(s90.MAGIC,12))
                            self.assertEqual(struct.unpack_from('<I',got[2],12)[0],0)
                        else:self.assertEqual(got[2],bytes(0x300))

    def test_stalled_service_is_logged_without_fake_completion(self):
        for fn,stage in zip(CALLS,(2,4,6,8,10)):
            got=run(IMAGE.read_bytes(),True,block=fn)
            self.assertEqual(got[1],0)
            self.assertEqual(struct.unpack_from('<I',got[2],4)[0],stage)
            self.assertEqual(struct.unpack_from('<I',got[2],12)[0],1)

    def test_metadata_lock_and_builder_boundaries_preserve_arguments(self):
        for active in (False,True):
            for block,stage in ((0x10172f44,20),(0x1027cc5a,22),(None,24)):
                c=Context(IMAGE.read_bytes());c.map(s90.s84.P,0x1000)
                c.write(s90.s84.P,bytes(0x1000))
                c.word(s90.TRACE,s90.MAGIC);c.word(s90.TRACE+12,int(active))
                calls=[]
                def observe(u,a,size,data):
                    if a not in (0x10172f44,0x1027cc5a,0x10172f3e):return
                    calls.append((a,u.reg_read(rc.UC_ARM_REG_R0),u.reg_read(rc.UC_ARM_REG_R1)))
                    if a==block:u.emu_stop();return
                    u.reg_write(rc.UC_ARM_REG_R0,1);u.reg_write(rc.UC_ARM_REG_PC,u.reg_read(rc.UC_ARM_REG_LR))
                c.u.hook_add(UC_HOOK_CODE,observe)
                if block:
                    with self.assertRaises(AssertionError):c.call(s90.META,(RAM,RAM+4))
                else:self.assertEqual(c.call(s90.META,(RAM,RAM+4)),1)
                self.assertEqual(calls[0][1],0xc284cc6c)
                if len(calls)>1:self.assertEqual(calls[1][1:],(RAM,RAM+4))
                self.assertEqual(c.read_word(s90.TRACE+4),stage if active else 0)

    def test_exact_saved_build(self):
        self.assertEqual(s90.build()[0],IMAGE.read_bytes())


if __name__=='__main__':unittest.main()
