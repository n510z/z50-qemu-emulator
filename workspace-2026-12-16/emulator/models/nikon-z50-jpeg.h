/* SPDX-License-Identifier: GPL-2.0-or-later
 * WI movie thumbnail encoder, 0x24072000, GIC 105. Register protocol and
 * 4:2:2 JPEG conversion adapted from Arne Baeyens (c) 2026, qemu-expeed
 * 663416a, qemu/expeed6_jpeg.c and qemu/jpeg_model.c. No decoder.
 *
 * S228: builds without libjpeg use a builtin baseline encoder with the same
 * register protocol, WI quantizers, 4:2:2 sampling and per-image optimal
 * Huffman tables (ITU T.81 Annex K.2). Z50_JPEG_BACKEND names the backend.
 */
#ifndef NIKON_Z50_JPEG_H
#define NIKON_Z50_JPEG_H
#ifdef Z50_HAVE_JPEG
#include <setjmp.h>
#include <jpeglib.h>
#define Z50_JPEG_BACKEND_NAME "libjpeg"

typedef struct Z50JpegOutput {
    struct jpeg_error_mgr err;
    jmp_buf failed;
    struct jpeg_compress_struct enc;
    unsigned char *data;
    unsigned long size;
} Z50JpegOutput;

static void z50_jpeg_error(j_common_ptr c)
{
    Z50JpegOutput *job = (Z50JpegOutput *)c->err;
    longjmp(job->failed, 1);
}

static bool z50_jpeg_encode(Z50JpegOutput *job, const uint32_t *r,
                            unsigned w, unsigned h, const uint8_t *y,
                            const uint8_t *uv, uint8_t *row, bool optimize)
{
    static const uint8_t zigzag[64] = {
        0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,
        12,19,26,33,40,48,41,34,27,20,13,6,7,14,21,28,
        35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,
        58,59,52,45,38,31,39,46,53,60,61,54,47,55,62,63
    };
    struct jpeg_compress_struct *c = &job->enc;
    unsigned step = 1u << ((r[0x400/4] >> 4) & 3);
    c->err = jpeg_std_error(&job->err);
    job->err.error_exit = z50_jpeg_error;
    if (setjmp(job->failed)) {
        jpeg_destroy_compress(c);
        return false;
    }
    jpeg_create_compress(c);
    jpeg_mem_dest(c, &job->data, &job->size);
    c->image_width = w / step;
    c->image_height = h / step;
    c->in_color_space = JCS_YCbCr;
    c->input_components = 3;
    jpeg_set_defaults(c);
    c->optimize_coding = optimize;
    c->write_JFIF_header = FALSE;
    c->comp_info[0].v_samp_factor = 1;
    for (unsigned t = 0; t < 2; ++t) {
        unsigned table[64], base = 0x40 + 16 * ((r[3] >> (2*t)) & 3);
        for (unsigned k = 0; k < 64; ++k) {
            unsigned q = (r[base + k/4] >> (24 - 8*(k % 4))) & 255;
            table[zigzag[k]] = q ? q : 1;
        }
        jpeg_add_quant_table(c, t, table, 100, TRUE);
    }
    jpeg_start_compress(c, TRUE);
    while (c->next_scanline < c->image_height) {
        for (unsigned x = 0; x < c->image_width; ++x) {
            unsigned sum[3] = {0};
            for (unsigned dy = 0; dy < step; ++dy) {
                unsigned sy = c->next_scanline * step + dy;
                for (unsigned dx = 0; dx < step; ++dx) {
                    unsigned sx = x * step + dx, off = (sy/2)*w + (sx & ~1u);
                    sum[0] += y[sy*w + sx];
                    sum[1] += uv[off];
                    sum[2] += uv[off+1];
                }
            }
            for (unsigned k = 0; k < 3; ++k) {
                row[3*x+k] = sum[k] / (step*step);
            }
        }
        jpeg_write_scanlines(c, &row, 1);
    }
    jpeg_finish_compress(c);
    jpeg_destroy_compress(c);
    return true;
}
#else
#include <math.h>
#define Z50_JPEG_BACKEND_NAME "builtin"

typedef struct Z50JpegOutput {
    unsigned char *data;
    unsigned long size;
} Z50JpegOutput;

typedef struct Z50MjBits {
    GByteArray *out;
    uint32_t acc;
    int n;
} Z50MjBits;

static void z50_mj_put(Z50MjBits *b, uint32_t code, int len)
{
    if (!len) {
        return;
    }
    b->acc = (b->acc << len) | (code & ((1u << len) - 1u));
    b->n += len;
    while (b->n >= 8) {
        uint8_t byte = (b->acc >> (b->n - 8)) & 255u, zero = 0;
        g_byte_array_append(b->out, &byte, 1);
        if (byte == 0xff) {
            g_byte_array_append(b->out, &zero, 1);
        }
        b->n -= 8;
    }
}

static int z50_mj_cat(int v)
{
    unsigned a = v < 0 ? -v : v;
    int n = 0;
    while (a) {
        ++n;
        a >>= 1;
    }
    return n;
}

/* ITU T.81 Annex K.2, as libjpeg jpeg_gen_optimal_table. */
static unsigned z50_mj_optimal(const uint32_t count[256], uint8_t bits_out[17],
                               uint8_t val[256])
{
    int64_t freq[257];
    int codesize[257], others[257], bits[64] = {0};
    unsigned n = 0;
    for (int i = 0; i < 257; ++i) {
        freq[i] = i < 256 ? count[i] : 1;
        codesize[i] = 0;
        others[i] = -1;
    }
    for (;;) {
        int c1 = -1, c2 = -1;
        int64_t v = INT64_MAX;
        for (int i = 0; i < 257; ++i) {
            if (freq[i] && freq[i] <= v) {
                v = freq[i];
                c1 = i;
            }
        }
        v = INT64_MAX;
        for (int i = 0; i < 257; ++i) {
            if (freq[i] && freq[i] <= v && i != c1) {
                v = freq[i];
                c2 = i;
            }
        }
        if (c2 < 0) {
            break;
        }
        freq[c1] += freq[c2];
        freq[c2] = 0;
        codesize[c1]++;
        while (others[c1] >= 0) {
            c1 = others[c1];
            codesize[c1]++;
        }
        others[c1] = c2;
        codesize[c2]++;
        while (others[c2] >= 0) {
            c2 = others[c2];
            codesize[c2]++;
        }
    }
    for (int i = 0; i < 257; ++i) {
        if (codesize[i]) {
            bits[MIN(codesize[i], 63)]++;
        }
    }
    for (int i = 63; i > 16; --i) {
        while (bits[i] > 0) {
            int j = i - 2;
            while (bits[j] == 0) {
                --j;
            }
            bits[i] -= 2;
            bits[i - 1]++;
            bits[j + 1] += 2;
            bits[j]--;
        }
    }
    int top = 16;
    while (bits[top] == 0) {
        --top;
    }
    bits[top]--;
    for (int i = 1; i < 64; ++i) {
        for (int j = 0; j < 256; ++j) {
            if (codesize[j] == i) {
                val[n++] = j;
            }
        }
    }
    bits_out[0] = 0;
    for (int i = 1; i <= 16; ++i) {
        bits_out[i] = bits[i];
    }
    return n;
}

static void z50_mj_codes(const uint8_t bits[17], const uint8_t *val,
                         uint16_t code[256], uint8_t size[256])
{
    unsigned c = 0, k = 0;
    memset(size, 0, 256);
    for (unsigned l = 1; l <= 16; ++l) {
        for (unsigned i = 0; i < bits[l]; ++i, ++k) {
            code[val[k]] = c++;
            size[val[k]] = l;
        }
        c <<= 1;
    }
}

static void z50_mj_block(const uint8_t *plane, unsigned pw, unsigned ph,
                         unsigned bx, unsigned by, const uint16_t *qt,
                         int16_t *out)
{
    static double cs[8][8];
    static bool ready;
    double f[8][8], t[8][8];
    if (!ready) {
        for (unsigned u = 0; u < 8; ++u) {
            for (unsigned x = 0; x < 8; ++x) {
                cs[u][x] = 0.5 * (u ? 1.0 : M_SQRT1_2) * cos((2*x + 1) * u * M_PI / 16);
            }
        }
        ready = true;
    }
    for (unsigned yy = 0; yy < 8; ++yy) {
        unsigned sy = MIN(by + yy, ph - 1);
        for (unsigned xx = 0; xx < 8; ++xx) {
            unsigned sx = MIN(bx + xx, pw - 1);
            f[yy][xx] = plane[(size_t)sy * pw + sx] - 128.0;
        }
    }
    for (unsigned yy = 0; yy < 8; ++yy) {
        for (unsigned u = 0; u < 8; ++u) {
            double s = 0;
            for (unsigned xx = 0; xx < 8; ++xx) {
                s += f[yy][xx] * cs[u][xx];
            }
            t[yy][u] = s;
        }
    }
    for (unsigned v = 0; v < 8; ++v) {
        for (unsigned u = 0; u < 8; ++u) {
            double s = 0;
            for (unsigned yy = 0; yy < 8; ++yy) {
                s += t[yy][u] * cs[v][yy];
            }
            long q = lround(s / qt[v*8 + u]);
            long lim = (u | v) ? 1023 : 2047;
            out[v*8 + u] = q > lim ? lim : q < -lim ? -lim : q;
        }
    }
}

/* One block: statistics when b is NULL, otherwise emit with code/size. */
static void z50_mj_emit(const int16_t *q, const uint8_t *zigzag, int *pred,
                        uint32_t *fdc, uint32_t *fac, Z50MjBits *b,
                        const uint16_t *cdc, const uint8_t *sdc,
                        const uint16_t *cac, const uint8_t *sac)
{
    int diff = q[0] - *pred, c = z50_mj_cat(diff), run = 0;
    *pred = q[0];
    if (!b) {
        fdc[c]++;
    } else {
        z50_mj_put(b, cdc[c], sdc[c]);
        z50_mj_put(b, (uint32_t)(diff < 0 ? diff - 1 : diff), c);
    }
    for (unsigned k = 1; k < 64; ++k) {
        int v = q[zigzag[k]];
        if (!v) {
            ++run;
            continue;
        }
        while (run > 15) {
            if (!b) {
                fac[0xf0]++;
            } else {
                z50_mj_put(b, cac[0xf0], sac[0xf0]);
            }
            run -= 16;
        }
        c = z50_mj_cat(v);
        unsigned sym = (unsigned)run << 4 | c;
        if (!b) {
            fac[sym]++;
        } else {
            z50_mj_put(b, cac[sym], sac[sym]);
            z50_mj_put(b, (uint32_t)(v < 0 ? v - 1 : v), c);
        }
        run = 0;
    }
    if (run) {
        if (!b) {
            fac[0]++;
        } else {
            z50_mj_put(b, cac[0], sac[0]);
        }
    }
}

static void z50_mj_marker(GByteArray *o, uint8_t m, const uint8_t *body, unsigned n)
{
    uint8_t head[4] = {0xff, m, (n + 2) >> 8, (n + 2) & 255};
    g_byte_array_append(o, head, 4);
    g_byte_array_append(o, body, n);
}

static bool z50_jpeg_encode(Z50JpegOutput *job, const uint32_t *r,
                            unsigned w, unsigned h, const uint8_t *y,
                            const uint8_t *uv, uint8_t *row, bool optimize)
{
    static const uint8_t zigzag[64] = {
        0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,
        12,19,26,33,40,48,41,34,27,20,13,6,7,14,21,28,
        35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,
        58,59,52,45,38,31,39,46,53,60,61,54,47,55,62,63
    };
    unsigned step = 1u << ((r[0x400/4] >> 4) & 3);
    unsigned ow = w / step, oh = h / step, cw = (ow + 1) / 2;
    uint16_t qt[2][64];
    (void)row;
    (void)optimize;     /* Huffman tables are always optimal here. */
    if (!ow || !oh || ow > 65535 || oh > 65535) {
        return false;
    }
    for (unsigned t = 0; t < 2; ++t) {
        unsigned base = 0x40 + 16 * ((r[3] >> (2*t)) & 3);
        for (unsigned k = 0; k < 64; ++k) {
            unsigned q = (r[base + k/4] >> (24 - 8*(k % 4))) & 255;
            qt[t][zigzag[k]] = q ? q : 1;
        }
    }
    uint8_t *Y = g_malloc((size_t)ow * oh), *Cb = g_malloc((size_t)cw * oh);
    uint8_t *Cr = g_malloc((size_t)cw * oh), *fcb = g_malloc(ow), *fcr = g_malloc(ow);
    for (unsigned oy = 0; oy < oh; ++oy) {
        for (unsigned x = 0; x < ow; ++x) {
            unsigned sum[3] = {0};
            for (unsigned dy = 0; dy < step; ++dy) {
                unsigned sy = oy * step + dy;
                for (unsigned dx = 0; dx < step; ++dx) {
                    unsigned sx = x * step + dx, off = (sy/2)*w + (sx & ~1u);
                    sum[0] += y[sy*w + sx];
                    sum[1] += uv[off];
                    sum[2] += uv[off+1];
                }
            }
            Y[(size_t)oy * ow + x] = sum[0] / (step*step);
            fcb[x] = sum[1] / (step*step);
            fcr[x] = sum[2] / (step*step);
        }
        for (unsigned i = 0; i < cw; ++i) {
            unsigned a = 2*i, b2 = MIN(2*i + 1, ow - 1);
            Cb[(size_t)oy * cw + i] = (fcb[a] + fcb[b2] + 1) / 2;
            Cr[(size_t)oy * cw + i] = (fcr[a] + fcr[b2] + 1) / 2;
        }
    }
    unsigned mx = (ow + 15) / 16, my = (oh + 7) / 8;
    size_t blocks = (size_t)mx * my * 4;
    int16_t *coef = g_malloc(blocks * 64 * sizeof(int16_t));
    for (unsigned j = 0; j < my; ++j) {
        for (unsigned i = 0; i < mx; ++i) {
            int16_t *q = coef + ((size_t)j * mx + i) * 4 * 64;
            z50_mj_block(Y, ow, oh, i*16, j*8, qt[0], q);
            z50_mj_block(Y, ow, oh, i*16 + 8, j*8, qt[0], q + 64);
            z50_mj_block(Cb, cw, oh, i*8, j*8, qt[1], q + 128);
            z50_mj_block(Cr, cw, oh, i*8, j*8, qt[1], q + 192);
        }
    }
    /* Tables: 0 DC luma, 1 AC luma, 2 DC chroma, 3 AC chroma. */
    static const uint8_t table_of[4] = {0, 0, 2, 2}, comp_of[4] = {0, 0, 1, 2};
    uint32_t freq[4][256] = {{0}};
    int pred[3] = {0};
    for (size_t m = 0; m < blocks / 4; ++m) {
        for (unsigned k = 0; k < 4; ++k) {
            unsigned t = table_of[k];
            z50_mj_emit(coef + (m*4 + k) * 64, zigzag, &pred[comp_of[k]],
                        freq[t], freq[t + 1], NULL, NULL, NULL, NULL, NULL);
        }
    }
    uint8_t bits[4][17], val[4][256];
    uint16_t code[4][256];
    uint8_t size[4][256];
    unsigned nval[4];
    for (unsigned t = 0; t < 4; ++t) {
        nval[t] = z50_mj_optimal(freq[t], bits[t], val[t]);
        z50_mj_codes(bits[t], val[t], code[t], size[t]);
    }
    GByteArray *o = g_byte_array_new();
    static const uint8_t soi[2] = {0xff, 0xd8};
    g_byte_array_append(o, soi, 2);
    uint8_t dqt[130];
    for (unsigned t = 0; t < 2; ++t) {
        dqt[t*65] = t;
        for (unsigned k = 0; k < 64; ++k) {
            dqt[t*65 + 1 + k] = qt[t][zigzag[k]];
        }
    }
    z50_mj_marker(o, 0xdb, dqt, sizeof(dqt));
    uint8_t sof[15] = {8, oh >> 8, oh & 255, ow >> 8, ow & 255, 3,
                       1, 0x21, 0, 2, 0x11, 1, 3, 0x11, 1};
    z50_mj_marker(o, 0xc0, sof, sizeof(sof));
    static const uint8_t dht_id[4] = {0x00, 0x10, 0x01, 0x11};
    for (unsigned t = 0; t < 4; ++t) {
        uint8_t body[1 + 16 + 256];
        body[0] = dht_id[t];
        memcpy(body + 1, bits[t] + 1, 16);
        memcpy(body + 17, val[t], nval[t]);
        z50_mj_marker(o, 0xc4, body, 17 + nval[t]);
    }
    static const uint8_t sos[10] = {3, 1, 0x00, 2, 0x11, 3, 0x11, 0, 63, 0};
    z50_mj_marker(o, 0xda, sos, sizeof(sos));
    Z50MjBits b = {o, 0, 0};
    memset(pred, 0, sizeof(pred));
    for (size_t m = 0; m < blocks / 4; ++m) {
        for (unsigned k = 0; k < 4; ++k) {
            unsigned t = table_of[k];
            z50_mj_emit(coef + (m*4 + k) * 64, zigzag, &pred[comp_of[k]], NULL, NULL,
                        &b, code[t], size[t], code[t + 1], size[t + 1]);
        }
    }
    if (b.n) {
        z50_mj_put(&b, 0xff, 8 - b.n);
    }
    static const uint8_t eoi[2] = {0xff, 0xd9};
    g_byte_array_append(o, eoi, 2);
    job->size = o->len;
    job->data = malloc(o->len);
    memcpy(job->data, o->data, o->len);
    g_byte_array_free(o, TRUE);
    g_free(coef);
    g_free(Y);
    g_free(Cb);
    g_free(Cr);
    g_free(fcb);
    g_free(fcr);
    return true;
}
#endif

typedef struct Z50JpegState {
    uint32_t reg[1024], len;
    QEMUTimer *timer;
    bool busy;
} Z50JpegState;

static uint32_t z50_jpeg_run(Z50LabState *s)
{
    const uint32_t *r = s->jpeg->reg;
    uint32_t w = r[0x418/4] & 65535, h = r[0x41c/4] & 65535;
    uint32_t yp = r[0x410/4], cp = r[0x414/4], ya = r[0x430/4], ca = r[0x434/4];
    uint32_t dst = r[0x440/4], shift = (r[0x400/4] >> 4) & 3;
    uint64_t limit = (uint64_t)r[0x458/4] * 512;
    if (!(w >> shift) || !(h >> shift) || ((w | h) & 1) ||
        w > 8192 || h > 8192 || w > yp || w > cp ||
        !ya || !ca || !dst || !z50_copy_ram_range(ya, (uint64_t)yp*(h-1)+w) ||
        !z50_copy_ram_range(ca, (uint64_t)cp*(h/2-1)+w)) {
        return 0;
    }
    uint8_t *buf = g_malloc(w*h + w*h/2 + 3*w);
    uint8_t *uv = buf + w*h;
    for (unsigned i = 0; i < h; ++i) {
        cpu_physical_memory_read(ya + i*yp, buf + i*w, w);
        if (i < h/2) {
            cpu_physical_memory_read(ca + i*cp, uv + i*w, w);
        }
    }
    bool preview = z50_preview_plane(s->h264, buf, uv, w, h, w, 0);
    Z50JpegOutput job = {0};
    uint32_t len = 0;
    bool ok = z50_jpeg_encode(&job, r, w, h, buf, uv, uv + w*h/2, false);
    /* S200: synthetic ISP previews only. Keep WI's quantizers, dimensions,
     * destination and DMA limit. Adaptive Huffman tables are a host model
     * choice, not a measured property of the camera. */
    if (preview && ok && limit && job.size > limit) {
        unsigned long original = job.size;
        free(job.data);
        memset(&job, 0, sizeof(job));
        ok = z50_jpeg_encode(&job, r, w, h, buf, uv, uv + w*h/2, true);
        fprintf(stderr, "Z50_JPEG_HUFFMAN original=%lu limit=%llu optimized=%lu ok=%d synthetic_isp=1\n",
                original, (unsigned long long)limit, job.size, ok);
    }
    if (ok && (!limit || job.size <= limit) && z50_copy_ram_range(dst, job.size)) {
        len = job.size;
        cpu_physical_memory_write(dst, job.data, len);
    }
    fprintf(stderr, "Z50_JPEG_JOB size=%ux%u dst=0x%08x bytes=%u synthetic_isp=%d\n",
            w >> shift, h >> shift, dst, len, preview);
    free(job.data);
    g_free(buf);
    return len;
}

static void z50_jpeg_irq(Z50LabState *s)
{
    if (s->priv) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 105-32),
                     s->jpeg->reg[0x480/4] != 0);
    }
}

static void z50_jpeg_done(void *opaque)
{
    Z50LabState *s = opaque;
    Z50JpegState *j = s->jpeg;
    j->busy = false;
    j->reg[0x20/4] = j->len;
    j->reg[0x2c/4] |= 0x80000000u;
    j->reg[0x480/4] |= 0x08001000;
    z50_jpeg_irq(s);
}

static void z50_jpeg_init(Z50LabState *s)
{
    if (g_strcmp0(getenv("Z50_JPEG_MODEL"), "1") == 0) {
        s->jpeg = g_new0(Z50JpegState, 1);
        s->jpeg->timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_jpeg_done, s);
        fprintf(stderr, "Z50_JPEG_BACKEND name=%s\n", Z50_JPEG_BACKEND_NAME);
    }
}

static bool z50_jpeg_access(Z50LabState *s, hwaddr addr, unsigned size,
                            bool write, uint64_t *value)
{
    Z50JpegState *j = s->jpeg;
    if (!j || size != 4 || (addr & 3) || addr < 0x24072000 || addr >= 0x24073000) {
        return false;
    }
    unsigned off = addr - 0x24072000;
    uint32_t *reg = &j->reg[off/4], old = *reg;
    if (!write) {
        *value = off == 0x488 ? 0 : old;
    } else if (off == 0x480) {
        *reg &= ~*value;
        z50_jpeg_irq(s);
    } else if (off == 0x2c) {
        *reg &= *value;
    } else {
        *reg = *value;
        if (off == 0x404 && (*reg & ~old & 0x4000) && (j->reg[1] & 1) &&
            !(j->reg[0] & 8) && !j->busy) {
            j->len = z50_jpeg_run(s);
            if (j->len) {
                j->busy = true;
                timer_mod(j->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
            }
        }
    }
    return true;
}
#endif
