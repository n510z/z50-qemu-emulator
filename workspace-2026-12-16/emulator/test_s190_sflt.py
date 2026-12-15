# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the generated DAFI and SFLT control, completion and IRQ."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command
from overlay_fixture import generate_overlay

PREFIX = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef uint64_t hwaddr;
typedef struct {
    bool sflt_model, sflt_running, frame_scene, frame_video;
    bool dafi_model;
    unsigned dafi_log, dafi_timer;
    uint32_t dafi_regs[1024];
    unsigned ppc_frame_seq, sflt_log, sflt_timer;
    uint32_t sflt_regs[1024];
} Z50LabState;
static int irq;
static int dafi_irq;
static unsigned delay;
#define qdev_get_gpio_in(dev,n) (n)
#define qemu_set_irq(n,value) do { if ((n)==91) dafi_irq=(value); else { assert((n)==92); irq=(value); } } while(0)
#define qemu_clock_get_ns(clock) 0
#define timer_mod(timer,deadline) (delay=(deadline))
#define timer_del(timer) (delay=0)
"""
CHECK = r"""
int main(void) {
    Z50LabState s={.frame_video=true, .ppc_frame_seq=2};
    uint64_t v=1;
    assert(!z50_sflt_access(&s,0x20203004,4,true,&v));
    s.sflt_model=true;
    assert(!z50_sflt_access(&s,0x20203004,1,true,&v));
    assert(!z50_sflt_access(&s,0x20203006,4,true,&v));
    assert(!z50_sflt_access(&s,0x20204000,4,true,&v));
    assert(z50_sflt_access(&s,0x20203054,4,true,&v));
    assert(z50_sflt_access(&s,0x20203004,4,true,&v));
    assert(!irq && s.sflt_running && !delay);
    z50_sflt_tick(&s);
    assert(z50_sflt_access(&s,0x2020302c,4,false,&v) && v==0x408 && irq);
    v=8;
    assert(z50_sflt_access(&s,0x2020302c,4,true,&v) && irq);
    v=0x400;
    assert(z50_sflt_access(&s,0x2020302c,4,true,&v) && !irq);
    v=0;
    assert(z50_sflt_access(&s,0x20203004,4,true,&v));
    assert(delay==2000000 && !s.sflt_running);
    z50_sflt_tick(&s);
    assert(!irq);
    z50_sflt_done(&s);
    assert(z50_sflt_access(&s,0x2020302c,4,false,&v) && v==1 && irq);
    assert(z50_sflt_access(&s,0x2020302c,4,true,&v) && !irq);
    assert(z50_sflt_access(&s,0x20203004,4,true,&v) && s.sflt_running);
    assert(z50_sflt_access(&s,0x20203008,4,true,&v) && !s.sflt_running);
    z50_sflt_tick(&s);
    assert(!irq);
    v=1;
    assert(!z50_dafi_access(&s,0x20202008,4,true,&v));
    s.dafi_model=true;
    assert(!z50_dafi_access(&s,0x20202008,2,true,&v));
    assert(!z50_dafi_access(&s,0x20202009,4,true,&v));
    assert(!z50_dafi_access(&s,0x20203000,4,true,&v));
    for (unsigned mode=0;mode<2;mode++) {
        v=mode;
        assert(z50_dafi_access(&s,0x20202200,4,true,&v));
        v=1; delay=0;
        assert(z50_dafi_access(&s,0x20202008,4,true,&v));
        if (mode) {
            assert(!delay && !dafi_irq);
            z50_dafi_tick(&s);
            assert(!dafi_irq);
            v=0x13050507;
            assert(z50_dafi_access(&s,0x20202020,4,true,&v));
            for (int i=0;i<3;i++) {
                z50_dafi_tick(&s);
                assert(z50_dafi_access(&s,0x2020202c,4,false,&v) && v==0x1000000 && dafi_irq);
                assert(z50_dafi_access(&s,0x2020202c,4,true,&v) && !dafi_irq);
                assert(z50_dafi_access(&s,0x20202008,4,false,&v) && v==1);
            }
            assert(z50_dafi_access(&s,0x2020200c,4,true,&v));
        } else {
            assert(delay==2000000 && !dafi_irq);
            z50_dafi_done(&s);
        }
        assert(z50_dafi_access(&s,0x20202008,4,false,&v) && !v);
        assert(z50_dafi_access(&s,0x2020202c,4,false,&v) && v==(mode?2:0x10000));
        assert(dafi_irq && !irq);
        assert(z50_dafi_access(&s,0x2020202c,4,true,&v) && !dafi_irq);
    }
    v=1;
    assert(z50_dafi_access(&s,0x20202014,4,true,&v) && !dafi_irq);
    assert(z50_dafi_access(&s,0x20202008,4,true,&v));
    assert(z50_dafi_access(&s,0x20202014,4,true,&v) && dafi_irq && !delay);
    assert(z50_dafi_access(&s,0x2020202c,4,false,&v) && v==4);
    assert(z50_dafi_access(&s,0x2020202c,4,true,&v) && !dafi_irq);
    z50_dafi_done(&s);
    z50_dafi_tick(&s);
    assert(!dafi_irq);
    return 0;
}
"""


class FilterTest(unittest.TestCase):
    def test_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            text = (generate_overlay(root)/'nikon-z50-display.c').read_text(encoding='utf8')
            start = text.index('static void z50_dafi_irq(')
            end = text.index('static void z50_imp_stream_tick(', start)
            (root/'sflt.c').write_text(PREFIX + text[start:end] + CHECK, encoding='ascii')
            exe = root/('sflt.exe' if os.name == 'nt' else 'sflt')
            subprocess.run([*gcc_command(), '-Wall', '-Werror', '-std=c11', 'sflt.c',
                            '-o', exe.name], cwd=root, check=True, timeout=90)
            subprocess.run([str(exe)], cwd=root, check=True, timeout=15)
