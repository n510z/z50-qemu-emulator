# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the generated FE end-of-sequence IRQ without starting QEMU."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command
from overlay_fixture import generate_overlay


PREFIX = """
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef struct {
    bool capture_drain_pending, ppc_drain_model, ppc_drain_active, ppc_drain_stopped;
    unsigned capture_native0_frames, ppc_frame_seq;
    uint32_t capture_isp_gate[3], capture_control[3], capture_isp_irq_status[8];
    unsigned irq_count;
} Z50LabState;
static void z50_isp_irq(Z50LabState *s) {
    assert(s->capture_isp_irq_status[0] == 0x280);
    s->irq_count++;
}
"""


CHECK = """
int main(void) {
    /* No stream, unrelated traffic, no stop request, still-running TG
     * or busy engines must never manufacture a drain completion. */
    Z50LabState s = {.capture_isp_irq_status={0x200}, .ppc_frame_seq=185,
                     .capture_control={0,0,1}, .ppc_drain_model=true};
    z50_capture_maybe_drained(&s);
    s.capture_control[2] = 0;
    s.ppc_drain_active = true;
    z50_capture_maybe_drained(&s);
    s.capture_drain_pending = true;
    s.ppc_drain_active = false;
    z50_capture_maybe_drained(&s);
    s.ppc_drain_active = true;
    s.ppc_drain_model = false;
    z50_capture_maybe_drained(&s);
    s.ppc_drain_model = true;
    s.capture_control[2] = 1;
    z50_capture_maybe_drained(&s);
    assert(!s.irq_count && s.capture_drain_pending && s.ppc_drain_active);
    assert(s.capture_isp_irq_status[0] == 0x200);

    /* TG stopped, restarted, then the asynchronous engine stop arrived.
     * A busy enabled channel still defers the common stop cause. */
    s.ppc_drain_stopped = true;
    for (unsigned bit=1; bit<=0x800; bit<<=1) {
        if (!(bit & 0xeff)) continue;
        s.capture_isp_gate[1] = bit;
        z50_capture_maybe_drained(&s);
        assert(!s.irq_count && s.capture_drain_pending && s.ppc_drain_stopped);
    }
    s.capture_isp_gate[1] = 0;
    z50_capture_maybe_drained(&s);
    assert(s.irq_count == 1 && !s.capture_drain_pending);
    assert(!s.ppc_drain_active && !s.ppc_drain_stopped);
    assert(!s.capture_native0_frames && s.ppc_frame_seq == 185);
    for (unsigned i=1; i<8; ++i) assert(!s.capture_isp_irq_status[i]);

    /* Acknowledging and retrying must not replay a previous frame. */
    s.capture_isp_irq_status[0] &= ~0x80u;
    s.capture_control[2] = 0;
    z50_capture_maybe_drained(&s);
    s.capture_drain_pending = true;
    z50_capture_maybe_drained(&s);
    assert(s.irq_count == 1 && s.capture_isp_irq_status[0] == 0x200);

    /* Opposite ordering: engines already idle before TG stops.
     * Exercise all TG stop conditions and the pre-existing RAW path. */
    for (unsigned raw=0; raw<2; raw++) {
        for (unsigned mask=0; mask<4; mask++) {
            Z50LabState t = {.capture_isp_irq_status={0x200}, .capture_control={0,0,1},
                             .capture_drain_pending=true, .capture_native0_frames=raw,
                             .ppc_drain_model=!raw, .ppc_drain_active=!raw};
            z50_capture_maybe_drained(&t);
            assert(!t.irq_count && t.capture_drain_pending);
            if (mask) t.capture_control[0] = mask;
            else t.capture_control[2] = 0;
            z50_capture_maybe_drained(&t);
            assert(t.irq_count == 1 && !t.capture_drain_pending);
            assert(!t.ppc_drain_active && !t.ppc_drain_stopped);
            assert(t.capture_native0_frames == raw);
        }
    }
    return 0;
}
"""


class DrainTests(unittest.TestCase):
    def test_common_stop_irq(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            board = generate_overlay(root) / 'nikon-z50-display.c'
            source = board.read_text(encoding='utf8')
            start = source.index('static void z50_capture_maybe_drained(Z50LabState *s)\n{')
            end = source.index('\n}', start) + 2
            (root / 'drain.c').write_text(PREFIX + source[start:end] + CHECK, encoding='utf8')
            exe = root / ('drain.exe' if os.name == 'nt' else 'drain')
            subprocess.run([*gcc_command(), '-Wall', '-Werror', '-std=c11', 'drain.c',
                            '-o', exe.name], cwd=root, check=True, timeout=90)
            subprocess.run([str(exe)], cwd=root, check=True, timeout=15)


if __name__ == '__main__':
    unittest.main()
