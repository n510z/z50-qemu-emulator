# SPDX-License-Identifier: GPL-2.0-or-later
"""Wire inputs and passive observations only. These tests do not boot QEMU."""
import contextlib
from datetime import datetime, timezone
import io
import struct
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import z50_input as z


def frames(env):
    for spec in env['Z50_EXMCU_BOOT_FRAMES'].split(';'):
        delay, channel, route, data = spec.split(':')
        yield int(delay), int(channel), int(route), bytes.fromhex(data)


class SelectorTest(unittest.TestCase):
    def test_rtc_does_not_move_other_reports(self):
        def timeline(env):
            t = 0
            for delay, ch, route, body in frames(env):
                t += delay
                yield t, ch, route, body

        env = z.shooting_env(initial_key_ms=1900)
        z.attach_virtual_lens(env, attach_ms=25000)
        before = list(timeline(env))
        self.assertNotIn('Z50_EXMCU_RTC', env)
        value = datetime(2026, 12, 12, 12, 34, 56)
        for invalid in (datetime(1999, 1, 1), datetime(2100, 1, 1),
                        value.replace(tzinfo=timezone.utc), 'bad'):
            with self.assertRaises(ValueError):
                z.attach_rtc(env, invalid)
        for invalid in (True, 0, 1900, 25000, 2**32):
            with self.assertRaises(ValueError):
                z.attach_rtc(env, value, invalid)
        z.attach_rtc(env, value)
        self.assertEqual(env['Z50_EXMCU_RTC'], '1')
        self.assertEqual([p for p in timeline(env) if p[1] != 7], before)
        self.assertIn((6100, 7, 2, bytes.fromhex('010000001a0b0b0c2238')), list(timeline(env)))
        with self.assertRaises(ValueError):
            z.attach_rtc(env, value)
        env = z.shooting_env()
        z.attach_rtc(env, datetime(2000, 1, 1))
        self.assertEqual(list(timeline(env))[-1], (6100, 7, 2, bytes([1]) + bytes(9)))

    def test_early_switch_frame_preserves_power_and_lens_timing(self):
        ref = list(frames(z.shooting_env()))
        env = z.shooting_env(initial_key_ms=1900, selector_edges=((750, 'photo'),))
        z.attach_virtual_lens(env, attach_ms=25000)
        packets = list(frames(env))
        self.assertEqual(ref[:4], packets[:4])
        self.assertEqual(ref[4][1:], packets[4][1:])
        self.assertEqual(sum(f[0] for f in ref), 3000)
        t = 0
        events = []
        for delay, channel, _, _ in packets:
            t += delay
            if channel in (2, 13):
                events.append((t, channel))
        self.assertEqual(events, [(1900, 2), (2650, 2), (3500, 13), (25000, 13)])
        for invalid in (0, 1700, 1900.0, True, 2**33):
            with self.assertRaises(ValueError):
                z.shooting_env(initial_key_ms=invalid)

    def test_diagnostic_interrupts_require_explicit_profile(self):
        env = z.shooting_env()
        diag = z.lv_diagnostic_env()
        for key in ('Z50_SDES_TRANSITIONS','Z50_PPC_FRAME_CHANNELS',
                    'Z50_PPC_FRAME_MODEL','Z50_SPI3_FIFO_MODEL','Z50_ISP_STATS_MODEL'):
            self.assertNotIn(key, env)
            self.assertEqual(diag[key], '1')
        self.assertNotIn('Z50_CAPTURE_ISP_BOUNDARY_TEST', diag)
        self.assertNotIn('Z50_EXMCU_BOOT_FRAMES', diag)

    def test_custom_attach_time(self):
        for t in (3500, -1, 3.6, True):
            with self.assertRaises(ValueError):
                z.attach_virtual_lens(z.shooting_env(), attach_ms=t)
        env = z.shooting_env()
        z.attach_virtual_lens(env, attach_ms=25000)
        self.assertEqual(sum(item[0] for item in frames(env)), 25000)
        self.assertEqual(list(frames(env))[-1][3][12], 1)

    def test_stock_lens_notice_waits_for_service(self):
        env = z.shooting_env()
        z.attach_virtual_lens(env, stock=True)
        time_ms = 0
        notices = []
        for delay, ch, route, data in frames(env):
            time_ms += delay
            if ch == 13 and data[0] == 0x91:
                notices.append((time_ms, data[12]))
        self.assertEqual(notices, [(3500, 0), (42000, 1)])

    def test_virtual_lens_notice_preserves_boot_timeline(self):
        env = z.shooting_env()
        original = list(frames(env))
        self.assertNotIn('Z50_VIRTUAL_LENS', env)
        z.attach_virtual_lens(env)
        packets = list(frames(env))
        self.assertEqual(env['Z50_VIRTUAL_LENS'], '1')
        self.assertEqual(packets[:-2], original)
        self.assertEqual([f[:3] for f in packets[-2:]], [(500, 13, 2), (14000, 13, 2)])
        self.assertEqual([f[3][12] for f in packets[-2:]], [0, 1])
        body = packets[-1][3]
        data = Path(__file__).resolve().parents[1] / 'hardware-evidence/camera/s159-lens-replies.json'
        import json
        capture = bytes.fromhex(json.loads(data.read_text())['0xc18da900'])
        # The sequence advances from 1 to 2 for a hot insertion.
        self.assertEqual(body[:1] + body[5:10] + body[12:13], capture[0x58:0x59] + capture[0x5a:0x60])
        env = z.shooting_env(selector_edges=((500, 'photo'), (14000, 'movie')))
        z.attach_virtual_lens(env)
        t = 0
        keys = []
        for delay, ch, route, body in frames(env):
            self.assertGreater(delay, 0)
            t += delay
            if ch == 2:
                keys.append(t)
        self.assertEqual(keys, [3000, 3500, 17500])

    def test_original_boot_profile(self):
        old_key = bytearray(0x79)
        old_key[0], old_key[4], old_key[15], old_key[87] = 1, 1, 3, 1
        for full in (False, True):
            with contextlib.redirect_stderr(io.StringIO()) as log:
                env = z.shooting_env(full_battery=full)
            self.assertEqual(log.getvalue(), '')
            self.assertEqual(list(frames(env)), [
                (500, 16, 2, z.backup_body()), (200, 4, 2, z.ch4_first_body()),
                (200, 4, 2, z.battery_info_body(full)), (800, 4, 2, z.ch4_later_body()),
                (1300, 2, 2, bytes(old_key))])

    def test_selector_edges_only_change_channel_two(self):
        baseline = list(frames(z.shooting_env()))
        with contextlib.redirect_stderr(io.StringIO()) as log:
            env = z.shooting_env(selector='photo', key_word8=10,
                                 selector_edges=((12000, 'movie'), (2500, 'photo')))
        schedule = list(frames(env))
        self.assertEqual(schedule[:4], baseline[:4])
        self.assertEqual(len(schedule), 7)
        self.assertEqual(log.getvalue().count('hypothesis=1'), 3)
        for frame, delay, position in zip(schedule[4:], (1300, 12000, 2500), (0, 1, 0)):
            expected = bytearray(baseline[4][3])
            expected[0x0f], expected[0x57] = 10, position
            self.assertEqual(frame, (delay, 2, 2, bytes(expected)))

    def test_mode_dial_matches_stock_control_tables(self):
        stock = Path(__file__).resolve().parents[1] / 'firmware/extracted/z50-eg-stock.bin'
        if not stock.is_file():
            self.skipTest('stock C2.60 image unavailable')
        with stock.open('rb') as image:
            def read(addr, length):
                image.seek(addr - 0x10020000)
                return image.read(length)

            controls = {}
            for code, index in struct.iter_unpack('<II', read(0x11d4f0bc, 8 * 8)):
                label, = struct.unpack('<I', read(0x11d4ed48 + 8 * index, 4))
                name = read(label, 24).split(b'\0')[0].decode('ascii')
                self.assertTrue(name.startswith('ExpModeDial '), name)
                controls[name.split()[-1].upper()] = code
        self.assertEqual(z.MODE_DIAL, {k: controls[k] for k in ('P', 'S', 'A', 'M', 'AUTO')})

    def test_mode_dial_changes_only_exposure_byte(self):
        reference = list(frames(z.shooting_env()))
        for mode, code in [('P', 0), ('S', 1), ('A', 2), ('M', 3), ('AUTO', 10)]:
            with self.subTest(mode=mode), contextlib.redirect_stderr(io.StringIO()):
                actual = list(frames(z.shooting_env(mode_dial=mode)))
                body = bytearray(reference[-1][3])
                body[0x0f] = code
                self.assertEqual(actual, reference[:-1] + [(1300, 2, 2, bytes(body))])
                self.assertEqual(actual, list(frames(z.shooting_env(key_word8=code))))

    def test_dial_and_lever_change_independently(self):
        with contextlib.redirect_stderr(io.StringIO()) as log:
            env = z.shooting_env(mode_dial='AUTO', selector_edges=(
                (12000, 'movie', 'M'), (2500, 'photo'), (1000, 'photo', 'P')))
        inputs = [(ms, b[0x0f], b[0x57]) for ms, channel, route, b in frames(env) if channel == 2]
        self.assertEqual(inputs, [(1300, 10, 1), (12000, 3, 1), (2500, 3, 0), (1000, 0, 0)])
        self.assertEqual(log.getvalue().count('hypothesis=1'), 4)

    def test_invalid_input_rejected(self):
        for options in (dict(selector='invalid'), dict(key_word8=4),
                        dict(key_word8=True), dict(mode_dial='bad'),
                        dict(mode_dial='P', key_word8=0),
                        dict(selector_edges=((1, 'photo', 'bad'),)),
                        dict(selector_edges=((1, 'photo', 'M', 'P'),)),
                        dict(selector_edges=((1, 'bad'),)),
                        *(dict(selector_edges=((n, 'movie'),)) for n in
                          (0, -1, 2**32, True, 0.5))):
            with self.subTest(options=options), self.assertRaises(ValueError):
                z.shooting_env(**options)

    def test_live_dials_preserve_selector_and_held_keys(self):
        for dial, delta, index, selector in [('main', 1, 4, 0), ('sub', -1, 5, 0x10000)]:
            with self.subTest(dial=dial):
                baseline = [0x80000200, 0x400, 0, 0, 0, 0, 0, 0, 10, selector, 0, 0]
                old = baseline.copy()
                old[4:6] = [1, 0xffffffff]
                remote = Mock()
                remote.memory.return_value = struct.pack('<12I', *old)
                session = SimpleNamespace(remote=remote)
                with patch.object(z, 'submit_state', side_effect=lambda s, words: (0, words.copy())) as send:
                    result = z.turn(session, dial, delta, live=True)
                remote.memory.assert_called_once_with(z.KEY_STORE, 48)
                pulse = baseline.copy()
                pulse[index] = delta & 0xffffffff
                self.assertEqual([c.args[1] for c in send.call_args_list], [pulse, baseline])
                self.assertTrue(result['copied'] and result['released'])

    def test_invalid_dial_never_submits(self):
        session = Mock()
        with patch.object(z, 'submit_state') as send:
            for dial, delta in [('bad', 1), ('main', True), ('main', 1.5),
                                ('sub', 1 << 31), ('sub', -(1 << 31) - 1)]:
                with self.subTest(dial=dial, delta=delta), self.assertRaises(ValueError):
                    z.turn(session, dial, delta, live=True)
            session.remote.memory.assert_not_called()
            session.remote.memory.return_value = bytes(47)
            with self.assertRaises(struct.error):
                z.turn(session, 'main', 1, live=True)
            send.assert_not_called()

    def test_console_dial_retains_idle_profile(self):
        session = Mock()
        with patch.object(z, 'submit_state', side_effect=lambda s, words: (0, words)) as send:
            z.turn(session, 'sub', -1)
        session.remote.memory.assert_not_called()
        self.assertEqual([c.args[1] for c in send.call_args_list],
                         [z.key_words(dial=('sub', -1)), list(z.IDLE)])

    def test_observe_separate_key_setting_and_capture_mode(self):
        # Key store words 8..9 captured in 20261211-225535-139367/key_store.bin.
        # The separate property and capture service values below are test inputs.
        blocks = {(0xc1f94ba4, 8): bytes.fromhex('0a00000000000100'),
                  (0xc24df5f4, 4): struct.pack('<I', 0),
                  (0xc18c05fb, 1): b'\x02'}
        session = SimpleNamespace(remote=SimpleNamespace(memory=lambda a, n: blocks[a, n]))
        self.assertEqual(z.selector_state(session), dict(
            key_word8=10, key_word9=65536, movie_switch=True, setting_158e=0, capture_mode=2))
        blocks[0xc24df5f4, 4] = struct.pack('<I', 1)
        state = z.selector_state(session)
        self.assertEqual(state['setting_158e'], 1)
        self.assertEqual(state['capture_mode'], 2)


if __name__ == '__main__':
    unittest.main()
