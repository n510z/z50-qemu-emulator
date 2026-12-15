# SPDX-License-Identifier: GPL-2.0-or-later
"""S111 Ф6e (П3 residue): ONE 12-sensor-row gain-error pattern produces BOTH
residue periods through the two resizer steps used by the open-gate chain.

Camera facts [К]: S102/S108 files carry residues at coded periods 7.14 and
8.27 rows simultaneously; the residue is a ~0.4 % row-gain error (S98
analysis). Formula (E7 note): coded_period = 12 * (den/num) * 2160/2236.
  vertical 13/8 (S54 chain): 12*8/13 = 7.385 -> *2160/2236 = 7.134 (7.14 [К])
  fixed 7/5 path:            12*5/7  = 8.571 -> *2160/2236 = 8.279 (8.27 [К])

This test feeds a synthetic 12-row gain pattern through the polyphase engine
with (a) the STOCK camera 7/5 T2 record and (b) the camera-proven computed
13/8 design (tools/resizer_filter_model.design, the S51/S54 method) and
measures the output row-mean modulation period by autocorrelation. It
validates the MECHANISM (one cause -> two periods via two steps); it does
NOT identify which camera path carries the 7/5 step. The final 2236->2160
scale (factor 0.966) is not part of this engine, so the expected periods
here are the pre-scale values 12*den/num. [СИНТЕТИКА] input, camera
coefficients [К].
"""
import ctypes
import json
import struct
import sys
import unittest
from pathlib import Path

from blind_check_lab import load_c_models_lib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from resizer_filter_model import design  # noqa: E402

BASE = 1000


def pack_words(blob24):
    return [struct.unpack_from('<I', blob24, i)[0] for i in range(0, 24, 4)]


def phase_layout(block):
    taps = [len(p) for p in block['phases']] + [0] * (8 - len(block['phases']))
    words = [taps[0] | (taps[1] << 8) | (taps[2] << 16) | (taps[3] << 24),
             taps[4] | (taps[5] << 8) | (taps[6] << 16) | (taps[7] << 24)]
    coef = bytearray(24)
    at = 0
    for phase in block['phases']:
        for c in phase:
            coef[at] = c & 0xff
            at += 1
    assert at <= 24
    return words, bytes(coef)


def peak_period(row_means):
    """Dominant modulation period via the largest DFT magnitude bin.

    The joint input-pattern/resampler-grid cycle repeats every 12*den output
    rows (autocorrelation locks onto that full repeat: measured 60/96), while
    the camera-visible RIPPLE is the dominant harmonic inside that cycle --
    exactly what a banded-frequency measurement on the movie shows. Return
    (period, relative_magnitude)."""
    import math
    n = len(row_means)
    mean = sum(row_means) / n
    x = [v - mean for v in row_means]
    energy = math.sqrt(sum(v * v for v in x)) or 1.0
    best_k, best_m = 0, -1.0
    for k in range(2, n // 6):
        c = s = 0.0
        for i, v in enumerate(x):
            a = 2.0 * math.pi * k * i / n
            c += v * math.cos(a)
            s += v * math.sin(a)
        m = math.hypot(c, s)
        if m > best_m:
            best_m, best_k = m, k
    return n / best_k, best_m / (energy * n ** 0.5)


class TResiduePeriodMechanism(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        records = json.loads((ROOT / 'docs/reports/resizer-records.json')
                             .read_text(encoding='utf8'))
        # stock camera 7/5 record (out_w 4000, b 492 -- camera-verified pair)
        rec75 = next(r for r in records if r['camera'] == 'Z50'
                     and r['num'] == 7 and r['den'] == 5)
        p75, blocks75 = design(7, 5, rec75.get('c0', 0.3854))
        cls.cases = [
            dict(name='7/5 stock', num=7, den=5, b=rec75['b'], a=rec75['a'],
                 out_w=4000, phases=blocks75, expect=12 * 5 / 7,
                 camera_period=8.27),
            dict(name='13/8 computed (S54 method)', num=13, den=8, b=738, a=17,
                 out_w=3446, phases=design(13, 8, 0.3854)[1],
                 expect=12 * 8 / 13, camera_period=7.14),
        ]

    def _run(self, case, gain=1.004):
        lib = self.lib
        m = ctypes.c_void_p(lib.z50_v6_alloc())
        try:
            num, den, b = case['num'], case['den'], case['b']
            out_w = case['out_w']
            out_h = 2268
            need_rows = -(-out_h * num // den) + 16
            in_w = out_w
            # seed the sensor window like test_pixel_fidelity does (ch8 packet)
            packet = bytearray([0x81, 0, 0] + [0] * 21)
            struct.pack_into('<HH', packet, 13, 0, need_rows + 32)
            wire = (ctypes.c_uint8 * len(packet)).from_buffer_copy(packet)
            lib.z50_v6_send_sensor_packet(m, wire, len(wire))
            blocks = case['phases']
            words1, coef1 = phase_layout({'phases': blocks[0]})
            words2, coef2 = phase_layout({'phases': blocks[1]})
            regs = {
                0x20069d00: need_rows << 16,
                0x20069e78: need_rows << 16,
                0x20069e70: (out_w << 16) | in_w,
                0x20069ed4: out_h,
                0x20069ee8: (case['a'] << 16) | num,
                0x20069eec: (b << 16) | (den << 1),
                0x20069a08: (out_w * 12 + 7) // 8,
                0x20069e80: 0x00010000 | (den & 0xff) << 8,
            }
            regs[0x20069e84], regs[0x20069e88] = words1
            regs[0x20069eac], regs[0x20069eb0] = words2
            for i, w in enumerate(pack_words(coef1)):
                regs[0x20069e94 + 4 * i] = w
            for i, w in enumerate(pack_words(coef2)):
                regs[0x20069ebc + 4 * i] = w
            for addr, val in regs.items():
                lib.z50_v6_mmio_write(m, addr, 4, val)
            in_stride = in_w * 2
            src = (ctypes.c_uint8 * (in_stride * need_rows))()
            for y in range(need_rows):
                level = int(round(BASE * (gain if (y % 12) == 0 else 1.0)))
                for x in range(in_w):
                    struct.pack_into('<H', src, y * in_stride + 2 * x, level)
            out_stride = (out_w * 12 + 7) // 8
            dst = (ctypes.c_uint8 * (out_stride * out_h))()
            self.assertEqual(
                lib.z50_v6_process_buffer(m, src, len(src), in_stride,
                                          dst, len(dst)), 1)
            self.assertEqual(lib.z50_v6_get_u32(m, b'isp_failure'), 0,
                             'b-pair gate must accept the camera-verified pairs')
            row_means = []
            for y in range(out_h):
                row = bytes(dst[y * out_stride:(y + 1) * out_stride])
                packed = int.from_bytes(row, 'little')
                s = sum((packed >> (12 * x)) & 0xfff for x in range(0, out_w, 16))
                row_means.append(s / (out_w // 16))
            return row_means
        finally:
            lib.z50_v6_free(m)

    def test_one_pattern_two_periods(self):
        for case in self.cases:
            with self.subTest(step=case['name']):
                rows = self._run(case)
                period, r = peak_period(rows)
                self.assertAlmostEqual(
                    period, case['expect'], delta=0.4,
                    msg='period %.3f vs %.3f (mag=%.2f)' % (period, case['expect'], r))
                self.assertGreater(r, 0.05)
                # the camera number additionally includes the final
                # 2236->2160 scale (x0.966) which this engine does not model
                scaled = period * 2160 / 2236
                self.assertAlmostEqual(scaled, case['camera_period'], delta=0.4)


if __name__ == '__main__':
    unittest.main()
