# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile the overlay's live IIP clock, PPC phase scheduler and IRQ102 logic."""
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
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
typedef struct { bool continuous; } TestEncoder;
typedef struct {
    TestEncoder *h264;
    unsigned ppc_preroll_ns, ppc_lv_frames, lv_cpu_shift;
    bool ppc_lv_pace, ppc_record_pace;
    bool ppc_preroll_active, ppc_encoder_seen;
    bool iip_lv_clock, frame_scene, frame_video, ppc_frame_running;
    bool ppc_drain_model, ppc_drain_active, ppc_drain_stopped;
    bool ppc_frame_bank7, sdes_transitions, sdes_mode_submitted;
    bool ppc_frame_sdes, sdes_model, sdes_armed;
    unsigned ppc_frame_seq, ppc_frame_phase, ppc_frame_sdes_count;
    unsigned sdes_mode_written, sdes_sequence_enable, sdes_sequence_status;
    unsigned capture_isp_gate[3], capture_isp_irq_enable[8], capture_isp_irq_status[8];
    unsigned iip_ticks[2], iip_frame_count, iip_output_divisor;\n    bool iip_fe_sync, iip_fresh_rows, iip_row_input;
    uint16_t iip_dirty[2][8];
    unsigned iip_row_log, iip_latency[2], iip_warmup[2];
    unsigned iip_rec_hold, iip_rec_tick;
    bool iip_recover;
    unsigned iip_late_channels, iip_late_seq;
#define z50_iip_lv_tick(s) z50_iip_lv_step(s, false)
    void *iip_direct_timer;
    uint32_t iip_direct_busy;
    uint32_t engine_regs[9], image_command_config[2][0xa8/4];
    uint32_t image_sequence_config[0x94/4], image_command_lists[2][64];
} Z50LabState;

static int irq;
static int boost;
#define z50_lv_cpu_clock(n) (boost += (n))
static void qemu_set_irq(int line, int level) {
    assert(line == 102 - 32);
    irq = level;
}
#define qdev_get_gpio_in(dev, line) (line)
#define z50_ppc_period_ns(s) UINT64_C(40000000)
static int direct_starts;
#define timer_mod(timer, when) ((void)((when) == 1000000 && ++direct_starts))
#define qemu_clock_get_ns(clock) 0
#define z50_imp_stream_tick(s) ((void)0)
#define z50_sflt_tick(s) ((void)0)
#define z50_dafi_tick(s) ((void)0)
#define z50_ppc_channels(s, phase) ((void)0)
#define z50_isp_irq(s) ((void)0)
#define z50_sdes_int_ready(s, irq) false
#define z50_sdes_sequence_irq(s) ((void)0)
"""


CHECK = """
static void check_frame(Z50LabState *s, unsigned events) {
    assert(!irq);
    unsigned first=s->iip_ticks[0], second=s->iip_ticks[1];
    for (unsigned phase=0; phase<4; phase++) {
        assert(s->ppc_frame_phase==phase);
        z50_ppc_frame_tick(s);
        if (phase<3) {
            assert(!irq && s->engine_regs[8]==0x80000000u);
            assert(first==s->iip_ticks[0] && second==s->iip_ticks[1]);
        }
    }
    assert(s->engine_regs[8]==(0x80000000u | events));
    assert(irq==!!(events & s->engine_regs[5]));
    assert(!s->engine_regs[6] && !s->engine_regs[7]);
    s->engine_regs[8] &= ~events;
    z50_engine_irq(s);
    assert(!irq);
}

int main(void) {
    Z50LabState shot = {0};
    uint64_t val = 1;
    assert(!z50_iip_direct_access(&shot, 0x20100940, 4, true, &val));
    shot.iip_direct_timer = &shot;
    assert(!z50_iip_direct_access(&shot, 0x20100940, 2, true, &val));
    assert(!z50_iip_direct_access(&shot, 0x20100950, 4, true, &val));
    assert(!z50_iip_direct_access(&shot, 0x20100a00, 4, true, &val));
    val = 3;
    assert(!z50_iip_direct_access(&shot, 0x20100940, 4, true, &val));
    for (unsigned i = 0; i < 8; ++i) {
        unsigned addr = i < 6 ? 0x20100940 + 32*i : 0x20100ba0 + 32*(i-6);
        val = 1;
        assert(z50_iip_direct_access(&shot, addr, 4, true, &val));
        assert(z50_iip_direct_access(&shot, addr, 4, true, &val));
        assert(z50_iip_direct_access(&shot, addr, 4, false, &val) && val == 3);
        assert(shot.iip_direct_busy == (2u << i)-1);
    }
    assert(direct_starts == 1 && !irq && !shot.engine_regs[7]);
    z50_iip_direct_done(&shot);
    assert(!shot.iip_direct_busy && !irq && shot.engine_regs[7] == 255);
    assert(z50_iip_direct_access(&shot, 0x20100940, 4, false, &val) && !val);
    shot.engine_regs[7] = 1;
    shot.engine_regs[4] = 128;
    val = 1;
    assert(z50_iip_direct_access(&shot, 0x20100bc0, 4, true, &val));
    z50_iip_direct_done(&shot);
    assert(direct_starts == 2 && irq && shot.engine_regs[7] == 129);
    shot.engine_regs[7] = 0;
    z50_engine_irq(&shot);
    z50_iip_direct_done(&shot);
    assert(!irq && !shot.engine_regs[7]);
    TestEncoder enc = {0};
    Z50LabState pre = {.h264=&enc, .ppc_frame_running=true, .ppc_preroll_ns=100000000,
                       .engine_regs={[4]=0x71}};
    z50_ppc_frame_tick(&pre);
    assert(!pre.ppc_preroll_active);
    pre.engine_regs[4]=0xf1;
    for (unsigned i=0;i<3;i++) z50_ppc_frame_tick(&pre);
    assert(!pre.ppc_preroll_active);
    z50_ppc_frame_tick(&pre);
    assert(pre.ppc_preroll_active);
    enc.continuous=true;
    for (unsigned i=0;i<4;i++) z50_ppc_frame_tick(&pre);
    assert(!pre.ppc_preroll_active && pre.ppc_encoder_seen);
    enc.continuous=false;
    for (unsigned i=0;i<4;i++) z50_ppc_frame_tick(&pre);
    assert(!pre.ppc_preroll_active && pre.ppc_encoder_seen);
    pre.engine_regs[4]=0x71;
    for (unsigned i=0;i<4;i++) z50_ppc_frame_tick(&pre);
    assert(!pre.ppc_preroll_active && !pre.ppc_encoder_seen);
    pre.engine_regs[4]=0x71;
    pre.ppc_lv_pace=true;
    pre.lv_cpu_shift=4;
    pre.ppc_lv_frames=0;
    for (unsigned i=0;i<31*4;i++) z50_ppc_frame_tick(&pre);
    assert(!pre.ppc_preroll_active);
    for (unsigned i=0;i<4;i++) z50_ppc_frame_tick(&pre);
    assert(pre.ppc_preroll_active);
    pre.engine_regs[4]=0;
    for (unsigned i=0;i<4;i++) z50_ppc_frame_tick(&pre);
    assert(!pre.ppc_preroll_active && !pre.ppc_lv_frames);
    assert(boost == 4 && !pre.lv_cpu_shift);
    pre.engine_regs[4]=0x31;
    pre.lv_cpu_shift=3;
    for (unsigned i=0;i<32*4;i++) z50_ppc_frame_tick(&pre);
    assert(boost == 7 && !pre.lv_cpu_shift && pre.ppc_preroll_active);
    pre.engine_regs[4]=0xb1;
    for (unsigned i=0;i<4;i++) z50_ppc_frame_tick(&pre);
    assert(!pre.ppc_lv_frames && pre.ppc_preroll_active);
    pre.engine_regs[4]=0xf1;
    pre.ppc_record_pace=true;
    enc.continuous=true;
    for (unsigned i=0;i<4;i++) z50_ppc_frame_tick(&pre);
    assert(pre.ppc_preroll_active && pre.ppc_encoder_seen);
    Z50LabState s = {.ppc_frame_seq=7, .ppc_frame_running=true, .frame_video=true,
                     .engine_regs={[5]=0x3ff7ffc, [8]=0x80000000u}};
    uint32_t *a=s.image_command_config[0], *b=s.image_command_config[1];
    a[0]=0x131;
    s.image_sequence_config[2]=1;
    for (unsigned bank=0; bank<2; ++bank)
        for (unsigned i=0; i<64; ++i)
            s.image_command_lists[bank][i]=1+64*bank+i;
    a[15]=0xdead;
    a[25]=0xbeef;
    check_frame(&s, 0);
    s.iip_lv_clock=true;
    s.frame_video=false;
    check_frame(&s, 0);
    assert(!s.iip_ticks[0] && !a[16]);
    s.frame_scene=true;
    s.image_sequence_config[2]=0x100;
    check_frame(&s, 0);
    s.image_sequence_config[2]=1;
    s.engine_regs[5]=0x40;
    for (unsigned n=0; n<9; ++n) {
        check_frame(&s, n%4==3 ? 0x154 : 0x114);
        assert(a[0]==0x133 && !b[0]);
        for (unsigned j=0; j<9; ++j) assert(a[16+j]==1+16*(n%8)+j);
        assert(a[15]==0xdead && a[25]==0xbeef);
    }
    /* Bank selection and four-row boundary are independent per channel. */
    s.frame_scene=false;
    s.frame_video=true;
    b[0]=1;
    s.image_sequence_config[18]=2;
    s.engine_regs[5]=0x80;
    check_frame(&s, 0x33c);
    assert(a[16]==17 && b[16]==1);
    check_frame(&s, 0x33c);
    check_frame(&s, 0x37c);
    check_frame(&s, 0x3bc);
    assert(a[16]==65 && b[16]==49);
    a[0]&=~1u;
    s.engine_regs[5]=8;
    check_frame(&s, 0x228);
    assert(a[0]==0x130 && !s.iip_ticks[0] && b[16]==65);
    s.image_sequence_config[18]=0;
    check_frame(&s, 0);
    assert(b[0]==1 && !s.iip_ticks[1]);
    a[0]|=1;
    s.engine_regs[5]=4;
    check_frame(&s, 0x114);
    assert(a[16]==1 && s.iip_ticks[0]==1);
    /* Isolate unit events (+1c) from the separately masked bank events. */
    s.engine_regs[5]=0;
    s.engine_regs[4]=0x71;
    a[4]=0x74011;
    z50_iip_lv_tick(&s);
    assert(irq && s.engine_regs[7]==0x10);
    s.engine_regs[7]=0;
    s.engine_regs[4]=0xff;
    a[4]=0x6000fc00;
    z50_iip_lv_tick(&s);
    assert(s.engine_regs[7]==0xff);
    s.engine_regs[7]=0;
    s.engine_regs[4]=0;
    z50_iip_lv_tick(&s);
    assert(!irq && !s.engine_regs[7]);
    s.iip_ticks[0]=1;
    s.ppc_frame_running=false;
    for (unsigned i=0; i<4; ++i) z50_ppc_frame_tick(&s);
    assert(!irq && s.iip_ticks[0]==1 && !s.ppc_frame_phase);
    s.ppc_frame_running=true;
    s.iip_fe_sync=true;
    s.engine_regs[8]=0x80000000u;
    s.engine_regs[5]=0x400;
    a[0]=0;
    check_frame(&s, 0x7fc);
    assert(s.iip_frame_count==1 && !a[16] && !b[16]);
    a[0]=1;
    check_frame(&s, 0x7bc);
    assert(s.iip_frame_count==2 && a[16]==1 && !b[16]);
    s.iip_output_divisor=2;
    s.engine_regs[4]=0x71;
    s.engine_regs[5]=0;
    a[4]=0x74011;
    z50_iip_lv_tick(&s);
    assert(irq && s.engine_regs[7]==0x10 && s.iip_ticks[0]==2);
    s.engine_regs[7]=0;
    z50_iip_lv_tick(&s);
    assert(!irq && s.engine_regs[7]==0 && s.iip_ticks[0]==3);
    z50_iip_lv_tick(&s);
    assert(irq && s.engine_regs[7]==0x10 && s.iip_ticks[0]==4);
    a[0]=0;
    s.engine_regs[7]=0;
    z50_iip_lv_tick(&s);
    assert(!irq && s.iip_ticks[0]==0);
    a[0]=1;
    z50_iip_lv_tick(&s);
    assert(!irq && s.iip_ticks[0]==1);
    s.iip_output_divisor=1;
    s.iip_fresh_rows=true;
    a[6]=2;
    s.image_command_lists[0][17]=0x1234;
    s.iip_dirty[0][1]=2;
    s.iip_dirty[1][1]=2;
    z50_iip_lv_tick(&s);
    assert(irq && s.engine_regs[7]==0x10 && !s.iip_dirty[0][1] && s.iip_dirty[1][1]==2);
    s.engine_regs[7]=0;
    for (unsigned i=0; i<8; i++) z50_iip_lv_tick(&s);
    assert(!irq && !s.engine_regs[7] && s.iip_ticks[0]==10);
    s.iip_dirty[0][2]=4; /* Unrelated slot. */
    z50_iip_lv_tick(&s);
    assert(!irq && !s.engine_regs[7]);
    s.iip_dirty[0][3]=2;
    s.image_command_lists[0][49]=0; /* No DMA address. */
    z50_iip_lv_tick(&s);
    assert(!irq && !s.engine_regs[7]);
    s.iip_dirty[0][4]=2;
    s.image_command_lists[1][1]=0x2345;
    z50_iip_lv_tick(&s);
    assert(irq && s.engine_regs[7]==0x10);
    s.iip_row_input=true;
    s.engine_regs[7]=s.engine_regs[8]=0;
    s.engine_regs[5]=4;
    z50_iip_lv_tick(&s);
    assert(!irq && s.engine_regs[8]==0x7b8 && !s.engine_regs[7]);
    s.engine_regs[8]=0;
    s.iip_dirty[0][6]=2;
    s.image_command_lists[1][33]=0x2345;
    z50_iip_lv_tick(&s);
    assert(irq && s.engine_regs[8]==0x7bc && s.engine_regs[7]==0x10);
    s.engine_regs[7]=s.engine_regs[8]=0;
    z50_iip_lv_tick(&s);
    assert(!irq && s.engine_regs[8]==0x7f8);
    /* One and two stages of independent channel latency. */
    s.iip_fresh_rows=s.iip_row_input=false;
    s.iip_ticks[0]=s.iip_ticks[1]=0;
    s.iip_latency[0]=2;
    s.iip_latency[1]=1;
    s.image_sequence_config[18]=2;
    b[0]=1;
    b[4]=0x20008400;
    s.engine_regs[4]=0x71;
    s.engine_regs[5]=0;
    s.engine_regs[8]=0;
    z50_iip_lv_tick(&s);
    assert(!irq && s.engine_regs[8]==0x730 && !s.iip_ticks[0] && !s.iip_ticks[1]);
    s.engine_regs[8]=0;
    z50_iip_lv_tick(&s);
    assert(irq && s.engine_regs[8]==0x738 && s.engine_regs[7]==0x61);
    assert(s.iip_ticks[1]==1 && b[16]==1 && !s.iip_ticks[0]);
    s.engine_regs[7]=s.engine_regs[8]=0;
    z50_iip_lv_tick(&s);
    assert(s.engine_regs[8]==0x73c && s.engine_regs[7]==0x71 && s.iip_ticks[0]==1);
    b[0]=0;
    z50_iip_lv_tick(&s);
    assert(!s.iip_warmup[1] && !s.iip_ticks[1]);
    b[0]=1;
    s.engine_regs[7]=s.engine_regs[8]=0;
    z50_iip_lv_tick(&s);
    assert(s.engine_regs[7]==0x10 && !s.iip_ticks[1] && s.iip_ticks[0]==3);
    /* A bounded REC stall keeps both command cursors and emits no new
     * output. FE increments every period, including the 24 held ones. */
    s.iip_rec_hold=5;
    for (unsigned take=0;take<2;take++) {
        unsigned before=s.iip_frame_count;
        s.engine_regs[4]=0xf1;
        unsigned progressed=0;
        for (unsigned t=1;t<=48;t++) {
            unsigned x=s.iip_ticks[0], y=s.iip_ticks[1];
            s.engine_regs[7]=s.engine_regs[8]=0;
            z50_iip_lv_tick(&s);
            bool advance=take || t<=14 || t>44 || (t-14)%5==0;
            assert(s.iip_frame_count==before+t && s.iip_rec_tick==(take ? 0 : t));
            assert(s.iip_ticks[0]==x+advance && s.iip_ticks[1]==y+advance);
            if (!advance) assert(!s.engine_regs[7] && s.engine_regs[8]==0x730);
            progressed+=advance;
        }
        assert(progressed==(take ? 48 : 24));
        s.engine_regs[4]=0x71;
        unsigned x=s.iip_ticks[0];
        z50_iip_lv_tick(&s);
        assert(!s.iip_rec_tick && s.iip_ticks[0]==x+1);
    }
    /* S218. A held command may progress once, with no FE transition.
     * A missed acknowledgement, disabled channel or STOP cancels it. */
    s.iip_recover=true;
    for (unsigned action=0; action<5; action++) {
        s.iip_rec_tick=14;
        s.iip_rec_hold=2;
        s.engine_regs[4]=0xf1;
        s.engine_regs[7]=s.engine_regs[8]=0;
        a[0]=b[0]=1;
        unsigned x=s.iip_ticks[0], y=s.iip_ticks[1], before=s.iip_frame_count;
        z50_iip_lv_tick(&s);
        assert(s.iip_late_channels==3 && s.iip_frame_count==before+1);
        s.ppc_frame_seq+=action==4 ? 2 : 1;
        s.engine_regs[8]=action==1 ? 4 : 0;
        if (action==2) b[0]=0;
        if (action==3) s.engine_regs[4]=0x71;
        z50_iip_lv_step(&s,true);
        z50_iip_lv_step(&s,true);
        assert(!s.iip_late_channels && s.iip_rec_tick==15 && s.iip_frame_count==before+1);
        assert(s.iip_ticks[0]==x+(action==0 || action==2));
        assert(s.iip_ticks[1]==y+(action==0 || action==1));
        assert(!(s.engine_regs[8] & 0x730));
    }
    return 0;
}
"""


class IipTests(unittest.TestCase):
    def test_live_irq_and_banks(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            board = generate_overlay(root) / 'nikon-z50-display.c'
            source = board.read_text(encoding='utf8')
            parts = [PREFIX]
            for signature in ('z50_engine_irq(Z50LabState *s)',
                              'z50_iip_direct_done(void *opaque)',
                              'z50_iip_direct_access(Z50LabState *s, uint64_t addr, unsigned size,',
                              'z50_iip_lv_step(Z50LabState *s, bool late)',
                              'z50_ppc_frame_tick(void *opaque)'):
                start = source.index('static bool ' + signature) if signature.startswith('z50_iip_direct_access') else source.index('static void ' + signature + '\n{')
                parts.append(source[start:source.index('\n}', start) + 2])
            (root / 'iip.c').write_text('\n'.join(parts + [CHECK]), encoding='utf8')
            exe = root / ('iip.exe' if os.name == 'nt' else 'iip')
            subprocess.run([*gcc_command(), '-Wall', '-Werror', '-std=c11', 'iip.c',
                            '-o', exe.name], cwd=root, check=True, timeout=90)
            subprocess.run([str(exe)], cwd=root, check=True, timeout=15)


if __name__ == '__main__':
    unittest.main()
