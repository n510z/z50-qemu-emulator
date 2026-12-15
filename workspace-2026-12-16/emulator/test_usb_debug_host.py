# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/z50_usb'))
from z50_debug import DebugClient, acquire, in_range, WORD_RANGES, OK
from z50_ptp import PtpError


class Camera:
    def __init__(self,mode=1,gate=1,magic=0x53363944):
        self.mode,self.gate,self.magic = mode,gate,magic
        self.calls = []
        self.short = False

    def send(self,op,params):
        self.calls.append((op,params))
        assert op==0x94fd and len(params)==5
        if params[0]==0xfee1:
            return OK,(OK,self.magic,self.gate,0,0)
        assert params[0]==0xfee2
        if self.gate!=1:
            return OK,(0xa001,self.gate,params[1],0,0)
        return OK,(OK,*range(params[1],params[1]+16,4))

    def read(self,op,params):
        self.calls.append((op,params))
        if op==0x1015:
            return bytes([self.mode if params[0]==0xd1a6 else 0]),(OK,())
        assert op==0x94ff and params[0]==0xfee0 and len(params)==5
        if self.gate!=1:
            return b'',(OK,(0xa001,self.gate,params[1],0,0))
        address,n = params[1:3]
        data = (struct.pack('<4I',0xc0300000,0xc0400000,0,0) if address==0xc18faf48
                else bytes((i&255 for i in range(n))))
        return data[:-1] if self.short else data,(OK,(OK,0,0,0,0))


class DebugHostTests(unittest.TestCase):
    def test_exact_protocol_and_nested_response(self):
        c = Camera()
        d = DebugClient(c)
        self.assertEqual(d.probe()['gate_setting'],'0x2100')
        self.assertEqual(struct.unpack('<4I',d.words(0x20061230)),tuple(range(0x20061230,0x20061240,4)))
        self.assertEqual(d.ram(0xc0001000,32),bytes(range(32)))
        self.assertEqual([p for op,p in c.calls if op==0x94ff],[(0xfee0,0xc0001000,32,0,0)])
        self.assertTrue(all(op in (0x94fd,0x94ff,0x1015) for op,p in c.calls))

    def test_photo_mode_never_issues_memory_request(self):
        c = Camera(mode=0)
        for fn,args in ((DebugClient(c).words,(0x20061230,)),(DebugClient(c).ram,(0xc0001000,16))):
            with self.assertRaisesRegex(RuntimeError,'movie mode required'):
                fn(*args)
        self.assertFalse(any(p[0] in (0xfee0,0xfee2) for op,p in c.calls))

    def test_gate_failure_is_not_outer_ptp_success(self):
        with self.assertRaises(PtpError) as caught:
            DebugClient(Camera(gate=0)).words(0x20061230)
        self.assertEqual(caught.exception.code,0xa001)

    def test_unknown_identity_and_short_transfer_stop_without_retry(self):
        with self.assertRaisesRegex(ValueError,'identity'):
            DebugClient(Camera(magic=0)).probe()
        c = Camera(); c.short=True
        with self.assertRaisesRegex(ValueError,'Short camera read'):
            DebugClient(c).ram(0xc0001000,16)
        self.assertEqual(sum(op==0x94ff for op,p in c.calls),1)

    def test_invalid_ranges_never_reach_transport(self):
        c = Camera(); d = DebugClient(c)
        for addr in (0x20061231,0x24070000,0x2006fff4,0xfffffff0,-1):
            with self.assertRaises(ValueError):
                d.words(addr)
        for addr,n in ((0x20061230,16),(0xc0001000,0),(0xc0001000,0x8001),(0xfffffff0,32)):
            with self.assertRaises(ValueError):
                d.ram(addr,n)
        self.assertEqual(c.calls,[])
        self.assertFalse(in_range(0xffffffff,2,WORD_RANGES))

    def test_calibration_resolves_only_documented_pointers(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            report = {}
            c = Camera(magic=0x53373052)
            acquire(DebugClient(c),folder,'calibration',report)
            self.assertEqual(report['outcome'],'captured')
            self.assertEqual((folder/'sensor_modes_24.bin').stat().st_size,24*0x50)
            # Full 8-block set enabled since S111 (all request types, S46 layout)
            for name in ('calibration_req0_2','calibration_req1','calibration_req3',
                         'calibration_req4_9','calibration_req5','calibration_req6',
                         'calibration_req7','calibration_req8'):
                self.assertEqual((folder/f'{name}.bin').stat().st_size,0x5860, name)
            self.assertFalse(report['snapshot_atomic'])
            # modes at blob+0x8d0 (S22), calibration at blob2 + request offsets (S46)
            self.assertEqual([p[1] for op,p in c.calls if op==0x94ff],
                             [0xc18faf48,0xc03008d0,
                              0xc04ae3c0,0xc04b3c20,0xc04b9480,0xc04bece0,
                              0xc04c4540,0xc04c9da0,0xc04cf600,0xc04d4e60])

    def test_mode_rechecked_between_transactions(self):
        c = Camera(); d = DebugClient(c)
        d.words(0x20061230)
        c.mode=0
        with self.assertRaises(RuntimeError):
            d.words(0x20061240)
        self.assertEqual(sum(op==0x94fd and p[0]==0xfee2 for op,p in c.calls),1)


if __name__=='__main__':
    unittest.main()
