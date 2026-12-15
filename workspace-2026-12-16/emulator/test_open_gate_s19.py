# SPDX-License-Identifier: GPL-3.0-or-later
"""S19 post-ISP hooks: exact photo-LV output only for 1080p record type 3.

Executes the hooked builders 0x10125248 (crop) and 0x10126074 (frame buffers
0x1b/0x20/0x2c) on S19 and S18. The guarded case must equal the native
photo-LV (mode 0, area 0) result of S18; every other state must be byte-equal
to S18. Shared state must not change. Not proof of pixels on hardware.
"""
import struct
import unittest

from recording_lab import ROOT, RAM, Context, load_image
from readout_geometry_lab import selector_state

S18 = ROOT/'output/open-gate-s18/EG1630SK.BIN'
S19 = ROOT/'output/open-gate-s19/EG1630SL.BIN'
STATE, OBJ, HOLDER = RAM + 0x10000, RAM + 0x8000, RAM + 0x7000
BASES = (0x40000000, 0x40000123)   # aligned and unaligned base fixtures

CASES = [
    ('fhd_record', dict(mode=1, size=1), 2, 3),
    ('fhd_record_area0', dict(mode=1, size=1), 0, 3),
    ('fhd_record_type9', dict(mode=1, size=1), 2, 9),
    ('fhd_field4', dict(mode=1, size=1, f4=1), 2, 5),
    ('4k_record', dict(mode=1, size=2), 2, 8),
    ('4k_type3_fixture', dict(mode=1, size=2), 2, 3),
    ('slow0', dict(mode=1, size=1, slow=0), 2, 3),
    ('slow1', dict(mode=1, size=1, slow=1), 2, 3),
    ('byte1', dict(mode=1, size=1, f1=1), 2, 3),
    ('photo_lv', dict(mode=0), 2, 3),
    ('photo_lv_area0', dict(mode=0), 0, 3),
]
GUARDED = {'fhd_record'}


def state_bytes(fields, area, kind, flag):
    s = bytearray(selector_state(**fields))
    s[0x490], s[0x1402], s[0x2a16] = area, kind, flag
    return bytes(s)


def run(image, state, buffer_id, base):
    c = Context(image)
    c.write(STATE, state)
    c.write(RAM, bytes(12))
    c.call(0x10125248, (STATE, RAM, RAM + 4))
    crop = bytes(c.u.mem_read(RAM, 12))
    c.write(OBJ, bytes(0x80))
    c.write(HOLDER, struct.pack('<I', base))
    c.word(OBJ + 4, HOLDER)
    c.call(0x10126074, (OBJ, STATE, buffer_id))
    desc = bytes(c.u.mem_read(OBJ, 0x80))
    if bytes(c.u.mem_read(STATE, len(state))) != state:
        raise AssertionError('shared state changed')
    return crop, desc


class OpenGateS19(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s18, cls.s19 = load_image(S18), load_image(S19)

    def test_guarded_case_equals_native_photo(self):
        for flag in (0, 0x1b, 0x12, 0x05):
            for buffer_id in (0x1b, 0x20, 0x2c):
                for base in BASES:
                    got = run(self.s19, state_bytes(dict(mode=1, size=1), 2, 3, flag), buffer_id, base)
                    want = run(self.s18, state_bytes(dict(mode=0), 0, 3, flag), buffer_id, base)
                    self.assertEqual(got, want, (hex(flag), hex(buffer_id), hex(base)))

    def test_other_states_unchanged(self):
        for name, fields, area, kind in CASES:
            if name in GUARDED:
                continue
            for flag in (0, 0x1b):
                for buffer_id in (0x1b, 0x20, 0x2c):
                    state = state_bytes(fields, area, kind, flag)
                    self.assertEqual(run(self.s19, state, buffer_id, BASES[0]),
                                     run(self.s18, state, buffer_id, BASES[0]), (name, hex(flag), hex(buffer_id)))

    def test_photo_geometry(self):
        crop, desc = run(self.s19, state_bytes(dict(mode=1, size=1), 2, 3, 0), 0x1b, BASES[0])
        self.assertEqual(struct.unpack('<2H4h', crop), (1390, 928, 5, 3, 1393, 929))
        self.assertEqual(struct.unpack_from('<H', desc, 0x1a)[0], 1392)
        self.assertEqual(struct.unpack_from('<2H', desc, 0x1e), (1390, 928))


if __name__ == '__main__':
    unittest.main()
