"""Native patched writer, original validators and scaler; MMIO is a register fixture.

These tests prove control flow and isolation, not the physical LCD image.
"""
import binascii
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import build_open_gate_s132 as s
from z50_native import Context, RAM
from unicorn import UC_HOOK_MEM_WRITE, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_PC


class LCD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image, cls.manifest = s.build()

    def context(self, width=720, stride=768, instance=0x4000, recording=True, movie=True):
        c=Context(self.image)
        c.map(0x20140000,0xc000);c.map(0x20069000,0x1000)
        c.write(RAM,struct.pack('<2I',0x143,instance))
        desc=bytearray(28);desc[0]=4;desc[3]=3
        struct.pack_into('<6H',desc,8,width,480,stride,stride,0,0)
        c.write(RAM+0x100,desc)
        c.word(0x20069e70,0xd2015e0 if recording else 0x57815e0)
        c.word(0x20069e7c,0xfa00000 if recording else 0x5780000)
        for a,v in ((0x20144400,0),(0x20144404,0x101),(0x20144408,0x101)):
            c.word(a,v)
        writes=[]
        def trace(u,access,address,size,value,data):
            if address<0x50000000:writes.append((address,size,value))
        c.u.hook_add(UC_HOOK_MEM_WRITE,trace)
        # This one getter is an explicit photo/movie input fixture. The display
        # writer, validators, restoration and scale programming execute natively.
        def setting(u,address,size,data):
            if address==0x10172412:
                self.assertEqual(u.reg_read(UC_ARM_REG_R0),0x158e)
                u.reg_write(UC_ARM_REG_R0,int(movie))
                u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
        c.u.hook_add(UC_HOOK_CODE,setting)
        return c,bytes(desc),writes

    def call(self,c):
        return c.call(s.HOOK,(RAM,RAM+0x100))

    def test_record_crop_scale_and_no_input_mutation(self):
        c,desc,writes=self.context()
        for _ in range(3):
            self.assertEqual(self.call(c),0)
            self.assertEqual(bytes(c.u.mem_read(RAM+0x100,28)),desc)
            self.assertEqual(c.read_word(0x20144204),(480<<16)|600)
            self.assertEqual(c.read_word(0x20144240),768)
            self.assertEqual(c.read_word(0x20144400),1)
            self.assertEqual(c.read_word(0x20144404),0x506)
            self.assertEqual(c.read_word(0x20144408),0x101)
        allowed={0x20144200,0x20144204,0x20144240,0x20144250,0x20144600,
                 0x20144604,0x2014440c,0x20144400,0x20144404,0x20144408}
        self.assertTrue(all(a in allowed and n==4 for a,n,v in writes))

    def test_stop_restores_default_scaler(self):
        c,_,_=self.context();self.call(c)
        c.word(0x20069e70,0x57815e0);c.word(0x20069e7c,0x5780000)
        self.assertEqual(self.call(c),0)
        self.assertEqual(c.read_word(0x20144204),(480<<16)|720)
        self.assertEqual(c.read_word(0x20144400),0)
        self.assertEqual(c.read_word(0x20144404),0x101)

    def test_preview_and_other_geometries_passthrough(self):
        for kw in (dict(recording=False),dict(movie=False),dict(width=640),dict(stride=800),dict(instance=0)):
            with self.subTest(kw=kw):
                c,desc,writes=self.context(**kw)
                self.assertEqual(self.call(c),0)
                reg=0x20140204+kw.get('instance',0x4000)
                self.assertEqual(c.read_word(reg),(480<<16)|kw.get('width',720))
                self.assertFalse(any(a in (0x20144400,0x20144404,0x20144408) for a,_,_ in writes))

    def test_existing_custom_scale_is_not_overwritten(self):
        c,_,writes=self.context();c.word(0x20144404,0x302)
        writes.clear();self.call(c)
        self.assertEqual(c.read_word(0x20144204),(480<<16)|720)
        self.assertEqual(c.read_word(0x20144404),0x302)

    def test_rejected_descriptor_never_writes_hardware(self):
        c,_,writes=self.context(stride=767)
        self.assertEqual(self.call(c),1)
        self.assertEqual(writes,[])

    def test_only_source_writer_and_append_changed(self):
        original=s.SOURCE.read_bytes()
        differences={i+s.b.BASE for i in range(len(original)-2) if original[i]!=self.image[i]}
        self.assertTrue(differences <= set(range(s.HOOK,s.RESUME)))
        self.assertEqual(binascii.crc_hqx(self.image,0),0)
        s.s127.check_width(self.image,3216)


if __name__=='__main__':unittest.main()
