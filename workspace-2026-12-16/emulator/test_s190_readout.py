# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the pure ch8/T2/ISP readout mapping, without QEMU or a camera."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command

HERE = Path(__file__).resolve().parent
CAMERA = (HERE.parents[1] / 'mv10/apps/live/reports' /
          '20261120-044334-c2b-2688-2640-3840x2560-s26-p660.json')

HARNESS = r'''
#include <stdio.h>
#include <assert.h>
#include "nikon-z50-readout.h"

int main(void)
{
    unsigned top = 9999, rows = 8888;
    assert(!z50_readout_span(32, 3728, NULL, &rows));
    assert(!z50_readout_crop(26, 3780, 7, 5, 8, 2640, &top, &top));
    /* DSC_0307: both units hold origin 10/14 despite ISP offY=4. */
    uint32_t cfg[] = {4000,2688,6,4,3976,2652,3976,2652};
    uint32_t a[260] = {[0x48/4]=0xfa00a80, [0x400/4]=0xe0a60, [0x40c/4]=0xf8c000a};
    uint32_t b[260] = {[0x48/4]=0xfa00a80, [0x400/4]=0xe0a60, [0x40c/4]=0xf8c000a};
    unsigned px, py;
    assert(z50_imp_movie_origin(a,b,cfg,&px,&py) && px==12 && py==16);
    assert(z50_readout_window(26,3780,7,5,py/2,2652,2,&top,&rows));
    assert(top==16 && rows==3713);
    assert(z50_readout_window(26,3780,7,5,2,2656,2,&top,&rows));
    assert(top==0 && rows==3718);
    /* S198 theoretical 4/3 T2. IMP Y=2 is outside, Y=4 leaves both
     * sides of a centred 3712-row still inside the visible interval. */
    assert(!z50_readout_window(26,3780,4,3,2,2792,2,&top,&rows));
    assert(z50_readout_window(26,3780,4,3,3,2792,2,&top,&rows));
    assert(top==2 && rows==3723 && top+rows>=3720);
    assert(!z50_readout_window(26,3780,7,5,2,2656,0,&top,&rows));
    assert(!z50_readout_window(26,3780,7,5,1,2656,2,&top,&rows));
    assert(!z50_readout_window(26,3780,11,8,2,2656,2,&top,&rows));
    assert(!z50_readout_window(26,3780,7,5,py/2,2654,2,&top,&rows));
    b[0x400/4]=0xe0a54;
    assert(!z50_imp_movie_origin(a,b,cfg,&px,&py));
    a[0x400/4]=0xe0a54;
    assert(!z50_imp_movie_origin(a,b,cfg,&px,&py));
    cfg[3]=8; cfg[5]=cfg[7]=2640;
    assert(z50_imp_movie_origin(a,b,cfg,&px,&py) && px==12 && py==16);
    a[0x40c/4]=b[0x40c/4]=0xf8c0020;
    assert(!z50_imp_movie_origin(a,b,cfg,&px,&py));
    unsigned crop, start, height, num, den, y, ch;
    while (scanf("%u %u %u %u %u %u %u", &crop, &start, &height, &num, &den, &y, &ch) == 7) {
        top = 9999;
        rows = 8888;
        bool ok = crop ? z50_readout_crop(start, height, num, den, y, ch, &top, &rows)
                       : z50_readout_span(start, height, &top, &rows);
        if (!ok) {
            assert(top == 9999 && rows == 8888);
            puts("invalid");
        } else {
            assert(rows && top + rows <= Z50_SCENE_ROWS);
            printf("%u %u\n", top, rows);
        }
    }
    return 0;
}
'''


class MovieReadoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        work = Path(tmp.name)
        (work/'readout.c').write_text(HARNESS, encoding='ascii')
        cls.exe = work/'readout.exe'
        subprocess.run([*gcc_command(), '-std=c11', '-Wall', '-Werror', '-I', str(HERE/'models'),
                        'readout.c', '-o', cls.exe.name], check=True, cwd=work, timeout=60)

    def check_cases(self, cases):
        lines = []
        for args in cases:
            row = (1, *args) if len(args) == 6 else (0, *args, 0, 0, 0, 0)
            lines.append(' '.join(map(str, row)) + '\n')
        out = subprocess.check_output([str(self.exe)], input=''.join(lines), text=True, timeout=15)
        self.assertEqual(len(out.splitlines()), len(cases))
        for args, line in zip(cases, out.splitlines()):
            with self.subTest(args=args):
                result = None if line == 'invalid' else tuple(map(int, line.split()))
                self.assertEqual(result, cases[args])

    def test_transmitted_and_physical_rows(self):
        self.check_cases({(308, 1058): (276, 3174), (308, 3174): (276, 3174),
                          (32, 3728): (0, 3728), (106, 1132): None, (0, 1242): None,
                          (32, 1058): None, (308, 3728): None, (26, 3780): None,
                          (26, 2640): None, (0, 0): None})

    def test_stock_and_extended_isp(self):
        # Round the two edges separately, preserving the fractional origin.
        self.check_cases({(308, 3174, 7, 5, 8, 2236): (298, 3131),
                          (26, 3780, 7, 5, 8, 2640): (16, 3696),
                          (26, 3780, 7, 5, 4, 2652): (5, 3713),
                          (32, 3728, 1, 1, 0, 3728): (0, 3728)})

    def test_capture_c2_verified_tall(self):
        if not CAMERA.exists():
            self.skipTest('external Z50 USB capture not installed')
        take = json.loads(CAMERA.read_text(encoding='utf8'))
        self.assertEqual(take['profile'], 'c2b-2688-2640-3840x2560-s26-p660')
        for time in ('rec_0.5s', 'rec_1.5s'):
            capture = take['snaps'][time]
            def values(key):
                return [int(x, 16) for x in capture[key]]
            vertical = values('vertical')
            height = values('horizontal')[2] >> 16
            row = values('isp_row5')
            self.assertEqual(row, [4000, 2688, 6, 8, 3976, 2640, 3976, 2640])
            self.assertEqual(vertical[1], row[1])
            self.assertLessEqual(2*row[3]+row[5], row[1])
            self.check_cases({(26, height, vertical[6] & 65535, (vertical[7] >> 1) & 32767,
                               row[3], row[5]): (16, 3696)})

    def test_inconsistent_windows_never_publish_a_crop(self):
        # Reject missing, stale, out-of-bounds or malformed parameters.
        bad = [(26, 3780, 0, 5, 8, 2640), (26, 3780, 7, 0, 8, 2640),
               (26, 3780, 7, 5, 8, 0), (26, 3780, 7, 5, 8, 2652),
               (26, 3780, 7, 5, 0, 2640), (25, 3780, 7, 5, 8, 2640),
               (308, 3174, 7, 5, 8, 2640), (308, 1058, 7, 5, 8, 2640),
               (26, 2640, 7, 5, 8, 2640), (2, 3780, 5, 3, 8, 2236)]
        for i in range(6):
            args = [26, 3780, 7, 5, 8, 2640]
            args[i] = 0xffffffff
            bad.append(tuple(args))
        self.check_cases(dict.fromkeys(bad))
