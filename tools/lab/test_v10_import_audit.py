# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import struct
import tempfile
import unittest
from xml.etree import ElementTree as ET

from make_z50_svd import PERIPHERALS, build_svd
from eg_query import register_card
from read_s77_irq import decode
from test_usb_debug_host import Camera
from z50_debug import DebugClient


class ImportedEvidenceTests(unittest.TestCase):
    def test_svd_has_correct_native_filter_addresses_and_no_invented_cpu_reset(self):
        xml=build_svd({}, [], 'test-input')
        tree=ET.fromstring(xml)
        self.assertIsNone(tree.find('cpu'))
        self.assertEqual(tree.findall('.//resetValue'), [])
        regs={}
        for per in tree.findall('./peripherals/peripheral'):
            base=int(per.findtext('baseAddress'),0)
            extent=int(per.findtext('./addressBlock/size'),0)
            for reg in per.findall('./registers/register'):
                offset=int(reg.findtext('addressOffset'),0)
                self.assertTrue(0<=offset and offset+4<=extent)
                regs[(per.findtext('name'),reg.findtext('name'))]=base+offset
        self.assertEqual(regs['RESIZER','T1_COEF'],0x20069e08)
        self.assertEqual(regs['RESIZER','T1_TAIL'],0x20069e74)
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);(d/'z.svd').write_text(xml,encoding='utf8')
            (d/'w.json').write_text(json.dumps(dict(peripherals={},diag_ranges=[])))
            self.assertEqual(register_card(0x20069e08,d/'z.svd',d/'w.json')['register'],'T1_COEF')
            self.assertIsNone(register_card(0xdeadbeec,d/'z.svd',d/'w.json')['peripheral'])

    def test_irq_decoder_preserves_publication_and_capacity_uncertainty(self):
        before=bytearray(64);struct.pack_into('<I',before,0,0x5452564f)
        struct.pack_into('<I',before,0x34,2)
        log=bytearray(640)
        struct.pack_into('<4I',log,0,2<<24|1,0x8000,0x08dc03a0,0x08dc0386)
        struct.pack_into('<4I',log,16,0xcdcdcdcd,0,0,0)
        result=decode(before,log,before)
        self.assertTrue(result['stable_count'])
        self.assertTrue(result['entries'][-1]['potentially_partial'])
        self.assertEqual(result['entries'][0]['imp0']['tile_width'],928)
        self.assertEqual(result['hardware_fault_cause'],'unknown')
        for invalid in (bytes(64), bytes(63)):
            with self.assertRaises(ValueError):decode(invalid,log,before)
        struct.pack_into('<I',before,0x34,41)
        with self.assertRaises(ValueError):decode(before,log,before)

    def test_ram_via_words_avoids_bulk_and_checks_photo_gate(self):
        c=Camera();d=DebugClient(c);d.ram_via_words=True
        data=d.ram(0xc0001003,21)
        expected=(struct.pack('<4I',*range(0xc0001000,0xc0001010,4))+
                  struct.pack('<4I',*range(0xc0001010,0xc0001020,4)))[3:24]
        self.assertEqual(data,expected)
        self.assertFalse(any(op==0x94ff for op,_ in c.calls))
        c.mode=0
        with self.assertRaises(RuntimeError):d.ram(0xc0001000,16)


if __name__=='__main__':unittest.main()
