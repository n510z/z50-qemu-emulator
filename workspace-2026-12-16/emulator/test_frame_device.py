# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise generated QEMU handlers with memory, timer and interrupt spies.

These are device transport tests, distinct from boot/real firmware evidence.
"""
import os
from pathlib import Path
import re
import subprocess
from host_gcc import gcc_command
import tempfile
import unittest

from overlay_fixture import generate_overlay
from test_z50_c_models import QEMU_OSDEP_STUB

SPY = r'''
static uint8_t test_ram[0x40000];
static unsigned test_writes, test_irqs[128];
static inline void *qdev_get_gpio_in(DeviceState *d, int n) { return &test_irqs[n]; }
static inline void qemu_set_irq(void *irq, int level) { *(unsigned *)irq = level; }
static inline void cpu_physical_memory_read(hwaddr a, void *p, size_t n) {
    /* No configured movie ISP row in the isolated frame device. */
    if (a == 0xc18fa850 && n == 32) { memset(p, 0, n); return; }
    assert(a >= 0x82800000 && a+n <= 0x82840000);
    memcpy(p, test_ram+a-0x82800000, n);
}
static inline void cpu_physical_memory_write(hwaddr a, const void *p, size_t n) {
    assert(a >= 0x82800000 && a+n <= 0x82840000);
    memcpy(test_ram+a-0x82800000, p, n); test_writes++;
}
'''

HARNESS = r'''
#include "nikon-z50-display.c"
static void reg(Z50LabState *s, uint32_t a, uint32_t v) {
    uint64_t value = v;
    assert(z50_capture_processing_access(s, a, 4, true, &value));
    z50_v6_raw_reg_write(&s->v6, a, v);
}
int main(void) {
    Z50LabState *s = calloc(1,sizeof(*s)); assert(s);
    s->graphics_profile = s->recovery_profile = true;
    assert(!z50_frame_running(s));
    z50_frame_tick(s); assert(!test_writes);
    s->v6.frame_model = s->v6.sensor_model = s->v6.resizer_model = true;
    s->capture_control[2] = 1;
    reg(s, 0x20068008, 0x600); reg(s, 0x20068010, 0x600);
    assert(z50_frame_running(s));
    assert(!z50_frame_period(s));
    z50_frame_tick(s); assert(s->frame_problem == 5 && !test_writes);
    uint8_t pkt[24] = {0x81,0,0}; pkt[15] = 5;
    z50_v6_sensor_commit_packet(&s->v6, pkt, sizeof(pkt));
    z50_v6_tg_write(&s->v6, 0x2006123c, 5);
    z50_v6_raw_reg_write(&s->v6, 0x2006850c, (5<<16)|1866);
    reg(s, 0x20069808, 2799); /* packed RAW12 */
    reg(s, 0x20069a08, 2799);
    for (unsigned i=0;i<8;i++) {
        reg(s,0x20069850+4*i,0x82800000+0x4000*i);
        reg(s,0x20069a50+4*i,0x82820000+0x4000*i);
    }
    uint64_t v = 0;
    assert(!z50_v6_isp_resizer_access(&s->v6,0x20069a00,4,true,&v));
    assert(s->v6.isp_out_slots[0] == 0x82820000);
    reg(s,0x20069d00,5<<16); reg(s,0x20069e78,5<<16);
    reg(s,0x20069e70,(1866<<16)|1866); reg(s,0x20069ed4,5);
    reg(s,0x20069ee8,1); reg(s,0x20069eec,(333<<16)|2);
    reg(s,0x20069e84,1); reg(s,0x20069eac,1);
    reg(s,0x20069e94,128); reg(s,0x20069ebc,128);
    reg(s,0x20068260,0x80000000); /* IRQ96 raw completion */
    reg(s,0x20068280,0x100);      /* IRQ96 resizer completion */
    memset(test_ram,0xa5,sizeof(test_ram));
    for (unsigned i=0;i<4;i++) {
        assert(z50_frame_transfer(s));
        assert(memcmp(test_ram+0x4000*i,test_ram+0x20000+0x4000*i,13995)==0);
        assert(test_ram[0x4000*i+13995] == 0xa5);
        assert(test_ram[0x20000+0x4000*i+13995] == 0xa5);
    }
    assert(s->v6.raw_frames_generated == 4 && s->v6.isp_frames_processed == 4);
    assert(test_irqs[96-32]);
    reg(s,0x20068270,0x80000000); reg(s,0x20068290,0x100);
    assert(!test_irqs[96-32]);
    assert(memcmp(test_ram,test_ram+0x4000,13995)!=0); /* frames advance */
    /* S163: a stride wider than the 2799-byte footprint keeps the row tail. */
    reg(s,0x20069a08,2816);
    memset(test_ram,0xa5,sizeof(test_ram));
    s->frame_scene = calloc(5600u*3728u, 2);
    assert(s->frame_scene);
    unsigned left = ((5600u-1866)/2) & ~1u, top = ((3728u-5)/2) & ~1u;
    uint8_t *scene = (uint8_t *)s->frame_scene + 2*(5600*top+left);
    scene[0]=0xbc; scene[1]=0x0a; scene[2]=0x23; scene[3]=0x01;
    assert(z50_frame_transfer(s));
    assert(!memcmp(test_ram, "\xbc\x3a\x12", 3));
    assert(!memcmp(test_ram+0x20000, test_ram, 3));
    free(s->frame_scene); s->frame_scene=NULL;
    {
        unsigned written = 0, tail_changed = 0;
        for (unsigned k=0;k<8;k++) for (unsigned row=0;row<5;row++) {
            uint8_t *line = test_ram+0x20000+0x4000*k+2816*row;
            for (unsigned b=0;b<2799;b++) written += line[b] != 0xa5;
            for (unsigned b=2799;b<2816;b++) tail_changed += line[b] != 0xa5;
        }
        assert(written && !tail_changed);
    }
    reg(s,0x20069a08,2799);
    unsigned writes = test_writes;
    reg(s,0x20069a54,0x10020000); /* fifth transfer advanced to slot 1 */
    assert(!z50_frame_transfer(s)); assert(test_writes == writes);
    reg(s,0x20069a54,0x82824000);
    reg(s,0x20069e94,127); /* invalid filter -> no output/IRQ */
    assert(!z50_frame_transfer(s));
    assert(s->v6.isp_failure==3 && s->v6.isp_frames_processed==5);
    assert(s->capture_isp_irq_status[0] & 0x100);
    reg(s,0x20068014,0x600);
    assert(!z50_frame_running(s));
    free(s); return 0;
}
'''


class FrameDeviceTests(unittest.TestCase):
    def test_bounded_dma_ring_interrupts_and_failures(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            overlay = generate_overlay(root)
            start = QEMU_OSDEP_STUB.index('static inline void *qdev_get_gpio_in')
            end = QEMU_OSDEP_STUB.index('static inline uint16_t lduw_le_p', start)
            stub = QEMU_OSDEP_STUB[:start] + SPY + QEMU_OSDEP_STUB[end:]
            headers = set()
            for source in overlay.glob('*'):
                if source.suffix in ('.c', '.h'):
                    headers.update(re.findall(r'^#include "([^"]+)"', source.read_text(), re.M))
            for header in headers:
                if (overlay/header).exists():
                    continue
                target = root/header
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(stub if header == 'qemu/osdep.h' else '/* API stub */\n')
            source = root/'frame.c'
            source.write_text(HARNESS)
            exe = root/('frame.exe' if os.name == 'nt' else 'frame')
            cmd = [*gcc_command(), '-O1', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
                   '-Wno-unused-function', '-Wno-missing-field-initializers',
                   '-DZ50_NO_BUS_WAIT',
                   '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
                   '-I'+str(root), '-I'+str(overlay), str(source), '-o', str(exe), '-lm']
            built = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(ran.returncode, 0, ran.stderr)
