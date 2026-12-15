# SPDX-License-Identifier: GPL-3.0-or-later
"""S35: request 5 (4K) takes the sensor setting block of request 9 (mode 21); everything else unchanged."""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b
import build_open_gate_s35 as s35

SAVED = ROOT/'output/open-gate-s35/EG1630T6.BIN'


def block_offsets(raw):
    """Decode 0x1011b69a's tbb: request -> blob offset (ldr r0,[pc,#imm] at the target)."""
    tbb = raw[s35.TBB-b.BASE:s35.TBB-b.BASE+10]
    out = {}
    for req, x in enumerate(tbb):
        target = s35.TBB + 2*x
        ins = struct.unpack_from('<H', raw, target-b.BASE)[0]
        if ins >> 11 != 0b01001:          # ldr rX,[pc,#imm8*4]
            out[req] = None
            continue
        lit = ((target+4) & ~3) + (ins & 0xff)*4
        out[req] = struct.unpack_from('<I', raw, lit-b.BASE)[0]
    return out


class OpenGateS35(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = s35.SOURCE.read_bytes()
        cls.raw, cls.report = s35.build(cls.source)

    def test_rebuild_matches_saved(self):
        self.assertEqual(self.raw, SAVED.read_bytes())

    def test_only_request_5_block_changes(self):
        before, after = block_offsets(self.source), block_offsets(self.raw)
        self.assertEqual(before[5], 0xc4540)
        self.assertEqual(after[5], 0xbece0)
        self.assertEqual(after[5], before[9])
        self.assertEqual(after[5], before[4])
        for req in range(10):
            if req != 5:
                self.assertEqual(after[req], before[req], req)

    def test_single_byte_diff(self):
        diff = [i for i in range(len(self.source)-2) if self.raw[i] != self.source[i]]
        self.assertEqual([d+b.BASE for d in diff], [s35.TBB+s35.REQUEST])


if __name__ == '__main__':
    unittest.main()
