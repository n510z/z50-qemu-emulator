# SPDX-License-Identifier: GPL-2.0-or-later
"""Check scheduled keys and the generated EXMCU host-file transport without QEMU."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command
from overlay_fixture import generate_overlay
import z50_input


PREFIX = r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define QEMU_CLOCK_VIRTUAL 1
#define CHECK(cond) do { if (!(cond)) { fprintf(stderr, "Failed: %s\n", #cond); return 1; } } while (0)
typedef struct {
    const char *exmcu_key_file;
    bool exmcu_boot_armed;
    int exmcu_bridge_fd;
    unsigned exmcu_rx_head, exmcu_rx_count, exmcu_key_index, exmcu_gpio_pending;
    int64_t exmcu_next_key_ns;
    uint8_t exmcu_rx[2][256];
    unsigned irq_count, exmcu_hold_ms;
} Z50LabState;
static int64_t now_ns;
static int64_t qemu_clock_get_ns(int clock) { return now_ns; }
static void stw_le_p(uint8_t *p, uint16_t v) { p[0] = v; p[1] = v >> 8; }
static void z50_exmcu_irq(Z50LabState *s) { s->irq_count++; }
"""


CHECK = r"""
int main(void) {
    Z50LabState s = {.exmcu_bridge_fd = -1, .exmcu_rx_head = 1, .exmcu_rx_count = 1,
                     .exmcu_gpio_pending = 2, .exmcu_key_file = "keys.bin"};
    memset(s.exmcu_rx, 0xa5, sizeof(s.exmcu_rx));
    z50_exmcu_key_tick(&s);  /* Not armed yet. */
    s.exmcu_boot_armed = true;
    s.exmcu_bridge_fd = 0;
    z50_exmcu_key_tick(&s);  /* The external bridge owns input. */
    s.exmcu_bridge_fd = -1;
    s.exmcu_rx_count = 2;
    z50_exmcu_key_tick(&s);  /* Full response queue. */
    s.exmcu_rx_count = 1;
    const char *bad[] = {"missing.bin", "partial.bin", "bad_press.bin", "bad_release.bin"};
    for (unsigned i = 0; i < ARRAY_SIZE(bad); i++) {
        s.exmcu_key_file = bad[i];
        now_ns += 100000000;
        z50_exmcu_key_tick(&s);
    }
    CHECK(!s.exmcu_key_index && !s.irq_count && s.exmcu_rx_count == 1 && s.exmcu_gpio_pending == 2);

    s.exmcu_key_file = "keys.bin";
    FILE *out = fopen("frames.bin", "wb");
    CHECK(out);
    now_ns += 100000000;
    for (unsigned i = 0; i < 4; i++) {
        if (i == 2) s.exmcu_hold_ms=250;
        z50_exmcu_key_tick(&s);
        CHECK(s.exmcu_rx_count == 2 && s.exmcu_key_index == i + 1);
        CHECK(s.irq_count == i + 1 && s.exmcu_gpio_pending == 10);
        /* The existing reply stays intact, even when the tail wraps to slot 0. */
        if (!i) for (unsigned j = 0; j < 256; j++) CHECK(s.exmcu_rx[1][j] == 0xa5);
        CHECK(fwrite(s.exmcu_rx[i % 2], 1, 256, out) == 256);
        s.exmcu_rx_head ^= 1;
        s.exmcu_rx_count--;
        s.exmcu_gpio_pending &= ~8u;
        now_ns += 99999999;
        if (i == 2) {
            now_ns++;
            z50_exmcu_key_tick(&s);
            CHECK(s.exmcu_key_index==3);
            now_ns += 149999999;
        }
        z50_exmcu_key_tick(&s);
        CHECK(s.exmcu_rx_count == 1 && s.exmcu_key_index == i + 1 && s.irq_count == i + 1);
        now_ns++;
    }
    z50_exmcu_key_tick(&s);  /* EOF must not repeat the last report. */
    CHECK(s.exmcu_rx_count == 1 && s.exmcu_key_index == 4 && s.irq_count == 4);
    return fclose(out);
}
"""


class McuKeyTests(unittest.TestCase):
    def test_schedule_after_lens_uses_last_dial_and_selector(self):
        env = z50_input.shooting_env(selector_edges=[(300, 'photo', 'A')])
        z50_input.attach_virtual_lens(env)
        previous = env['Z50_EXMCU_BOOT_FRAMES']
        z50_input.schedule_keys(env, [(120, 'menu'), (350, 'rec')], hold_ms=75)
        idle = z50_input.idle_key_body(selector='photo', key_word8=2)
        expected = [previous]
        for delay, offset in [(120, 0x4b), (350, 0x11)]:
            press = bytearray(idle)
            press[offset - 8] = 1
            expected.extend([f'{delay}:2:2:{press.hex()}', f'75:2:2:{idle.hex()}'])
        self.assertEqual(env['Z50_EXMCU_BOOT_FRAMES'], ';'.join(expected))

    def test_invalid_schedule_and_incomplete_queue_are_unchanged(self):
        env = z50_input.shooting_env()
        previous = env.copy()
        for delay, key, hold in [(0, 'ok', 1), (True, 'ok', 1), (1, 'unknown', 1),
                                 (1, 'ok', 0), (1, 'ok', 2**32)]:
            with self.subTest(delay=delay, key=key, hold=hold), self.assertRaises(ValueError):
                z50_input.schedule_keys(env, [(1, 'rec'), (delay, key)], hold)
            self.assertEqual(env, previous)
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / 'keys.bin'
            env['Z50_EXMCU_KEY_FILE'] = str(path)
            path.write_bytes(z50_input.idle_key_body())
            with self.assertRaises(ValueError):
                z50_input.queue_mcu_key(env, 'menu')
            self.assertEqual(path.read_bytes(), z50_input.idle_key_body())

    def test_file_to_generated_exmcu_packets(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            path = root / 'keys.bin'
            env = dict(z50_input.shooting_env(), Z50_EXMCU_KEY_FILE=str(path))
            previous = env.copy()
            for i, key in enumerate(('menu', 'rec')):
                self.assertEqual(z50_input.queue_mcu_key(env, key),
                                 dict(key=key, queued_pair=i, transport='EXMCU'))
            self.assertEqual(env, previous)
            data = path.read_bytes()
            self.assertEqual(len(data), 484)
            (root / 'partial.bin').write_bytes(data[:241])
            for name, offset in [('bad_press', 0), ('bad_release', 121)]:
                pair = bytearray(data[:242])
                pair[offset] = 0
                (root / f'{name}.bin').write_bytes(pair)

            source = (generate_overlay(root) / 'nikon-z50-display.c').read_text(encoding='utf8')
            start = source.index('static void z50_exmcu_key_tick(Z50LabState *s)\n{')
            end = source.index('\n}', start) + 2
            (root / 'mcu.c').write_text(PREFIX + source[start:end] + CHECK, encoding='utf8')
            exe = root / ('mcu.exe' if os.name == 'nt' else 'mcu')
            subprocess.run([*gcc_command(), '-Wall', '-Werror', '-std=c11', 'mcu.c',
                            '-o', exe.name], cwd=root, check=True, timeout=90)
            subprocess.run([str(exe)], cwd=root, check=True, timeout=15)

            actual = (root / 'frames.bin').read_bytes()
            self.assertEqual(len(actual), 4 * 256)
            for i, offset in enumerate((0x4b, None, 0x11, None)):
                expected = bytearray(256)
                expected[:4] = bytes([2, 2, 121, 0])
                expected[8:129] = z50_input.idle_key_body()
                if offset is not None:
                    expected[offset] = 1
                expected[252:254] = b'\x01\x01'
                expected[255] = (0xff - sum(expected)) & 255
                self.assertEqual(actual[256*i:256*(i+1)], expected, f'EXMCU report {i}')


if __name__ == '__main__':
    unittest.main()
