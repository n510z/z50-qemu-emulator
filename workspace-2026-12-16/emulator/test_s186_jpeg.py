# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the Z50 JPEG MMIO interface and decode its output using libjpeg."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command

HERE = Path(__file__).resolve().parent

HARNESS = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <jpeglib.h>

typedef uint64_t hwaddr;
typedef struct {
    int64_t deadline;
    void (*run)(void *);
    void *opaque;
} QEMUTimer;
typedef struct {
    int *priv;
    struct Z50JpegState *jpeg;
    void *h264;
} Z50LabState;
static int irq[160];
static int64_t now;
static QEMUTimer job;
#define QEMU_CLOCK_VIRTUAL 0
#define qemu_clock_get_ns(clock) now
#define timer_new_ns(clock, cb, arg) (job = (QEMUTimer){-1, cb, arg}, &job)
#define timer_mod(t, when) ((t)->deadline = (when))
#define DEVICE(d) (d)
#define qdev_get_gpio_in(d, n) ((d) + (n) + 32)
#define qemu_set_irq(pin, level) (*(pin) = (level))
#define g_new0(type, n) calloc(n, sizeof(type))
#define g_malloc(n) malloc(n)
#define g_free(p) free(p)
#define g_strcmp0(a,b) ((a) ? strcmp((a),(b)) : -1)
static bool synthetic;
#define z50_preview_plane(s,y,c,w,h,stride,n) synthetic

enum { W = 640, H = 360, PITCH = W + 16, UV = PITCH*H, DST = UV*2, GO = 1 << 14 };
#define MMIO 0x24072000u
#define BASE 0xcea00000u
static uint8_t mem[DST + 8192];
static unsigned writes;

static bool z50_copy_ram_range(uint32_t addr, uint64_t n)
{
    return addr >= BASE && n <= sizeof(mem) && addr - BASE <= sizeof(mem) - n;
}

static void cpu_physical_memory_read(uint32_t addr, void *dst, size_t n)
{
    assert(z50_copy_ram_range(addr, n));
    memcpy(dst, mem + (addr - BASE), n);
}

static void cpu_physical_memory_write(uint32_t addr, const void *src, size_t n)
{
    assert(z50_copy_ram_range(addr, n));
    assert(addr >= BASE + DST);
    memcpy(mem + (addr - BASE), src, n);
    writes++;
}

#include "nikon-z50-jpeg.h"

static Z50LabState state = {.priv = irq};

static void put(unsigned off, uint64_t value)
{
    assert(z50_jpeg_access(&state, MMIO + off, 4, true, &value));
}

static uint32_t get(unsigned off)
{
    uint64_t value = UINT64_MAX;
    assert(z50_jpeg_access(&state, MMIO + off, 4, false, &value));
    return value;
}

static void start(void)
{
    put(0x404, 0x0b);
    put(0x404, GO | 0x0b);
}

static void refused(void)
{
    unsigned before = writes;
    start();
    assert(writes == before && job.deadline == -1 && !irq[105]);
    assert(!get(0x480) && !get(0x2c));
}

static unsigned encode(void)
{
    unsigned before = writes;
    start();
    assert(job.deadline == now + 1000000 && !irq[105] && !get(0x480));
    ++now;
    start();  /* A second rising edge while busy must not reschedule or write. */
    assert(job.deadline == now + 999999 && writes == before + 1);
    now = job.deadline;
    job.deadline = -1;
    job.run(job.opaque);
    assert(irq[105] && get(0x2c) == 0x80000000u);
    put(0x2c, 0);
    assert(get(0x480) == 0x08001000);
    put(0x480, 0x1000);
    assert(irq[105] && get(0x480) == 0x08000000);
    put(0x480, 0x08000000);
    assert(!irq[105] && !get(0x480));
    return get(0x020);
}

static void decode(unsigned length)
{
    assert(length > 2 && length < sizeof(mem) - DST);
    assert(mem[DST + length - 2] == 0xff && mem[DST + length - 1] == 0xd9);
    struct jpeg_decompress_struct d;
    struct jpeg_error_mgr err;
    d.err = jpeg_std_error(&err);
    jpeg_create_decompress(&d);
    jpeg_mem_src(&d, mem + DST, length);
    assert(jpeg_read_header(&d, TRUE) == JPEG_HEADER_OK);
    d.out_color_space = JCS_GRAYSCALE;
    assert(jpeg_start_decompress(&d));
    assert(d.output_width == W/4 && d.output_height == H/4);
    assert(d.comp_info[0].h_samp_factor == 2 && d.comp_info[0].v_samp_factor == 1);
    assert(d.quant_tbl_ptrs[0]->quantval[8] == 3);
    assert(d.quant_tbl_ptrs[1]->quantval[0] == 9);
    uint8_t pixels[W/4];
    JSAMPROW row = pixels;
    while (d.output_scanline < d.output_height) {
        assert(jpeg_read_scanlines(&d, &row, 1) == 1);
        assert(pixels[8] < 96 && pixels[W/4-8] > 160);
    }
    assert(jpeg_finish_decompress(&d) && !err.num_warnings);
    jpeg_destroy_decompress(&d);
}

int main(void)
{
    uint64_t v = 0;
    assert(!z50_jpeg_access(&state, MMIO, 4, false, &v));
    z50_jpeg_init(&state);
    assert(state.jpeg);
    assert(!z50_jpeg_access(&state, MMIO-4, 4, false, &v));
    assert(!z50_jpeg_access(&state, MMIO+0x1000, 4, false, &v));
    assert(!z50_jpeg_access(&state, MMIO+1, 4, false, &v));
    assert(!z50_jpeg_access(&state, MMIO, 2, false, &v));
    /* WI thumbnail trace. Use a local destination and known quantizers. */
    put(0, 0x31);
    put(0x00c, 0x14);
    put(0x100, 0x01020304);
    put(0x140, 0x09080706);
    put(0x410, W);
    put(0x414, W);
    put(0x418, W);
    put(0x41c, H);
    put(0x430, BASE);
    put(0x434, BASE + W*H);
    put(0x440, BASE + DST);
    put(0x458, 0);
    put(0x400, 0x4028);
    memset(mem, 0xa5, sizeof(mem));
    memset(mem + W*H, 128, H * W / 2);
    for (unsigned y = 0; y < H; ++y) {
        memset(mem + y * W, 48, W / 2);
        memset(mem + y * W + W / 2, 196, W / 2);
    }

    put(4, 0x80000000u);
    refused();
    put(4, 0x80000001u);
    put(0, 0x39);  /* No decoder in this model. */
    refused();
    put(0, 0x31);
    unsigned size = encode();
    decode(size);
    assert(mem[DST - 1] == 0xa5 && mem[DST + size] == 0xa5);
    put(0x404, GO | 0x0b);
    assert(job.deadline == -1 && !irq[105]);

    memset(mem + DST, 0x5a, sizeof(mem) - DST);
    put(0x458, 1);
    refused();
    /* An over-budget synthetic preview can use optimized Huffman codes.
       Check the quantizers, decoded pixels and byte immediately after DMA. */
    synthetic = true;
    unsigned compact = encode();
    assert(compact <= 512 && size > 512 && mem[DST + compact] == 0x5a);
    decode(compact);
    memset(mem + DST, 0x5a, sizeof(mem) - DST);
    synthetic = false;
    put(0x458, 16);
    put(0x440, 0xffffff00);
    refused();
    put(0x440, BASE + DST);
    put(0x430, BASE + sizeof(mem) - 1);
    refused();
    put(0x430, BASE);
    put(0x434, BASE - 1);
    refused();
    for (size_t i = DST; i < sizeof(mem); ++i) assert(mem[i] == 0x5a);
    put(0x434, BASE + UV);
    put(0x410, W - 1);
    refused();
    put(0x410, UINT32_MAX);
    refused();
    put(0x410, PITCH);
    put(0x414, PITCH);
    memset(mem + UV, 128, H * PITCH / 2);
    for (unsigned y = H; y-- > 0;) {
        memmove(mem + y * PITCH, mem + y * W, W);
    }
    size = encode();
    decode(size);
    assert(mem[DST + size] == 0x5a);
    free(state.jpeg);
    return 0;
}
'''


class JpegTests(unittest.TestCase):
    def test_jpeg_dma_and_irq(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / 'jpeg.c').write_text(HARNESS, encoding='utf8')
            exe = root / ('jpeg.exe' if os.name == 'nt' else 'jpeg')
            lib = 'C:/msys64/mingw64/lib/libjpeg.a' if os.name == 'nt' else '-ljpeg'
            subprocess.run([*gcc_command(), '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-DZ50_HAVE_JPEG', '-I', str(HERE / 'models'), 'jpeg.c',
                            lib, '-o', exe.name], cwd=root, check=True, timeout=60)
            subprocess.run([str(exe)], cwd=root, check=True, timeout=15,
                           env=dict(os.environ, Z50_JPEG_MODEL='1'))


if __name__ == '__main__':
    unittest.main()
