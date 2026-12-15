"""S80 = S79 diagnostics on the working width 4000: native width chain equals S70R, hooks kept."""
import binascii, struct, unittest
from unittest.mock import patch
import build_open_gate_s80 as s80
import build_z50 as b
import test_open_gate_s59 as t59
import test_open_gate_s73 as t73
import test_open_gate_s76 as t76
import test_open_gate_s79 as t79
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R4

IMAGE = b.ROOT/'output/open-gate-s80/EG1630UM.BIN'
S70R = b.ROOT/'output/usb-debug-s70r/EG1630UC.BIN'
HOOK_SITES = {(0x100e1818, 12), (0x10110c30, 8), (0x10110d90, 8), (0x10115704, 8), (0x11387ff0, 2)}


class S80Bytes(unittest.TestCase):
    def test_exact_rebuild(self):
        image, report = s80.build()
        self.assertEqual(image, IMAGE.read_bytes())
        self.assertEqual(binascii.crc_hqx(image, 0), 0)
        self.assertEqual(report['restored_width_runs'], 45)

    def test_only_hook_sites_differ_from_s70r(self):
        a, s = IMAGE.read_bytes(), S70R.read_bytes()
        runs = []
        for i in range(len(s)-2):
            if a[i] != s[i]:
                if runs and runs[-1][1] == i: runs[-1][1] = i+1
                else: runs.append([i, i+1])
        self.assertEqual({(lo+b.BASE, hi-lo) for lo, hi in runs}, HOOK_SITES)
        # Appended S73-S79 diagnostics are byte-identical to S79.
        s79 = s80.SOURCE.read_bytes()
        self.assertEqual(a[len(s)-2:-2], s79[len(s)-2:-2])


class S80NativeWidth(t59.S67ResizerBuffer):
    """Native resizer T1, buffer descriptor, size table and final ISP give the stock 4K chain."""
    test_stock_and_s67 = None
    T1 = t59.S62HorizontalResizer.T1

    def test_width_4000_chain(self):
        path = str(IMAGE.relative_to(b.ROOT))
        self.check(path, 6000, 4000, 6000*2268)
        r = t59.S62HorizontalResizer.regs(self, IMAGE)
        self.assertEqual(r(0x20069e70)[0], 4000 << 16 | 5600)
        self.assertEqual(r(0x20069dd0, 5), (0x7, 0x38, 0x1c0, 0xe00, 0x3000))
        image = IMAGE.read_bytes()
        u, sp, h = t59.run(image, 0x101e6118, 0x101e6120, {UC_ARM_REG_R0: 2})
        self.assertEqual(struct.unpack('<2H', u.mem_read(u.reg_read(UC_ARM_REG_R0), 4)), (3840, 2160))
        u, sp, h = t59.run(image, 0x101230e4, 0x101230f4, {UC_ARM_REG_R4: t59.DESC})
        self.assertEqual((h(t59.DESC+0x44), h(t59.DESC+0x46)), (3840, 2160))


def native_b():
    return struct.unpack_from('<H', IMAGE.read_bytes(), 0x1136e0dc+0x68-b.BASE)[0]


class S80NativeB(unittest.TestCase):
    def test_record_b_is_stock_492(self):
        self.assertEqual(native_b(), 492)


class S80Prestart(t79.S79PrestartTests):
    test_exact_rebuild_and_bounded_changes = None

    def setUp(self):
        p = patch.object(t79, 'IMAGE', IMAGE); p.start(); self.addCleanup(p.stop)
        q = patch.object(t79.s79, 'SOURCE', s80.SOURCE); q.start(); self.addCleanup(q.stop)

    def test_capture_and_activation_preserve_native_state(self):
        ref = t79.run(S70R); got = t79.run(IMAGE)
        got[0][12] = ref[0][12]
        self.assertEqual(got[:2], ref[:2]); self.assertEqual(got[4], ref[4])
        self.assertEqual(struct.unpack('<I', got[2][:4])[0], t79.s79.MAGIC)

    def test_inactive_gates_do_not_read_mmio_or_write_snapshot(self):
        for kw in (dict(armed=0), dict(dual=0), dict(unit=1), dict(count=2), dict(done=1)):
            with self.subTest(**kw):
                ref = t79.run(S70R, **kw); got = t79.run(IMAGE, **kw)
                got[0][12] = ref[0][12]
                self.assertEqual(got[:2], ref[:2]); self.assertEqual(got[4], ref[4])
                self.assertEqual(got[3], []); self.assertEqual(got[2], bytes([0xaa])*64)


class S80Filter(t73.S73Hook):
    """Reference = S70R (same width 4000, no hook); armed b=738 is only a hook check here."""
    def setUp(self):
        p = patch.object(t73, 'S73', IMAGE); p.start(); self.addCleanup(p.stop)
        q = patch.object(t73, 'S72', S70R); q.start(); self.addCleanup(q.stop)

    def test_noop_arm_keeps_stock_registers_and_counts_hit(self):
        w70, _ = t73.resizer_writes(S70R.read_bytes())
        w80, u = t73.resizer_writes(IMAGE.read_bytes(), t73.override([(0x68, native_b())]))
        self.assertEqual(w80, w70)
        self.assertEqual(struct.unpack('<I', u.mem_read(t73.s73.OVR+0x3c, 4))[0], 1)


class S80Commands(t73.S73Write):
    def setUp(self):
        p = patch.object(t73, 'S73', IMAGE); p.start(); self.addCleanup(p.stop)


class S80ReleaseSnapshot(t76.S76Snapshot):
    def setUp(self):
        p = patch.object(t76, 'S76', IMAGE); p.start(); self.addCleanup(p.stop)


if __name__ == '__main__': unittest.main()
