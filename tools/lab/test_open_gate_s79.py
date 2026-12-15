import binascii,struct,unittest
from unittest.mock import patch
from pathlib import Path
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
import unicorn.arm_const as rc
import build_open_gate_s79 as s79
import build_z50 as b
import test_open_gate_s73 as t73
import test_open_gate_s76 as t76

IMAGE=b.ROOT/'output/open-gate-s79/EG1630UL.BIN'


def run(path,armed=1,dual=1,unit=0,count=1,done=0):
    image=path.read_bytes();u=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    u.mem_map(b.BASE,(len(image)+4095)&~4095);u.mem_write(b.BASE,image)
    u.mem_map(0x30000000,0x10000);u.mem_map(0xc180a000,0x1000)
    u.mem_map(0xd0396000,0x1000);u.mem_write(0xd0396000,bytes([0xaa])*0x1000)
    u.mem_write(0xd0396000,struct.pack('<I',0x5452564f if armed else 0))
    u.mem_write(0xd039600c,struct.pack('<I',count));u.mem_write(0xd0396030,struct.pack('<I',done))
    u.mem_write(0xc180afec,struct.pack('<I',dual));u.mem_write(0x30001004,bytes([unit]))
    for n in (0,1):
        base=0x20380000+n*0x40000;u.mem_map(base,0x1000)
        for off in s79.OFFSETS:u.mem_write(base+off,struct.pack('<I',0x11000000+n*0x10000+off))
    regs=[getattr(rc,f'UC_ARM_REG_R{i}') for i in range(13)]+[rc.UC_ARM_REG_SP,rc.UC_ARM_REG_LR]
    for i,r in enumerate(regs[:13]):u.reg_write(r,0x1230+i)
    u.reg_write(rc.UC_ARM_REG_R0,0x30001000);u.reg_write(rc.UC_ARM_REG_SP,0x30004000)
    u.reg_write(rc.UC_ARM_REG_LR,0x30008001)
    reads=[];writes=[]
    u.hook_add(UC_HOOK_MEM_READ,lambda uc,ac,a,s,v,d:reads.append(a),begin=0x20380000,end=0x203c0fff)
    u.hook_add(UC_HOOK_MEM_WRITE,lambda uc,ac,a,s,v,d:writes.append((a,v)),begin=0x20380000,end=0x203c0fff)
    u.emu_start(s79.ENTRY|1,0x30008000,count=1000)
    if u.reg_read(rc.UC_ARM_REG_PC)!=0x30008000:raise AssertionError('Did not return')
    return [u.reg_read(r) for r in regs],bytes(u.mem_read(0x30004000,32)),bytes(u.mem_read(s79.SNAP,64)),reads,writes,u


class S79PrestartTests(unittest.TestCase):
    def test_capture_and_activation_preserve_native_state(self):
        ref=run(s79.SOURCE)
        got=run(IMAGE)
        got[0][12]=ref[0][12]
        self.assertEqual(got[:2],ref[:2]);self.assertEqual(got[4],ref[4])
        words=struct.unpack('<16I',got[2])
        self.assertEqual(words[:2],(s79.MAGIC,0x30008001))
        self.assertEqual(words[2:],tuple(0x11000000+n*0x10000+off for n in (0,1) for off in s79.OFFSETS))
        self.assertEqual(len(got[3]),14)
        self.assertEqual(bytes(got[5].mem_read(s79.SNAP-16,16)),bytes([0xaa])*16)
        self.assertEqual(bytes(got[5].mem_read(s79.SNAP+64,16)),bytes([0xaa])*16)

    def test_inactive_gates_do_not_read_mmio_or_write_snapshot(self):
        for kw in (dict(armed=0),dict(dual=0),dict(unit=1),dict(count=2),dict(done=1)):
            with self.subTest(**kw):
                ref=run(s79.SOURCE,**kw);got=run(IMAGE,**kw)
                got[0][12]=ref[0][12]
                self.assertEqual(got[:2],ref[:2]);self.assertEqual(got[4],ref[4])
                self.assertEqual(got[3],[]);self.assertEqual(got[2],bytes([0xaa])*64)

    def test_exact_rebuild_and_bounded_changes(self):
        image,report=s79.build();self.assertEqual(image,IMAGE.read_bytes())
        self.assertEqual(binascii.crc_hqx(image,0),0)
        source=s79.SOURCE.read_bytes()
        changes={b.BASE+i for i in range(len(source)-2) if source[i]!=image[i]}
        self.assertTrue(changes<=set(range(s79.HOOK,s79.RESUME)))
        self.assertEqual(report['prestart']['length'],64)


class S79Filter(t73.S73Hook):
    def setUp(self):
        p=patch.object(t73,'S73',IMAGE);p.start();self.addCleanup(p.stop)


class S79Commands(t73.S73Write):
    def setUp(self):
        p=patch.object(t73,'S73',IMAGE);p.start();self.addCleanup(p.stop)


class S79ReleaseSnapshot(t76.S76Snapshot):
    def setUp(self):
        p=patch.object(t76,'S76',IMAGE);p.start();self.addCleanup(p.stop)


if __name__=='__main__':unittest.main()
