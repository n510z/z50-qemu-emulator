"""S82/S82c wide IMP IRQ journal, executed in Unicorn; inherited S80/S81 behaviour on the new images."""
import binascii, struct, unittest
from unittest.mock import patch
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
import unicorn.arm_const as rc
import build_open_gate_s82 as s82
import build_open_gate_s73 as s73
import build_open_gate_s77 as s77
import build_z50 as b
import test_open_gate_s73 as t73
import test_open_gate_s76 as t76
import test_open_gate_s79 as t79
import test_open_gate_s80 as t80
import test_open_gate_s81 as t81

S82 = b.ROOT/'output/open-gate-s82/EG1630UO.BIN'
S82C = b.ROOT/'output/open-gate-s82c/EG1630UP.BIN'
IMAGES = {'s82': S82, 's82c': S82C}
STACK = 0x30020000


def run(path, literal, group, status, armed=True, count=0):
    image = path.read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.mem_map(b.BASE, (len(image)+0xfff) & ~0xfff); u.mem_write(b.BASE, image)
    u.mem_map(STACK, 0x10000)
    u.mem_map(s73.OVR & ~0xfff, 0x1000); u.mem_write(s73.OVR & ~0xfff, bytes([0x55])*0x1000)
    u.mem_map(s82.LOG2, 0x4000); u.mem_write(s82.LOG2, bytes([0xaa])*0x4000)
    u.mem_map(0xc1801000, 0x1000); u.mem_map(0xc180a000, 0x1000); u.mem_map(0x20069000, 0x1000)
    u.mem_write(s82.STATE, struct.pack('<I', 0x0201)); u.mem_write(s82.DUAL, struct.pack('<I', 1))
    u.mem_write(s82.SVC_STARTED, struct.pack('<I', 1)); u.mem_write(s82.RESIZER_LINES, struct.pack('<I', 0x8dc))
    for unit in (0, 1):
        base = 0x20380000+unit*0x40000; u.mem_map(base, 0x1000)
        for off in s82.IMP_REGS:
            u.mem_write(base+off, struct.pack('<I', 0x1000*(unit+1)+off))
    o = bytearray(0x40)
    struct.pack_into('<I', o, 0, s73.OVR_MAGIC if armed else 0)
    struct.pack_into('<I', o, s82.COUNT2_OFFSET, count)
    u.mem_write(s73.OVR, bytes(o))
    original = s77.LITERALS[literal][0] & ~1
    target = struct.unpack_from('<I', image, literal-b.BASE)[0]
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x8000); u.reg_write(rc.UC_ARM_REG_LR, STACK+1)
    u.reg_write(rc.UC_ARM_REG_R0, group); u.reg_write(rc.UC_ARM_REG_R1, status)
    for n in (2, 3, 12):
        u.reg_write(getattr(rc, f'UC_ARM_REG_R{n}'), 0x1230+n)
    u.emu_start(target, original, count=500)
    regs = [u.reg_read(getattr(rc, f'UC_ARM_REG_R{n}')) for n in (0, 1, 2, 3, 12)]
    regs.append(u.reg_read(rc.UC_ARM_REG_SP))
    cnt = struct.unpack('<I', u.mem_read(s73.OVR+s82.COUNT2_OFFSET, 4))[0]
    entry = struct.unpack('<16I', u.mem_read(s82.LOG2+count*s82.ENTRY, 64)) if count < s82.LOG2_MAX else None
    return regs, cnt, entry, u.reg_read(rc.UC_ARM_REG_PC), original


class S82Journal(unittest.TestCase):
    def test_every_group_logged_with_state_registers(self):
        for name, path in IMAGES.items():
            for literal, (_, tag) in s77.LITERALS.items():
                for group in (0, 1, 2):
                    with self.subTest(image=name, literal=hex(literal), group=group):
                        regs, cnt, e, pc, original = run(path, literal, group, 0x2000, count=3)
                        self.assertEqual(pc, original)
                        # r12 (AAPCS scratch) carries the callback address, as in the camera-verified S77-S81 wrappers.
                        self.assertEqual(regs, [group, 0x2000, 0x1232, 0x1233, original | 1, STACK+0x8000])
                        self.assertEqual(cnt, 4)
                        want = [tag << 24 | group, 0x2000, 0x0201, 1]
                        want += [0x1000*(u+1)+o for u in (0, 1) for o in s82.IMP_REGS] + [1, 0x8dc]
                        self.assertEqual(list(e), want)

    def test_unarmed_and_full_do_not_write(self):
        for name, path in IMAGES.items():
            for literal in s77.LITERALS:
                for armed, count in ((False, 0), (True, s82.LOG2_MAX)):
                    with self.subTest(image=name, literal=hex(literal), armed=armed):
                        regs, cnt, e, pc, original = run(path, literal, 1, 0x14a0000, armed, count)
                        self.assertEqual(pc, original); self.assertEqual(cnt, count)
                        if e is not None:
                            self.assertEqual(set(e), {0xaaaaaaaa})

    def test_exact_rebuild_and_bounded_changes(self):
        for variant, path in IMAGES.items():
            with self.subTest(variant=variant):
                image, report = s82.build(variant)
                self.assertEqual(image, path.read_bytes()); self.assertEqual(binascii.crc_hqx(image, 0), 0)
                src = s82.VARIANTS[variant][0].read_bytes()
                changed = {b.BASE+i for i in range(len(src)-2) if src[i] != image[i]}
                self.assertTrue(changed <= {l+i for l in s77.LITERALS for i in range(4)})
                self.assertEqual(image[0x11e13a30-b.BASE:len(src)-2], src[0x11e13a30-b.BASE:len(src)-2])


class S82Decoder(unittest.TestCase):
    def test_decodes_entries_and_marks_partial(self):
        import tempfile, read_s82_log
        from pathlib import Path
        with tempfile.TemporaryDirectory(dir=b.ROOT/'.tmp') as d:
            d = Path(d)
            e0 = [0 << 24 | 2, 0x14a0000, 0x0201, 1] + [7, 0, 0, 0, 0x08dc02e0] * 2 + [1, 0x8dc]
            e1 = [0 << 24 | 1, 0x2000, 0x0201, 1] + [1, 0x2000, 1, 2, 0x08dc03a0] + [1, 0x2000, 0, 2, 0x08dc0386] + [1, 0x8dc]
            (d/'early-log-log2.bin').write_bytes(struct.pack('<16I', *e0) + struct.pack('<16I', *e1) + bytes([0xaa])*64)
            ovr = bytearray(0x40); struct.pack_into('<I', ovr, 0x24, 2); (d/'early-log-ovr.bin').write_bytes(bytes(ovr))
            st = read_s82_log.decode(d, 'early-log')
            self.assertEqual(st['count'], 2); self.assertEqual(len(st['entries']), 2)
            self.assertTrue(st['entries'][0]['all_done']); self.assertEqual(st['entries'][1]['status'], '0x2000')
            self.assertEqual(st['entries'][1]['imp0']['ra4'], '0x2'); self.assertTrue(st['entries'][1]['potentially_partial'])
            self.assertEqual(st['entries'][1]['imp1']['progress'], dict(lines=2268, tile_width=902))


# S82 keeps everything S81 does (except the replaced journal wrappers).
class S82Decision(t81.S81Decision):
    def setUp(self):
        p = patch.object(t81, 'IMAGE', S82); p.start(); self.addCleanup(p.stop)


class S82Prestart(t79.S79PrestartTests):
    test_exact_rebuild_and_bounded_changes = None
    def setUp(self):
        p = patch.object(t79, 'IMAGE', S82); p.start(); self.addCleanup(p.stop)


class S82Filter(t73.S73Hook):
    def setUp(self):
        p = patch.object(t73, 'S73', S82); p.start(); self.addCleanup(p.stop)


class S82Commands(t73.S73Write):
    def setUp(self):
        p = patch.object(t73, 'S73', S82); p.start(); self.addCleanup(p.stop)


class S82Release(t76.S76Snapshot):
    def setUp(self):
        p = patch.object(t76, 'S76', S82); p.start(); self.addCleanup(p.stop)


# S82c keeps the S80 control behaviour: native width 4000 chain, no-op arm.
class S82cWidth(t80.S80NativeWidth):
    def setUp(self):
        p = patch.object(t80, 'IMAGE', S82C); p.start(); self.addCleanup(p.stop)


class S82cFilter(t80.S80Filter):
    def setUp(self):
        super().setUp()
        p = patch.object(t73, 'S73', S82C); p.start(); self.addCleanup(p.stop)
        q = patch.object(t80, 'IMAGE', S82C); q.start(); self.addCleanup(q.stop)


class S82cPrestart(t80.S80Prestart):
    def setUp(self):
        super().setUp()
        p = patch.object(t79, 'IMAGE', S82C); p.start(); self.addCleanup(p.stop)
        q = patch.object(t80, 'IMAGE', S82C); q.start(); self.addCleanup(q.stop)


if __name__ == '__main__': unittest.main()
