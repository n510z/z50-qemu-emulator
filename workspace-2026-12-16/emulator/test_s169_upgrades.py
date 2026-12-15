# SPDX-License-Identifier: GPL-2.0-or-later
"""Verification suite for S169 emulator upgrades:
  1. EXPEED 6 H.264 protocol fidelity in nikon-z50-h264.h:
     - 0x454=1/2 sync_only IRQ bit 7 without resetting frame counter or ring
     - 0xC00=0x8000 per-frame encode with 0x10000/0x20000 bank-free release on frame 3+
     - 0xC00=0x2000 immediately followed by 0x454=2 (0x104d6108 -> 0x104d6142) still fires
       0x8080 STOP and publishes 0x04ac (bank_off) and 0x04a4 (bank_b flag)
     - 3248x2160 (Open Gate S144 3:2) bitstream passes ffprobe -v error with exact geometry
  2. Opt-in Z50_COPY_FILL_MODEL and opaque-OSD live-bridge guard in prepare_z50.py
  3. Build manifest integrity (source_matches_build_manifest & binary_matches_build_manifest)
  4. Session/CLI opt-in defaults (copy_fill_model defaults to False for stock parity)
"""
import inspect
import json
import os
import shutil
import subprocess
from host_gcc import gcc_command
import tempfile
import unittest
from pathlib import Path

import run_evidence
import session_z50

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / 'emulator/models'


S169_H264_HARNESS = r'''
#include <assert.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <glib.h>

typedef uint64_t hwaddr;
typedef void QEMUTimer;
typedef void DeviceState;
#define QEMU_CLOCK_VIRTUAL 0
#define DEVICE(x) (x)
#ifndef MIN
#define MIN(a,b) ((a)<(b)?(a):(b))
#endif
#ifndef CLAMP
#define CLAMP(x,lo,hi) ((x)<(lo)?(lo):((x)>(hi)?(hi):(x)))
#endif

static inline void stl_le_p(void *p, uint32_t v) { memcpy(p, &v, 4); }
static inline uint16_t lduw_le_p(const void *p) { uint16_t v; memcpy(&v, p, 2); return v; }

static uint8_t guest_ram[32 * 1024 * 1024];
#define RAM_BASE 0x80000000u

static bool z50_copy_ram_range(uint32_t addr, uint64_t len) {
    return addr >= RAM_BASE && (uint64_t)(addr - RAM_BASE) + len <= sizeof(guest_ram);
}
static void cpu_physical_memory_read(hwaddr addr, void *buf, size_t len) {
    assert(z50_copy_ram_range((uint32_t)addr, len));
    memcpy(buf, guest_ram + (addr - RAM_BASE), len);
}
static void cpu_physical_memory_write(hwaddr addr, const void *buf, size_t len) {
    assert(z50_copy_ram_range((uint32_t)addr, len));
    memcpy(guest_ram + (addr - RAM_BASE), buf, len);
}

static int last_irq_num = -1, last_irq_level = -1;
static void *qdev_get_gpio_in(void *dev, int n) { (void)dev; return (void *)(intptr_t)(n + 1); }
static void qemu_set_irq(void *irq, int level) {
    last_irq_num = (int)(intptr_t)irq - 1 + 32;
    last_irq_level = level;
}

typedef void (*QEMUTimerCB)(void *);
static QEMUTimerCB saved_cb;
static void *saved_opaque;
static QEMUTimer *timer_new_ns(int clock, QEMUTimerCB cb, void *opaque) {
    (void)clock; saved_cb = cb; saved_opaque = opaque; return (QEMUTimer *)1;
}
static int64_t qemu_clock_get_ns(int clock) { (void)clock; return 1000000000LL; }
static int64_t deadline;
static void timer_mod(QEMUTimer *t, int64_t expire) { (void)t; deadline = expire; }
static void timer_del(QEMUTimer *t) { (void)t; deadline = 0; }

typedef struct { int dummy; } Z50V6Models;
static void z50_v6_finish_start(Z50V6Models *m) { (void)m; }
static const char *z50_v6_finish_state_name(const Z50V6Models *m) { (void)m; return "recording"; }

struct Z50H264State;
typedef struct Z50LabState {
    void *priv;
    Z50V6Models v6;
    struct Z50H264State *h264;
} Z50LabState;

#include "nikon-z50-h264.h"

static void reg_w(Z50LabState *s, uint32_t off, uint32_t val) {
    uint64_t v = val;
    assert(z50_h264_mmio_access(s, Z50_H264_BASE + off, 4, true, &v));
}
static uint32_t reg_r(Z50LabState *s, uint32_t off) {
    uint64_t v = 0;
    assert(z50_h264_mmio_access(s, Z50_H264_BASE + off, 4, false, &v));
    return (uint32_t)v;
}

int main(int argc, char **argv) {
    assert(argc == 2);
    putenv("Z50_H264_MODEL=1");
    memset(guest_ram, 0, sizeof(guest_ram));
    Z50LabState s = { .priv = (void *)1 };
    z50_h264_init(&s);
    assert(s.h264 && s.h264->enabled);

    /* Open Gate S144 3248x2160 (203x135 MBs) */
    uint32_t w = 3248, h = 2160;
    uint32_t y_addr = RAM_BASE, uv_addr = RAM_BASE + 0x00800000u;
    uint32_t b0 = RAM_BASE + 0x01000000u, b0_sz = 0x00c00000u;
    uint32_t b1 = RAM_BASE + 0x01c00000u, b1_sz = 0x00300000u;
    uint32_t r0 = RAM_BASE + 0x01f00000u, r0_sz = 0x00010000u;
    memset(guest_ram + (y_addr - RAM_BASE), 0xb0, (size_t)w * h);
    memset(guest_ram + (uv_addr - RAM_BASE), 0x80, (size_t)w * (h / 2));

    reg_w(&s, 0x0c24, 0x001ffeb0u);
    reg_w(&s, 0x0e00, 0x8000u | w);
    reg_w(&s, 0x0e04, h);
    reg_w(&s, 0x0e10, 15);
    reg_w(&s, 0x0490, b0);
    reg_w(&s, 0x0494, b0_sz);
    reg_w(&s, 0x0498, b1);
    reg_w(&s, 0x049c, b1_sz);
    reg_w(&s, 0x04b0, r0);
    reg_w(&s, 0x04c4, r0_sz);
    reg_w(&s, 0x0438, 0); reg_w(&s, 0x043c, y_addr);
    reg_w(&s, 0x0438, 1); reg_w(&s, 0x043c, uv_addr);
    reg_w(&s, 0x0440, 1);

    /* Encode 4 frames, interleaving 0x454=2 sync_only after every frame */
    FILE *fp = fopen(argv[1], "wb");
    assert(fp);
    uint32_t ring_cur = 0;
    bool saw_bank_free = false;
    for (int f = 0; f < 4; f++) {
        reg_w(&s, 0x0c00, 0x8000u);
        saved_cb(saved_opaque);
        uint32_t st = reg_r(&s, 0x0c28);
        assert((st & 0x1080u) == 0x1080u);
        if (f >= 2 && (st & 0x30000u)) saw_bank_free = true;
        uint32_t nals = reg_r(&s, 0x0ea4);
        assert(nals == (f == 0 ? 4u : 2u));
        for (uint32_t i = 0; i < nals; i++) {
            uint8_t *rec = guest_ram + (r0 - RAM_BASE) + ring_cur;
            uint32_t addr = (uint32_t)rec[0] | ((uint32_t)rec[1] << 8) |
                            ((uint32_t)rec[2] << 16) | ((uint32_t)rec[3] << 24);
            uint32_t len = (uint32_t)rec[4] | ((uint32_t)rec[5] << 8) |
                           ((uint32_t)rec[6] << 16) | (((uint32_t)rec[7] & 7u) << 24);
            assert(len > 0);
            fwrite(guest_ram + (addr - RAM_BASE), 1, len, fp);
            ring_cur += 8;
        }
        reg_w(&s, 0x0c30, st);
        /* Firmware calls 0x454=2 after every frame; must NOT clear frames or ring_off */
        reg_w(&s, 0x0454, 2);
        saved_cb(saved_opaque);
        assert(s.h264->frames == (uint32_t)(f + 1));
        uint32_t sync_st = reg_r(&s, 0x0c28);
        assert((sync_st & 0x0080u) == 0x0080u && (sync_st & 0x1000u) == 0);
        reg_w(&s, 0x0c30, sync_st);
    }
    assert(saw_bank_free);
    uint32_t expected_bank_off = s.h264->bank_off;
    /* Stop command 0x2000 followed by 0x454=2 must preserve ending and publish 0x04ac/0x04a4 */
    reg_w(&s, 0x0c00, 0x2000u);
    reg_w(&s, 0x0454, 2);
    saved_cb(saved_opaque);
    uint32_t stop_st = reg_r(&s, 0x0c28);
    assert((stop_st & 0x8080u) == 0x8080u);
    assert(reg_r(&s, 0x04ac) == expected_bank_off);
    assert(reg_r(&s, 0x04a4) == (s.h264->bank_b ? 0x20u : 0u));
    fclose(fp);
    /* S185: WI 104d61b5 writes 440 before the bitstream ring, then 104d61cb
     * writes C00 once for the entire run. No 454 between frames. */
    reg_w(&s, 0x0c30, stop_st);
    s.h264->stream_model = true;
    reg_w(&s, 0x0440, 0x02003003);
    assert(s.h264->continuous && !deadline);
    reg_w(&s, 0x04b0, r0);
    reg_w(&s, 0x0c00, 0x8000);
    for (unsigned i = 1; i <= 6; ++i) {
        assert(deadline == 1000000000LL + s.h264->frame_ns);
        deadline = 0;
        saved_cb(saved_opaque);
        uint32_t status = reg_r(&s, 0x0c28);
        assert((status & 0x1080) == 0x1080 && s.h264->frames == i);
        if (i == 3) { assert(status & 0x10000); }
        if (i == 6) { assert(status & 0x20000); }
        reg_w(&s, 0x0c30, status);
    }
    reg_w(&s, 0x0c00, 0x2000);
    deadline = 0;
    saved_cb(saved_opaque);
    assert(!deadline && !s.h264->continuous && s.h264->frames == 6);
    assert(reg_r(&s, 0x04ac) == s.h264->bank_off);
    for (unsigned partial = 1; partial <= 2; ++partial) {
        reg_w(&s, 0x0c30, reg_r(&s, 0x0c28));
        reg_w(&s, 0x0440, 0x02003003);
        reg_w(&s, 0x0c00, 0x8000);
        for (unsigned i = 0; i < partial; i++) {
            saved_cb(saved_opaque);
            reg_w(&s, 0x0c30, reg_r(&s, 0x0c28));
        }
        if (partial == 1) {
            uint8_t src[16] = {0}, y[4] = {0}, uv[2] = {0};
            src[8] = 255;
            src[9] = 15;
            z50_h264_bind_preview(s.h264, src, 2, 2, 4, 2, false);
            assert(z50_h264_preview_plane(s.h264, y, uv, 2, 2, 2));
            assert(y[0] == 63 && uv[1] == 240);
            assert(!z50_h264_preview_plane(s.h264, y, uv, 2, 2, 2));
            s.h264->preview = NULL;
        }
        reg_w(&s, 0x0c00, 0x2000);
        assert(s.h264->drain_group);
        for (unsigned i = partial; i < 3; i++) {
            saved_cb(saved_opaque);
        }
        assert(s.h264->frames == 3 && s.h264->ending);
        assert(reg_r(&s, 0x0c28) & 0x10000);
        reg_w(&s, 0x0c30, reg_r(&s, 0x0c28));
        deadline = 0;
        saved_cb(saved_opaque);
        assert(!deadline && (reg_r(&s, 0x0c28) & 0x8000));
    }
    reg_w(&s, 0x0440, 1);
    reg_w(&s, 0x0c00, 0x8000);
    deadline = 0;
    saved_cb(saved_opaque);
    assert(!deadline && s.h264->frames == 1);
    free(s.h264);
    printf("S169_H264_OK\n");
    return 0;
}
'''


class S169UpgradesTests(unittest.TestCase):
    def test_h264_expeed6_protocol_and_s144_3248x2160_ffprobe(self):
        env = os.environ.copy()
        env['PATH'] = r'C:\msys64\mingw64\bin;' + env.get('PATH', '')
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / 's169_h264.c'
            exe = td / 's169_h264.exe'
            h264_out = td / 'opengate_3248x2160.h264'
            src.write_text(S169_H264_HARNESS, encoding='utf-8')
            subprocess.run([
                *gcc_command(), '-O2', '-Wall', '-I', str(MODELS),
                '-IC:/msys64/mingw64/include/glib-2.0',
                '-IC:/msys64/mingw64/lib/glib-2.0/include',
                str(src), '-o', str(exe),
                '-LC:/msys64/mingw64/lib', '-lglib-2.0',
            ], check=True, env=env)
            out = subprocess.check_output([str(exe), str(h264_out)], text=True, env=env)
            self.assertIn('S169_H264_OK', out)
            ffprobe = shutil.which('ffprobe')
            if ffprobe:
                res = subprocess.run([
                    ffprobe, '-v', 'error', '-select_streams', 'v:0',
                    '-show_entries', 'stream=codec_name,width,height',
                    '-of', 'json', str(h264_out),
                ], text=True, capture_output=True, check=True)
                self.assertEqual(res.stderr.strip(), '')
                st = json.loads(res.stdout)['streams'][0]
                self.assertEqual(st['codec_name'], 'h264')
                self.assertEqual((st['width'], st['height']), (3248, 2160))

    def test_prepare_z50_has_optin_copy_fill_and_opaque_osd_guard(self):
        src = (ROOT / 'emulator/prepare_z50.py').read_text(encoding='utf-8')
        self.assertIn('Z50_COPY_FILL_MODEL', src)
        self.assertIn('s->copy_fill_model', src)
        self.assertIn('if (samples && opaque * 10 > samples * 6)', src)

    def test_session_copy_fill_model_defaults_false_for_stock_parity(self):
        sig = inspect.signature(session_z50.Session.__init__)
        self.assertIn('copy_fill_model', sig.parameters)
        self.assertIs(sig.parameters['copy_fill_model'].default, False)

    def test_build_manifest_source_and_binary_match(self):
        fw = ROOT / 'firmware/extracted/z50-eg-stock.bin'
        qemu = run_evidence.qemu_binary()
        info = run_evidence.identity(fw, qemu)
        self.assertTrue(info['source_matches_build_manifest'], info)
        self.assertTrue(info['binary_matches_build_manifest'], info)


if __name__ == '__main__':
    unittest.main(verbosity=2)
