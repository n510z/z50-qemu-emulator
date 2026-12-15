# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify the bounded S175 diagnostic replay, independently of QEMU."""
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / 'mv10/evidence/camera/toneprobe/stdW1.json'

HARNESS = r'''
#include <assert.h>
#include "nikon-z50-isp-stats.h"

int main(void)
{
    Z50IspStats s = {0};
    uint64_t v = 0xfeedface;
    assert(!z50_isp_stats_access(&s, 0x20068140, 4, false, &v));
    assert(!z50_isp_stats_access(&s, 0x2006a100, 4, false, &v));
    assert(!z50_isp_stats_access(&s, 0x2006a3dc, 4, false, &v));
    assert(!z50_isp_stats_access(&s, 0x2006a3f0, 4, false, &v));
    assert(!z50_isp_stats_access(&s, 0x2006bf30, 4, false, &v));
    assert(!z50_isp_stats_access(&s, 0x2006bf01, 4, false, &v));
    assert(!z50_isp_stats_access(&s, 0x2006bf00, 2, false, &v));
    assert(!z50_isp_stats_access(&s, 0x2006b400, 4, false, &v));
    assert(v == 0xfeedface);
    s.pc = 0x11e15690;
    assert(!z50_isp_stats_access(&s, 0x20068140, 4, true, &v));
    assert(z50_isp_stats_access(&s, 0x20068140, 4, false, &v));
    printf("%x\n", (unsigned)v);
    Z50IspStats block = {.pc=0x11e1567c};
    assert(z50_isp_stats_access(&block, 0x20068140, 4, false, &v) && v == 0x1bb);
    block.pc = 0x11e1567a;
    assert(!z50_isp_stats_access(&block, 0x20068140, 4, false, &v));
    s.pc = 0x10116552;
    v = 1;
    assert(!z50_isp_stats_access(&s, 0x2006b400, 4, true, &v));
    s.filter_mode = 1;
    v = 2;
    assert(!z50_isp_stats_access(&s, 0x2006b400, 4, true, &v));
    v = 1;
    assert(z50_isp_stats_access(&s, 0x2006b400, 4, true, &v));
    assert(s.requests == 1 && v == 1);
    for (unsigned i = 0; i < 16; ++i) {
        unsigned a = i < 12 ? 0x2006bf00 + 4*i : 0x2006a3e0 + 4*(i-12);
        assert(!z50_isp_stats_access(&s, a, 4, true, &v));
        assert(z50_isp_stats_access(&s, a, 4, false, &v));
        printf("%x\n", (unsigned)v);
    }
    assert(s.journal_reads == 1 && s.bank_reads == 12 && s.result_reads == 4);
    return 0;
}
'''


class StatsReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix='z50-stats-') as work:
            root = Path(work)
            shutil.copyfile(HERE/'models/nikon-z50-isp-stats.h', root/'nikon-z50-isp-stats.h')
            (root/'check.c').write_text(HARNESS, encoding='ascii')
            exe = root/'check.exe'
            subprocess.run([*gcc_command(), '-std=c11', '-Wall', '-Wextra', '-Werror',
                            'check.c', '-o', exe.name], cwd=root, check=True, timeout=90)
            result = subprocess.run([str(exe)], cwd=root, check=True, timeout=15,
                                    capture_output=True, text=True)
        cls.words = [int(word, 16) for word in result.stdout.splitlines()]
        cls.log = result.stderr.splitlines()

    def test_replay_disclosed_and_restricted(self):
        self.assertEqual(len(self.words), 17)
        self.assertEqual(self.words[0], 0x1bb)
        # 17 samples, a second journal access from the TCG block and one command.
        self.assertEqual(len(self.log), 19)
        self.assertEqual(sum('pc=11e1567c' in line for line in self.log), 1)
        self.assertEqual(sum('pc=11e15690' in line for line in self.log), 1)
        for line in self.log:
            self.assertIn('replay=stdW1 measured_this_frame=0 completed=0 hypothesis=1', line)

    @unittest.skipUnless(SOURCE.is_file(), 'optional sibling mv10 camera evidence is absent')
    def test_replay_matches_camera_words(self):
        capture = json.loads(SOURCE.read_text(encoding='utf-8'))
        self.assertFalse(capture['fake'])
        region = capture['regions']['isp']
        self.assertEqual(int(region['address'], 16), 0x20068000)
        raw = bytes.fromhex(region['hex'])
        offsets = [0x140, *range(0x3f00, 0x3f30, 4), *range(0x23e0, 0x23f0, 4)]
        self.assertEqual(self.words, [struct.unpack_from('<I', raw, i)[0] for i in offsets])


if __name__ == '__main__':
    unittest.main()
