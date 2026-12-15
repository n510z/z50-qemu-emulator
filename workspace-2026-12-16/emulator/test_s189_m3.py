# SPDX-License-Identifier: GPL-2.0-or-later
"""WI M3 IPCU handshake and ACK/DEST interrupt lifetimes."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command

HARNESS = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <string.h>
typedef uint32_t hwaddr;
typedef struct { int due; } QEMUTimer;
static QEMUTimer timer;
static int irq_level[2];
static int enabled;
#define QEMU_CLOCK_VIRTUAL 0
#define qemu_clock_get_ns(c) 0
#define timer_mod(t, d) ((t)->due=(d))
#define timer_new_ns(c, f, s) (&timer)
#define g_strcmp0(a,b) (!enabled)
#define g_new0(t,n) calloc(n,sizeof(t))
#define qdev_get_gpio_in(priv, i) ((i)-195)
#define qemu_set_irq(i,v) (irq_level[i]=(v))
typedef struct { struct Z50M3Ipcu *m3; } Z50LabState;
#include "nikon-z50-m3-ipcu.h"
static Z50LabState s;
static void wr(unsigned off, unsigned val) {
    uint64_t v = val;
    assert(z50_m3_access(&s,0x24061000+off,4,true,&v));
}
static unsigned rd(unsigned off) {
    uint64_t v = 0;
    assert(z50_m3_access(&s,0x24061000+off,4,false,&v));
    return v;
}
static void tick(void) {
    assert(timer.due);
    timer.due=0;
    z50_m3_tick(&s);
}
int main(void) {
    z50_m3_init(&s);
    assert(!s.m3);
    enabled=1;
    z50_m3_init(&s);
    uint64_t v = 0x8030c000;
    assert(!z50_m3_access(&s,0x24060014,4,true,&v));
    assert(!z50_m3_access(&s,0x24061101,4,true,&v));
    assert(!z50_m3_access(&s,0x24061100,2,true,&v));
    assert(!irq_level[1]);
    tick();
    assert(irq_level[1] && !irq_level[0] && rd(0x84)==0x480 && rd(0x900)==0x80);
    wr(0x494,1);
    assert(irq_level[1]);
    wr(0x494,2);
    assert(!irq_level[1] && !rd(0x900));
    wr(0x108,1);
    assert(!timer.due);
    for (int i=0;i<600;i++) {
        wr(0x100,1); wr(0x104,3); wr(0x110,4);
        wr(0x140,0); wr(0x144,0xc234978c); wr(0x108,1);
        tick();
        assert(irq_level[0] && irq_level[1] && rd(0x80)==0x100 && rd(0x900)==0x81);
        assert(rd(0x138)==4 && rd(0x498)==2 && rd(0x4c0)==0);
        wr(0x134,2);
        assert(irq_level[0]);
        wr(0x134,4); wr(0x100,0);
        assert(!irq_level[0] && irq_level[1] && rd(0x900)==0x80);
        wr(0x494,2);
        assert(!irq_level[1] && !rd(0x900));
    }
    free(s.m3);
}
"""


class M3Tests(unittest.TestCase):
    def test_handshake(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'peer.c').write_text(HARNESS)
            subprocess.run([*gcc_command(), '-std=c11', '-I', str(Path(__file__).resolve().parent/'models'),
                            'peer.c', '-o', 'peer.exe'], check=True, cwd=tmp, timeout=45)
            subprocess.run([str(Path(tmp, 'peer.exe'))], check=True, cwd=tmp,
                           stderr=subprocess.PIPE, timeout=10)

