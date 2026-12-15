# SPDX-License-Identifier: GPL-2.0-or-later
"""S154: LCD scanout in the camera layout, checked pixel by pixel in QEMU.

Camera facts (USB reads of the controller, mv10/docs/04-USB-RU.md 8.8-8.9 [K]):
GUI overlay 720x480 format 0x30006 ([Y0,Y1,U,V] per pixel pair, colour stride 1440,
alpha plane stride 720) is the screen; the live layer is 720x404 NV12 (0x300004, Y/UV
stride 768) at LCD +0x0600 = y<<16|x = 0x00260000 (38 rows down).

The stock firmware never programs the LCD in QEMU (all LCD registers stay 0, see
docs 15 section 7), so the test plays the camera's register values in itself: planes go
into guest RAM over the debugger, registers are stored by a stock 'str r1,[r0]; bx lr'
(0x1005b910) because debugger writes do not reach MMIO. The frame QEMU renders is
compared with an independent reference computed here with the same BT.601 matrix.
Two frames: overlay over live view, and overlay alone (live layer off, as in menus).
"""
import json
import os
import struct
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

LCD = 0x20144000
STORE_WORD = 0x1005b910            # str r1,[r0]; bx lr  (bytes 01 60 70 47)
W, H, LW, LH, LS = 720, 480, 720, 404, 768
POSITION = 0x00260000
# free display-region RAM (camera's own buffers sit at F1C5AC00 / F1D88000 / ECxxxxxx)
OSD_COLOR, OSD_ALPHA, LIVE_Y, LIVE_UV = 0xf4000000, 0xf4200000, 0xf4400000, 0xf4500000
REPORT = HERE.parents[0] / 'reports/lcd-camera-layout-s154.json'


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else v


def yuv_rgb(y, u, v):
    c, d, e = max(0, y - 16), u - 128, v - 128
    return (clamp((298 * c + 409 * e + 128) >> 8), clamp((298 * c - 100 * d - 208 * e + 128) >> 8),
            clamp((298 * c + 516 * d + 128) >> 8))


def planes():
    color = bytearray(W * H * 2)
    alpha = bytearray(W * H)
    for y in range(H):
        for x in range(0, W, 2):
            o = (y * W + x) * 2
            color[o:o + 4] = bytes(((x * 7 + y) & 0xff, (x * 7 + y + 3) & 0xff, (y * 3) & 0xff, (x // 3) & 0xff))
        for x in range(W):
            # opaque bands where the camera draws its top/bottom info rows, a half-transparent
            # box and a fully opaque box over the live view, transparent elsewhere
            if y < 38 or y >= 442:
                a = 255
            elif 100 <= y < 160 and 100 <= x < 300:
                a = 128
            elif 300 <= y < 340 and 500 <= x < 640:
                a = 255
            else:
                a = 0
            alpha[y * W + x] = a
    live_y = bytearray(LS * LH)
    live_uv = bytearray(LS * (LH // 2))
    for y in range(LH):
        for x in range(LW):
            live_y[y * LS + x] = 16 + (x + 2 * y) % 220
    for y in range(LH // 2):
        for x in range(0, LW, 2):
            live_uv[y * LS + x] = 64 + (x // 4) % 128
            live_uv[y * LS + x + 1] = 200 - (y % 128)
    return bytes(color), bytes(alpha), bytes(live_y), bytes(live_uv)


def reference(color, alpha, live_y, live_uv, live):
    x0, y0 = POSITION & 0xffff, POSITION >> 16
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            p = (0, 0, 0)
            if live and x0 <= x < x0 + LW and y0 <= y < y0 + LH:
                lx, ly = x - x0, y - y0
                uv = (ly // 2) * LS + (lx & ~1)
                p = yuv_rgb(live_y[ly * LS + lx], live_uv[uv], live_uv[uv + 1])
            i = y * W + x
            q = (i & ~1) * 2
            top = yuv_rgb(color[q + (i & 1)], color[q + 2], color[q + 3])
            a = alpha[i]
            out[i * 3:i * 3 + 3] = bytes((top[c] * a + p[c] * (255 - a) + 127) // 255 for c in range(3))
    return bytes(out)


def ppm_pixels(data):
    magic, dims, maximum, pixels = data.split(b'\n', 3)
    assert magic == b'P6' and maximum == b'255', data[:20]
    return tuple(map(int, dims.split())), pixels


def compare(got, want):
    bad = [i for i in range(0, len(want), 3) if got[i:i + 3] != want[i:i + 3]]
    first = bad[0] // 3 if bad else None
    return dict(pixels=len(want) // 3, mismatched=len(bad),
                first=None if first is None else [first % W, first // W,
                                                  list(got[bad[0]:bad[0] + 3]), list(want[bad[0]:bad[0] + 3])])


def run():
    os.environ['PATH'] = os.environ['PATH'] + os.pathsep + r'C:\msys64\mingw64\bin'
    from session_z50 import Session
    import record_probe
    s = Session('lcd-camera-layout-s154', device_env={'Z50_LCD_SCANOUT_TEST': '1'})
    report = dict(camera_layout=dict(osd=f'{W}x{H} 0x30006', live=f'{LW}x{LH} NV12 stride {LS}',
                                     position=hex(POSITION)))
    try:
        s.run_to(0x100531bc, seconds=240)
        gadget = s.remote.memory(STORE_WORD, 4)
        report['gadget'] = gadget.hex()
        assert gadget == bytes.fromhex('01607047'), gadget.hex()
        before = {hex(o): struct.unpack('<I', s.remote.memory(LCD + o, 4))[0] for o in (0x110, 0x2110, 0x2204)}
        report['lcd_before'] = before
        color, alpha, live_y, live_uv = planes()
        t = time.time()
        for address, data in ((OSD_COLOR, color), (OSD_ALPHA, alpha), (LIVE_Y, live_y), (LIVE_UV, live_uv)):
            for o in range(0, len(data), 0x700):
                record_probe.write(s, address + o, data[o:o + 0x700])
        report['planes_written_s'] = round(time.time() - t, 1)

        def store(offset, value):
            record_probe.call_on(s, '02', STORE_WORD | 1, [LCD + offset, value], seconds=30)

        registers = [(0x200, 0x300004), (0x204, LH << 16 | LW), (0x210, LIVE_Y), (0x220, LIVE_UV),
                     (0x240, LS), (0x250, LS), (0x260, 0), (0x600, POSITION),
                     (0x2200, 0x30006), (0x2204, H << 16 | W), (0x2440, OSD_COLOR), (0x24c0, OSD_ALPHA),
                     (0x2500, W * 2), (0x2540, W), (0x110, 1), (0x2110, 1)]
        for offset, value in registers:
            store(offset, value)
        report['lcd_after'] = {hex(o): hex(struct.unpack('<I', s.remote.memory(LCD + o, 4))[0])
                               for o, _ in registers}
        frames = {}
        for name, live in (('overlay+live', True), ('overlay-only', False)):
            if not live:
                store(0x110, 0)
            ppm = s.graphics / 'gui-latest.ppm'
            if ppm.exists():
                ppm.unlink()
            s.run_for(3)
            if not ppm.exists():
                frames[name] = dict(error='no frame rendered')
                continue
            size, got = ppm_pixels(ppm.read_bytes())
            s.frame('s154-' + name.replace('+', '-'))
            result = compare(got, reference(color, alpha, live_y, live_uv, live)) if size == (W, H) else {}
            frames[name] = dict(size=list(size), **result)
        report['frames'] = frames
    finally:
        s.close()
    log = (s.out / 'devices.log').read_text(encoding='utf-8', errors='replace')
    report['scanout_log'] = [l for l in log.splitlines() if 'Z50_LCD_SCANOUT' in l][:4]
    report['directory'] = str(s.out)
    report['passed'] = all(f.get('mismatched') == 0 for f in report['frames'].values())
    REPORT.write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    return report


class CameraLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = run()

    def test_lcd_untouched_by_firmware(self):
        """Documents the gate: the stock boot leaves the LCD controller unprogrammed."""
        self.assertEqual(set(self.report['lcd_before'].values()), {0})

    def test_overlay_over_live(self):
        self.assertEqual(self.report['frames']['overlay+live'].get('mismatched'), 0, self.report['frames'])

    def test_overlay_only(self):
        self.assertEqual(self.report['frames']['overlay-only'].get('mismatched'), 0, self.report['frames'])

    def test_log_names_layout(self):
        self.assertTrue(any('layout=camera' in l and 'position=0,38' in l for l in self.report['scanout_log']),
                        self.report['scanout_log'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
