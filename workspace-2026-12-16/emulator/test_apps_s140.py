"""S140 applications (exclusive Snake) as compiled ARM code in Unicorn. NES.NKA: test_apps_s142.py
(this file keeps the machine fixture and the picture check it uses).

The NKA image is placed in heap memory the way the loader does it (relocations, zero bss); every firmware
service, the kernel calls, the card file, the keys, the clock and the overlay are fixtures of this test, so
it covers our application code only. Native evidence is separate: kernel suspend/resume and the clock in
QEMU (reports/s139/sus-probe-r2.json, reports/s140/api-probe.json), the loader in S138.
"""
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'tools/nka/nes')]
import build_nka as nka
import testrom
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_INTR
from unicorn.arm_const import *

HEAP, STACK, STOP, API, STATE = 0xc3000000, 0x60000000, 0x600ff000, 0x11e18000, 0xd0395f00
KEYS, TOUCH, LCD, TASKS_POINTER, TASKS = 0xc25565e8, 0xc18171a4, 0x20144000, 0xc18fff98, 0xc2a58008
COLOR, ALPHA, W, H = 0xc8000000, 0xc8100000, 720, 480
FILE_OK = 0x04390080
SERVICES = dict(malloc=0x10172348, free=0x1017235a, memcpy=0x10172fb4, bzero=0x10173018, cache_ci=0x101db080,
                clean=0x101db010, inval=0x101db04c, cre=0x10035fdc, sta=0x10036444, dly=0x10036094, ext=0x100360e4,
                exd=0x1005223c, path=0x102e3642, open=0x102e3646, read_handle=0x102924ca, write=0x102924fa,
                close=0x102e36d2, setting=0x10172412, log=0x11e18100, otm=0x10036174, read=0x102e37b8)
THUMB = {'malloc', 'free', 'bzero', 'cache_ci', 'clean', 'inval', 'path', 'open', 'read_handle', 'write', 'close',
         'setting', 'log', 'read'}
API_ORDER = ('malloc', 'free', 'memcpy', 'bzero', 'cache_ci', 'clean', 'inval', 'cre', 'sta', 'dly', 'ext', 'exd',
             'path', 'open', 'read_handle', 'write', 'close', 'setting')
UI = ('APPIDLE', 'APPMENU', 'APPPLAY', 'APPLV', 'APPMSG', 'APPTHUMB')
BIT = dict(up=(0, 5), down=(0, 4), left=(0, 6), right=(0, 7), ok=(1, 0), menu=(1, 15), fn1=(0, 14), fn2=(2, 14), i=(1, 10))


class Machine:
    """One application run. on_wait(machine, n) is called at the n-th tk_dly_tsk (the scenario)."""

    def __init__(self, app, files=None, on_wait=None, heap_limit=None):
        self.u = u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.files, self.on_wait, self.heap_limit = dict(files or {}), on_wait, heap_limit
        self.clock, self.waits, self.top, self.live, self.position = 1000, [], HEAP, {}, {}
        self.svc, self.log, self.cleaned = [], [], []
        for at, n in ((HEAP, 0x400000), (STACK, 0x100000), (API & ~0xfff, 0x1000), (STATE & ~0xfff, 0x1000),
                      (KEYS & ~0xfff, 0x1000), (TOUCH & ~0xfff, 0x1000), (LCD, 0x4000), (TASKS_POINTER & ~0xfff, 0x1000),
                      (TASKS & ~0xfff, 0x10000), (COLOR, 0x200000)):
            u.mem_map(at, n)
        for name, at in SERVICES.items():
            if not any(a <= at < z for a, z, _ in u.mem_regions()):
                u.mem_map(at & ~0xfff, 0x1000)
            u.hook_add(UC_HOOK_CODE, self.service, name, begin=at, end=at)
        u.hook_add(UC_HOOK_INTR, self.interrupt)
        table = [1, 0] + [SERVICES[k] | (k in THUMB) for k in API_ORDER]
        table += [KEYS, LCD, 0, 0, SERVICES['log'] | 1, STATE + 4, TOUCH]
        table[1] = 4*len(table)
        u.mem_write(API, struct.pack(f'<{len(table)}I', *table))
        u.mem_write(TASKS_POINTER, struct.pack('<I', TASKS))
        for i, name in enumerate(('SYSCTL', 'GUISRV') + UI):
            cell = TASKS + (i + 3)*0xd8
            u.mem_write(cell + 8, struct.pack('<I', 0x010000c0 + i))
            u.mem_write(cell + 0xcc, name.encode()[:8])
        self.ids = {name: 0x010000c2 + i for i, name in enumerate(UI)}
        for off, value in ((0x2110, 1), (0x2200, 0x30006), (0x2204, H << 16 | W), (0x2440, COLOR), (0x24c0, ALPHA),
                           (0x2500, W*2), (0x2540, W)):
            u.mem_write(LCD + off, struct.pack('<I', value))
        self.camera_picture = (bytes(range(256))*((W*2*H)//256 + 1))[:W*2*H], (b'\x40\x00\x80'*(W*H))[:W*H]
        u.mem_write(COLOR, self.camera_picture[0])
        u.mem_write(ALPHA, self.camera_picture[1])
        u.mem_write(KEYS, struct.pack('<3I', 0x200, 0, 0))
        header = struct.unpack_from(nka.HEADER, app)
        _, size, _, image, bss, entry, reloc_off, relocs = header[:8]
        self.base = self.malloc(image + bss, limited=False)
        body = bytearray(app[size:size + image])
        for site in struct.unpack_from(f'<{relocs}I', body, reloc_off):
            struct.pack_into('<I', body, site, struct.unpack_from('<I', body, site)[0] + self.base)
        u.mem_write(self.base, bytes(body) + bytes(bss))
        self.entry = self.base + entry

    def malloc(self, size, limited=True):
        if limited and self.heap_limit is not None and size > self.heap_limit:
            return 0
        at, self.top = self.top, self.top + ((size + 0x3f) & ~0x1f)
        self.u.mem_write(at, b'\xa5'*size)                       # heap memory is not zero
        self.live[at] = size
        return at

    def keys(self, *names):
        words = [0x200, 0, 0]
        for name in names:
            words[BIT[name][0]] |= 1 << BIT[name][1]
        self.u.mem_write(KEYS, struct.pack('<3I', *words))

    def osd(self):
        return bytes(self.u.mem_read(COLOR, W*2*H)), bytes(self.u.mem_read(ALPHA, W*H))

    def service(self, u, address, size, name):
        r = [u.reg_read(UC_ARM_REG_R0 + i) for i in range(4)]
        result = 0
        if name == 'malloc':
            result = self.malloc(r[0])
        elif name == 'free':
            del self.live[r[0]]
        elif name == 'memcpy':
            u.mem_write(r[0], bytes(u.mem_read(r[1], r[2])))
            result = r[0]
        elif name == 'bzero':
            u.mem_write(r[0], bytes(r[1]))
        elif name == 'clean':
            self.cleaned.append((r[0], r[1]))
        elif name == 'dly':
            self.clock += r[0]
            self.waits.append(r[0])
            if self.on_wait:
                self.on_wait(self, len(self.waits))
        elif name == 'otm':
            self.clock += 1                                       # time passes between two readings
            u.mem_write(r[0], struct.pack('<iI', 0, self.clock))
        elif name == 'path':
            u.mem_write(r[0], struct.pack('<I', r[1]))
        elif name == 'open':
            path = bytes(u.mem_read(struct.unpack('<I', bytes(u.mem_read(r[0], 4)))[0], 40)).split(b'\0')[0].decode()
            result = FILE_OK if path in self.files and r[1] == 0 else 0x0439008c
            if result == FILE_OK:
                self.position[r[0]] = [path, 0]
        elif name == 'read':
            path, at = self.position[r[0]]
            assert any(a <= r[1] and r[1] + r[2] <= a + n for a, n in self.live.items()), 'card read outside a heap block'
            data = self.files[path][at:at + r[2]]
            u.mem_write(r[1], data)
            u.mem_write(r[3], struct.pack('<I', len(data)))
            self.position[r[0]][1] += len(data)
            result = FILE_OK
        elif name == 'close':
            del self.position[r[0]]
            result = FILE_OK
        elif name == 'log':
            self.log.append(bytes(u.mem_read(r[0], 60)).split(b'\0')[0].decode())
        elif name not in ('cache_ci', 'inval'):
            raise AssertionError(f'service {name} is not expected from an application')
        u.reg_write(UC_ARM_REG_R0, result)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def interrupt(self, u, number, _):
        code, task = u.reg_read(UC_ARM_REG_R12), u.reg_read(UC_ARM_REG_R0)
        assert number == 2 and code in (0x80180100, 0x80190100), f'unexpected exception {number} code {code:#x}'
        self.svc.append(('sus' if code == 0x80180100 else 'rsm', task, len(self.waits)))
        u.reg_write(UC_ARM_REG_R0, 0)

    def run(self):
        u = self.u
        u.reg_write(UC_ARM_REG_R0, API)
        u.reg_write(UC_ARM_REG_R1, 0)
        u.reg_write(UC_ARM_REG_R2, 0)
        u.reg_write(UC_ARM_REG_SP, STACK + 0xf0000)
        u.reg_write(UC_ARM_REG_LR, STOP | 1)
        u.emu_start(self.entry, STOP)
        assert u.reg_read(UC_ARM_REG_PC) == STOP and u.reg_read(UC_ARM_REG_SP) == STACK + 0xf0000
        result = u.reg_read(UC_ARM_REG_R0)
        return result - (1 << 32) if result >> 31 else result


class Apps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snake, _ = nka.build_app('snakex')
        cls.nes, cls.nes_info = nka.build_app('nes')
        cls.rom = testrom.build()

    def exclusive(self, m, first_wait=1):
        """All six UI tasks suspended after the first wait and before anything is drawn, resumed in reverse at the end."""
        ids = [m.ids[k] for k in UI]
        self.assertEqual([(k, t) for k, t, _ in m.svc], [('sus', t) for t in ids] + [('rsm', t) for t in reversed(ids)])
        self.assertTrue(all(n == first_wait for k, _, n in m.svc if k == 'sus'))
        self.assertEqual(m.osd(), m.camera_picture)               # the camera picture is back
        self.assertEqual(list(m.live), [m.base])                  # nothing left allocated but the image itself
        self.assertFalse(m.position)

    def test_snake_owns_the_screen_and_gives_it_back(self):
        seen = {}

        def scenario(m, n):
            if n == 1:
                self.assertEqual(m.osd(), m.camera_picture)       # nothing drawn before the UI stops
                m.keys('ok')                                      # still held from the menu
            elif n == 4:
                m.keys()
            elif n == 30:
                seen['game'] = m.osd()
                m.keys('menu')
            elif n == 34:
                m.keys()
        m = Machine(self.snake, on_wait=scenario)
        self.assertEqual(m.run(), 0)
        self.exclusive(m)
        self.assertEqual(set(seen['game'][1]), {255})             # opaque over the whole screen
        self.assertNotEqual(seen['game'][0], m.camera_picture[0])
        self.assertEqual(m.waits[0], 300)
        self.assertGreaterEqual(len(m.waits), 34)                 # waited for MENU to be released before resuming

    def test_snake_without_memory_for_the_copy_and_touch_exit(self):
        def scenario(m, n):
            if n == 20:
                m.u.mem_write(TOUCH, struct.pack('<I', 0x100))
        m = Machine(self.snake, on_wait=scenario, heap_limit=0x10000)
        m.run()
        self.assertEqual(len(m.svc), 12)
        self.assertEqual(m.osd()[1], bytes(W*H))                  # no copy: the overlay is left transparent
        self.assertLess(len(m.waits), 25)

    def test_snake_leaves_when_the_overlay_is_not_recognised(self):
        m = Machine(self.snake)
        m.u.mem_write(LCD + 0x2110, bytes(4))
        self.assertEqual(m.run(), -2)
        self.assertEqual(m.svc, [])                               # nothing suspended, nothing drawn
        self.assertEqual(m.osd(), m.camera_picture)

    def nes_picture(self, colour, alpha, scroll, sprite1=0x63):
        import re
        text = (ROOT/'tools/nka/nes/nes_core.c').read_text(encoding='utf8')
        block = text[text.index('NES_RGB[64][3] = {'):]
        rgb = [tuple(map(int, x)) for x in re.findall(r'\{(\d+),(\d+),(\d+)\}', block[:block.index('};')])]

        def pair(r, g, b):
            y = ((66*r + 129*g + 25*b + 128) >> 8) + 16
            u = ((-38*r - 74*g + 112*b + 128) >> 8) + 128
            v = ((112*r - 94*g - 18*b + 128) >> 8) + 128
            return bytes((y, y, u, v))
        pairs = [pair(*c) for c in rgb]
        black = pair(0, 0, 0)
        want = testrom.expected(scroll, sprite1)
        self.assertEqual(set(alpha), {255})
        for y in range(H):
            row = colour[y*W*2:(y + 1)*W*2]
            expect = black*52 + b''.join(pairs[c] for c in want[y // 2]) + black*52
            self.assertEqual(row, expect, f'overlay line {y}')

    def test_image_fits_the_loader_limits(self):
        self.assertLess(self.nes_info['image'], 512*1024)
        self.assertLess(self.nes_info['bss'], 512*1024)


if __name__ == '__main__':
    unittest.main()
