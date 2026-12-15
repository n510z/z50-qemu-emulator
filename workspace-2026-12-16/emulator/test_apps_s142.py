"""S142 NES.NKA (list of games, settings, sound) as compiled ARM code in Unicorn.

Everything outside the application is a fixture of this test: the card (files, the folder listing call with the
entry layout seen in native QEMU, reports/s142/dir-probe.json), the keys, the clock, the overlay and a model of
the sound driver (BAudioService) written from the decompiled dispatcher 0x100dd2dc: the state table
0x106330f8 of the stock image, the fields each command reads and writes, and a player that reads the ring by
the fixture clock and reports every block. The model says what our code sends; it is NOT evidence that the
camera plays sound.
"""
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'tools/nka/nes'), str(ROOT/'emulator')]
import build_nka as nka
import testrom
import test_nes_sound
from test_apps_s140 import Machine, BIT, COLOR, ALPHA, W, H, FILE_OK, UI, STACK, TOUCH
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *

BIT.update(iso=(1, 29), ael=(0, 13), delete=(1, 14), expcomp=(0, 10))
LIST, POST, TRAMPOLINE = 0x102e38ba, 0x100dbc02, STACK + 0xfe000
DRIVER, PARAMETERS = 0xc1808b00, 0xc1d49000
# commands allowed per driver state: the stock table 0x106330f8 (columns 0x101 0x102 0x10a 0x103 0x104 0x105 0x106 0x107 0x108)
ALLOWED = {0x101: (4, 5), 0x102: (2, 3, 4, 5), 0x103: (1,), 0x104: (1,), 0x105: (2,), 0x106: (4,), 0x107: (2, 3), 0x108: (4, 5)}
MIC_RING = (5, 0x17760, 0, 0x5dd8, 1, 0xc9a80200, 0x101744af, 0x101744bb)       # camera, reports/s141/audio-idle
BLOCK, BLOCKS = 0x17760, 4
FONT = {tuple(int(x, 16) for x in g): chr(32 + i) for i, g in enumerate(
    re.findall(r'\{(0x\w\w),(0x\w\w),(0x\w\w),(0x\w\w),(0x\w\w),(0x\w\w),(0x\w\w)\}', (ROOT/'tools/nka/z50_text.h').read_text(encoding='utf8')))}


class Camera(Machine):
    """Machine + folder listing, file writing and the sound driver model. Starts in movie mode: microphone runs."""

    def __init__(self, app, files=None, on_wait=None, heap_limit=None, refuse=(), silent=False, state=5):
        super().__init__(app, files, on_wait, heap_limit)
        u = self.u
        for at in (DRIVER & ~0xfff, PARAMETERS & ~0xfff, LIST & ~0xfff, POST & ~0xfff):
            if not any(a <= at < z for a, z, _ in u.mem_regions()):
                u.mem_map(at, 0x1000)
        for name, at in (('list', LIST), ('post', POST), ('return', TRAMPOLINE)):
            u.hook_add(UC_HOOK_CODE, self.service, name, begin=at, end=at)
        self.refuse, self.silent, self.nested = set(refuse), silent, None
        self.sound, self.played, self.written, self.handles, self.playing = [], [], {}, {}, None
        u.mem_write(DRIVER + 0x38, struct.pack('<I', 0x101cf1a7))
        u.mem_write(DRIVER + 0x44, bytes((0, 0, 0, 1, 0, 0, 1, 5, 1, 5, 5, 5, 0, state, 1, 0)))
        if state == 5:
            for off, value in ((0x64, 1), (0x70, 1), (0x74, 1), (0x78, 1)):
                u.mem_write(DRIVER + off, struct.pack('<I', value))
            u.mem_write(PARAMETERS + 0x7dc, struct.pack('<8I', *MIC_RING))
            u.mem_write(PARAMETERS + 0x81c, struct.pack('<II', 1, 0x1515))
        self.driver_at_start = self.driver_ram()

    # ---- helpers
    def byte(self, off, value=None):
        if value is None:
            return self.u.mem_read(DRIVER + off, 1)[0]
        self.u.mem_write(DRIVER + off, bytes((value,)))

    def word(self, at, value=None):
        if value is None:
            return struct.unpack('<I', bytes(self.u.mem_read(at, 4)))[0]
        self.u.mem_write(at, struct.pack('<I', value))

    def driver_ram(self):
        u = self.u
        return (bytes(u.mem_read(DRIVER + 0x38, 4)), bytes(u.mem_read(DRIVER + 0x44, 16)), bytes(u.mem_read(DRIVER + 0x64, 4)),
                bytes(u.mem_read(DRIVER + 0x74, 8)), bytes(u.mem_read(PARAMETERS + 0x7dc, 0x20)), bytes(u.mem_read(PARAMETERS + 0x81c, 0x1c)))

    def text(self, row):
        """Characters of one text row of the overlay, read back through the font."""
        colour = bytes(self.u.mem_read(COLOR + row*32*W*2, 32*W*2))
        out = ''
        for column in range(30):
            cell = lambda x, y: colour[y*W*2 + (column*24 + x)*2:][:4]  # noqa: E731
            paper = cell(20, 0)
            glyph = tuple(sum((cell(dot*4, line*4) != paper) << (4 - dot) for dot in range(5)) for line in range(7))
            out += FONT.get(glyph, '\x7f')
        return out.rstrip()

    def calls(self, calls, result):
        self.nested = dict(calls=list(calls), lr=self.u.reg_read(UC_ARM_REG_LR), result=result)
        self.next_call()

    def next_call(self):
        u, n = self.u, self.nested
        if n['calls']:
            function, arguments = n['calls'].pop(0)
            for i, value in enumerate(arguments):
                u.reg_write(UC_ARM_REG_R0 + i, value)
            u.reg_write(UC_ARM_REG_LR, TRAMPOLINE | 1)
            u.reg_write(UC_ARM_REG_PC, function)
        else:
            self.nested = None
            u.reg_write(UC_ARM_REG_R0, n['result'])
            u.reg_write(UC_ARM_REG_PC, n['lr'])

    # ---- the sound driver
    def post(self, message):
        u = self.u
        reply, code, at, context = struct.unpack('<4I', bytes(u.mem_read(message + 0xc, 16)))
        p = bytearray(u.mem_read(at, 40))
        state, command = self.byte(0x51), code & 0xfff
        ok = state in ALLOWED.get(command, ()) and command not in self.refuse
        self.sound.append((command, state, bytes(p), reply))
        result_at = {0x101: 0x10, 0x102: 0xc, 0x103: 4, 0x104: 8, 0x105: 4, 0x106: 8, 0x107: 0, 0x108: 0, 0x109: 0x20}[command]
        if command == 0x109:
            ok = True
            words = list(struct.unpack('<8I', p[:32]))
            words[3] = words[1]//4 if state in (2, 3, 4, 5) else 0
            u.mem_write(PARAMETERS + 0x7dc, struct.pack('<8I', *words))
            if state in (2, 3, 4, 5):
                self.word(DRIVER + 0x64, 1)
        elif not ok:
            pass
        elif command == 0x108:
            self.byte(0x51, 1); self.word(DRIVER + 0x64, 0)
        elif command == 0x103:
            for off, value in zip((0x4b, 0x4c, 0x4d, 0x50), p[:4]):
                self.byte(off, value)
            u.mem_write(PARAMETERS + 0x75c, bytes(0x2c))
            self.byte(0x51, 2)
        elif command == 0x102 and state in (2, 3):
            assert p[0] == 0 and tuple(p[4:8]) == (1, 0, 0, 0) and p[9] == 0, 'the path bytes of the camera player'
            u.mem_write(PARAMETERS + 0x75c, struct.pack('<II', 1, p[8]))
        elif command == 0x105:
            ring = struct.unpack('<8I', bytes(u.mem_read(PARAMETERS + 0x7dc, 32)))
            ok = self.word(DRIVER + 0x64) == 1 and self.word(PARAMETERS + 0x75c) == 1
            if ok:
                assert ring[:5] == (BLOCKS, BLOCK, 0, BLOCK//4, 1) and ring[7] == 0 and ring[5] % 0x400 == 0
                assert any(a <= ring[5] and ring[5] + BLOCK*BLOCKS <= a + n for a, n in self.live.items()), 'ring outside its heap block'
                self.byte(0x44, p[0]); self.byte(0x51, 3)
                self.playing = dict(start=self.clock, frames=0, reported=0, base=ring[5], done=ring[6])
        elif command == 0x107:
            self.advance()
            self.playing = None
            self.byte(0x51, 1); self.word(DRIVER + 0x64, 0)
        elif command == 0x104:
            for off, value in zip((0x4b, 0x4c, 0x4e, 0x50), p[:4]):
                self.byte(off, value)
            u.mem_write(DRIVER + 0x38, bytes(p[4:8]))
            self.byte(0x51, 4)
        elif command == 0x101:
            u.mem_write(PARAMETERS + 0x81c, struct.pack('<IBBxxIBBxxIBBxxB', p[4], p[7], p[8], p[5], p[9], p[10], p[6], p[11], p[12], p[0]))
        elif command == 0x106:
            ok = self.word(DRIVER + 0x64) == 1
            if ok:
                self.byte(0x44, p[0]); self.word(DRIVER + 0x74, p[4]); self.word(DRIVER + 0x78, p[5])
                self.word(DRIVER + 0x70, 1); self.byte(0x51, 5)
        if command not in (0x107, 0x108) or not ok:
            u.mem_write(at + result_at, struct.pack('<I', int(ok)))
        else:
            u.mem_write(at, struct.pack('<I', 1))
        if reply and not self.silent and command not in (0x107, 0x108):
            self.calls([(reply, (code, context))], 1)
        else:
            assert command in (0x107, 0x108) or self.silent or not reply
            u.reg_write(UC_ARM_REG_R0, 1)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def advance(self):
        """The player reads the ring up to the present moment of the fixture clock; -> block reports that are due."""
        g, due = self.playing, []
        if not g:
            return due
        target = (self.clock - g['start'])*48
        while g['frames'] < target:
            at = g['frames'] % (BLOCK*BLOCKS//4)
            n = min(target - g['frames'], BLOCK*BLOCKS//4 - at)
            data = struct.unpack(f'<{2*n}h', bytes(self.u.mem_read(g['base'] + at*4, n*4)))
            assert data[0::2] == data[1::2], 'both channels carry the same samples'
            self.played += data[0::2]
            g['frames'] += n
        while (g['reported'] + 1)*(BLOCK//4) <= g['frames']:
            index = g['reported'] % BLOCKS
            due.append((g['done'], (g['base'] + index*BLOCK, 0, index, 0)))
            g['reported'] += 1
        return due

    # ---- services
    def service(self, u, address, size, name):
        r = [u.reg_read(UC_ARM_REG_R0 + i) for i in range(4)]
        if name == 'return':
            self.next_call()
        elif name == 'post':
            self.post(r[0])
        elif name == 'list':
            folder = bytes(u.mem_read(r[0], 40)).split(b'\0')[0].decode()
            assert r[1] == 0x27
            block = self.malloc(0x220*8, limited=False)
            del self.live[block]
            calls = []
            names = [p[len(folder):] for p in list(self.files) if p.startswith(folder) and '\\' not in p[len(folder):]]
            for i, entry in enumerate(names[:8]):
                at = block + 0x220*i
                u.mem_write(at, entry.encode() + b'\0' + b'LEFTOVER'[:12 - len(entry)])
                u.mem_write(at + 0x20e, bytes((0x10 if self.files[folder + entry] is None else 0x20,)))
                u.mem_write(at + 0x218, struct.pack('<I', len(self.files[folder + entry] or b'')))
                calls.append((r[2], (at,)))
            self.calls(calls, 0x04390084)
        elif name == 'open' and r[1] == 0x301:
            path = bytes(u.mem_read(self.word(r[0]), 40)).split(b'\0')[0].decode()
            self.handles[len(self.handles) + 7] = path
            self.written[path] = b''
            self.word(r[0] + 8, len(self.handles) + 6)
            self.position[r[0]] = [path, 0]
            u.reg_write(UC_ARM_REG_R0, FILE_OK)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        elif name == 'write':
            self.written[self.handles[r[0]]] += bytes(u.mem_read(r[1], r[2]))
            u.mem_write(r[3], struct.pack('<I', r[2]))
            u.reg_write(UC_ARM_REG_R0, FILE_OK)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        elif name == 'open' and bytes(u.mem_read(self.word(r[0]), 40)).split(b'\0')[0].decode() in self.files \
                and self.files[bytes(u.mem_read(self.word(r[0]), 40)).split(b'\0')[0].decode()] is None:
            u.reg_write(UC_ARM_REG_R0, 0x0439008c)                    # a folder is not a file
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        else:
            super().service(u, address, size, name)
            if name == 'dly':
                due = self.advance()
                if due:
                    self.calls(due, 0)


def pulse_cartridge():
    """440 Hz square wave, no picture."""
    return test_nes_sound.cartridge([(0x4017, 0x40), (0x4015, 0x0f), (0x4000, 0xbf), (0x4001, 0x08), (0x4002, 0xfd), (0x4003, 0x00)])


def tone(samples):
    """(Hz from rising crossings, peak) of a stretch of samples."""
    marks = [i for i, (a, b) in enumerate(zip(samples, samples[1:])) if a < 0 <= b]
    return (len(marks) - 1)*48000/(marks[-1] - marks[0]) if len(marks) > 2 else 0, max(map(abs, samples))


class Nes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # the saved S142 build: the source has moved on (S145 gamepad, test_apps_s145.py)
        cls.app = (ROOT/'output/apps/s142/NES.NKA').read_bytes()
        header = struct.unpack_from(nka.HEADER, cls.app)
        cls.info = dict(image=header[3], bss=header[4])
        cls.rom = testrom.build()
        cls.card = {'A:\\NES\\ZELDA.NES': cls.rom, 'A:\\NES\\NOTES.TXT': b'text', 'A:\\MARIO.NES': cls.rom,
                    'A:\\NES\\BROKEN.NES': b'not a cartridge file'*4, 'A:\\DCIM': None, 'A:\\NES\\sub.nes': None}

    def script(self, steps, seen=None):
        """steps: {wait number: keys tuple or callable}. Keys are held until the next step."""
        def scenario(m, n):
            step = steps.get(n)
            if callable(step):
                step(m)
            elif step is not None:
                m.keys(*step)
        return scenario

    def finished(self, m):
        ids = [m.ids[k] for k in UI]
        self.assertEqual([(k, t) for k, t, _ in m.svc], [('sus', t) for t in ids] + [('rsm', t) for t in reversed(ids)])
        self.assertEqual(m.osd(), m.camera_picture)
        self.assertEqual(list(m.live), [m.base])
        self.assertFalse(m.position)
        self.assertIsNone(m.playing)
        self.assertIn('A:\\NESLOG.TXT', m.written)

    def test_list_settings_game_and_pause(self):
        seen = {}

        def look(name):
            return lambda m: seen.__setitem__(name, [m.text(r) for r in range(15)])
        steps = {3: look('list'), 4: ('down',), 6: (), 8: look('second'), 9: ('right',), 11: (), 13: look('settings'),
                 14: ('down',), 16: (), 17: ('down',), 19: (), 20: ('left',), 22: (), 24: look('key'), 25: ('menu',), 27: (),
                 29: ('ok',), 31: (), 80: lambda m: seen.__setitem__('game', m.osd()), 81: ('menu',), 83: (), 86: look('pause'),
                 87: ('up',), 89: (), 91: look('exit'), 92: ('ok',), 94: ()}
        m = Camera(self.app, self.card, on_wait=self.script(steps), state=1)
        frames = m.run()
        self.finished(m)
        self.assertEqual(seen['list'][0], ' NES - CHOOSE A GAME')
        self.assertEqual(seen['list'][2:6], [' > BROKEN.NES', '   MARIO.NES', '   ZELDA.NES', ''])   # by name; folders and other files left out
        self.assertEqual(seen['second'][2:5], ['   BROKEN.NES', ' > MARIO.NES', '   ZELDA.NES'])
        self.assertEqual(seen['settings'][0], ' SETTINGS')
        self.assertEqual(seen['settings'][2:9], [' > VOLUME          5', '   SOUND          ON', '   BUTTON A       FN1 OR AE-L',
                                                 '   BUTTON B       FN2 OR ISO', '   SELECT         I', '   START          OK',
                                                 '   EXIT TO CAMERA'])
        self.assertEqual(seen['key'][4], ' > BUTTON A       DELETE')            # one step back from the first choice
        self.assertEqual(seen['pause'][0], ' PAUSE')
        self.assertEqual(seen['pause'][2], ' > CONTINUE')
        self.assertEqual(seen['exit'][10], ' > EXIT TO CAMERA')
        self.assertTrue(40 <= frames <= 52, frames)
        self.assertEqual(len({seen['game'][0][i:i + 4] for i in range(0, 52*4, 4)}), 1)   # black beside the picture
        config = m.written['A:\\NES.CFG']
        self.assertEqual(len(config), 36)
        self.assertEqual(config[:12], b'NCF1' + bytes((5, 1, 9, 1, 7, 8, 0, 0)))
        self.assertEqual(config[12:].rstrip(b'\0'), b'A:\\MARIO.NES')
        self.assertIn(b'GAMES 3', m.written['A:\\NESLOG.TXT'])

    def test_sound_takes_the_stream_and_gives_the_microphone_back(self):
        card = {'A:\\NES\\TONE.NES': pulse_cartridge()}
        steps = {3: ('ok',), 5: (), 150: ('menu',), 152: (), 155: ('down',), 157: (), 158: ('right',), 160: (), 162: ('up',), 164: (),
                 166: ('up',), 168: (), 170: ('ok',), 172: ()}
        m = Camera(self.app, card, on_wait=self.script(steps))
        m.run()
        self.finished(m)
        self.assertEqual([c for c, *_ in m.sound], [0x108, 0x103, 0x102, 0x109, 0x105, 0x102, 0x107, 0x104, 0x109, 0x101, 0x106])
        self.assertEqual([s for _, s, *_ in m.sound], [5, 1, 2, 2, 2, 3, 3, 1, 4, 4, 4])
        self.assertTrue(all(not reply for c, _, _, reply in m.sound if c in (0x107, 0x108)))   # no pointer left in the driver
        self.assertEqual(m.sound[2][2][8:12], bytes((15, 0, 15, 15)))    # volume 5 -> 15 units, the camera's own value
        self.assertEqual(m.sound[5][2][8:12], bytes((18, 0, 18, 18)))    # one step up in the pause menu
        self.assertEqual(m.sound[1][2][:4], bytes((5, 1, 5, 0)))
        self.assertEqual(m.driver_ram(), m.driver_at_start)              # microphone state as it was found
        self.assertEqual(m.word(PARAMETERS + 0x7f4), MIC_RING[6])
        played = m.played
        self.assertGreater(len(played), 48000)
        self.assertEqual(max(map(abs, played[:2000])), 0)                # the lead before the first samples
        hz, peak = tone(played[12000:60000])
        self.assertAlmostEqual(hz, 440.4, delta=1.5)
        self.assertTrue(4000 < peak < 9000, peak)                        # the core's level times 3
        gaps = [i for i in range(12000, 60000, 240) if max(map(abs, played[i:i + 240])) == 0]
        self.assertEqual(gaps, [])                                       # no hole of 5 ms in the stream
        log = m.written['A:\\NESLOG.TXT'].decode()
        self.assertIn('FAILED 0 DEAD 0', log)
        self.assertIn(' 0:5 8:1 3:2 2:2 9:2 5:3 7:1 4:4 9:4 1:4 6:5', log)
        self.assertEqual(m.written['A:\\NES.CFG'][4], 6)

    def test_sound_refused_by_the_driver(self):
        card = {'A:\\NES\\TONE.NES': pulse_cartridge()}
        steps = {3: ('ok',), 5: (), 60: ('menu',), 62: (), 64: lambda m: self.assertEqual(m.text(12), ' NO SOUND: STEP 05'),
                 65: ('up',), 67: (), 69: ('ok',), 71: ()}
        m = Camera(self.app, card, on_wait=self.script(steps), refuse={0x105})
        self.assertGreater(m.run(), 20)                                  # the game runs without sound
        self.finished(m)
        self.assertEqual([c for c, *_ in m.sound], [0x108, 0x103, 0x102, 0x109, 0x105, 0x107, 0x104, 0x109, 0x101, 0x106])
        self.assertEqual(m.driver_ram(), m.driver_at_start)
        self.assertEqual(m.played, [])

    def test_driver_that_does_not_answer(self):
        card = {'A:\\NES\\TONE.NES': pulse_cartridge()}
        steps = {3: ('ok',), 5: (), 1060: ('menu',), 1062: (), 1065: ('up',), 1067: (), 1069: ('ok',), 1071: ()}
        m = Camera(self.app, card, on_wait=self.script(steps), silent=True, state=1)
        self.assertGreater(m.run(), 20)
        self.assertEqual([c for c, *_ in m.sound], [0x103])              # one unanswered message, then nothing more
        self.assertIn(b'DEAD 1', m.written['A:\\NESLOG.TXT'])

    def test_stream_in_use_is_left_alone(self):
        card = {'A:\\NES\\TONE.NES': pulse_cartridge()}
        steps = {3: ('ok',), 5: (), 40: ('menu',), 42: (), 45: ('up',), 47: (), 49: ('ok',), 51: ()}
        m = Camera(self.app, card, on_wait=self.script(steps), state=3)
        m.run()
        self.assertEqual(m.sound, [])

    def test_sound_off_and_keys_from_the_settings_file(self):
        """Sound off: no message to the driver. ISO is A: sprite 1 of the test cartridge moves up one line per frame."""
        config = b'NCF1' + bytes((7, 0, 5, 1, 7, 8, 0, 0)) + b'A:\\NES\\ZELDA.NES'.ljust(24, b'\0')
        seen = {}
        steps = {3: lambda m: seen.__setitem__('list', m.text(4)), 4: ('ok',), 6: (), 16: ('iso',), 21: (),
                 46: lambda m: seen.__setitem__('game', m.osd()), 47: ('menu',), 49: (), 52: ('up',), 54: (), 56: ('ok',), 58: ()}
        m = Camera(self.app, dict(self.card, **{'A:\\NES.CFG': config}), on_wait=self.script(steps))
        m.run()
        self.finished(m)
        self.assertEqual(seen['list'], ' > ZELDA.NES')                   # the last game is under the cursor
        self.assertEqual(m.sound, [])
        self.assertNotIn('A:\\NES.CFG', m.written)                       # nothing changed: the card is not written
        import test_apps_s140
        check = test_apps_s140.Apps('nes_picture')
        check.nes_picture(*seen['game'], 0, 0x63 - 5)

    def test_bad_file_and_empty_card(self):
        seen = {}
        steps = {3: ('ok',), 5: (), 8: lambda m: seen.__setitem__('error', [m.text(5), m.text(7)]),
                 120: lambda m: seen.__setitem__('back', m.text(0)), 121: ('menu',), 123: ()}
        m = Camera(self.app, self.card, on_wait=self.script(steps))
        self.assertEqual(m.run(), 0)
        self.finished(m)
        self.assertEqual(seen['error'], [' NOT A MAPPER 0-3 CARTRIDGE', ' BROKEN.NES'])
        self.assertEqual(seen['back'], ' NES - CHOOSE A GAME')
        steps = {3: lambda m: seen.__setitem__('empty', [m.text(5), m.text(14)]), 4: ('ok',), 6: (), 8: ('menu',), 10: ()}
        m = Camera(self.app, {}, on_wait=self.script(steps))
        self.assertEqual(m.run(), 0)
        self.finished(m)
        self.assertEqual(seen['empty'], [' NO GAMES ON THE CARD', ' > SETTINGS  MENU EXIT'])

    def test_touch_leaves_from_the_list(self):
        m = Camera(self.app, self.card, on_wait=lambda m, n: n == 6 and m.u.mem_write(TOUCH, struct.pack('<I', 0x100)))
        self.assertEqual(m.run(), 0)
        self.finished(m)

    def test_image_fits_the_loader_limits(self):
        self.assertLess(self.info['image'], 512*1024)
        self.assertLess(self.info['bss'], 512*1024)


if __name__ == '__main__':
    unittest.main()
