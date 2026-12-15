# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the WI microphone setup against the generated HDMAC handlers."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command
from overlay_fixture import generate_overlay
from z50_audio_dma import FIELDS


PREFIX = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint64_t hwaddr;
typedef int64_t QEMUTimer;
typedef struct {
    bool recovery_profile, lens_enabled;
    int driver_fifo_depth;
    int *priv;
    uint32_t driver_control[3];
    uint32_t peripheral_dma_regs[2][8][4];
''' + FIELDS + r'''
} Z50LabState;
static int64_t now;
static int line[160];
static int lens;
#define QEMU_CLOCK_VIRTUAL 0
#define qemu_clock_get_ns(clock) now
#define timer_mod(t, deadline) (*(t) = (deadline))
#define timer_del(t) (*(t) = -1)
#define DEVICE(d) (d)
#define qdev_get_gpio_in(d, line) ((d) + (line) + 32)
#define qemu_set_irq(pin, level) (*(pin) = (level))
#define z50_mmio_trace(a,b,c,d) ((void)0)
#define z50_lens_dma_irq(s, ch) (++lens)
#define MIN(a,b) ((a) < (b) ? (a) : (b))

#define BASE 0xc9700200u
#define BLOCK 0x17760u
static uint8_t memory[2*BLOCK + 1];
static bool z50_copy_ram_range(uint32_t addr, uint64_t size)
{
    return addr >= BASE && addr + size <= BASE + 2*BLOCK;
}
static void cpu_physical_memory_write(uint32_t addr, const void *src, size_t len)
{
    assert(z50_copy_ram_range(addr, len));
    memcpy(memory + addr - BASE, src, len);
}
'''


CHECK = r'''
static void put(Z50LabState *s, int ch, int offset, uint64_t v)
{
    assert(z50_peripheral_dma_access(s, 0x2c030010 + ch*16 + offset, 4, true, &v));
}

/* WI MMIO sequence from s178-early, PC 10069ad8 through 10069ba6. */
static void arm(Z50LabState *s, int ch, uint32_t dst)
{
    uint32_t a = ch == 2 ? 0x05005dd7 : 0x06005dd7;
    put(s, ch, 0, a);
    put(s, ch, 4, 0x2ae00000);
    put(s, ch, 8, 0x2c080100);
    put(s, ch, 12, dst);
    put(s, ch, 4, 0x2af80000);
    put(s, ch, 0, 0x80000000u | a);
}

int main(void)
{
    Z50LabState s = {.recovery_profile = true, .driver_fifo_depth = 1,
                     .driver_control = {0, 0x80000000u}, .priv = line};
    QEMUTimer timer = -1;
    memset(memory, 0x55, sizeof(memory));
    arm(&s, 2, BASE);
    assert(!s.audio_rx_count && !s.audio_rx_completed);
    s.audio_rx_timer = &timer;
    arm(&s, 2, BASE);
    arm(&s, 3, BASE + BLOCK);
    assert(timer == 500500000 && s.audio_rx_count == 2 && !line[144] && !line[145]);
    now = 100000;
    put(&s, 2, 0, 0x85005dd7u);
    assert(timer == 500500000 && s.audio_rx_count == 2 && memory[0] == 0x55);
    now = timer;
    z50_audio_rx_complete(&s);
    assert(line[144] && !line[145] && s.audio_rx_completed == 1);
    assert(timer == 1001000000 && s.audio_rx_count == 1);
    assert(s.peripheral_dma_regs[1][2][0] == 0x05005dd7);
    assert(s.peripheral_dma_regs[1][2][1] == 0x2afd0000);
    for (unsigned i = 0; i < BLOCK; i++) assert(!memory[i]);
    assert(memory[BLOCK] == 0x55);
    put(&s, 2, 4, 0x2af80000);
    assert(!line[144]);
    arm(&s, 2, BASE);
    put(&s, 3, 4, 0x2ae00000);
    now = timer;
    z50_audio_rx_complete(&s);
    assert(!line[145] && !line[144] && s.audio_rx_completed == 2);
    assert(timer == 1501500000 && s.audio_rx_count == 1);
    for (unsigned i = BLOCK; i < 2 * BLOCK; i++) assert(!memory[i]);
    assert(memory[2*BLOCK] == 0x55);
    put(&s, 3, 4, 0x2afd0000);
    assert(line[145]);
    put(&s, 3, 4, 0x2af80000);
    assert(!line[145]);
    put(&s, 2, 0, 0x05005dd7);
    assert(timer == -1 && !s.audio_rx_count);
    arm(&s, 2, BASE + 1);
    arm(&s, 3, BASE + BLOCK + 4);
    arm(&s, 2, 0xfffffffc);
    assert(timer == -1 && !s.audio_rx_count);
    s.audio_frame_ns = 66666666;
    arm(&s, 2, BASE);
    assert(timer == now + 30 * s.audio_frame_ns);
    arm(&s, 3, BASE + BLOCK);
    put(&s, 3, 12, BASE);
    assert(s.audio_rx_count == 1);
    put(&s, 2, 8, 0x2c0a0204);
    assert(!s.audio_rx_count && timer == -1);
    put(&s, 2, 0, 0x05005dd7);
    put(&s, 2, 0, 0x85005dd7);
    assert(!s.audio_rx_count);
    s.audio_uhd25 = true;
    s.audio_frame_ns = 100000000;
    /* 96000 bytes = 0.5 seconds = 12.5 UHD25 pictures. */
    put(&s, 2, 8, 0x2c080100);
    put(&s, 2, 0, 0x05005dbf);
    put(&s, 2, 0, 0x85005dbf);
    assert(timer == now + 1250000000 && s.audio_rx_count == 1);
    put(&s, 2, 0, 0x05005dbf);
    assert(timer == -1 && !s.audio_rx_count);
    arm(&s, 2, BASE);
    assert(timer == now + 1251250000);
    uint64_t v = 0;
    assert(z50_driver_init_access(&s, 0x2c030000, 4, true, &v));
    z50_audio_rx_complete(&s);
    assert(!s.audio_rx_count && timer == -1 && s.audio_rx_completed == 2);
    s.lens_enabled = true;
    assert(z50_peripheral_dma_access(&s, 0x2c020034, 4, true, &v));
    assert(lens == 1 && !s.audio_rx_count && !line[144]);
    return 0;
}
'''


class AudioDmaTests(unittest.TestCase):
    def test_paced_capture(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            board = generate_overlay(root) / 'nikon-z50-display.c'
            source = board.read_text(encoding='utf8')
            self.assertIn(FIELDS, source)
            self.assertIn('g_strcmp0(getenv("Z50_AUDIO_DMA"), "1")', source)
            start = source.index('static bool z50_driver_init_access(')
            control = source[start:source.index('\n}', start) + 2]
            start = source.index('static uint32_t z50_audio_rx_bytes(')
            end = source.index('static bool z50_peripheral_dma_access(', start)
            dma = source[start:source.index('\n}', end) + 2]
            (root / 'audio.c').write_text('\n'.join([PREFIX, control, dma, CHECK]), encoding='utf8')
            exe = root / ('audio.exe' if os.name == 'nt' else 'audio')
            subprocess.run([*gcc_command(), '-std=c11', '-Wall', '-Wextra', '-Werror',
                            'audio.c', '-o', exe.name], cwd=root, check=True, timeout=60)
            subprocess.run([str(exe)], cwd=root, check=True, timeout=15)


if __name__ == '__main__':
    unittest.main()
