"""S101: native 0x1011643a and mode record hook, unarmed against armed; the ISP and encoder are not modeled."""
import struct
import unittest
import unicorn.arm_const as rc
from unicorn import UC_HOOK_MEM_WRITE
import build_open_gate_s101 as patch
from z50_native import Context

b=patch.b
s84=patch.s84
IMAGE=b.ROOT/'output/open-gate-s101/EG1630V9.BIN'
STRUCT=0xc2a00000


def run_struct(image,armed,entries=()):
    c=Context(image);c.map(s84.P,0x1000);c.write(s84.P,bytes(0x1000));c.map(STRUCT,0x1000);c.map(0x2006b000,0x1000)
    c.write(STRUCT,bytes((i*3+1)&255 for i in range(0x80)))
    c.word(s84.P,s84.P_MAGIC if armed else 0);c.word(s84.P+patch.COUNT,len(entries))
    for i,(o,w,v) in enumerate(entries):c.write(s84.P+patch.ENTRIES+8*i,struct.pack('<HHI',o,w,v))
    writes=[]
    def mem(u,access,addr,size,value,data):
        if 0x2006b000<=addr<0x2006c000:writes.append((addr,value))
    c.u.hook_add(UC_HOOK_MEM_WRITE,mem)
    c.call(patch.STRUCT_FN,(0,STRUCT))
    return c,writes


class S101(unittest.TestCase):
    def setUp(self):self.image=IMAGE.read_bytes();self.src=patch.SOURCE.read_bytes()

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],self.image)

    def test_unarmed_equals_s100(self):
        self.assertEqual(run_struct(self.image,False)[1],run_struct(self.src,False)[1])
        self.assertEqual(run_struct(self.image,True)[1],run_struct(self.src,False)[1])

    def test_override_changes_only_named_registers(self):
        stock=dict(run_struct(self.src,False)[1])
        c,w=run_struct(self.image,True,[(0x1a,2,600),(0x1c,4,0x42),(0x44,2,0)])
        w=dict(w);diff={hex(k) for k in w if w[k]!=stock.get(k)}
        self.assertEqual(w[0x2006b370],600);self.assertEqual(w[0x2006b374],0x42)
        self.assertLessEqual(diff,{'0x2006b370','0x2006b374','0x2006b398'})
        self.assertEqual(c.read_word(s84.P+patch.STRUCT_HITS),1)

    def test_source_struct_untouched(self):
        c,_=run_struct(self.image,True,[(0x1a,2,600)])
        self.assertEqual(bytes(c.u.mem_read(STRUCT,0x80)),bytes((i*3+1)&255 for i in range(0x80)))

    def test_mode_stub_bytes(self):
        old=struct.unpack_from('<I',self.src,patch.MODE_LIT-b.BASE)[0]
        new=struct.unpack_from('<I',self.image,patch.MODE_LIT-b.BASE)[0]
        self.assertNotEqual(old,new);self.assertTrue(new&1)
        self.assertEqual(struct.unpack_from('<I',self.image,patch.MODE_LIT-b.BASE+4),struct.unpack_from('<I',self.src,patch.MODE_LIT-b.BASE+4))


if __name__=='__main__':unittest.main()
