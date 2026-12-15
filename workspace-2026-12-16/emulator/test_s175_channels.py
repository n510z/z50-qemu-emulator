# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise generated FE boundary routing and host timing option validation."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command
from overlay_fixture import generate_overlay
from session_z50 import Session


PREFIX = """
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef struct {
    bool ppc_frame_edge, ppc_frame_channels, capture_isp_boundary_test, frame_video, frame_scene;
    uint32_t capture_isp_gate[3], capture_isp_irq_status[8], capture_isp_irq_enable[8];
    bool sdes_mode_submitted, ppc_pair_tg, capture_periodic_paired_test;
    unsigned ppc_frame_seq, ppc_stream_period_ns, sdes_mode_written, capture_period_ns;
    bool ppc_preroll_active;
    unsigned ppc_preroll_ns, ppc_uhd_row;
} Z50LabState;
"""

CHECK = """
int main(void) {
    Z50LabState s = {.frame_video=true, .ppc_frame_seq=18,
                     .capture_isp_gate={0, 0x2bf, 0x2bf},
                     .capture_isp_irq_enable={0,0,0,0xa1,0x30180}};
    s.capture_period_ns = 16666667;
    s.ppc_stream_period_ns = 66666668;
    assert(z50_tg_start_delay_ns(&s) == 33333333);
    s.ppc_pair_tg = true;
    assert(z50_tg_start_delay_ns(&s) == 33333333);
    s.capture_periodic_paired_test = true;
    assert(z50_tg_start_delay_ns(&s) == 8333333);
    assert(z50_tg_start_delay_ns(&s) + s.ppc_stream_period_ns/2 < 50000000);
    assert(z50_ppc_period_ns(&s) == 16666667);
    s.sdes_mode_submitted = true;
    s.sdes_mode_written = 0x8000;
    assert(z50_ppc_period_ns(&s) == 66666668);
    s.ppc_preroll_ns = 100000000;
    s.ppc_preroll_active = true;
    assert(z50_ppc_period_ns(&s) == 100000000);
    s.sdes_mode_written = 1;
    assert(z50_ppc_period_ns(&s) == 16666667);
    z50_ppc_channels(&s, 2);
    assert(!s.capture_isp_irq_status[3] && !s.capture_isp_irq_status[4]);
    s.ppc_frame_channels = true;
    for (unsigned i=0; i<4; i++) if (i!=2) z50_ppc_channels(&s,i);
    assert(!s.capture_isp_irq_status[3] && !s.capture_isp_irq_status[4]);
    s.frame_video = false;
    z50_ppc_channels(&s, 2);
    assert(!s.capture_isp_irq_status[3] && !s.capture_isp_irq_status[4]);
    s.frame_scene = true;
    s.capture_isp_boundary_test = true;
    z50_ppc_channels(&s, 2);
    assert(!s.capture_isp_irq_status[3] && !s.capture_isp_irq_status[4]);
    s.capture_isp_boundary_test = false;
    s.capture_isp_irq_status[3]=0x100;
    z50_ppc_channels(&s, 2);
    assert(s.capture_isp_irq_status[3]==0x121 && s.capture_isp_irq_status[4]==0x80);
    for (unsigned i=0;i<8;i++) {
        if (i!=3 && i!=4) assert(!s.capture_isp_irq_status[i]);
    }
    for (unsigned i=0;i<3;i++) {
        s.capture_isp_irq_status[3]=s.capture_isp_irq_status[4]=0;
        uint32_t before=s.capture_isp_gate[i];
        s.capture_isp_gate[i]=i ? 0x10 : 0x220;
        z50_ppc_channels(&s,2);
        assert(s.capture_isp_irq_status[3]==0x20 && !s.capture_isp_irq_status[4]);
        s.capture_isp_gate[i]=before;
    }
    s.capture_isp_irq_status[3]=0;
    /* Unrelated gates 0x40/0x80 alone do not enable these physical channels. */
    s.capture_isp_gate[1]=0xc0;
    s.capture_isp_gate[2]=0xc0;
    z50_ppc_channels(&s,2);
    assert(!s.capture_isp_irq_status[3] && !s.capture_isp_irq_status[4]);
    s.capture_isp_gate[1]=s.capture_isp_gate[2]=0x20;
    z50_ppc_channels(&s,2);
    assert(s.capture_isp_irq_status[3]==1 && !s.capture_isp_irq_status[4]);
    s.capture_isp_irq_status[3]=0;
    s.capture_isp_gate[1]=s.capture_isp_gate[2]=0x200;
    z50_ppc_channels(&s,2);
    assert(!s.capture_isp_irq_status[3] && s.capture_isp_irq_status[4]==0x80);
    s.capture_isp_irq_status[4]=0;
    s.capture_isp_gate[1]=s.capture_isp_gate[2]=0x2bf;
    s.capture_isp_irq_enable[3]=0x81;
    s.capture_isp_irq_enable[4]=0x100;
    z50_ppc_channels(&s,2);
    assert(s.capture_isp_irq_status[3]==1 && !s.capture_isp_irq_status[4]);
    s.ppc_frame_edge=true;
    s.capture_isp_gate[0]=0;
    s.capture_isp_gate[1]=s.capture_isp_gate[2]=0x1d;
    s.capture_isp_irq_status[3]=0;
    z50_ppc_channels(&s,2);
    assert(s.capture_isp_irq_status[3]==0x80);
    s.capture_isp_irq_status[3]=0;
    s.capture_isp_gate[0]=0x10;
    z50_ppc_channels(&s,2);
    assert(!s.capture_isp_irq_status[3]);
    s.capture_isp_gate[0]=0;
    s.capture_isp_irq_enable[3]=1;
    z50_ppc_channels(&s,2);
    assert(!s.capture_isp_irq_status[3]);
    assert(!s.capture_isp_irq_status[4]);
    s.capture_isp_irq_enable[4]=0x30180;
    s.capture_isp_gate[1]=s.capture_isp_gate[2]=0xabf;
    for (unsigned i=1; i<=8; ++i) {
        s.capture_isp_irq_status[4]=0;
        z50_ppc_channels(&s,2);
        assert(s.capture_isp_irq_status[4]==(i%4 ? 0x10080 : 0x30080));
    }
    s.capture_isp_irq_status[4]=0;
    s.capture_isp_gate[0]=0x800;
    z50_ppc_channels(&s,2);
    assert(s.capture_isp_irq_status[4]==0x80 && !s.ppc_uhd_row);
    return 0;
}
"""


class ChannelTests(unittest.TestCase):
    def test_route(self):
        with tempfile.TemporaryDirectory() as scratch:
            board = generate_overlay(scratch) / 'nikon-z50-display.c'
            text = board.read_text(encoding='utf8')
        start = text.index('static void z50_ppc_channels(')
        stop = text.index('\n}', start) + 2
        self.assertEqual(text.count('z50_ppc_channels(s, phase);'), 1)
        period = text.index('static uint64_t z50_ppc_period_ns(')
        period_fn = text[period:text.index('\n}', period) + 2]
        delay = text.index('static uint64_t z50_tg_start_delay_ns(')
        period_fn += '\n' + text[delay:text.index('\n}', delay) + 2]
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            f = root / 'check.c'
            f.write_text(PREFIX + period_fn + '\n' + text[start:stop] + CHECK, encoding='ascii')
            exe = root / ('check.exe' if os.name == 'nt' else 'check')
            subprocess.run([*gcc_command(), '-Wall', '-Werror', '-std=c11',
                            f.name, '-o', exe.name], cwd=root, check=True, timeout=90)
            subprocess.run([str(exe)], cwd=root, check=True, timeout=15)

    def test_bad_shift_is_rejected_before_boot(self):
        for value in (-1, 7, 1.5, True, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                Session('invalid-shift', icount_shift=value)


if __name__ == '__main__':
    unittest.main()
