# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute diagnostic machine code with explicit kernel/filesystem fixtures.

These tests cover gate isolation, memory ownership, error cleanup and cache
ordering. Full-QEMU SD transport is checked separately; no camera claim here.
"""
import struct
import unittest
import build_diag_s58 as d
from read_diag_s58 import decode
from readout_geometry_lab import selector_state
from z50_native import Context,RAM,STOP
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *


class Harness:
    def __init__(self,image,layout,fail=None):
        self.c=Context(image);self.layout=layout;self.calls=[];self.writes=[];self.cleaned=None;self.fail=fail
        self.buf=RAM+0x40000;self.state=RAM+0x10000;self.desc=RAM+0x8000;self.task_arg=None;self.path=None
        self.c.write(self.state,selector_state(mode=1,size=2))
        self.c.write(self.desc,bytes(0x80));self.c.word(self.desc+4,RAM+0x7000);self.c.word(RAM+0x7000,0x40000000)
        for _,a,n in d.REGIONS:self.c.map(a,n)
        self.resource=bytes(range(256))*257
        self.c.map(0xc3000000,len(self.resource));self.c.write(0xc3000000,self.resource)
        self.c.write(d.RESOURCE,struct.pack('<7I',0x3b,0,0xc3000000,len(self.resource),0,1,0))
        targets=[d.CRE,d.STA,d.DEL,d.EXD,d.DLY,d.MALLOC,d.FREE,d.CACHE_CLEAN,
                 d.api.MEMSET,d.api.PATH_SET,d.api.OPEN,d.api.WRITE,d.api.CLOSE]
        for a in targets:self.c.u.hook_add(UC_HOOK_CODE,self.api,begin=a,end=a)

    def api(self,u,a,size,_):
        r=[u.reg_read(x) for x in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        self.calls.append((a,r));value=0
        if a==d.api.MEMSET:self.c.write(r[0],bytes(r[1]))
        elif a==d.CRE:value=0xffffffff if self.fail=='duplicate' else 12
        elif a==d.MALLOC:value=0 if self.fail=='malloc' else self.buf
        elif a==d.STA:self.task_arg=r[1];value=0xffffffff if self.fail=='start' else 0
        elif a==d.api.PATH_SET:self.path=bytes(u.mem_read(r[1],16)).split(b'\0')[0]
        elif a==d.api.OPEN:
            value=0 if self.fail=='open' else d.api.FILE_OK;self.c.word(r[0]+8,42)
        elif a==d.CACHE_CLEAN:self.cleaned=(r[0],r[1])
        elif a==d.api.WRITE:
            assert self.cleaned==(r[1],r[2]),'SD source not cleaned exactly'
            assert r[0]==42,'Wrong file handle'
            self.writes.append(bytes(u.mem_read(r[1],r[2])))
            self.c.word(r[3],r[2]-1 if self.fail=='short' else r[2]);self.cleaned=None
        elif a==d.EXD:u.reg_write(UC_ARM_REG_PC,STOP);return
        u.reg_write(UC_ARM_REG_R0,value);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))

    def spawn(self,mode=1,size=2,bid=0x1b):
        self.c.write(self.state,selector_state(mode=mode,size=size))
        self.c.call(int(self.layout['logger'],16),(self.desc,self.state,bid))

    def task(self):
        # RTOS exit deletes its stack, so Context.call's normal-return stack
        # assertion does not apply to this non-returning entry point.
        u=self.c.u;u.reg_write(UC_ARM_REG_R0,self.task_arg);u.reg_write(UC_ARM_REG_SP,0x600f0000)
        u.emu_start(int(self.layout['task'],16)|1,STOP,count=4000000)
        assert u.reg_read(UC_ARM_REG_PC)==STOP


class DiagnosticS58(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.source=d.SOURCE.read_bytes();cls.image,cls.manifest=d.build(cls.source)

    def harness(self,fail=None):return Harness(self.image,self.manifest['layout'],fail)

    def test_photo_and_other_modes_cannot_spawn(self):
        for mode,size,bid in [(0,2,0x1b),(2,2,0x1b),(1,0,0x1b),(1,2,0x20)]:
            h=self.harness();h.spawn(mode,size,bid);self.assertEqual(h.calls,[])

    def test_native_photo_builder_matches_source(self):
        for mode in (0,):
            results=[]
            for image in (self.source,self.image):
                h=Harness(image,self.manifest['layout']);h.c.write(h.state,selector_state(mode=mode))
                ret=h.c.call(d.HOOK,(h.desc,h.state,0x1b))
                results.append((ret,bytes(h.c.u.mem_read(h.desc,0x80))))
                self.assertFalse(any(a==d.CRE for a,_ in h.calls))
            self.assertEqual(*results)

    def test_full_resource_exact_chunks_and_immutable_state(self):
        h=self.harness();h.spawn();captured=bytes(h.c.u.mem_read(h.state,d.STATE_SIZE))
        h.c.write(h.state,bytes(d.STATE_SIZE));h.task();raw=b''.join(h.writes);r=decode(raw)
        self.assertEqual(raw[d.STATE_AT:d.DESC_AT],captured)
        self.assertEqual(raw[d.FIXED:-8],h.resource);self.assertEqual(r['mode'],1)
        self.assertEqual(h.path,b'A:\\W58R2.BIN')
        self.assertEqual([a for a,_ in h.calls].count(d.FREE),1)

    def test_cleanup_failures_and_no_forged_footer(self):
        for failure in ('duplicate','malloc','start','open','short'):
            h=self.harness(failure);h.spawn()
            if failure in ('open','short'):h.task()
            calls=[a for a,_ in h.calls]
            self.assertEqual(calls.count(d.FREE),int(failure in ('start','open','short')))
            self.assertEqual(calls.count(d.DEL),int(failure in ('malloc','start')))
            self.assertFalse(any(w[:4]==b'W58E' for w in h.writes))

    def test_bad_resource_pointer_and_size_are_rejected(self):
        for p,n in [(0x24070000,0x1000),(0xdffffffe,4),(0xc3000000,0),(0xc3000000,0x400001)]:
            h=self.harness();h.c.write(d.RESOURCE,struct.pack('<7I',0x3b,0,p,n,0,1,0));h.spawn();h.task()
            r=decode(b''.join(h.writes));self.assertEqual(r['resource']['status'],'descriptor_rejected')
            self.assertEqual(r['resource']['bytes'],0)

    def test_encoder_parameter_snapshot_has_native_pointer_provenance(self):
        h=self.harness();param=bytes(range(256))+bytes(range(160))
        h.c.map(0xc3010000,len(param));h.c.write(0xc3010000,param)
        h.c.word(d.ENCODER_GLOBAL,0xc3010000);h.spawn();h.task()
        decoded=decode(b''.join(h.writes))['encoder_parameters']
        self.assertTrue(decoded['copied']);self.assertEqual(bytes.fromhex(decoded['hex']),param)


if __name__=='__main__':unittest.main()
