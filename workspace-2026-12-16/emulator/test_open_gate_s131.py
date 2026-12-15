# SPDX-License-Identifier: GPL-3.0-or-later
"""S131 verification: S128 with the T1 5/3 cycle stored twice (P 6, S 20).

  1. Exact rebuild; the only bytes that differ from S128 lie in the two T1 type 8 blocks and its tail.
  2. Native T1 writer 0x10115578 in Unicorn: the registers receive the record blocks verbatim,
     0x20069e70 = 3360 << 16 | 5600, 0x20069e74 = a 10 / 8 / S 20.
  3. A slot-sequenced model of the engine (one slot per same-colour input, taps under the phase mask,
     output on the end marker, block 2 started a - 8 inputs after block 1) gives bit-identical lines for
     the S128 and S131 records: same filter, same output count, only the cycle length differs.
  4. Nikon envelope: every stock T1 record has S >= 12 and S >= a + 2; S128's record does not, S131's
     does. The stock 4/3 record is itself a doubled 3-phase cycle.
  5. pipeline_v9 and the downstream contract equal S128; FHD and photo equal S126.
The engine rule is inferred from Nikon's tables and the S128 stripe period. Camera behaviour is NOT
proven by any of this.
"""
import binascii
import random
import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'tools'), str(ROOT / 'tools/z50_usb')]
import build_z50 as b  # noqa: E402
import build_open_gate_s73 as s73  # noqa: E402
import build_open_gate_s131 as s131  # noqa: E402
from downstream_contract_lab import inspect  # noqa: E402
from pipeline_v9 import inspect_firmware  # noqa: E402
from z50_native import Context  # noqa: E402

S131 = ROOT / 'output/open-gate-s131' / s131.OUT_NAME
S128 = ROOT / 'output/open-gate-s128/EG1630W1.BIN'
S126 = ROOT / 'output/open-gate-s126/EG1630VZ.BIN'
T1 = s131.T1


def record(image, at=T1):
    return image[at - b.BASE:at - b.BASE + 0x178]


def t1_registers(image):
    c = Context(image)
    c.map(0x20069000, 0x1000); c.map(s73.OVR, s73.OVR_LEN)
    c.call(0x10115578, (1, T1 + 0xd0))
    return lambda a, n: bytes(c.u.mem_read(a, n))


def engine(rec, line):
    """Same-colour samples through both T1 blocks; outputs interleaved even/odd as the engine emits them."""
    _, span, a = s131.envelope(rec)
    outs = []
    for at, start in zip(s131.BLOCKS, (0, a - 8)):
        masks = struct.unpack_from('<7I', rec, at)
        ends = struct.unpack_from('<7I', rec, at + 0x1c)
        coef = rec[at + 0x38:at + 0x50]
        acc, block = 0, []
        for i, x in enumerate(line[start:]):
            slot = i % span
            if any(m >> slot & 1 for m in masks):
                acc += x*coef[slot]
            if any(e >> slot & 1 for e in ends):
                block.append(acc)
                acc = 0
        outs.append(block)
    n = min(len(outs[0]), len(outs[1]))
    return [v for pair in zip(outs[0][:n], outs[1][:n]) for v in pair]


class OpenGateS131Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img = S131.read_bytes()
        cls.s128 = S128.read_bytes()
        cls.s126 = S126.read_bytes()

    def test_rebuild_and_only_t1_blocks_change(self):
        rebuilt, report = s131.build()
        self.assertEqual(rebuilt, self.img)
        self.assertEqual(report['sha256'], b.sha(self.img))
        self.assertEqual(binascii.crc_hqx(self.img, 0), 0)
        self.assertEqual(len(self.img), len(self.s128))
        changed = {b.BASE + i for i in range(len(self.img) - 2) if self.img[i] != self.s128[i]}
        allowed = set(range(T1 + 0xd0, T1 + 0x170)) | {T1 + 0x176}
        self.assertTrue(changed and changed <= allowed, sorted(hex(x) for x in changed - allowed))
        self.assertEqual(changed, {int(e['address'], 16) for e in report['edits']})
        self.assertEqual(struct.unpack_from('<2H', record(self.img), 0x170), (3360, 5600))
        self.assertEqual(record(self.img)[:0xd0], record(self.s128)[:0xd0])

    def test_record_is_the_s128_cycle_twice(self):
        for at in s131.BLOCKS:
            taps, coef = s131.parse_block(record(self.s128), at)
            taps2, coef2 = s131.parse_block(record(self.img), at)
            self.assertEqual((taps2, coef2), (taps*2, coef*2))
        self.assertEqual(s131.parse_block(record(self.img), 0xd0)[0], [4, 3, 3, 4, 3, 3])
        self.assertEqual(s131.parse_block(record(self.img), 0x120)[0], [3, 4, 3, 3, 4, 3])
        self.assertEqual(s131.envelope(record(self.img)), (6, 20, 10))
        self.assertEqual(s131.envelope(record(self.s128)), (3, 10, 10))

    def test_native_writer_registers(self):
        for image, span in ((self.img, 20), (self.s128, 10), (self.s126, 13)):
            r, rec = t1_registers(image), record(image)
            self.assertEqual(r(0x20069dd0, 0xa0), rec[0xd0:0x170])       # masks, ends, coefficients x 2 blocks
            self.assertEqual(struct.unpack('<I', r(0x20069e74, 4))[0], 10 << 16 | 8 << 8 | span)
        r = t1_registers(self.img)
        self.assertEqual(struct.unpack('<I', r(0x20069e70, 4))[0], 3360 << 16 | 5600)
        self.assertEqual(struct.unpack('<7I', r(0x20069dd0, 28)), (0xf, 0x70, 0x380, 0x3c00, 0x1c000, 0xe0000, 0))
        self.assertEqual(struct.unpack('<7I', r(0x20069dec, 28)), (0x8, 0x40, 0x200, 0x2000, 0x10000, 0x80000, 0))

    def test_engine_model_output_identical_to_s128(self):
        rng = random.Random(131)
        line = [rng.randrange(4096) for _ in range(2800)]
        old, new = engine(record(self.s128), line), engine(record(self.img), line)
        self.assertEqual(old, new)
        self.assertGreaterEqual(len(new), 1676)                # 2800 * 3/5 = 1680 per colour, minus the edges
        flat = engine(record(self.img), [1000]*2800)
        self.assertEqual(set(flat), {128000})                   # unit gain in every phase
        # the same model: Nikon's doubled 4/3 equals its own half cycle
        r43 = record(self.img, 0x1136c87c)
        half = bytearray(r43)
        for at in s131.BLOCKS:
            taps, coef = s131.parse_block(r43, at)
            half[at:at + 0x50] = s131.s62.t1_block(taps[:3], coef[:len(coef)//2])
        half[0x176] = 8
        self.assertEqual(engine(bytes(half), line), engine(r43, line))

    def test_nikon_envelope(self):
        rows = s131.nikon_rule(self.img)
        self.assertGreaterEqual(len(rows), 4)
        self.assertEqual({(P, S, a) for _, P, S, a in rows}, {(2, 16, 12), (6, 16, 9), (3, 18, 11)})
        self.assertEqual(s131.envelope(record(b.ROOT.joinpath('firmware/extracted/z50-eg-stock.bin').read_bytes())),
                         (5, 14, 10))
        ok = lambda P, S, a: S >= s131.MIN_SPAN and S >= a + 2  # noqa: E731
        self.assertFalse(ok(*s131.envelope(record(self.s128))))
        self.assertTrue(ok(*s131.envelope(record(self.img))))
        self.assertTrue(ok(*s131.envelope(record(self.s126))))   # camera-proven 13/8: P 4, S 13

    def test_pipeline_and_downstream_equal_s128(self):
        new, old = inspect_firmware(self.img, '4k_record'), inspect_firmware(self.s128, '4k_record')
        self.assertEqual((new['producer_size'], new['stage_producer_size']), ([3360, 2268], [4000, 2268]))
        self.assertEqual((new['isp_failure'], new['contracts'], new['prediction']), (0, [], 'no_stall_in_executed_stages'))
        for k in ('producer_size', 'stage_producer_size', 'contracts', 'prediction', 'isp_failure'):
            self.assertEqual(new.get(k), old.get(k), k)
        down, ref = inspect(self.img), inspect(self.s128)
        self.assertEqual({k: v for k, v in down.items() if k != 'sha256'},
                         {k: v for k, v in ref.items() if k != 'sha256'})
        self.assertEqual((down['quarter'], down['eighth'], down['hazards']), ([1000, 567, 4512], [500, 284, 1504], []))
        for mode in ('fhd_record', 'photo_lv'):
            a, ref = inspect_firmware(self.img, mode), inspect_firmware(self.s126, mode)
            for k in ('producer_size', 'stage_producer_size', 'contracts', 'prediction', 'isp_failure'):
                self.assertEqual(a.get(k), ref.get(k), (mode, k))


if __name__ == '__main__':
    unittest.main()
