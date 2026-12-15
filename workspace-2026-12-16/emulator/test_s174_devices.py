# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile the same USB and SDES handlers used in the generated ARM board."""
import os
from pathlib import Path
import shutil
import subprocess
from host_gcc import gcc_command
from overlay_fixture import generate_overlay
import tempfile
import unittest

HERE = Path(__file__).resolve().parent

PREFIX = r'''
#include <stdbool.h>
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "nikon-z50-usb-idle.h"
typedef uint64_t hwaddr;
typedef struct {
    bool sdes_model, sdes_armed, sdes_mode_submitted, capture_periodic_test, sdes_transitions;
    struct { bool frame_model; } v6;
    uint32_t sdes_mode_regs[2], sdes_mode_written, sdes_mode_pending;
    uint32_t sdes_input_config[2], sdes_sequence_status, sdes_sequence_enable;
    unsigned sdes_mode_retries, sdes_mode_timer;
} Z50LabState;
struct Cpu { struct { unsigned regs[16]; } env; };
static struct Cpu *current_cpu;
#define ARM_CPU(cpu) (cpu)
#define QEMU_CLOCK_VIRTUAL 0
#define qemu_clock_get_ns(clock) 0
static unsigned calls;
#define timer_mod(timer, time) do { assert((time)==100000); ++calls; } while (0)
static void z50_sdes_sequence_irq(Z50LabState *s) { (void)s; }
'''

MAIN = r'''
int main(void) {
    uint64_t status = 0x1ff;
    assert(z50_spi3_idle(0x28, true, &status));
    status = 0x200;
    assert(!z50_spi3_idle(0x28, true, &status));
    assert(!z50_spi3_idle(0x28, false, &status));
    assert(!z50_spi3_idle(0x14, true, &status));
    assert(z50_spi3_idle(0x14, false, &status) && status == 0x24);
    assert(!z50_spi3_idle(4, false, &status));
    assert(!z50_spi3_idle(0, true, &status));
    Z50UsbIdle u = {0};
    uint64_t v = 3;
    assert(!z50_usb_idle_access(&u, 0x2aa20000, 2, true, &v));
    assert(!z50_usb_idle_access(&u, 0x2aa20001, 4, true, &v));
    assert(!z50_usb_idle_access(&u, 0x2aa0c8fc, 4, true, &v));
    assert(z50_usb_idle_access(&u, 0x2aa20000, 4, true, &v));
    v = 0x400;
    assert(z50_usb_idle_access(&u, 0x2aa0c408, 4, true, &v));
    assert(!z50_usb_idle_access(&u, 0x2aa0c40c, 4, true, &v));
    assert(z50_usb_idle_access(&u, 0x2aa0c708, 4, true, &v));
    v = 0x40000000;
    assert(z50_usb_idle_access(&u, 0x2aa0c704, 4, true, &v));
    assert(z50_usb_idle_access(&u, 0x2aa0c704, 4, false, &v) && !v);
    assert(z50_usb_idle_access(&u, 0x2aa0c708, 4, false, &v) && !v);
    assert(z50_usb_idle_access(&u, 0x2aa0c408, 4, false, &v) && v == 0x400);
    assert(z50_usb_idle_access(&u, 0x2aa20000, 4, false, &v) && v == 3);
    /* Replay C2.60 EP0 startup. Configuration can complete, transfers cannot. */
    v = 0x10;
    assert(z50_usb_idle_access(&u, 0x2aa20008, 4, true, &v));
    assert(z50_usb_idle_access(&u, 0x2aa20008, 4, false, &v) && v == 0x10);
    assert(!z50_usb_idle_access(&u, 0x2aa0c70c, 4, true, &v));
    assert(!z50_usb_idle_access(&u, 0x2aa0c714, 4, true, &v));
    v = 0x40a;
    assert(z50_usb_idle_access(&u, 0x2aa0c714, 4, true, &v));
    assert(z50_usb_idle_access(&u, 0x2aa0c714, 4, false, &v) && v == 0xa);
    v = 0x409;
    assert(z50_usb_idle_access(&u, 0x2aa0c80c, 4, true, &v));
    for (unsigned ep = 0; ep < 2; ++ep) {
        uint32_t base = 0x2aa0c800 + 16*ep;
        v = 0x402;
        assert(!z50_usb_idle_access(&u, base+12, 4, true, &v));
        v = 0x1000;
        assert(z50_usb_idle_access(&u, base+8, 4, true, &v));
        v = 0x500 | (ep << 25);
        assert(z50_usb_idle_access(&u, base+4, 4, true, &v));
        v = 0x401;
        assert(z50_usb_idle_access(&u, base+12, 4, true, &v));
        v = 1;
        assert(z50_usb_idle_access(&u, base+8, 4, true, &v));
        v = 0;
        assert(z50_usb_idle_access(&u, base+4, 4, true, &v));
        v = 0x402;
        assert(z50_usb_idle_access(&u, base+12, 4, true, &v));
    }
    assert(u.resources == 3 && !u.setup_pending);
    v = 0;
    assert(z50_usb_idle_access(&u, 0x2aa0c808, 4, true, &v));
    v = 0x406;
    assert(!z50_usb_idle_access(&u, 0x2aa0c80c, 4, true, &v));
    v = 0xc95c7420;
    assert(z50_usb_idle_access(&u, 0x2aa0c804, 4, true, &v));
    v = 0x406;
    assert(!z50_usb_idle_access(&u, 0x2aa0c81c, 4, true, &v));
    assert(z50_usb_idle_access(&u, 0x2aa0c80c, 4, true, &v));
    assert(!z50_usb_idle_access(&u, 0x2aa0c80c, 4, true, &v));
    assert(z50_usb_idle_access(&u, 0x2aa0c80c, 4, false, &v) && v == 0x10006);
    assert(z50_usb_idle_access(&u, 0x2aa0c40c, 4, false, &v) && !v && u.setup_pending);
    v = 0x40000000;
    assert(z50_usb_idle_access(&u, 0x2aa0c704, 4, true, &v));
    assert(!u.setup_pending && !u.resources && !u.configured);
    Z50LabState s = {0};
    v = 0;
    assert(!z50_sdes_access(&s, 0x20065504, 4, true, &v));
    s.sdes_model = s.v6.frame_model = s.sdes_transitions = true;
    v = 0xf3;
    assert(!z50_sdes_access(&s, 0x2006550c, 4, true, &v));
    assert(!s.sdes_armed && !calls && s.sdes_sequence_enable == 0xf3);
    v = 0;
    assert(!z50_sdes_access(&s, 0x2006550c, 4, false, &v) && !v);
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(!s.sdes_mode_pending && !calls && !s.sdes_mode_submitted);
    assert(z50_sdes_access(&s, 0x2006550c, 4, false, &v) && v == 0xf3);
    v = 1;
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(!calls && s.sdes_mode_regs[1] == 1);
    v = 0x8001;
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(calls == 1 && s.sdes_mode_pending == 0x40000);
    v = 0x8000;
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(calls == 1 && s.sdes_mode_regs[1] == 0x8000);
    v = 0;
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(calls == 2 && s.sdes_mode_pending == 0x40400);
    assert(s.sdes_mode_submitted && !s.sdes_mode_written);
    s.sdes_transitions = false;
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(calls == 3);
    struct Cpu cpu = {0};
    current_cpu = &cpu;
    s.sdes_transitions = true;
    s.sdes_mode_pending = 0;
    cpu.env.regs[15] = 0x100d99e2;
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(calls == 4 && s.sdes_mode_pending == 0x400);
    v = 0x8000;
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(calls == 5);
    /* Self-cleared mode followed by bit 0 RMW must not cause a stop. */
    s.sdes_mode_pending = s.sdes_mode_regs[1] = 0;
    cpu.env.regs[15] = 0x100d9bd6;
    v = 1;
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(calls == 5 && !s.sdes_mode_pending && s.sdes_mode_written == 0x8000);
    cpu.env.regs[15] = 0x100d99d6;
    v = 0x8001;
    assert(z50_sdes_access(&s, 0x20065504, 4, true, &v));
    assert(calls == 6 && s.sdes_mode_pending == 0x40000);
    return 0;
}
'''


class DeviceTests(unittest.TestCase):
    def test_native_mmio(self):
        with tempfile.TemporaryDirectory() as work:
            board = (generate_overlay(work)/'nikon-z50-display.c').read_text(encoding='utf-8')
        start = board.index('static bool z50_sdes_access(')
        end = board.index('\n}', start) + 2
        spi = board.index('static bool z50_spi3_idle(')
        spi_end = board.index('\n}', spi) + 2
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            shutil.copyfile(HERE/'models/nikon-z50-usb-idle.h', root/'nikon-z50-usb-idle.h')
            (root/'check.c').write_text(PREFIX + board[start:end] + '\n' + board[spi:spi_end] + MAIN, encoding='utf-8')
            exe = root / ('check.exe' if os.name == 'nt' else 'check')
            subprocess.run([*gcc_command(), '-std=c11', '-Wall', '-Werror', 'check.c', '-o', exe.name],
                           cwd=root, check=True, timeout=90)
            subprocess.run([str(exe)], cwd=root, check=True, timeout=15)


if __name__ == '__main__':
    unittest.main()
