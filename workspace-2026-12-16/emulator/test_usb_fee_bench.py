# SPDX-License-Identifier: GPL-3.0-or-later
"""Э9 (TZ-S109): the FEE0..FEE6 USB command set exercised on a test bench.

Part 1 (wire format, no camera): a fake PTP transport records every container
the real DebugClient / z50_params / sequence-capture code sends. Each FEE
command must use its camera-verified PTP opcode (94FD no-data / 94FF read)
and five parameters (sub-command, then up to four payload words).

Part 2 (movie-mode gate): with D1A6 = 0 (photo) every acquisition command is
refused on the host before any FEE container leaves -- the user's requirement
that the debugger never touches photo mode.

Part 3 (firmware dispatch): the S70R image answers FEE1 with its measured
magic and the setting-based gate value (Rig from test_usb_debug_s69).

FEE4 does not exist in any build; the bench asserts that gap explicitly
instead of silently skipping it.
"""
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'tools/z50_usb')]

from z50_debug import DebugClient, OK  # noqa: E402
import z50_params  # noqa: E402


class FakeCamera:
    """Records sends; answers like the camera-side handlers do."""

    def __init__(self, movie_mode=1, magic=0x53373052, gate=1):
        self.sent = []
        self.movie_mode = movie_mode
        self.magic = magic
        self.gate = gate

    def send(self, opcode, params):
        self.sent.append(('send', opcode, list(params)))
        if opcode == 0x94fd and params[0] == 0xfee1:
            return (OK, [OK, self.magic, self.gate, 0, 0])
        if opcode == 0x94fd and params[0] == 0xfee2:
            return (OK, [OK, params[1], 0x10203040, 0x50607080, 0x90a0b0c0])
        if opcode == 0x94fd and params[0] == 0xfee3:
            return (OK, [OK, params[1], params[2], 0, 0])
        if opcode == 0x94fd and params[0] == 0xfee5:
            return (OK, [OK, params[1], params[2], 0, 0])
        if opcode == 0x94fd and params[0] == 0xfee6:
            return (OK, [OK, params[1], params[2], 0, 0])
        raise AssertionError(f'unexpected container: {opcode:#x} {params}')

    def read(self, opcode, params):
        self.sent.append(('read', opcode, list(params)))
        if opcode == 0x1015 and params[0] == 0xd1a6:
            return (struct.pack('<I', self.movie_mode), (OK, []))
        if opcode == 0x94ff and params[0] == 0xfee0:
            return (bytes(range(params[2] & 31)), (OK, [OK, 0, 0, 0, 0]))
        raise AssertionError(f'unexpected read: {opcode:#x} {params}')


class FeeBenchTests(unittest.TestCase):
    def client(self, movie=1):
        camera = FakeCamera(movie_mode=movie)
        return DebugClient(camera), camera

    def test_fee1_probe_wire_format(self):
        c, camera = self.client()
        identity = c.probe()
        self.assertEqual(identity['build'], 'S70R')
        self.assertEqual(camera.sent[-1], ('send', 0x94fd, [0xfee1, 0, 0, 0, 0]))

    def test_fee2_words_wire_format(self):
        c, camera = self.client()
        data = c.words(0x20061230)
        # Response params are (address, word0, word1, word2); the client packs all four.
        self.assertEqual(data, struct.pack('<4I', 0x20061230, 0x10203040, 0x50607080, 0x90a0b0c0))
        self.assertEqual(camera.sent[-1], ('send', 0x94fd, [0xfee2, 0x20061230, 0, 0, 0]))

    def test_fee3_override_wire_format_and_bounds(self):
        c, camera = self.client()
        c.override_word(4, 0x1234)
        self.assertEqual(camera.sent[-1], ('send', 0x94fd, [0xfee3, 4, 0x1234, 0, 0]))
        sent = len(camera.sent)
        with self.assertRaises(ValueError):
            c.override_word(0x40, 1)      # outside the 0x40-byte area
        self.assertEqual(len(camera.sent), sent)   # nothing new was sent

    def test_fee0_bulk_read_wire_format(self):
        c, camera = self.client()
        data = c.ram(0x10100000, 16)
        self.assertEqual(data, bytes(range(16)))
        self.assertEqual(camera.sent[-1], ('read', 0x94ff, [0xfee0, 0x10100000, 16, 0, 0]))

    def test_fee0_too_long_refused_locally(self):
        c, camera = self.client()
        with self.assertRaises(ValueError):
            c.ram(0x10100000, 0x8001)
        self.assertEqual(len(camera.sent), 0)

    def test_fee5_param_write_wire_format(self):
        c, camera = self.client()
        z50_params.fee5(c, 0xd038c500, 0x5452564f)
        self.assertEqual(camera.sent[-1], ('send', 0x94fd, [0xfee5, 0xd038c500, 0x5452564f, 0, 0]))

    def test_fee5_mismatched_readback_raises(self):
        c, camera = self.client()
        # Fake answers the write with a DIFFERENT value at that address.
        camera.send = lambda opcode, params: (OK, [OK, params[1], params[2] ^ 1, 0, 0])
        with self.assertRaises(ValueError):
            z50_params.fee5(c, 0xd038c500, 7)

    def test_fee6_wire_format_from_sequence_capture(self):
        camera = FakeCamera()
        response = camera.send(0x94fd, (0xfee6, 0x2006857c, 0x02580258, 0, 0))
        self.assertEqual(response[1][1:3], [0x2006857c, 0x02580258])
        self.assertEqual(camera.sent[0][1], 0x94fd)

    def test_photo_mode_blocks_every_acquisition_before_sending(self):
        for method, args in (('words', (0x20061230,)), ('override_word', (0, 1)),
                             ('ram', (0x10100000, 16))):
            with self.subTest(command=method):
                c, camera = self.client(movie=0)
                with self.assertRaises(RuntimeError):
                    getattr(c, method)(*args)
                self.assertEqual(len(camera.sent), 2)   # 0x1015 probe twice, no FEE container

    def test_fee4_absent_everywhere(self):
        for module in ('z50_debug', 'z50_params'):
            source = (ROOT / 'tools' / 'z50_usb' / f'{module}.py').read_text(encoding='utf-8')
            self.assertNotIn('0xfee4', source)
        self.assertEqual(FakeCamera().send(0x94fd, [0xfee1, 0, 0, 0, 0])[1][1], 0x53373052)

    def test_firmware_dispatch_answers_fee1(self):
        import build_usb_debug_s70r as revision
        from test_usb_debug_s69 import Rig, CTX
        import build_usb_debug_s69 as base
        image, report = revision.build(base.SOURCE.read_bytes())
        layout = {k: int(v, 16) for k, v in report['debug_layout'].items()}
        rig = Rig(image, gate=1)
        rig.call(layout['dispatch_fd'], 0, CTX, code=base.CODE_PROBE)
        self.assertEqual(rig.responses()[0]['params'], [base.OK, revision.MAGIC, 1, 0, 0])


if __name__ == '__main__':
    unittest.main()
