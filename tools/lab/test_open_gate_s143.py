"""S143/S144: clip pictures of an Open Gate clip from the coded columns, run natively in Unicorn.

Part 1 runs the whole 0x100aa5da (four resizer jobs) of S139 and S143; the job post 0x1012c058 and the
event wait are replaced by Python and record what each job would see (job arguments, source
descriptor). Part 2 runs the native job setup 0x1012a2d6 on those arguments and reads the resizer
register image it builds (0xc18b6630: x/y start, x/y step, output size).
Fixtures: frame descriptors in the layout read by 0x10127e50 / 0x101300ca; addresses are not camera ones.
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import build_open_gate_s143 as s
import build_open_gate_s144 as s144
import test_open_gate_s135 as t
from z50_native import RAM
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_LR, UC_ARM_REG_PC

GATE, NORMAL = 0x3154474f, 0
WAIT, CLEAR = 0x10173246, 0x10173186
SETUP, REGS = 0x1012a2d6, 0xc18b6630
CONTEXT = s.JOB_ARGS - 0x8f8
FRAME, COPY, SMALL = RAM + 0x100, RAM + 0x200, RAM + 0x300


def descriptor(width, height, y=0x80000000, x=0):
    d = bytearray(s.DESCRIPTOR)
    d[0], d[1] = 1, 0
    stride = (width + 15) & ~15
    struct.pack_into('<4H', d, 2, stride, stride, stride, height)
    struct.pack_into('<4H', d, 0xa, width, height, x, 0)
    struct.pack_into('<2I', d, 0x14, y, y + stride*height)
    return bytes(d)


def jobs(image, mode, frame):
    """Run 0x100aa5da; return its result, the four jobs (mode, fit, source descriptor) and the frame after."""
    c = t.machine(image, mode)
    c.write(FRAME, frame)
    c.write(COPY, descriptor(3840, 2160, 0x81000000))
    for i, (w, h) in enumerate(((640, 360), (1920, 1080), (160, 120))):
        c.write(SMALL + 0x14 + 0x1c*i, descriptor(w, h, 0x82000000 + i*0x1000000))
    seen = []

    def code(u, address, size, _):
        if address == s.JOB:
            r0, r1, r2 = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            args = bytes(u.mem_read(s.JOB_ARGS, 0x28))
            source = struct.unpack_from('<I', args)[0]
            seen.append(dict(kind=r0, context=r1, done=r2, mode=args[0x20], fit=args[0x1c], source=source,
                             output=struct.unpack_from('<I', args, 8)[0],
                             descriptor=bytes(u.mem_read(source, s.DESCRIPTOR))))
            u.reg_write(UC_ARM_REG_R0, 1)
        elif address == WAIT:
            u.reg_write(UC_ARM_REG_R0, 1)
        elif address == CLEAR:
            u.reg_write(UC_ARM_REG_R0, 0)
        else:
            return
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE, code)
    result = c.call(s.RESIZE, (FRAME, COPY, SMALL))
    return result, seen, bytes(c.u.mem_read(FRAME, s.DESCRIPTOR))


def registers(image, job, output):
    """Native 0x1012a2d6 for one job: (x start, y start, x step, y step, output w, h)."""
    c = t.machine(image, GATE)
    c.map(CONTEXT, 0x940)
    c.write(RAM + 0x400, job['descriptor'])
    c.write(RAM + 0x500, output)
    c.write(CONTEXT + 0x8f8, struct.pack('<4I', RAM + 0x400, 0, RAM + 0x500, 0))
    c.word(CONTEXT + 0x908, 0)
    c.word(CONTEXT + 0x914, job['fit'])
    c.write(CONTEXT + 0x918, bytes([job['mode']]))
    c.call(SETUP, (CONTEXT, 0xc23549a0, 0xc2354944))
    w = struct.unpack('<7I', c.u.mem_read(REGS, 28))
    signed = lambda v: (v & 0x7fffffff) - ((v & 0x40000000) << 1)  # noqa: E731  31-bit start phase
    return signed(w[0]) / 65536, signed(w[1]) / 65536, (w[2] & 0xffffff) / 65536, (w[5] & 0xffffff) / 65536, \
        w[6] & 0x3fff, (w[6] >> 16) & 0x3fff


class ClipStill(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = s.SOURCE[0].read_bytes()
        cls.new, cls.manifest = s.build()

    def test_build(self):
        self.assertEqual(self.manifest['sha256'], s.b.sha(self.new))
        self.assertEqual(self.manifest['appended_bytes'], len(self.new) - len(self.old))
        self.assertEqual(self.manifest['clip_still']['width'], 3216)

    def test_stock_paths_unchanged(self):
        for mode in (NORMAL, GATE):
            for frame in (descriptor(1920, 1080), descriptor(3840, 2160) if mode == NORMAL else descriptor(1280, 720)):
                with self.subTest(mode=hex(mode), frame=frame[0xa:0xe].hex()):
                    self.assertEqual(jobs(self.new, mode, frame), jobs(self.old, mode, frame))

    def test_open_gate_first_job(self):
        frame = descriptor(3840, 2160)
        old_result, old_jobs, _ = jobs(self.old, GATE, frame)
        result, seen, after = jobs(self.new, GATE, frame)
        self.assertEqual((result, len(seen)), (old_result, 4))
        self.assertEqual(after, frame, 'the frame descriptor itself is not changed')
        first = seen[0]
        self.assertEqual((first['kind'], first['context'], first['done'], first['mode'], first['fit']),
                         (0xd, CONTEXT, s.DONE, 2, 1))
        self.assertEqual(first['output'], COPY)
        expected = bytearray(frame)
        struct.pack_into('<H', expected, 0xa, 3216)
        self.assertEqual(first['descriptor'], bytes(expected))
        self.assertNotEqual(first['source'], FRAME)
        for a, b in zip(seen[1:], old_jobs[1:]):
            self.assertEqual(a, b)

    def test_resizer_registers(self):
        frame, copy = descriptor(3840, 2160), descriptor(3840, 2160, 0x81000000)
        old = registers(self.old, jobs(self.old, GATE, frame)[1][0], copy)
        new = registers(self.new, jobs(self.new, GATE, frame)[1][0], copy)
        self.assertEqual(old, (0, 0, 1, 1, 3840, 2160))
        self.assertEqual(new, (-312, 0, 1, 1, 3840, 2160))       # 3216 columns 1:1, 312 empty each side

    def test_stock_letterbox_same_mechanism(self):
        """Stock job 4 (640x360 -> 160x120, fit): the negative start that gives the black rows of stock thumbnails."""
        job = dict(descriptor=descriptor(640, 360), fit=1, mode=0)
        x, y, sx, sy, w, h = registers(self.old, job, descriptor(160, 120))
        self.assertEqual((x, w, h, sx, sy), (0.5, 320, 240, 2, 2))          # setup runs this size as 2x output
        self.assertLess(y, -50)                                  # 30 output rows * step 2 above the picture


class FrameAtX(unittest.TestCase):
    """Camera, S143 (reports/s143/usb-stock4k-1): the record frame of the first picture job starts at x 128."""

    @classmethod
    def setUpClass(cls):
        cls.old = s.SOURCE[0].read_bytes()
        cls.s143 = s.build()[0]
        cls.new, cls.manifest = s144.build()

    def test_s143_unchanged(self):
        self.assertEqual(s.b.sha(self.s143), '48798002a1ba3963dbf8940fd95bdcb69686f0b11e4d11a03441b562ceb2fc44')
        self.assertEqual(self.manifest['step'], 'S144')

    def test_camera_reading_reproduced(self):
        """S139 path with the frame at x 128 gives the register image read on the camera: x 128, 1:1, 3840x2160."""
        job = jobs(self.old, GATE, descriptor(3840, 2160, x=128))[1][0]
        self.assertEqual(registers(self.old, job, descriptor(3840, 2160, 0x81000000)), (128, 0, 1, 1, 3840, 2160))

    def test_s143_never_acted(self):
        frame = descriptor(3840, 2160, x=128)
        self.assertEqual(jobs(self.s143, GATE, frame), jobs(self.old, GATE, frame))

    def test_s144_first_job(self):
        frame = descriptor(3840, 2160, x=128)
        result, seen, after = jobs(self.new, GATE, frame)
        old_result, old_jobs, _ = jobs(self.old, GATE, frame)
        self.assertEqual((result, len(seen), after), (old_result, 4, frame))
        expected = bytearray(frame)
        struct.pack_into('<H', expected, 0xa, 3216)
        self.assertEqual((seen[0]['descriptor'], seen[0]['fit'], seen[0]['mode']), (bytes(expected), 1, 2))
        self.assertEqual(seen[1:], old_jobs[1:])
        self.assertEqual(registers(self.new, seen[0], descriptor(3840, 2160, 0x81000000)), (-184, 0, 1, 1, 3840, 2160))

    def test_s144_other_paths_stock(self):
        cases = ((NORMAL, descriptor(3840, 2160, x=128)), (GATE, descriptor(1920, 1080, x=64)),
                 (GATE, descriptor(3840, 2160, x=625)), (NORMAL, descriptor(1920, 1080)))
        for mode, frame in cases:
            with self.subTest(mode=hex(mode), frame=frame[0xa:0x10].hex()):
                self.assertEqual(jobs(self.new, mode, frame), jobs(self.old, mode, frame))

if __name__ == '__main__':
    unittest.main()



