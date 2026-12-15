# SPDX-License-Identifier: GPL-3.0-or-later
import binascii
import struct
import unittest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_PC,UC_ARM_REG_LR

import build_usb_debug_s69 as base
import build_usb_debug_s70r as revision
from test_usb_debug_s69 import Rig,CTX,DATA,MMIO,DATA_WORDS


class S70ReadOnlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = base.SOURCE.read_bytes()
        cls.image,cls.report = revision.build(cls.source)
        cls.layout = {k:int(v,16) for k,v in cls.report['debug_layout'].items()}

    def test_body_and_stock_service_records_preserved(self):
        self.assertEqual(self.image,(base.b.ROOT/'output/usb-debug-s70r/EG1630UC.BIN').read_bytes())
        changed = [i+base.b.BASE for i in range(len(self.source)-2) if self.source[i]!=self.image[i]]
        self.assertTrue(changed)
        self.assertTrue(all(any(at<=p<at+4 for at in revision.PATCH_POINTS) for p in changed))
        self.assertEqual(self.image[base.TABLE_PTR-base.b.BASE:base.TABLE_PTR-base.b.BASE+4],
                         self.source[base.TABLE_PTR-base.b.BASE:base.TABLE_PTR-base.b.BASE+4])
        at=self.layout['table']-base.b.BASE
        self.assertEqual(self.image[at:at+161*base.REC],self.source[base.TABLE-base.b.BASE:base.TABLE-base.b.BASE+161*base.REC])
        self.assertEqual(binascii.crc_hqx(self.image,0),0)
        self.assertTrue(self.report['read_only'])

    def test_new_identity_queries_measured_setting(self):
        r=Rig(self.image,gate=1)
        r.call(self.layout['dispatch_fd'],0,CTX,code=base.CODE_PROBE)
        self.assertEqual(r.responses()[0]['params'],[base.OK,revision.MAGIC,1,0,0])
        self.assertEqual([x['regs'][0] for x in r.calls if x['name']=='setting'],[0x158e])

    def test_operation_table_routes_exact_commands_and_preserves_stock_args(self):
        for address,name in zip(revision.PATCH_POINTS,('dispatch_fd','dispatch_ff_begin','dispatch_ff_data')):
            self.assertEqual(struct.unpack_from('<I',self.image,address-base.b.BASE)[0],self.layout[name]|1)
        codes=[row[0] for row in base.read_table(self.source)[0]]+[0xfd01,0xffff]
        regs=(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
        for name,original in zip(('dispatch_fd','dispatch_ff_begin','dispatch_ff_data'),revision.PATCH_POINTS.values()):
            r=Rig(self.image)
            reached=[]
            def boundary(u,address,size,data):
                reached.append(tuple(u.reg_read(x) for x in regs))
                u.reg_write(UC_ARM_REG_R0,0x55)
                u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
            h=r.u.hook_add(UC_HOOK_CODE,boundary,begin=original&~1,end=original&~1)
            try:
                for code in codes:
                    self.assertEqual(r.call(self.layout[name],0x11223344,CTX,0xaabbccdd,0x99887766,code=code),0x55)
                    self.assertEqual(reached[-1],(0x11223344,CTX,0xaabbccdd,0x99887766))
                    self.assertTrue(r.saved_ok and r.sp_ok)
            finally:
                r.u.hook_del(h)

    def test_custom_routes_do_not_use_stock_service_precondition(self):
        r=Rig(self.image)
        r.call(self.layout['dispatch_fd'],0,CTX,code=base.CODE_WORDS,p2=DATA)
        self.assertEqual(r.responses()[0]['params'],[base.OK,*DATA_WORDS])
        r=Rig(self.image)
        self.assertEqual(r.call(self.layout['dispatch_ff_begin'],0,CTX,code=base.CODE_READ,p2=DATA,p3=16),1)
        self.assertEqual(r.responses(),[])
        self.assertEqual(r.call(self.layout['dispatch_ff_data'],0,CTX,code=base.CODE_READ,p2=DATA,p3=16),1)
        self.assertEqual(r.responses()[0]['params'][0],base.OK)

    def test_malformed_containers_keep_native_validation(self):
        for name,original in zip(('dispatch_fd','dispatch_ff_begin','dispatch_ff_data'),revision.PATCH_POINTS.values()):
            for length in (0,12,16,28,36,0xffffffff):
                r=Rig(self.image)
                def change_length(u,address,size,data):
                    u.mem_write(CTX,length.to_bytes(4,'little'))
                r.u.hook_add(UC_HOOK_CODE,change_length,begin=self.layout[name],end=self.layout[name])
                reached=[]
                def stock(u,address,size,data):
                    reached.append(True)
                    u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
                r.u.hook_add(UC_HOOK_CODE,stock,begin=original&~1,end=original&~1)
                r.call(self.layout[name],0,CTX,code=base.CODE_WORDS if name=='dispatch_fd' else base.CODE_READ,p2=MMIO,p3=16)
                self.assertEqual(reached,[True])
                self.assertEqual(r.mmio_reads,[])
                self.assertEqual(r.responses(),[])
                self.assertTrue(r.saved_ok and r.sp_ok)

    def test_photo_rejects_words_begin_and_data_before_source_access(self):
        for gate in (0,2):
            for stage,addr in (('words',MMIO),('read_begin',DATA),('read_data',DATA)):
                r=Rig(self.image,gate=gate)
                r.call(self.layout[stage],0,CTX,code=base.CODE_WORDS if stage=='words' else base.CODE_READ,p2=addr,p3=16)
                self.assertEqual(r.responses()[0]['params'][0],base.ERR_GATE)
                self.assertEqual(r.mmio_reads,[])
                self.assertFalse(any(x['name']=='data' for x in r.calls))
                self.assertTrue(r.saved_ok and r.sp_ok)

    def test_data_phase_revalidates_address_length_and_mode(self):
        for address,length in ((MMIO,16),(DATA,0),(DATA,base.MAX_LEN+1),(0xfffffff0,32)):
            r=Rig(self.image,gate=1)
            r.call(self.layout['read_data'],0,CTX,code=base.CODE_READ,p2=address,p3=length)
            self.assertEqual(r.responses()[0]['params'][0],base.ERR_PARAM)
            self.assertFalse(any(x['name']=='data' for x in r.calls))
            self.assertEqual(r.responses()[0]['mode'],1)

    def test_video_data_send_and_failure(self):
        for send_ok in (0,1):
            r=Rig(self.image,gate=1,send_ok=send_ok)
            result=r.call(self.layout['read_data'],0,CTX,code=base.CODE_READ,p2=DATA,p3=16)
            self.assertEqual(result,send_ok)
            self.assertEqual(r.responses()[0]['params'][0],base.OK if send_ok else base.ERR_SEND)
            self.assertEqual([x['regs'] for x in r.calls if x['name']=='data'],[[CTX,DATA,16,5000]])
            self.assertTrue(r.saved_ok and r.sp_ok)
            self.assertTrue(all(x['sp']%8==0 for x in r.calls))


if __name__=='__main__':
    unittest.main()
