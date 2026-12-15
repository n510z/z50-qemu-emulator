"""S83 = S82 at resizer output width 3440: native chain, tiles, live b hook and inherited diagnostics."""
import binascii, struct, unittest
from unittest.mock import patch
import build_open_gate_s83 as s83
import build_z50 as b
import test_open_gate_s59 as t59
import test_open_gate_s73 as t73
import test_open_gate_s76 as t76
import test_open_gate_s79 as t79
import test_open_gate_s81 as t81
import test_open_gate_s82 as t82

IMAGE = b.ROOT/'output/open-gate-s83/EG1630UQ.BIN'
S82 = b.ROOT/'output/open-gate-s82/EG1630UO.BIN'


class S83Bytes(unittest.TestCase):
    def test_exact_rebuild_and_only_width_sites(self):
        image, report = s83.build()
        self.assertEqual(image, IMAGE.read_bytes()); self.assertEqual(binascii.crc_hqx(image, 0), 0)
        src = S82.read_bytes()
        changed = {b.BASE+i for i in range(len(src)-2) if src[i] != image[i]}
        allowed = {a+i for a in s83.MOVW for i in range(4)} | {s83.LITERAL+i for i in range(4)} \
            | {a+i for a in s83.HALFWORDS for i in range(2)}
        self.assertTrue(changed and changed <= allowed)
        for at in s83.HALFWORDS:
            self.assertEqual(struct.unpack_from('<H', image, at-b.BASE)[0], 3440)


class S83NativeChain(t59.S67ResizerBuffer):
    test_stock_and_s67 = None
    T1 = t59.S62HorizontalResizer.T1

    def test_buffer_and_horizontal_resizer(self):
        path = str(IMAGE.relative_to(b.ROOT))
        self.check(path, 5168, 3440, 5168*2268)
        r = t59.S62HorizontalResizer.regs(self, IMAGE)
        self.assertEqual(r(0x20069e70)[0], 3440 << 16 | 5600)
        self.assertEqual(r(0x20069e74)[0], 10 << 16 | 8 << 8 | 13)       # 13/8 cycle span kept
        self.assertEqual(r(0x20069dd0, 5), (0xf, 0x70, 0x380, 0x1c00, 0))
        self.assertLessEqual(3440*13/8, 5600)


class S83Tiles(t59.S72DualImpTiles):
    def test_tiles(self):
        image = IMAGE.read_bytes()
        n, first, mid, last = self.split(image, 3440, 1)
        self.assertEqual(n, 4)
        self.assertEqual(first + mid*(n-2) + last - 2*40*(n-1), 3440)
        self.assertEqual((n, first, mid, last), self.split(S82.read_bytes(), 3440, 1))   # native, unpatched


class S83VerticalHook(unittest.TestCase):
    def test_live_b_changes_only_filter_word(self):
        w0, _ = t73.resizer_writes(IMAGE.read_bytes())
        w1, u = t73.resizer_writes(IMAGE.read_bytes(), t73.override([(0x68, 741)]))
        eec = 0x20069e70 + 0x7c
        d0, d1 = dict(w0), dict(w1)
        self.assertEqual(d0[eec] >> 16, 492)
        self.assertEqual(d1[eec], 741 << 16 | (d0[eec] & 0xffff))
        self.assertEqual({k: v for k, v in d1.items() if k != eec}, {k: v for k, v in d0.items() if k != eec})
        self.assertEqual(struct.unpack('<I', u.mem_read(t73.s73.OVR+0x3c, 4))[0], 1)

    def test_unarmed_differs_from_s82_only_in_width(self):
        w82, _ = t73.resizer_writes(S82.read_bytes()); w83, _ = t73.resizer_writes(IMAGE.read_bytes())
        self.assertEqual([a for a, _ in w82], [a for a, _ in w83])
        diff = [(a, x, y) for (a, x), (_, y) in zip(w82, w83) if x != y]
        self.assertTrue(diff)
        for a, x, y in diff:
            self.assertIn(3446, (x & 0xffff, x >> 16)); self.assertIn(3440, (y & 0xffff, y >> 16))


class S83Journal(t82.S82Journal):
    test_exact_rebuild_and_bounded_changes = None
    def setUp(self):
        p = patch.dict(t82.IMAGES, {'s82': IMAGE, 's82c': IMAGE}, clear=True); p.start(); self.addCleanup(p.stop)


class S83Decision(t81.S81Decision):
    def setUp(self):
        p = patch.object(t81, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)


class S83Prestart(t79.S79PrestartTests):
    test_exact_rebuild_and_bounded_changes = None
    def setUp(self):
        p = patch.object(t79, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)


class S83Commands(t73.S73Write):
    def setUp(self):
        p = patch.object(t73, 'S73', IMAGE); p.start(); self.addCleanup(p.stop)


class S83Release(t76.S76Snapshot):
    def setUp(self):
        p = patch.object(t76, 'S76', IMAGE); p.start(); self.addCleanup(p.stop)


if __name__ == '__main__': unittest.main()
