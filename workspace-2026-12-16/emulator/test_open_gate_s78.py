"""Execute S78 wrappers with preview, dual-job, disabled and full-log fixtures."""
import binascii
import struct
import unittest
from unittest.mock import patch
import test_open_gate_s73 as t73
import test_open_gate_s76 as t76
from test_open_gate_s77 import run,ROOT,STACK
import build_open_gate_s77 as s77
import build_open_gate_s78 as s78
import build_z50 as b

IMAGE=ROOT/'output/open-gate-s78/EG1630UK.BIN'


class S78Tests(unittest.TestCase):
    def test_gate_preserves_callback_state(self):
        for literal,(_,tag) in s77.LITERALS.items():
            for armed,dual,group,count,logged in (
                (1,0,0,0,False),(1,1,0,0,False),(1,0,1,0,False),
                (0,1,1,0,False),(1,1,1,3,True),(1,1,1,40,False)):
                with self.subTest(literal=literal,armed=armed,dual=dual,group=group,count=count):
                    regs,stack,(new_count,log),_=run(literal,armed,count,group,0x200004,IMAGE,dual)
                    expected=[0x2000+i for i in range(13)]+[STACK+0x8000,0x10111001]
                    expected[0:2]=[group,0x200004];regs[12]=expected[12]
                    self.assertEqual(regs,expected)
                    self.assertEqual(stack,bytes(((0x8000+i)*5)&255 for i in range(64)))
                    self.assertEqual(new_count,count+int(logged))
                    if logged:self.assertEqual(struct.unpack_from('<4I',log,count*16),(tag<<24|group,0x200004,0x08dc03a0,0x08dc0386))
                    else:self.assertEqual(log,bytes(len(log)))

    def test_saved_build_is_reproducible_and_only_three_literals_change(self):
        image,report=s78.build();self.assertEqual(image,IMAGE.read_bytes())
        self.assertEqual(binascii.crc_hqx(image,0),0)
        source=s78.SOURCE.read_bytes()
        changes={b.BASE+i for i in range(len(source)-2) if source[i]!=image[i]}
        self.assertTrue(changes);self.assertTrue(changes<={a+i for a in s77.LITERALS for i in range(4)})
        self.assertFalse(report['camera_verified']);self.assertFalse(report['open_gate_verified'])


class S78Filter(t73.S73Hook):
    def setUp(self):
        p=patch.object(t73,'S73',IMAGE);p.start();self.addCleanup(p.stop)


class S78Commands(t73.S73Write):
    def setUp(self):
        p=patch.object(t73,'S73',IMAGE);p.start();self.addCleanup(p.stop)


class S78Snapshot(t76.S76Snapshot):
    def setUp(self):
        p=patch.object(t76,'S76',IMAGE);p.start();self.addCleanup(p.stop)


if __name__=='__main__':unittest.main()
