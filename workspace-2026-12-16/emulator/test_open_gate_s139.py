"""S139: the LCD hold of complete(), executed natively in Unicorn against the camera timeline.

Fixture = what reports/s137/stop-fine-1 shows on the camera: request field +0xa4 is 0 in every request,
the LCD Y plane register 0x20144210 stays on one buffer while the last record frame is frozen and then
follows the preview ring. Display globals are RAM fixtures; no picture is modelled.
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import build_z50 as b
import build_open_gate_s134 as s134
import build_open_gate_s135 as s135
import build_open_gate_s139 as s
import test_open_gate_s135 as t
from z50_native import RAM

PLANE = 0x20144210


class Hold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = s.SOURCE[0].read_bytes()
        cls.new, cls.manifest = s.build()
        cls.where = {k: int(v, 16) for k, v in cls.manifest['lcd_hold']['stubs'].items()}
        cls.where_old = int(cls.manifest['lcd_hold']['old_complete'], 16)

    def context(self, image, t1, t2, scale):
        c = t.machine(image, 0x3154474f)
        for at, n in ((0x20140000, 0xc000), (t.GLOBALS, 0x400), (t.PANEL, 0x100), (t.REQUEST, 0x1000), (s134.DISPLAY, 0x40)):
            c.map(at, n)
        c.write(s134.DISPLAY, bytes([0]))
        c.word(s134.DISPLAY + 0x1c, t.OBJECT)
        c.word(s134.DISPLAY + 0x28, t.GLOBALS)
        c.write(t.OBJECT, struct.pack('<2I', 0x143, 0x4000))
        c.word(t.GLOBALS + 0x23c, 0x300)
        c.write(t.GLOBALS + 0x240, struct.pack('<4I', 0, s134.FULL, 0, s134.FULL))
        c.word(t.PANEL + 0xd0, 720)
        c.word(t.PANEL + 0xd4, 480)
        self.state(c, t1, t2, scale)
        return c

    def state(self, c, t1, t2, scale):
        c.word(s134.T1_REG, t1)
        c.word(s134.T2_REG, t2)
        for i, v in enumerate(scale):
            c.word(0x20144400 + 4*i, v)
        c.word(t.GLOBALS + 0x244, s134.CROP if scale[0] else s134.FULL)

    def send(self, c, routine, screen):
        """One request while the LCD shows the buffer `screen`; the stock code then puts the request on the screen."""
        c.word(PLANE, screen)
        r = bytearray(0xe0)
        r[0] = 4
        struct.pack_into('<2I', r, 4, 1, 0x300)
        c.write(t.REQUEST, r)
        c.call(routine, (t.REQUEST,))
        out = bytes(c.u.mem_read(t.REQUEST, 0xe0))
        source = struct.unpack_from('<3I', out, 0xc)
        scale = struct.unpack_from('<I', out, 0x24)[0], out[0x28:0x2e]
        if source == (1, 0, s134.CROP) and scale == (1, bytes((1, 6, 5, 0, 1, 1))):
            c.call(s134.SCALE_COPY, (1, t.REQUEST + 0x28, RAM + 0x900))
            self.assertEqual(c.call(s134.VALIDATE, (t.REQUEST, RAM + 0x900)), 1)
            self.state(c, c.u.mem_read(s134.T1_REG, 4) and struct.unpack('<I', c.u.mem_read(s134.T1_REG, 4))[0],
                       struct.unpack('<I', c.u.mem_read(s134.T2_REG, 4))[0], ON)
            return 'crop'
        if source == (1, 0, s134.FULL) and scale[0] == 1 and out[0x28] == 0:
            self.state(c, struct.unpack('<I', c.u.mem_read(s134.T1_REG, 4))[0],
                       struct.unpack('<I', c.u.mem_read(s134.T2_REG, 4))[0], OFF)
            return 'full'
        self.assertEqual(out, bytes(r))
        return 'untouched'

    def stop_sequence(self, image, routine):
        """Record, stop with a frozen frame (2 requests), then the preview ring. Returns the outcomes after the stop."""
        ring = (0xf1c5ac00, 0xf1e1ec00, 0xf1fe2c00, 0xf21a6c00)
        c = self.context(image, *REC, OFF)
        screen = ring[0]
        for i in range(8):                                      # record
            self.assertEqual(self.send(c, routine, screen), 'crop')
            screen = ring[(i + 1) % 4]
        frozen = screen
        self.state(c, 0x0ec40000, 0x0ec40000, ON)               # transitional registers (camera 10.11 s)
        seen = [self.send(c, routine, frozen)]
        self.state(c, *PRE, ON)
        seen.append(self.send(c, routine, frozen))
        for i in range(200):                                    # preview frames: the screen follows the ring
            seen.append(self.send(c, routine, frozen if i == 0 else ring[(i + 2) % 4 if ring[(i + 2) % 4] != frozen else 0]))
        return seen

    def test_old_hold_runs_to_the_limit_like_the_camera(self):
        seen = self.stop_sequence(self.old, self.where_old)
        self.assertEqual(seen.index('full'), s135.HOLD_LIMIT)   # 150 requests = the 5 s the owner saw
        self.assertEqual(set(seen[:s135.HOLD_LIMIT]), {'crop'})

    def test_crop_is_released_when_the_frozen_frame_leaves_the_screen(self):
        seen = self.stop_sequence(self.new, self.where['complete'])
        self.assertEqual(seen[:3], ['crop', 'crop', 'crop'])    # frozen frame twice + the request that replaces it
        self.assertEqual(seen[3], 'full')
        self.assertEqual(set(seen[4:]), {'untouched'})

    def test_hold_is_bounded(self):
        c = self.context(self.new, *REC, ON)
        self.assertEqual(self.send(c, self.where['complete'], 0xf1c5ac00), 'crop')
        self.state(c, *PRE, ON)
        seen = [self.send(c, self.where['complete'], 0xf1c5ac00) for _ in range(s.HOLD_LIMIT + 2)]
        self.assertEqual(seen[:s.HOLD_LIMIT], ['crop']*s.HOLD_LIMIT)
        self.assertEqual(seen[s.HOLD_LIMIT:], ['full', 'untouched'])

    def test_record_and_idle_requests_as_before(self):
        for image, routine in ((self.old, self.where_old), (self.new, self.where['complete'])):
            c = self.context(image, *REC, OFF)
            self.assertEqual(self.send(c, routine, 0xf1c5ac00), 'crop')
            for registers in (PRE, (0, 0), (0x0fa015e0, 0x0fa00000)):
                c = self.context(image, *registers, OFF)
                self.assertEqual(self.send(c, routine, 0xf1c5ac00), 'untouched')

    def test_only_declared_bytes_changed(self):
        declared = {int(e['address'], 16) - b.BASE + i for e in self.manifest['edits'] for i in range(e['bytes'])}
        diff = {i for i in range(len(self.old) - 2) if self.old[i] != self.new[i]}
        self.assertTrue(diff and diff <= declared)              # two literal words; equal bytes stay equal
        self.assertEqual(len(declared), 8)
        self.assertEqual(self.new[:len(self.old) - 2], bytes(b ^ 0 for b in self.new[:len(self.old) - 2]))


ON, OFF = (1, 0x506, 0x101), (0, 0x101, 0x101)
REC = (s134.T1_RECORD, s134.T2_RECORD)
PRE = (s135.T1_PREVIEW, 0x05780000)

if __name__ == '__main__':
    unittest.main()
