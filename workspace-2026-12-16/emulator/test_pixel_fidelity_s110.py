# SPDX-License-Identifier: GPL-2.0-or-later
"""S110 ЭМ-6: pixel-level fidelity of the resizer engine vs camera data.

1. Constant preservation through REAL camera polyphase coefficients:
   every Z50 T2 record whose (out_w, b) pair is camera-verified in the
   acceptance table is loaded into the model exactly as the firmware
   writer lays it out (tap counts + /128 coefficients, both Bayer parities)
   and fed a CONSTANT 12-bit image. A normalized polyphase filter
   (each phase sums to 128/128) must reproduce the constant EXACTLY --
   any deviation is an engine arithmetic error.

2. Camera-state geometry replay: all six live S70R USB states
   (4K/1080p x preview/record) are written word-by-word into the model;
   reads must return the camera values and the b-pair gate must accept
   every state's own (out_w, b) combination.
"""
import ctypes
import json
import struct
import unittest
from pathlib import Path

from blind_check_lab import load_c_models_lib

ROOT = Path(__file__).resolve().parents[1]
CONST = 1000


def pack_words(blob24):
    return [struct.unpack_from('<I', blob24, i)[0] for i in range(0, 24, 4)]


def phase_layout(block):
    """Camera block -> (2 words of 8 BYTE tap counts, 24-byte coefficient blob).

    The model (and the T2 record layout +0x1c) packs tap counts as eight
    bytes in two consecutive words, NOT u16s."""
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


class CameraFilterFidelity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        records = json.loads((ROOT / 'docs/reports/resizer-records.json')
                             .read_text(encoding='utf8'))
        # only camera-verified (out_w, b) pairs pass the acceptance table
        cls.z50 = [r for r in records
                   if r['camera'] == 'Z50' and r['out_w'] == 4000
                   and 280 <= r['b'] <= 506]

    def test_z50_records_present(self):
        self.assertGreaterEqual(len(self.z50), 1)

    def test_constant_preserved_by_camera_coefficients(self):
        for rec in self.z50:
            with self.subTest(record=rec['address'], step=f"{rec['num']}/{rec['den']}"):
                m = ctypes.c_void_p(self.lib.z50_v6_alloc())
                try:
                    self._run_constant(m, rec)
                finally:
                    self.lib.z50_v6_free(m)

    def _run_constant(self, m, rec):
        lib = self.lib
        # seed the sensor window like the identity test does (ch8 packet)
        packet = bytearray([0x81, 0, 0] + [0] * 21)
        # full physical window: the arithmetic test feeds every row the
        # filter window touches (the record's in_h is the camera crop)
        struct.pack_into('<HH', packet, 13, 0, max(rec['in_h'], 3728))
        wire = (ctypes.c_uint8 * len(packet)).from_buffer_copy(packet)
        lib.z50_v6_send_sensor_packet(m, wire, len(wire))
        num, den, b = rec['num'], rec['den'], rec['b']
        out_w, out_h, in_h = rec['out_w'], rec['out_h'], rec['in_h']
        max_taps = max(max(rec['block1']['taps']), max(rec['block2']['taps']))
        need_rows = -(-out_h * num // den) + max_taps - 1
        # note: the conservative Э4 extent formula exceeds the camera's own
        # in_h for 7/5 (3178 vs 3174); the engine is fed as many rows as the
        # filter needs, which is what the hardware tap window requires.
        in_h = need_rows
        in_w = out_w                               # isolate the VERTICAL filter
        out_stride = (out_w * 12 + 7) // 8
        in_stride = in_w * 2

        taps1, coef1 = phase_layout(rec['block1'])
        taps2, coef2 = phase_layout(rec['block2'])
        regs = {
            0x20069d00: need_rows << 16,
            0x20069e78: need_rows << 16,
            0x20069e70: (out_w << 16) | in_w,
            0x20069ed4: out_h,
            0x20069ee8: (rec['a'] << 16) | num,
            0x20069eec: (b << 16) | (den << 1),   # model/camera layout: den<<1 | flag
            0x20069a08: out_stride,
            0x20069e80: 0x00010000 | (den & 0xff) << 8,   # phase setup shape
        }
        # tap counts: 8 u16 per parity bank
        regs[0x20069e84], regs[0x20069e88] = taps1
        regs[0x20069eac], regs[0x20069eb0] = taps2
        for i, w in enumerate(pack_words(coef1)):
            regs[0x20069e94 + 4 * i] = w
        for i, w in enumerate(pack_words(coef2)):
            regs[0x20069ebc + 4 * i] = w
        for addr, val in regs.items():
            lib.z50_v6_mmio_write(m, addr, 4, val)

        src = (ctypes.c_uint8 * (in_stride * need_rows))()
        for y in range(need_rows):
            for x in range(in_w):
                struct.pack_into('<H', src, y * in_stride + 2 * x, CONST)
        need = out_stride * out_h
        dst = (ctypes.c_uint8 * need)()
        self.assertEqual(lib.z50_v6_process_buffer(m, src, len(src), in_stride, dst, need), 1)
        self.assertEqual(lib.z50_v6_get_u32(m, b'isp_failure'), 0)
        worst = 0
        for y in range(out_h):
            row = bytes(dst[y * out_stride:(y + 1) * out_stride])
            packed = int.from_bytes(row, 'little')
            for x in range(out_w):
                v = (packed >> (12 * x)) & 0xfff
                worst = max(worst, abs(v - CONST))
        self.assertEqual(worst, 0, 'constant must pass through normalized camera filters')


class CameraStateReplay(unittest.TestCase):
    """All six live S70R USB states replay into the model word-by-word."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.data = json.loads((ROOT / 'emulator/hardware-inputs/live-usb-s70r.json')
                              .read_text(encoding='utf8'))
        cls.model_addrs = [a for a in
                           cls.data['states']['4k30_record']['words']
                           if a.startswith('0x20069')]

    def test_all_states_retained_and_accepted(self):
        for name, state in self.data['states'].items():
            with self.subTest(state=name):
                m = ctypes.c_void_p(self.lib.z50_v6_alloc())
                try:
                    words = {a: int(v, 16) if isinstance(v, str) else v
                             for a, v in state['words'].items()}
                    for addr_s, value in words.items():
                        if addr_s.startswith('0x20069'):
                            self.lib.z50_v6_mmio_write(
                                m, int(addr_s, 16), 4, value)
                    # readback only for addresses the resizer model claims
                    retained = [a for a in words if a.startswith(('0x20069d0', '0x20069e'))
                                or a in ('0x20069a08', '0x20069ed0', '0x20069ed4',
                                         '0x20069ed8', '0x20069edc', '0x20069ee0',
                                         '0x20069ee4', '0x20069ee8', '0x20069eec')]
                    for addr_s in retained:
                        got = self.lib.z50_v6_mmio_read(m, int(addr_s, 16), 4)
                        self.assertEqual(got, words[addr_s], addr_s)
                    # b-pair acceptance: measured pairs accepted, unmeasured
                    # widths honestly unknown (-1), never silently accepted
                    out_w = words['0x20069e70'] >> 16
                    b = words['0x20069eec'] >> 16
                    interior = ctypes.c_bool()
                    verdict = self.lib.z50_v6_isp_b_window_export(out_w, b, ctypes.byref(interior))
                    if out_w == 4000:
                        self.assertEqual(verdict, 1, f'state {name}: ({out_w},{b}) refused')
                    else:
                        self.assertEqual(verdict, -1, f'state {name}: ({out_w},{b}) not "unknown"')
                finally:
                    self.lib.z50_v6_free(m)


if __name__ == '__main__':
    unittest.main()
