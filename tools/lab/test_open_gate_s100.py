"""S100 FEE6: native write handler and dispatcher on a mapped register page; the ISP block itself is not modeled."""
import struct
import unittest
import build_open_gate_s100 as patch
import test_open_gate_s84 as t84

b=patch.b
s84=patch.s84
dbg=patch.dbg
IMAGE=b.ROOT/'output/open-gate-s100/EG1630V8.BIN'
stock_machine=t84.machine


def machine(image):
    u=stock_machine(image);u.mem_map(0x20068000,0x1000);u.mem_write(patch.BLOCK,bytes(0x100));return u


class S100(unittest.TestCase):
    def setUp(self):
        self.saved=t84.IMAGE,t84.machine;t84.IMAGE,t84.machine=IMAGE,machine

    def tearDown(self):t84.IMAGE,t84.machine=self.saved

    def run_fd(self,prm,gate=1):return t84.S84Write.run_fd(self,prm,gate)

    def test_exact_build(self):
        self.assertEqual(patch.build()[0],IMAGE.read_bytes())

    def test_writes_block_words(self):
        for addr in (patch.BLOCK,patch.BLOCK+0x84,patch.BLOCK+0xfc):
            sent,u=self.run_fd((patch.CODE,addr,0x10001000,0,0))
            self.assertEqual(sent,[(dbg.OK,addr,0x10001000,0,0)])
            self.assertEqual(struct.unpack('<I',u.mem_read(addr,4))[0],0x10001000)

    def test_refusals(self):
        for prm,gate,status in (((patch.CODE,patch.BLOCK,1,0,0),0,dbg.ERR_GATE),((patch.CODE,patch.BLOCK+2,1,0,0),1,dbg.ERR_PARAM),
                                ((patch.CODE,patch.BLOCK+0x100,1,0,0),1,dbg.ERR_PARAM),((patch.CODE,patch.BLOCK-4,1,0,0),1,dbg.ERR_PARAM),
                                ((patch.CODE,s84.P,1,0,0),1,dbg.ERR_PARAM)):
            self.assertEqual(self.run_fd(prm,gate)[0][0][0],status)

    def test_fee5_still_dispatched(self):
        sent,u=self.run_fd((0xfee5,s84.P,0x12345678,0,0))
        self.assertEqual(sent,[(dbg.OK,s84.P,0x12345678,0,0)])


if __name__=='__main__':unittest.main()
