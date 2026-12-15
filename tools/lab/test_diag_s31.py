# SPDX-License-Identifier: GPL-3.0-or-later
"""S31-diag build, decoder, photo-mode static gate, cache-contract and MMIO-trace parsers.

Native kernel/FAT: reports/diag-s31-native-mutate.json; photo boot: reports/photo-safety-s31.json.
"""
from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
sys.path.insert(0, str(ROOT/'emulator'))
import build_z50 as b
import build_diag_s20 as s20
import build_diag_s31 as s31
import read_diag_s31
from diag_task_probe import cache_contract
from photo_safety_probe import static_check
from capture_mmio_trace import summarize

SAVED = ROOT/'output/diag-s31/EG1630T0.BIN'


class DiagS31(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.report = s31.build(s31.SOURCE.read_bytes())

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())

    def test_wrapper_and_spawner_equal_hardware_run_s30(self):
        s30 = (ROOT/'output/diag-s30/EG1630SZ.BIN').read_bytes()
        w = s20.WRAP_AT - b.BASE
        self.assertEqual(self.raw[w:w+s20.WRAP_SIZE], s30[w:w+s20.WRAP_SIZE])
        at = int(self.report['layout']['logger'], 16) - b.BASE
        self.assertEqual(self.raw[at:at+0x2a], s30[at:at+0x2a])

    def test_photo_static_gate(self):
        st = static_check(self.raw, self.report)
        self.assertEqual(st['changed_outside_wrapper'], [])
        self.assertTrue(st['gate_before_logger'])

    def test_layout(self):
        self.assertLess(s31.TOTAL, 0x45000)

    def test_decoder(self):
        lay = self.report['log_layout']
        raw = bytearray(lay['total_bytes'])
        struct.pack_into('<8I', raw, 0, 0x35534c57, 0x1010c, 30, 650, lay['snap_bytes'], 0x32, 30, lay['total_bytes'])
        for i in range(30):
            at = 0x40 + i*lay['snap_bytes']
            struct.pack_into('<I', raw, at, i)
            struct.pack_into('<13I', raw, at + lay['entries_at'] + 0x27*13*4,
                             0x20, 0x89e4d800, 0x400000, 0x100000, 0, 2, 0, 0, 0, 0, 0, 1, 0)
            fp = at + lay['fingerprints_at'] + (0x27*4*2)*16
            raw[fp:fp+16] = bytes([0xaa])*16                      # slot 0 start: fill, static
            raw[fp+16*2:fp+16*3] = bytes([(i % 5)+1])*16          # slot 1 start: written
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'WHP1.BIN'
            p.write_bytes(raw)
            res = read_diag_s31.decode(p, lay)
        self.assertEqual(res['live_ids'], ['0x27'])
        slots = {(x['slot'], x['where']): x for x in res['pools'][0]['slots']}
        self.assertTrue(slots[(0, 'slot start')]['fill_pattern'])
        self.assertEqual(slots[(0, 'slot start')]['writes'], 0)
        self.assertEqual(slots[(1, 'slot start')]['writes'], 29)

    def test_cache_contract(self):
        man = dict(log_layout=dict(total_bytes=0x1000))
        malloc = dict(stage='payload call returned', returned_from='0x10172348', r0='0xc2000000')
        write = dict(stage='payload call', target='0x102924fa', r0='0x5', r1='0xc2000000')
        clean = dict(stage='payload call', target='0x101db010', r0='0xc2000000', r1='0x1000')
        self.assertTrue(cache_contract([malloc, write], man)['violation'])
        self.assertFalse(cache_contract([malloc, clean, write], man)['violation'])

    def test_mmio_summary(self):
        log = ('Z50_CAPTURE_TRACE W 0x20022000 value=0x00000001 pc=0x1005a048 lr=0x10053083\n'
               'Z50_CAPTURE_TRACE W 0x20022004 value=0x00000002 pc=0x1005a048\n'
               'Z50_CAPTURE_POLL addr=0x20022300 pc=0x100208e0 lr=0x10020845 repeats>=1000\n')
        s = summarize(log)
        self.assertEqual(s['write_count'], 2)
        self.assertEqual(s['polls'], [dict(addr='0x20022300', pc='0x100208e0', lr='0x10020845')])
        self.assertEqual(s['top_sites'][0]['pc'], '0x1005a048')


if __name__ == '__main__':
    unittest.main()
