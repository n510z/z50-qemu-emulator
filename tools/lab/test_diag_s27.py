# SPDX-License-Identifier: GPL-3.0-or-later
"""Error injection/ABI tests. RTOS/file fixtures here do NOT validate the kernel.

Native kernel/SD integration is exercised separately by diag_task_probe.py.
"""
import json
import struct
import tempfile
import unittest
from pathlib import Path
from recording_lab import ROOT, Context, RAM, STACK, load_image
from readout_geometry_lab import selector_state
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *
import build_diag_s27 as b27
from read_diag_s26 import decode

S27=ROOT/'output/diag-s27/EG1630SW.BIN'
POOL=b27.POOL
STATE,OBJ,HOLDER=RAM+0x10000,RAM+0x8000,RAM+0x7000


class Fixture:
    def __init__(self,c,create=0x55,start=0,open_error=False,short_write=False,delay=0):
        self.c=c;self.calls=[];self.entry=None;self.files={};self.path=None
        self.create,self.start,self.open_error,self.short_write,self.delay=create,start,open_error,short_write,delay
        self.exited=False
        for a in (b27.CRE,b27.STA,b27.DEL,b27.EXD,b27.DLY,b27.s20.PATH_SET,b27.s20.OPEN,b27.s20.WRITE,b27.s20.CLOSE):
            c.u.hook_add(UC_HOOK_CODE,self.hook,begin=a,end=a)
    def hook(self,u,a,size,data):
        assert u.reg_read(UC_ARM_REG_SP)%8==0,'AAPCS stack alignment'
        r=[u.reg_read(x) for x in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        self.calls.append((a,r));result=0
        if a==b27.CRE:
            self.ctsk=bytes(u.mem_read(r[0],0x38));self.entry=struct.unpack_from('<I',self.ctsk,8)[0];result=self.create
        elif a==b27.STA:result=self.start
        elif a==b27.DLY:result=self.delay
        elif a==b27.EXD:self.exited=True;u.emu_stop();return
        elif a==b27.s20.PATH_SET:self.path=bytes(u.mem_read(r[1],16)).split(b'\0')[0].decode()
        elif a==b27.s20.OPEN:
            result=0x04390089 if self.open_error else b27.s20.FILE_OK
            if not self.open_error:self.files[self.path]=bytearray();u.mem_write(r[0]+8,struct.pack('<I',0x77))
        elif a==b27.s20.WRITE:
            n=r[2]-(1 if self.short_write else 0)
            self.files[self.path].extend(u.mem_read(r[1],n));u.mem_write(r[3],struct.pack('<I',n))
        elif a==b27.s20.CLOSE:result=b27.s20.FILE_OK
        u.reg_write(UC_ARM_REG_R0,result);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))


class DiagS27(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image=load_image(S27)
        cls.manifest=json.loads(S27.with_suffix('.json').read_text())
        cls.logger=int(cls.manifest['layout']['logger'],16)

    def spawn(self,**options):
        c=Context(self.image);f=Fixture(c,**options)
        c.write(OBJ,bytes(0x80));c.word(OBJ+0x2c,0xefc2c000)
        c.call(self.logger,(OBJ,))
        return c,f

    def task(self,valid=False,**options):
        c,f=self.spawn(**options);f.calls.clear()
        c.map(POOL,0x1450);pool=bytearray(0x1450)
        if valid:
            struct.pack_into('<6I',pool,0x1b*0x68,0x20,0xe1000000,0x400000,0x200000,0,2)
            c.map(0xe1000000,0x400000)
            self.pixels=bytes(range(256))*0x4000;c.write(0xe1000000,self.pixels)
        # Deliberately invalid nonzero pointer must never be dereferenced.
        struct.pack_into('<I',pool,0x1b*0x68+9*4,0x12345678)
        c.write(POOL,pool)
        u=c.u;u.reg_write(UC_ARM_REG_R0,12);u.reg_write(UC_ARM_REG_SP,STACK+0xf0000)
        u.reg_write(UC_ARM_REG_LR,0)
        u.emu_start(f.entry,0,timeout=3000000,count=1000000)
        self.assertTrue(f.exited,'Task must reach exit-and-delete; no swallowed exception')
        return c,f

    def test_correct_svc_codes_and_historical_negative(self):
        # Actual wrapper literal, not the fixture name. S26 used 800a0200 instead.
        for addr,code in ((b27.STA,0x80030200),(b27.CRE,0x80010100),(b27.EXD,0x80050000)):
            self.assertEqual(struct.unpack_from('<I',self.image,addr+0x20-0x10020000)[0],code)
        self.assertNotEqual(struct.unpack_from('<I',self.image,0x10035e90-0x10020000)[0],0x80030200)

    def test_creation_and_start_failure_cleanup(self):
        _,f=self.spawn(create=0xfff60000)
        self.assertEqual([a for a,_ in f.calls],[b27.CRE])
        _,f=self.spawn(start=0xffe70000)
        self.assertEqual([a for a,_ in f.calls],[b27.CRE,b27.STA,b27.DEL])
        self.assertEqual(f.calls[-1][1][0],0x55)
        self.assertEqual(f.ctsk[0x30:0x38],b'WLDIAGC\0')

    def test_native_buffer_hook_gate_preserves_descriptor(self):
        from test_diag_s26 import descriptor
        s19=load_image(ROOT/'output/open-gate-s19/EG1630SL.BIN')
        for name,fields,area,kind in [('fhd',dict(mode=1,size=1),2,3),('preview',dict(mode=1,size=1,f4=1),2,5),('4k',dict(mode=1,size=2),2,8),('photo',dict(mode=0),2,3)]:
            for bid in (0x1b,0x20,0x2c):
                c=Context(self.image);f=Fixture(c)
                state=bytearray(selector_state(**fields));state[0x490]=area;state[0x1402]=kind
                c.write(STATE,state);c.write(OBJ,bytes(0x80));c.word(HOLDER,0xefc2c000);c.word(OBJ+4,HOLDER)
                c.call(0x10126074,(OBJ,STATE,bid))
                want,_=descriptor(s19,fields,area,kind,bid,0xefc2c000)
                self.assertEqual(bytes(c.u.mem_read(OBJ,0x80)),want)
                self.assertEqual([a for a,_ in f.calls],[b27.CRE,b27.STA] if name=='fhd' and bid==0x1b else [])

    def test_invalid_pool_still_closes_real_metadata_layout(self):
        _,f=self.task()
        self.assertEqual({k:len(v) for k,v in f.files.items()},{'A:\\WKC.BIN':32,'A:\\WTC.BIN':6512})
        ops=[a for a,_ in f.calls]
        self.assertLess(ops.index(b27.s20.CLOSE),ops.index(b27.DLY))
        self.assertEqual(ops.count(b27.s20.CLOSE),2)
        self.assertEqual(f.files['A:\\WTC.BIN'][0x1470:0x14f0],bytes(0x80))

    def test_pixel_windows_and_snapshot_timing(self):
        _,f=self.task(valid=True)
        raw=f.files['A:\\WTC.BIN'];self.assertEqual(len(raw),530800)
        expected=b''.join(self.pixels[o:o+0x10000] for o in (0,0x200000,0xa0000,0x2a0000))
        self.assertEqual(raw[6512:],expected*2)
        self.assertEqual([r[0] for a,r in f.calls if a==b27.DLY],[3000,1000])

    def test_open_short_write_and_delay_errors(self):
        _,f=self.task(open_error=True);self.assertEqual(f.files,{})
        _,f=self.task(short_write=True)
        self.assertEqual(len(f.files['A:\\WKC.BIN']),31)
        self.assertEqual(sum(a==b27.s20.CLOSE for a,_ in f.calls),1)
        self.assertFalse(any(a==b27.DLY for a,_ in f.calls))
        _,f=self.task(delay=0xffe70000)
        self.assertEqual(list(f.files),['A:\\WKC.BIN'])

    def test_decoder_handles_checkpoint_metadata_and_truncation(self):
        _,f=self.task()
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)
            for name,data in f.files.items():
                p=d/name.split('\\')[-1];p.write_bytes(data)
                expected='task_checkpoint' if name.endswith('WKC.BIN') else 'metadata_only_invalid_pixel_pool'
                self.assertEqual(decode(p,d)['status'],expected)
            p=d/'bad.bin';p.write_bytes(b'WLT2')
            self.assertEqual(decode(p,d)['status'],'truncated_header')
            p.write_bytes(bytes(32));self.assertEqual(decode(p,d)['status'],'invalid_magic')


if __name__=='__main__':unittest.main()
