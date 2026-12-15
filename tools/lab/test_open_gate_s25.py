# SPDX-License-Identifier: GPL-3.0-or-later
"""S25 hooks on buffers 0x22/0x24: photo-LV geometry only for 1080p type 3.

Executes the hooked builders on S25 and S24. Under the S19 condition the
geometry fields must equal the native photo-LV (area 0) result; every other
state must be byte-equal to S24; shared state must not change. Hardware basis:
S24 DSC_0035 alternated correct and mis-laid-out frames. Not proof on camera.
"""
import struct
import unittest

from recording_lab import ROOT, RAM, Context, load_image
from readout_geometry_lab import selector_state

S24 = ROOT/'output/open-gate-s24/EG1630SS.BIN'
S25 = ROOT/'output/open-gate-s25/EG1630ST.BIN'
STATE, OBJ, HOLDER = RAM + 0x10000, RAM + 0x8000, RAM + 0x7000
BUILDERS = {0x22: (0x10125b50, ((0x18, 0x10),)), 0x24: (0x10125dda, ((0x1c, 0x10), (0x30, 0x10)))}
CASES = [
    ('fhd_record', dict(mode=1, size=1), 2, 3, True),
    ('fhd_preview', dict(mode=1, size=1, f4=1), 2, 3, True),
    ('fhd_type9', dict(mode=1, size=1), 2, 9, False),
    ('4k_record', dict(mode=1, size=2), 2, 8, False),
    ('slow', dict(mode=1, size=1, slow=0), 2, 3, False),
    ('byte1', dict(mode=1, size=1, f1=1), 2, 3, False),
    ('photo', dict(mode=0), 2, 3, False),
]


def run(image, fields, area, kind, bid, base=0x40000000):
    c = Context(image)
    s = bytearray(selector_state(**fields))
    s[0x490], s[0x1402] = area, kind
    c.write(STATE, bytes(s))
    c.write(OBJ, bytes(0x80))
    c.write(HOLDER, struct.pack('<I', base))
    c.word(OBJ + 4, HOLDER)
    c.call(BUILDERS[bid][0], (OBJ, STATE, bid))
    if bytes(c.u.mem_read(STATE, len(s))) != bytes(s):
        raise AssertionError('shared state changed')
    return bytes(c.u.mem_read(OBJ, 0x80))


class OpenGateS25(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s24, cls.s25 = load_image(S24), load_image(S25)

    def test_guarded_states_get_photo_geometry(self):
        for bid, (_, windows) in BUILDERS.items():
            photo = run(self.s24, dict(mode=0), 0, 3, bid)
            for name, fields, area, kind, guarded in CASES:
                for base in (0x40000000, 0x40000123):
                    got, stock = run(self.s25, fields, area, kind, bid, base), run(self.s24, fields, area, kind, bid, base)
                    if not guarded:
                        self.assertEqual(got, stock, (hex(bid), name))
                        continue
                    want = bytearray(stock)
                    for at, n in windows:
                        want[at:at+n] = photo[at:at+n]
                    self.assertEqual(got, bytes(want), (hex(bid), name, hex(base)))

    def test_quarter_size(self):
        d = run(self.s25, dict(mode=1, size=1), 2, 3, 0x22)
        self.assertEqual(struct.unpack_from('<2H', d, 0x1a), (350, 233))
        d = run(self.s25, dict(mode=1, size=1), 2, 3, 0x24)
        self.assertEqual(struct.unpack_from('<2H', d, 0x1e), (350, 233))
        self.assertEqual(struct.unpack_from('<2H', d, 0x32), (175, 117))


if __name__ == '__main__':
    unittest.main()
