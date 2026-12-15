# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the actual H.264 MMIO/timer paths with a tiny synthetic stream."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command

HERE = Path(__file__).resolve().parent

HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <glib.h>
typedef uint64_t hwaddr;
typedef struct { int64_t due; } QEMUTimer;
typedef struct {
    struct Z50H264State *h264;
    int priv, v6;
} Z50LabState;
static QEMUTimer timer;
static int64_t now;
static int irq_level;
#define qemu_clock_get_ns(c) now
#define timer_new_ns(c,f,p) (&timer)
#define timer_mod(t,n) ((t)->due = (n))
#define timer_del(t) ((t)->due = 0)
#define qemu_set_irq(pin,v) (irq_level = (v))
#define z50_copy_ram_range(a,n) ((a) != 0)
#define cpu_physical_memory_write(a,b,n) ((void)(b))
#define cpu_physical_memory_read(a,b,n) memset(b,0,n)
#define z50_v6_finish_start(v) ((void)0)
#define z50_v6_finish_state_name(v) "test"
#define stl_le_p(p,v) do { uint32_t u = GUINT32_TO_LE(v); memcpy(p,&u,4); } while(0)
static uint16_t lduw_le_p(const uint8_t *p) { return p[0] | p[1] << 8; }
#include "nikon-z50-h264.h"
static Z50LabState s = {.priv = 1};
static void wr(unsigned off, uint64_t value) {
    assert(z50_h264_mmio_access(&s,Z50_H264_BASE+off,4,true,&value));
}
static void plane(unsigned idx) {
    wr(0x438, idx);
    wr(0x43c, 0x80000000u + 4096 * idx);
}
static void bank(unsigned base) {
    for (unsigned i = 0; i < 3; ++i) {
        plane(base + 4*i);
        plane(base + 4*i + 1);
    }
}
static void tick(void) {
    assert(timer.due > now);
    now = timer.due;
    timer.due = 0;
    z50_h264_sync_tick(&s);
}
int main(void) {
    z50_h264_init(&s);
    Z50H264State *h = s.h264;
    assert(h && h->flow_control);
    wr(0xe00, 0x8010); wr(0xe04, 16);
    wr(0x470, 0x81000000); wr(0x494, 1<<20);
    wr(0x4b0, 0x82000000); wr(0x4c4, 4096);
    wr(0x440, 0x02003003);
    bank(0); bank(32); wr(0xc00, 0x8000);
    tick(); assert(h->frames == 1 && irq_level);
    tick(); assert(h->waiting_input && !timer.due && h->frames == 1);
    wr(0xc30, 0x80); assert(!timer.due);
    wr(0xc30, 0x1000); assert(timer.due && !irq_level);
    for (unsigned i = 2; i <= 6; ++i) {
        tick(); assert(h->frames == i);
        wr(0xc30, h->status);
    }
    tick(); assert(h->frames == 6 && !irq_level && !timer.due);
    bank(32); plane(0); plane(1); plane(4); plane(5); plane(8);
    assert(!timer.due);
    plane(9); tick(); assert(h->frames == 7);
    wr(0xc00, 0x2000);
    for (unsigned i = 8; i <= 9; ++i) {
        wr(0xc30, h->status); tick(); assert(h->frames == i);
    }
    wr(0xc30, h->status); tick();
    assert(h->frames == 9 && (h->status & 0x8000) && !timer.due);
    wr(0xc30, h->status);
    wr(0x440, 0x02003003); wr(0xc00, 0x8000);
    tick(); assert(!h->frames && !timer.due);
    wr(0xc00, 0x2000); tick(); assert(h->status & 0x8000);
    g_free(h);
}
'''


class FlowTests(unittest.TestCase):
    def test_ack_refill_drain_and_restart(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            (root/'flow.c').write_text(HARNESS)
            env = dict(os.environ, Z50_H264_MODEL='1', Z50_H264_STREAM='1',
                       Z50_H264_FLOW='1', Z50_H264_ENCODE='1', Z50_H264_COMPACT='1')
            if os.name == 'nt':
                prefix = Path('C:/msys64/mingw64')
                env['PATH'] = str(prefix/'bin') + os.pathsep + env['PATH']
                flags = ['-I'+str(prefix/'include/glib-2.0'), '-I'+str(prefix/'lib/glib-2.0/include'),
                         '-L'+str(prefix/'lib'), '-lglib-2.0']
            else:
                flags = shlex.split(subprocess.check_output(
                    ['pkg-config', '--libs', '--cflags', 'glib-2.0'], text=True))
            exe = root/('flow.exe' if os.name == 'nt' else 'flow')
            subprocess.run([*gcc_command(), '-std=gnu11', '-I', str(HERE/'models'),
                            'flow.c', *flags, '-lm', '-o', exe.name], cwd=root,
                           env=env, check=True, timeout=60)
            subprocess.run([str(exe)], cwd=root, env=env, check=True, timeout=15)
