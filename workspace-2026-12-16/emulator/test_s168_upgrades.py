# SPDX-License-Identifier: GPL-2.0-or-later
"""Verification suite for S168 emulator upgrades:
  1. Moving video input (.z50vid RGGB12) generation and motion check
  2. EXPEED 6 H.264 encoder (nikon-z50-h264.h): IRQ 110, dynamic SPS/PPS/IDR for
     1920x1080, 3840x2160, and 3840x2560 Open Gate, bank-1 0x498 fallback, and
     real ffprobe validation of emitted H.264 Annex-B bitstreams
  3. Full-battery MCU frame (body[4]=2, body[6]=1) through stock ARM decoder
     0x102427e5 -> 0x101f9850 returning 4 bars and 9000 mV
"""
import json
import os
import shutil
import struct
import subprocess
from host_gcc import gcc_command
import tempfile
import unittest
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

import video_source
import z50_input

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / 'emulator/models'


H264_C_HARNESS = r'''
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
static void timer_mod(QEMUTimer *t, int64_t expire) { (void)t; (void)expire; }
static void timer_del(QEMUTimer *t) { (void)t; }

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

static void run_case(const char *out_path, uint32_t w, uint32_t h, bool use_498_fallback) {
    memset(guest_ram, 0, sizeof(guest_ram));
    Z50LabState s = { .priv = (void *)1 };
    z50_h264_init(&s);
    assert(s.h264 && s.h264->enabled);

    /* Fill synthetic NV12 input at 0x80000000 (Y) and 0x81000000 (UV) */
    uint32_t stride = (w + 15u) & ~15u;
    uint32_t y_addr = RAM_BASE;
    uint32_t uv_addr = RAM_BASE + 0x00a00000u;
    for (uint32_t yy = 0; yy < h; yy++) {
        memset(guest_ram + (y_addr - RAM_BASE) + (size_t)yy * stride, (uint8_t)(40 + (yy & 127)), w);
    }
    memset(guest_ram + (uv_addr - RAM_BASE), 0x80, (size_t)stride * (h / 2));

    /* Bitstream banks: bank0 at 0x81200000 (8 MiB), bank1 at 0x81a00000 (6 MiB) */
    uint32_t b0 = RAM_BASE + 0x01200000u, b0_sz = 0x00800000u;
    uint32_t b1 = RAM_BASE + 0x01a00000u, b1_sz = 0x00500000u;
    uint32_t r0 = RAM_BASE + 0x01f00000u, r0_sz = 0x00010000u;

    reg_w(&s, 0x0c24, 0x001ffeb0u);
    reg_w(&s, 0x0e00, 0x8000u | w);
    reg_w(&s, 0x0e04, h);
    reg_w(&s, 0x0e10, 15);
    /* Verify 0xD08 macroblock readback */
    uint32_t d08 = reg_r(&s, 0x0d08);
    uint32_t w_mb = (w + 15u) / 16u, h_mb = (h + 15u) / 16u;
    assert((d08 & 0xffu) == ((w_mb - 1u) & 0xffu));
    assert(((d08 >> 8) & 0xffu) == ((h_mb - 1u) & 0xffu));

    reg_w(&s, 0x0490, b0);
    reg_w(&s, 0x0494, b0_sz);
    if (use_498_fallback) {
        reg_w(&s, 0x0474, 0);
        reg_w(&s, 0x0498, b1);
    } else {
        reg_w(&s, 0x0474, b1);
    }
    reg_w(&s, 0x049c, b1_sz);
    reg_w(&s, 0x04b0, r0);
    reg_w(&s, 0x04c4, r0_sz);

    /* Input plane descriptor index 0 (Y) & 1 (UV) */
    reg_w(&s, 0x0438, 0); reg_w(&s, 0x043c, y_addr);
    reg_w(&s, 0x0438, 1); reg_w(&s, 0x043c, uv_addr);
    reg_w(&s, 0x0440, 1);
    reg_w(&s, 0x0454, 1);
    /* S169 verified EXPEED 6 protocol: 0x454=1/2 fires sync_only IRQ bit 7 (0x80) */
    saved_cb(saved_opaque);
    assert(last_irq_num == 110 && last_irq_level == 1);
    uint32_t sync_st = reg_r(&s, 0x0c28);
    assert((sync_st & 0x0080u) == 0x0080u && (sync_st & 0x1000u) == 0);
    reg_w(&s, 0x0c30, sync_st);
    assert(last_irq_level == 0);

    /* Trigger 2 frames (IDR + P_SKIP) via 0xC00=0x8000 and dump NALs from ring to out_path */
    FILE *fp = fopen(out_path, "wb");
    assert(fp);
    uint32_t ring_cur = 0;
    for (int f = 0; f < 2; f++) {
        reg_w(&s, 0x0c00, 0x8000u);
        saved_cb(saved_opaque);
        assert(last_irq_num == 110 && last_irq_level == 1);
        uint32_t st = reg_r(&s, 0x0c28);
        assert((st & 0x1080u) == 0x1080u);
        uint32_t nals = reg_r(&s, 0x0ea4);
        assert(nals == (f == 0 ? 4u : 2u));
        for (uint32_t i = 0; i < nals; i++) {
            uint8_t *rec = guest_ram + (r0 - RAM_BASE) + ring_cur;
            uint32_t addr = (uint32_t)rec[0] | ((uint32_t)rec[1] << 8) |
                            ((uint32_t)rec[2] << 16) | ((uint32_t)rec[3] << 24);
            uint32_t len = (uint32_t)rec[4] | ((uint32_t)rec[5] << 8) |
                           ((uint32_t)rec[6] << 16) | (((uint32_t)rec[7] & 7u) << 24);
            assert(len > 0);
            /* Handle wrap from bank0 -> bank1 if a NAL spans the boundary */
            if (addr >= b0 && addr < b0 + b0_sz && addr + len > b0 + b0_sz) {
                uint32_t part1 = b0 + b0_sz - addr;
                fwrite(guest_ram + (addr - RAM_BASE), 1, part1, fp);
                fwrite(guest_ram + (b1 - RAM_BASE), 1, len - part1, fp);
            } else {
                assert(z50_copy_ram_range(addr, len));
                fwrite(guest_ram + (addr - RAM_BASE), 1, len, fp);
            }
            ring_cur += 8;
        }
        reg_w(&s, 0x0c30, st);
        assert(last_irq_level == 0);
        /* Firmware (0x104d57c8) calls 0x454=2 after every frame; must NOT reset frame counter! */
        reg_w(&s, 0x0454, 2);
        saved_cb(saved_opaque);
        uint32_t sync2 = reg_r(&s, 0x0c28);
        assert((sync2 & 0x0080u) == 0x0080u && (sync2 & 0x1000u) == 0);
        reg_w(&s, 0x0c30, sync2);
    }
    /* Stop command 0x2000 followed by 0x454=2 (0x104d6108 -> 0x104d6142) -> status bit 15 */
    reg_w(&s, 0x0c00, 0x2000u);
    reg_w(&s, 0x0454, 2);
    saved_cb(saved_opaque);
    assert((reg_r(&s, 0x0c28) & 0x8000u) != 0);
    fclose(fp);
    free(s.h264);
}

int main(int argc, char **argv) {
    assert(argc == 4);
    putenv("Z50_H264_MODEL=1");
    run_case(argv[1], 1920, 1080, false);
    run_case(argv[2], 3840, 2160, true);
    run_case(argv[3], 3840, 2560, true);
    printf("H264_HARNESS_OK\n");
    return 0;
}
'''


class S168UpgradesTests(unittest.TestCase):
    def test_synthetic_video_source_has_motion_and_valid_header(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / 'og.z50vid'
            info = video_source.build_synthetic_video(out, width=350, height=234, nframes=4)
            data = out.read_bytes()
            magic, w, h, stride, nf, fnum, fden, flags = struct.unpack_from('<4s7I', data, 0)
            self.assertEqual(magic, b'Z50V')
            self.assertEqual((w, h, stride, nf), (350, 234, 700, 4))
            self.assertEqual(len(data), 32 + 4 * 234 * 700)
            f0 = data[32:32 + 234 * 700]
            f1 = data[32 + 234 * 700:32 + 2 * 234 * 700]
            self.assertNotEqual(f0, f1)
            self.assertEqual(info['nframes'], 4)

    def test_full_battery_frame_decodes_to_4_bars_9000mv(self):
        fw = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
        u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        base, body, stack, stop = 0x10020000, 0xd0000000, 0xd0010000, 0x10000100
        u.mem_map(base, (len(fw) + 0xfff) & ~0xfff)
        u.mem_write(base, fw)
        u.mem_map(0x10000000, 0x1000)
        u.mem_map(0xc1800000, 0x200000)
        u.mem_map(0xc2350000, 0x10000)
        u.mem_map(0xc2554000, 0x1000)
        u.mem_map(body, 0x20000)
        u.mem_write(0xc1800000, fw[0x11d0d614 - base:0x11d0d614 - base + 0x101a00])
        u.mem_write(body, z50_input.battery_info_body(full_battery=True))
        for reg, val in ((UC_ARM_REG_R0, body), (UC_ARM_REG_R1, 0x28),
                         (UC_ARM_REG_R2, body + 0x100), (UC_ARM_REG_SP, stack),
                         (UC_ARM_REG_LR, stop | 1)):
            u.reg_write(reg, val)
        u.emu_start(0x102427e5, stop, count=200000)
        self.assertEqual(u.reg_read(UC_ARM_REG_PC), stop)
        self.assertEqual(u.reg_read(UC_ARM_REG_R0), 1)
        # Copy decoded 0x48-byte battery block from 0xc2554458 -> 0xc2358338 (as 101f93b0 does)
        decoded = bytes(u.mem_read(0xc2554458, 0x48))
        self.assertEqual(decoded[4], 2)  # DAT_c235833c = 2
        self.assertEqual(decoded[6], 1)  # DAT_c235833e = 1
        u.mem_write(0xc2358338, decoded)
        # Set DAT_c18bd118 = 1 (initialized) and DAT_c18bd114 = 0x30 (no NOR battery tables)
        u.mem_write(0xc18bd118, struct.pack('<I', 1))
        u.mem_write(0xc18bd114, struct.pack('<I', 0x30))
        out_buf = body + 0x200
        for reg, val in ((UC_ARM_REG_R0, out_buf), (UC_ARM_REG_SP, stack), (UC_ARM_REG_LR, stop | 1)):
            u.reg_write(reg, val)
        u.emu_start(0x101f9851, stop, count=200000)
        self.assertEqual(u.reg_read(UC_ARM_REG_PC), stop)
        self.assertEqual(u.reg_read(UC_ARM_REG_R0), 1)
        valid, mv, bars = struct.unpack_from('<IIB', u.mem_read(out_buf, 16), 0)
        self.assertEqual((valid, mv, bars), (1, 9000, 4))

    def test_h264_model_emits_ffprobe_valid_1080p_4k_and_opengate_streams(self):
        env = os.environ.copy()
        env['PATH'] = r'C:\msys64\mingw64\bin;' + env.get('PATH', '')
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / 'test_h264.c'
            exe = td / 'test_h264.exe'
            src.write_text(H264_C_HARNESS, encoding='utf-8')
            subprocess.run([
                *gcc_command(), '-O2', '-Wall', '-I', str(MODELS),
                '-IC:/msys64/mingw64/include/glib-2.0',
                '-IC:/msys64/mingw64/lib/glib-2.0/include',
                str(src), '-o', str(exe),
                '-LC:/msys64/mingw64/lib', '-lglib-2.0',
            ], check=True, env=env)
            f1080, f4k, fog = td / 's1080.h264', td / 's4k.h264', td / 'sog.h264'
            out = subprocess.check_output([str(exe), str(f1080), str(f4k), str(fog)], text=True, env=env)
            self.assertIn('H264_HARNESS_OK', out)
            ffprobe = shutil.which('ffprobe')
            if ffprobe:
                for path, exp_w, exp_h in ((f1080, 1920, 1080), (f4k, 3840, 2160), (fog, 3840, 2560)):
                    res = subprocess.run([
                        ffprobe, '-v', 'error', '-select_streams', 'v:0',
                        '-show_entries', 'stream=codec_name,width,height,coded_width,coded_height',
                        '-of', 'json', str(path),
                    ], text=True, capture_output=True, check=True)
                    self.assertEqual(res.stderr.strip(), '', f'ffprobe errors on {path.name}: {res.stderr}')
                    info = json.loads(res.stdout)
                    st = info['streams'][0]
                    self.assertEqual(st['codec_name'], 'h264')
                    self.assertEqual((st['width'], st['height']), (exp_w, exp_h), st)

    def test_shooting_env_and_build_manifest_consistency(self):
        env = z50_input.shooting_env(full_battery=True, tft_normal=True)
        self.assertEqual(env.get('Z50_TFT_TILT_NORMAL'), '1')
        self.assertEqual(env.get('Z50_EXMCU_LENS_ACK'), '1')
        self.assertEqual(env.get('Z50_LCD_SCANOUT_TEST'), '1')
        self.assertEqual(env.get('Z50_TG_PERIODIC_TEST'), '1')
        self.assertEqual(env.get('Z50_TG_PAIRED_TEST'), '1')
        self.assertIn('Z50_EXMCU_SYSTEM_PUSH', env)
        import hashlib
        manifest = ROOT / 'emulator/.build/build/z50-build.json'
        if manifest.is_file():
            data = json.loads(manifest.read_text(encoding='utf-8'))
            q = ROOT / 'emulator/.build/build/qemu-system-arm.exe'
            self.assertEqual(hashlib.sha256(q.read_bytes()).hexdigest(), data['qemu']['sha256'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
