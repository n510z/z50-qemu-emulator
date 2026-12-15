# SPDX-License-Identifier: GPL-3.0-or-later
"""S145 NES.NKA with the Bluetooth gamepad: the compiled application (Cortex-A7 Thumb) and the compiled HIDH926
(ARM926) together in Unicorn.

EG fixture (test_apps_s142.Camera + this file): the stock Bluetooth calls the application uses, with the behaviour
read from the stock code and seen on the camera with BTSCAN v5 (mode 0 and start answer through the callback,
inquiry answer 0x100e then 0x4006/0x4007 events). The ARM926 is emulator/arm926_hidh_model.Arm926: it boots from
the EG view of 0xc1000000 at the start request, so it runs whatever the application wrote there; its fixture is
the radio. Events of the ARM926 go to the handler cells the application registered. NOT evidence that the camera
connects to a pad, that the pad sends these reports, or that pairing is answered this way on the camera.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'tools/nka/nes'), str(ROOT/'emulator')]
import build_nka as nka  # noqa: E402
import build_hidh926 as hb  # noqa: E402
import testrom  # noqa: E402
import arm926_hidh_model as model  # noqa: E402
from test_apps_s142 import Camera, UI  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.arm_const import *  # noqa: E402,F403

PAD = bytes.fromhex('e417d8631040')
RESET, EVENT_TABLE, PENDING, SERVICE_CB = 0x0428105c, 0xc1d89270, 0xc180e824, 0xc2963f18
RECORDS = 0xc7000000
BT = dict(bt_register=0x102fa2ca, bt_slot=0x102fa24c, bt_inquiry=0x102fa50a, bt_cancel=0x102fa52c,
          bt_debugmode=0x102fa462, bt_ssp=0x102fa4a4, bt_start=0x102e77b0, bt_stop=0x102e77f8, bt_mode=0x102e762c)
REST = bytes.fromhex('0300000f80808080')              # report id, buttons x2, hat (null), stick x/y, right x/y


def config(pad_on=1, known=1, binds=b''):
    return (b'NCF2' + bytes((5, 1, 0, 1, 7, 8, pad_on, known)) + b'A:\\NES\\GAME.NES'.ljust(24, b'\0')
            + (PAD if known else bytes(6)) + bytes(2) + binds.ljust(32, b'\0'))


class BtCamera(Camera):
    def __init__(self, app, files=None, on_wait=None, reset=1, inquiry=((PAD, '8BitDo Pro 2', 0x2508),), **kw):
        super().__init__(app, files, on_wait, state=1, **kw)
        u = self.u
        self.stock = model.blob()
        for at, n in ((model.RUN, 0x300000), (RESET & ~0xfff, 0x1000), (EVENT_TABLE & ~0xfff, 0x1000),
                      (PENDING & ~0xfff, 0x1000), (SERVICE_CB & ~0xfff, 0x1000), (RECORDS, 0x1000)):
            u.mem_map(at, n)
        u.mem_write(model.RUN, self.stock)
        self.word(RESET, reset)
        u.mem_write(PENDING, b'\xff\xff')
        for name, at in BT.items():
            if not any(a <= at < z for a, z, _ in u.mem_regions()):
                u.mem_map(at & ~0xfff, 0x1000)
            u.hook_add(UC_HOOK_CODE, self.service, name, begin=at, end=at)
        self.arm, self.queue, self.bt, self.inquiry, self.ssp = None, [], [], inquiry, []
        self.booted = 0

    # ---- the ARM926 side
    def boot(self):
        memory = bytes(self.u.mem_read(model.RUN, model.END - model.RUN))
        self.arm = model.Arm926(memory)
        self.booted += 1
        self.events_seen = 0

    def to_eg(self):
        """ARM926 lines of the shared block back to the EG view (the A7 maps it non-cacheable)."""
        a = self.arm
        base, size = hb.BASE, len(hb.build(model.EG)[0])
        self.u.mem_write(base, a.shared(0, 0x20))
        self.u.mem_write(base + 0x40, a.shared(0x40, size - 0x40))
        for code, p1, p2 in a.events[self.events_seen:]:
            self.deliver(code, p1, p2)
        self.events_seen = len(a.events)

    def deliver(self, code, p1, p2):
        slot = (code & 0xff) if code & 0xff00 == 0x4000 else None
        handler = self.word(EVENT_TABLE + 4*slot) if slot is not None else 0
        if handler:
            self.queue.append((handler, (code, p1, p2)))

    def radio(self, *steps):
        """Steps: ('link',), ('channel', cid, event), ('report', bytes)."""
        for step in steps:
            if step[0] == 'link':
                self.arm.link(1, 0)
            elif step[0] == 'channel':
                self.arm.channel(step[1], step[2])
            elif step[0] == 'report':
                self.arm.channel(0x41, 5, data=b'\xa1' + step[1])
            self.to_eg()

    # ---- services
    def service(self, u, address, size, name):
        if not name.startswith('bt_'):
            super().service(u, address, size, name)
            if name == 'dly' and self.nested is None and self.queue:
                calls, self.queue = self.queue, []
                self.calls(calls, 0)
            return
        r = [u.reg_read(UC_ARM_REG_R0 + i) for i in range(4)]
        self.bt.append((name, r))
        result = 0
        if name == 'bt_slot':
            result = r[0] & 0xff if r[0] & 0xff00 == 0x4000 and r[0] & 0xff < 0xe else 0x57
        elif name == 'bt_register':
            self.word(EVENT_TABLE + 4*(r[0] & 0xff), r[1])
        elif name in ('bt_mode', 'bt_start', 'bt_stop'):
            self.word(RECORDS + 0x800, 1)
            if name == 'bt_start' and self.word(RESET) & 1:
                self.word(RESET, 0)
                self.boot()
            if name == 'bt_stop':
                self.word(RESET, 1)
                u.mem_write(model.RUN, self.stock)                # the EG loader copies the stock blob again
                self.arm = None
            self.queue.append((r[1], (0x040b0002, RECORDS + 0x800, 0)))
            result = 1
        elif name == 'bt_debugmode':
            a = self.arm
            a.u.mem_write(hb.BASE + 0x20, bytes(u.mem_read(hb.BASE + 0x20, 0x20)))
            body = model.STACK + 0x100
            a.u.mem_write(body, struct.pack('<II', 0, r[0]))
            a.call(a.info['command'], 0, body)
            self.queue.append((r[1], (0x1009, a.answers[-1][3], 0)))
            self.to_eg()
            result = 2
        elif name == 'bt_inquiry':
            self.queue.append((r[2], (0x100e, 2, 0)))
            for i, (address, text, cod) in enumerate(self.inquiry):
                at = RECORDS + 0x110*i
                u.mem_write(at, bytes((1,)) + address + b'\0' + struct.pack('<Ii', cod, -55) + text.encode() + b'\0')
                self.deliver(0x4006, at, 0)
            self.deliver(0x4007, 0, 0)
            result = 2
        elif name == 'bt_cancel':
            self.queue.append((r[0], (0x100f, 0, 0)))
            result = 2
        elif name == 'bt_ssp':
            self.ssp.append((r[0], r[1]))
            self.queue.append((r[2], (0x100b, 2, 0)))
            result = 2
        u.reg_write(UC_ARM_REG_R0, result)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))


def press(byte, bits=0, hat=0x0f):
    r = bytearray(REST)
    r[byte] |= bits
    r[3] = hat
    return bytes(r)


class Driver:
    """Scenario by what is on the screen: steps of (condition(m, n), action(m)). A camera key given by tap() is
    released at the next wait. seen[name] keeps screen texts taken by look()."""

    def __init__(self, steps):
        self.steps, self.release, self.last, self.seen, self.done = list(steps), False, 0, {}, []

    def __call__(self, m, n):
        if n - self.last > 3000:                       # no progress: leave by a touch of the screen
            if 'stuck' not in self.seen:
                self.seen['stuck'] = [m.text(r) for r in range(15)]
            m.u.mem_write(0xc18171a4, struct.pack('<I', 0x100 + n))
            return
        if self.release:
            m.keys()
            self.release = False
            return
        if self.steps and self.steps[0][0](self, m, n):
            _, action = self.steps.pop(0)
            self.last = n
            self.done.append(n)
            if action(self, m) == 'tap':
                self.release = True


def row(r, text):
    return lambda d, m, n: text in m.text(r)


def after(k):
    return lambda d, m, n: n >= d.last + k


def tap(*keys):
    def act(d, m):
        m.keys(*keys)
        return 'tap'
    return act


def look(name):
    return lambda d, m: d.seen.__setitem__(name, [m.text(r) for r in range(15)])


def radio(*steps):
    return lambda d, m: m.radio(*steps)


class Gamepad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app, cls.info = nka.build_app('nes')
        cls.rom = testrom.build()

    def sprite_shift(self, picture):
        import test_apps_s140
        check = test_apps_s140.Apps('nes_picture')
        for shift in range(0, 12):
            try:
                check.nes_picture(*picture, 0, 0x63 - shift)
                return shift
            except AssertionError:
                pass
        return None

    def finished(self, m):
        ids = [m.ids[k] for k in UI]
        self.assertEqual([(k, t) for k, t, _ in m.svc], [('sus', t) for t in ids] + [('rsm', t) for t in reversed(ids)])
        self.assertEqual(m.osd(), m.camera_picture)
        self.assertEqual(list(m.live), [m.base])
        self.assertFalse(m.position)

    def test_saved_pad_connects_learns_and_plays(self):
        steps = [(row(13, 'PAD: CONNECTING'), radio(('link',), ('channel', 0x40, 2), ('channel', 0x41, 2), ('report', REST)))]
        for name, report in (('A', press(1, 1)), ('B', press(1, 2)), ('SELECT', press(2, 4)), ('START', press(2, 8))):
            steps += [(row(5, 'PRESS ON THE PAD: ' + name), look('prompt ' + name)),
                      (after(1), radio(('report', report))), (after(3), radio(('report', REST)))]
        steps += [(row(0, 'NES - CHOOSE A GAME'), look('list')),
                  (after(1), radio(('report', press(1, 1)))),                  # pad A = OK: the game starts
                  (after(3), radio(('report', REST))),
                  (after(14), radio(('report', press(1, 1)))),                 # A held 5 frames: sprite 1 up by 5
                  (after(5), radio(('report', REST))),
                  (after(25), lambda d, m: d.seen.__setitem__('game', m.osd())),
                  (after(1), radio(('report', press(2, 12)))),                 # Select + Start: the pause menu
                  (after(2), radio(('report', REST))),
                  (row(0, 'PAUSE'), look('pause')),
                  (after(1), tap('up')), (after(2), tap('ok'))]
        d = Driver(steps)
        files = {'A:\\NES\\GAME.NES': self.rom, 'A:\\NES.CFG': config()}
        m = BtCamera(self.app, files, on_wait=d)
        m.run()
        self.assertEqual(d.steps, [], f'stopped before step {len(d.done)}: {d.seen.get("stuck")}')
        self.finished(m)
        names = [n for n, _ in m.bt]
        self.assertEqual(names[:3], ['bt_slot', 'bt_register', 'bt_slot'])
        self.assertEqual([n for n in names if n in ('bt_mode', 'bt_start', 'bt_stop', 'bt_debugmode')],
                         ['bt_mode', 'bt_start', 'bt_debugmode', 'bt_debugmode', 'bt_debugmode', 'bt_stop'])
        self.assertEqual([r[0] for n, r in m.bt if n == 'bt_debugmode'], [3, 1, 2])      # status, open, close
        self.assertEqual(m.booted, 1)
        for name in ('A', 'B', 'SELECT', 'START'):
            self.assertIn('PRESS ON THE PAD: ' + name, d.seen['prompt ' + name][5])
        self.assertEqual(d.seen['list'][13], ' PAD: CONNECTED')
        self.assertIn(self.sprite_shift(d.seen['game']), range(3, 8))  # A held about 5 frames: sprite 1 moved up
        cfg = m.written['A:\\NES.CFG']
        self.assertEqual(len(cfg), 76)
        self.assertEqual(cfg[:4], b'NCF2')
        binds = [tuple(cfg[44 + 4*k:48 + 4*k]) for k in range(8)]
        self.assertEqual(binds[4:], [(1, 1, 1, 0), (1, 1, 2, 0), (1, 2, 4, 0), (1, 2, 8, 0)])
        self.assertEqual(binds[:4], [(0, 0, 0, 0)]*4)                   # D-pad: automatic (hat byte 3)
        self.assertEqual([m.word(EVENT_TABLE + 4*c) for c in (2, 5, 6, 7, 9)], [0]*5)   # cells as they were found
        log = m.written['A:\\BTPAD.TXT'].decode()
        self.assertIn('install 1', log)
        self.assertIn('L2CAP: PSM Registered 00000011', log)
        self.assertIn('connected', log)

    def test_pad_dpad_and_stick_in_the_menus(self):
        """No learning asked again (A is learned); hat down and stick down move the cursor, B leaves settings."""
        binds = bytes(16) + bytes((1, 1, 1, 0, 1, 1, 2, 0, 1, 2, 4, 0, 1, 2, 8, 0))
        cards = {'A:\\NES\\A.NES': self.rom, 'A:\\NES\\B.NES': self.rom, 'A:\\NES\\C.NES': self.rom,
                 'A:\\NES.CFG': config(binds=binds)}
        steps = [(row(13, 'PAD: CONNECTING'), radio(('link',), ('channel', 0x40, 2), ('channel', 0x41, 2), ('report', REST))),
                 (row(13, 'PAD: CONNECTED'), radio(('report', press(0, 0, hat=4)))),       # hat down
                 (after(2), radio(('report', REST))),
                 (after(2), radio(('report', bytes.fromhex('0300000f8080f080')))),  # right stick: nothing
                 (after(2), radio(('report', REST))),
                 (after(2), radio(('report', bytes.fromhex('0300000f80f0')))),               # left stick down
                 (after(2), radio(('report', REST))),
                 (after(2), look('list')),
                 (after(1), tap('right')),
                 (row(0, 'SETTINGS'), radio(('report', press(1, 2)))),                    # pad B: back
                 (after(2), radio(('report', REST))),
                 (row(0, 'NES - CHOOSE A GAME'), tap('menu'))]
        d = Driver(steps)
        m = BtCamera(self.app, cards, on_wait=d)
        m.run()
        self.assertEqual(d.steps, [], f'stopped before step {len(d.done)}: {d.seen.get("stuck")}')
        self.finished(m)
        self.assertEqual(d.seen['list'][2:5], ['   A.NES', '   B.NES', ' > C.NES'])
        self.assertNotIn('A:\\NES.CFG', m.written)

    def test_search_choose_and_pairing_question(self):
        steps = [(row(0, 'NES - CHOOSE A GAME'), tap('right')),
                 (row(0, 'SETTINGS'), tap('up')), (after(2), tap('up')), (after(2), tap('ok')),
                 (row(0, 'GAMEPAD (BLUETOOTH)'), look('page')),
                 (after(1), tap('down')), (after(2), tap('ok')),
                 (row(7, '8BITDO PRO 2'), look('found')),
                 (after(1), tap('down')), (after(2), tap('down')), (after(2), tap('down')),
                 (after(2), tap('ok')),
                 (row(1, 'STATE: CONNECTING'), lambda d, m: m.deliver(0x4002, 0xc1f00000, 123456)),
                 (after(3), look('chosen')),
                 (after(1), tap('menu')), (row(0, 'SETTINGS'), tap('menu')), (row(0, 'NES - CHOOSE'), tap('menu'))]
        d = Driver(steps)
        m = BtCamera(self.app, {'A:\\NES\\GAME.NES': self.rom}, on_wait=d)
        m.run()
        self.assertEqual(d.steps, [], f'stopped before step {len(d.done)}: {d.seen.get("stuck")}')
        self.finished(m)
        self.assertEqual(d.seen['page'][1], ' STATE: OFF')
        self.assertIn('8BITDO PRO 2', d.seen['found'][7])
        self.assertEqual(m.ssp, [(0xc1f00000, 1)])                     # the pairing question answered yes
        self.assertEqual(d.seen['chosen'][1], ' STATE: CONNECTING')
        cfg = m.written['A:\\NES.CFG']
        self.assertEqual(cfg[36:42], PAD)
        self.assertEqual(cfg[10:12], b'\x01\x01')                      # Bluetooth on, pad known
        self.assertEqual([r[0] for n, r in m.bt if n == 'bt_debugmode'], [3, 1, 2])

    def test_bluetooth_already_running_is_left_alone(self):
        steps = [(row(0, 'NES - CHOOSE A GAME'), tap('right')),
                 (row(0, 'SETTINGS'), tap('up')), (after(2), tap('up')), (after(2), tap('ok')),
                 (row(0, 'GAMEPAD'), look('page')),
                 (after(1), tap('menu')), (row(0, 'SETTINGS'), tap('menu')), (row(0, 'NES - CHOOSE'), tap('menu'))]
        d = Driver(steps)
        files = {'A:\\NES\\GAME.NES': self.rom, 'A:\\NES.CFG': config()}
        m = BtCamera(self.app, files, on_wait=d, reset=0)
        m.run()
        self.assertEqual(d.steps, [], f'stopped before step {len(d.done)}: {d.seen.get("stuck")}')
        self.finished(m)
        self.assertEqual(bytes(m.u.mem_read(model.RUN, model.END - model.RUN)), m.stock)   # nothing written
        self.assertNotIn('bt_start', [n for n, _ in m.bt])
        self.assertIn('BT IN USE: TURN OFF, RESTART', d.seen['page'][2])
        self.assertIn('install -1', m.written['A:\\BTPAD.TXT'].decode())

    def test_old_settings_file_and_bluetooth_off(self):
        old = b'NCF1' + bytes((7, 0, 5, 1, 7, 8, 0, 0)) + b'A:\\NES\\GAME.NES'.ljust(24, b'\0')
        d = Driver([(row(0, 'NES - CHOOSE A GAME'), look('list')), (after(1), tap('menu'))])
        m = BtCamera(self.app, {'A:\\NES\\GAME.NES': self.rom, 'A:\\NES.CFG': old}, on_wait=d)
        m.run()
        self.assertEqual(d.steps, [])
        self.finished(m)
        self.assertEqual(m.bt, [])                                     # Bluetooth off: not touched at all
        self.assertNotIn('A:\\NES.CFG', m.written)                     # read as the same settings: not rewritten
        self.assertEqual(d.seen['list'][13], '')


if __name__ == '__main__':
    unittest.main()
