# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the optional single outstanding bank notification with WI MMIO."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command
from test_s188_flow import HARNESS as FLOW_HARNESS, HERE

HARNESS = FLOW_HARNESS.split('int main(')[0] + r"""
static void begin(void) {
    wr(0x440, 0x02003003);
    bank(0); bank(32); wr(0xc00, 0x8000);
}
static void complete(unsigned picture) {
    Z50H264State *h = s.h264;
    tick();
    assert(h->frames == picture && irq_level && (h->status & 0x1000));
    unsigned released = picture % 3 ? 0 : picture % 6 ? 0x10000 : 0x20000;
    assert((h->status & 0x30000) == released);
}
static void ack(void) {
    wr(0xc30, s.h264->status);
    assert(!irq_level);
}
static void finish(unsigned count) {
    Z50H264State *h = s.h264;
    assert(h->ending && !h->continuous && !h->waiting_input);
    tick();
    assert(h->frames == count && (h->status & 0x8000) && !timer.due);
    ack();
}
int main(void) {
    z50_h264_init(&s);
    Z50H264State *h = s.h264;
    assert(h && h->serial_banks && h->flow_control);
    wr(0xe00, 0x8040); wr(0xe04, 64);
    wr(0x470, 0x81000000); wr(0x494, 1<<20);
    wr(0x4b0, 0x82000000); wr(0x4c4, 4096);
    begin();
    for (unsigned i=1; i<=5; ++i) { complete(i); ack(); }
    tick();
    assert(h->waiting_input && !timer.due && !irq_level && h->frames == 5);
    bank(32); plane(0); plane(1); plane(4); plane(5); plane(8);
    assert(!timer.due);
    plane(9);
    assert(timer.due && !h->waiting_input);
    for (unsigned i=6; i<=8; ++i) { complete(i); ack(); }
    tick();
    assert(h->waiting_input && !timer.due && h->frames == 8);
    /* STOP while blocked by missing bank 1 must finish the current bank. */
    wr(0xc00, 0x2000);
    assert(timer.due && !h->waiting_input);
    complete(9); ack(); finish(9);
    begin();
    for (unsigned i=1; i<=4; ++i) { complete(i); ack(); }
    complete(5);
    tick();
    assert(h->waiting_input && !timer.due && h->frames == 5);
    /* STOP bypasses a refill, never a pending picture acknowledgment. */
    wr(0xc00, 0x2000);
    assert(!timer.due && h->waiting_input);
    ack();
    complete(6); ack(); finish(6);
    begin();
    for (unsigned i=1; i<=3; ++i) { complete(i); ack(); }
    wr(0xc00, 0x2000); finish(3);
    g_free(h);
}
"""


class SerialBanksTests(unittest.TestCase):
    def test_third_picture_and_stop(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root/'banks.c').write_text(HARNESS)
            env = dict(os.environ, Z50_H264_MODEL='1', Z50_H264_STREAM='1',
                       Z50_H264_SERIAL_BANKS='1', Z50_H264_FLOW='0',
                       Z50_H264_ENCODE='1', Z50_H264_X264='0', Z50_H264_COMPACT='1')
            if os.name == 'nt':
                prefix = Path('C:/msys64/mingw64')
                env['PATH'] = str(prefix/'bin') + os.pathsep + env['PATH']
                flags = ['-I'+str(prefix/'include/glib-2.0'), '-I'+str(prefix/'lib/glib-2.0/include'),
                         '-L'+str(prefix/'lib'), '-lglib-2.0']
            else:
                flags = shlex.split(subprocess.check_output(
                    ['pkg-config', '--libs', '--cflags', 'glib-2.0'], text=True))
            exe = root/('banks.exe' if os.name == 'nt' else 'banks')
            subprocess.run([*gcc_command(), '-std=gnu11', '-I', str(HERE/'models'),
                            'banks.c', *flags, '-lm', '-o', exe.name], cwd=root,
                           env=env, check=True, timeout=60)
            subprocess.run([str(exe)], cwd=root, env=env, check=True, timeout=15)
