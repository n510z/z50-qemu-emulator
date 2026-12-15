# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-only checks for the exact JDSDISP pixel and timer helpers used by QEMU."""
import os
from pathlib import Path
import shutil
import subprocess
from host_gcc import gcc_command
import tempfile
import unittest

HERE = Path(__file__).resolve().parent

HARNESS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define MIN(x,y) ((x)<(y) ? (x) : (y))
#define CLAMP(x,lo,hi) ((x) < (lo) ? (lo) : MIN(x,hi))
#include "nikon-z50-jdsdisp.h"

static uint32_t r[0x4000/4];

static void clock_test(void)
{
    int64_t now = 0;
    for (int i = 0; i < 600; ++i) {
        int64_t next = z50_jds_next_tick(now);
        assert(next-now == 16666666 || next-now == 16666667);
        now = next;
    }
    assert(now == 10000000000LL);
    assert(z50_jds_next_tick(999999999) == 1000000000);
    r[0x1214/4] = 4;
    assert(!z50_jds_vsync(r));
    r[0x1100/4] = 2;
    assert(!z50_jds_vsync(r));
    r[0x1210/4] = 0x10000;
    assert(z50_jds_vsync(r) && r[0x1214/4] == 0x10004);
    assert(!z50_jds_vsync(r));
    r[0x1214/4] &= ~0x10000u;
    assert(z50_jds_vsync(r));
}

static void layout_test(void)
{
    Z50JdsLive v;
    r[0x110/4] = 1;
    r[0x200/4] = 0x300104;
    r[0x204/4] = (720u<<16) | 1280;
    r[0x240/4] = r[0x250/4] = 1280;
    r[0x404/4] = r[0x408/4] = 0x1009; /* 720p scaled 9/16 */
    r[0x600/4] = 37u<<16;
    r[0x260/4] = 2u<<8;
    r[0x218/4] = 0xdf000000;
    r[0x228/4] = 0xdf100000;
    assert(z50_jds_live(&v,r));
    assert(v.x.span == 720 && v.y.span == 405 && v.rows == 360 && v.top == 37);
    assert(v.luma == 0xdf000000 && v.chroma == 0xdf100000);
    r[0x408/4] = 0x1007;
    assert(!z50_jds_live(&v,r)); /* scale below 1/2 */
    r[0x408/4] = 0x0001;
    assert(!z50_jds_live(&v,r)); /* invalid denominator */
    r[0x408/4] = 0x1009;
    r[0x204/4] -= 1;
    assert(!z50_jds_live(&v,r)); /* unpaired chroma */
    r[0x204/4] += 1;
    r[0x250/4] = 1279;
    assert(!z50_jds_live(&v,r)); /* too short */
}

static void interpolation_test(void)
{
    uint8_t y[] = {10,30,0xee,0xee,50,70,0xee,0xee};
    uint8_t uv[] = {20,100,0xee,0xee,60,140,0xee,0xee};
    uint8_t p[3];
    Z50JdsLive v;
    r[0x110/4] = 1;
    r[0x200/4] = 0x300000;
    r[0x204/4] = (2u<<16) | 2;
    r[0x240/4] = r[0x250/4] = 4;
    r[0x400/4] = 1;
    r[0x404/4] = r[0x408/4] = 0x0102;
    assert(z50_jds_live(&v,r));
    z50_jds_fetch(&v,y,uv,1,1,p);
    assert(p[0] == 40 && p[1] == 40 && p[2] == 120);
    z50_jds_fetch(&v,y,uv,3,3,p);
    assert(p[0] == 70 && p[1] == 60 && p[2] == 140);
    r[0x200/4] = 0x300004;
    r[0x404/4] = r[0x408/4] = 0;
    assert(z50_jds_live(&v,r));
    z50_jds_fetch(&v,y,uv,1,1,p);
    assert(p[0] == 70 && p[1] == 20 && p[2] == 100);
}

static void composite_test(void)
{
    uint32_t *g = r+0x3000/4;
    g[0x110/4] = 1;
    g[0x200/4] = 0x30006;
    g[0x204/4] = (480u<<16) | 720;
    g[0x500/4] = 1440;
    g[0x540/4] = 720;
    assert(z50_jds_overlay(g));
    g[0x580/4] = 1;
    assert(!z50_jds_overlay(g));
    uint8_t p[3] = {100,128,128};
    const uint8_t yyuv[] = {180,240,80,40};
    z50_jds_blend(p,yyuv,0,255,0);
    assert(p[0] == 100 && p[1] == 128 && p[2] == 128);
    z50_jds_blend(p,yyuv,0,128,255);
    assert(p[0] == 140 && p[1] == 104 && p[2] == 84);
    z50_jds_blend(p,yyuv,1,255,255);
    assert(p[0] == 240 && p[1] == 80 && p[2] == 40);
    const uint32_t red[] = {0x3000,0,0,0,0,0};
    z50_jds_csc(red,p);
    assert(p[0] == 180 && p[1] == 0 && p[2] == 0);
    const uint32_t stock[] = {0x4000,0x5a00,0xea004000,0xd200,0x71004000,0};
    p[0]=100; p[1]=192; p[2]=64;
    z50_jds_csc(stock,p);
    assert(p[0] == 10 && p[1] == 124 && p[2] == 213);
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    if (!strcmp(argv[1],"clock")) clock_test();
    else if (!strcmp(argv[1],"layout")) layout_test();
    else if (!strcmp(argv[1],"interpolation")) interpolation_test();
    else if (!strcmp(argv[1],"composite")) composite_test();
    else return 3;
    return 0;
}
"""


class JdsDisplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory(prefix='z50-jds-')
        cls.addClassCleanup(work.cleanup)
        root = Path(work.name)
        (root / 'check.c').write_text(HARNESS, encoding='ascii')
        shutil.copyfile(HERE / 'models/nikon-z50-jdsdisp.h', root / 'nikon-z50-jdsdisp.h')
        cls.exe = root / ('check.exe' if os.name == 'nt' else 'check')
        subprocess.run([*gcc_command(), '-std=c11', '-O2', '-Wall', '-Werror', 'check.c', '-o', cls.exe.name],
                       cwd=root, check=True, timeout=90)

    def case(self, name):
        subprocess.run([str(self.exe), name], cwd=self.exe.parent, check=True, timeout=10)

    def test_vsync(self):
        self.case('clock')

    def test_lrsz_bank_geometry(self):
        self.case('layout')

    def test_nv12_nv16_edges(self):
        self.case('interpolation')

    def test_overlay_alpha_q14(self):
        self.case('composite')


if __name__ == '__main__':
    unittest.main()

