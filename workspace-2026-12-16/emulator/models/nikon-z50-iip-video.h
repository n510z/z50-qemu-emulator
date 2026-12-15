/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Opt-in WI movie IIP. Window bit fields and row-relative UV addressing:
 * abaeyens/qemu-expeed 663416a, iip_regs.h:62-102, iip_model.c:628-659
 * (Arne Baeyens, GPL-2.0-or-later). Capture the source time and geometry
 * at the IIP event. Materialize only windows that the encoder actually
 * reads, after both ends agree on addresses and dimensions. No guest
 * state, jobs or IRQs are synthesized. This is not Nikon colour science. */
#ifndef NIKON_Z50_IIP_VIDEO_H
#define NIKON_Z50_IIP_VIDEO_H
#include <math.h>
#include "nikon-z50-readout.h"

/* Horizontal coordinates in T1 output units. Keep the scale rational
 * until sampling so 12 * 7/5 input columns is not rounded to 17. */
typedef struct Z50IipColumns {
    unsigned left, span, full;
} Z50IipColumns;

typedef struct Z50IipPicture {
    uint32_t y, uv, pitch, width, height, seq, win;
    unsigned top, rows, sensor_rows, raw_xy, raw_wh;
    bool submitted;
    unsigned source, reads;
    bool replaced_unread;
    unsigned noise_start;
    Z50IipColumns columns;
} Z50IipPicture;

typedef struct Z50IipVideo {
    uint32_t window[16][16];
    uint32_t lists[53];
    unsigned probes;
    Z50IipPicture pending[1024];
    unsigned next, dumps, misses, copied, row_log, slot_log, crop_log;
    unsigned serial[9];
    uint32_t movie_row[8];
    bool recording, grid, uhd_written, pyramid_noise, pyramid_luma;
    bool phase_band, epoch_guard, after_avc_stop;
    uint32_t deferred_y[4];
    unsigned deferred_seq[4];
    int8_t delta_y[3][32][48];
    uint8_t tone[4096];
} Z50IipVideo;

/* S221: WAIT may still need pending pictures while AVC drains. Only retire
 * the old destinations after a completed AVC STOP and a fresh PPC START.
 * Keep the source serial and copied count continuous for independent audits. */
static inline void z50_iip_new_capture(Z50IipVideo *v, unsigned seq)
{
    if (!v || !v->epoch_guard || !v->after_avc_stop) { return; }
    unsigned count = MIN(v->next, ARRAY_SIZE(v->pending));
    for (unsigned i = 0; i < count; ++i) {
        Z50IipPicture *p = &v->pending[(v->next - 1 - i) % ARRAY_SIZE(v->pending)];
        if (p->win == 1 && !p->reads) {
            fprintf(stderr, "Z50_IIP_RETIRE seq=%u old=%u order=%u y=%08x uv=%08x\n",
                    seq, p->seq, p->source, p->y, p->uv);
        }
    }
    fprintf(stderr, "Z50_IIP_NEW_CAPTURE seq=%u retired=%u copied=%u\n",
            seq, count, v->copied);
    v->next = v->slot_log = v->row_log = 0;
    memset(v->deferred_y, 0, sizeof(v->deferred_y));
}

static void z50_iip_video_mode(Z50LabState *s)
{
    Z50IipVideo *v = s->iip_video;
    bool recording = (s->engine_regs[4] & 0x80) != 0;
    if (recording && !v->recording) {
        /* Allow drain after output disable. Previous destinations cannot
         * satisfy the first encoder request of the next recording. */
        v->next = v->probes = v->slot_log = v->row_log = 0;
        memset(v->serial, 0, sizeof(v->serial));
        memset(v->movie_row, 0, sizeof(v->movie_row));
        v->uhd_written = false;
        memset(v->deferred_y, 0, sizeof(v->deferred_y));
    }
    v->recording = recording;
}

/* Inspect only the documented list fields. No synthetic responses or
 * guessed crop when the descriptor cannot be decoded. See iip_model.c
 * at 663416a:105-125,384-387,456-478,775-794, iip_model.h:98-106. */
static bool z50_iip_read32(uint32_t addr, uint32_t *value)
{
    uint32_t data;
    if (addr < 0x80000000u || (addr & 3) || !z50_copy_ram_range(addr, 4)) { return false; }
    cpu_physical_memory_read(addr, &data, 4);
    *value = ldl_le_p(&data);
    return true;
}

static bool z50_iip_unit_words(uint32_t list, uint32_t words[22])
{
    memset(words, 0, 22 * sizeof(*words));
    for (unsigned i = 0; i < 32; ++i) {
        uint32_t head;
        if (!z50_iip_read32(list, &head)) { return false; }
        unsigned off = head & 0xffff, n = (head >> 16) & 255;
        if (!n || (off & 3) || off + (n-1)*4 > 0x1000 ||
            list > UINT32_MAX - n*4 || !z50_copy_ram_range(list, n*4)) { return false; }
        for (unsigned j = 0; j+1 < n && off/4+j < 22; ++j) {
            if (!z50_iip_read32(list + 4*(j+1), &words[off/4+j])) { return false; }
        }
        if (!(head & 0x10000000u)) { return true; }
        list += 4*n;
    }
    return false;
}

static void z50_iip_probe(Z50LabState *s, const uint32_t *cfg)
{
    Z50IipVideo *v = s->iip_video;
    if (v->probes++ >= 3 && s->ppc_frame_seq % 60) { return; }
    static const unsigned scalers[] = {5, 6, 7, 36};
    uint64_t mask = cfg[4] | ((uint64_t)cfg[5] << 32);
    fprintf(stderr, "Z50_IIP_VIDEO_PATH seq=%u mask=%08x/%08x lists=%x/%x/%x/%x\n",
            s->ppc_frame_seq, cfg[4], cfg[5], v->lists[5], v->lists[6], v->lists[7], v->lists[36]);
    for (unsigned k = 0; k < ARRAY_SIZE(scalers); ++k) {
        unsigned n = scalers[k];
        uint32_t u[22], q[8];
        if (!z50_iip_unit_words(v->lists[n], u)) { continue; }
        uint32_t desc = u[0x54 / 4];
        if (desc < 0x80000000 || (desc & 3) || !z50_copy_ram_range(desc, sizeof(q))) { continue; }
        cpu_physical_memory_read(desc, q, sizeof(q));
        for (unsigned i = 0; i < ARRAY_SIZE(q); ++i) { q[i] = ldl_le_p(q + i); }
        fprintf(stderr, "Z50_IIP_VIDEO_SCALE seq=%u block=%x enabled=%u list=%08x desc=%08x src=%x/%x origin=%08x/%08x step=%08x/%08x dst=%ux%u extra=%x/%x/%x\n",
                s->ppc_frame_seq, 0x800 + n*32, (unsigned)((mask >> n) & 1), v->lists[n],
                desc, u[5], u[6], q[0], q[1], q[2], q[5], q[6] & 65535, q[6] >> 16,
                q[3], q[4], q[7]);
    }
    for (unsigned k = 0; k < 8; ++k) {
        unsigned n = k < 6 ? k+10 : k+23;
        uint32_t u[22];
        if (!(mask & (UINT64_C(1) << n)) || !z50_iip_unit_words(v->lists[n], u)) { continue; }
        fprintf(stderr, "Z50_IIP_VIDEO_OUT seq=%u block=%x list=%08x win=%u port=%x\n",
                s->ppc_frame_seq, 0x800 + n*32, v->lists[n], u[2] & 15, (u[0] >> 16) & 255);
    }
}

static void z50_iip_video_init(Z50LabState *s)
{
    bool grid = g_strcmp0(getenv("Z50_IIP_GRID"), "1") == 0;
    if (g_strcmp0(getenv("Z50_IIP_VIDEO_DMA"), "1") != 0) {
        if (grid) { error_report("Z50_IIP_GRID requires Z50_IIP_VIDEO_DMA=1"); exit(1); }
        return;
    }
    if (!s->frame_video || !s->frame_video_frames ||
        (s->frame_video_w | s->frame_video_h) & 1 ||
        s->frame_video_w > 16384 || s->frame_video_h > 16384) {
        error_report("Z50_IIP_VIDEO_DMA needs even-sized RGGB12 Z50V input up to 16384x16384");
        exit(1);
    }
    s->iip_video = g_new0(Z50IipVideo, 1);
    s->iip_video->grid = grid;
    s->iip_video->epoch_guard = g_strcmp0(getenv("Z50_IIP_EPOCH"), "1") == 0;
    s->iip_video->pyramid_noise = g_strcmp0(getenv("Z50_PYRAMID_NOISE"), "1") == 0;
    s->iip_video->pyramid_luma = g_strcmp0(getenv("Z50_PYRAMID_LUMA"), "1") == 0;
    const char *band = getenv("Z50_IIP_PHASE_FILE");
    if (band && *band) {
        /* DSC_0306 static wall only. Store block means relative to the
         * same column, not the source image. No NR or DMA fault inferred. */
        g_autofree char *bytes = NULL;
        gsize size = 0;
        if (grid || s->iip_video->pyramid_noise || s->iip_video->pyramid_luma ||
            !g_file_get_contents(band, &bytes, &size, NULL) ||
            size != sizeof(s->iip_video->delta_y)) {
            error_report("Z50_IIP_PHASE_FILE needs isolated C2 660/330 calibration");
            exit(1);
        }
        g_autofree char *hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                                                          (const guchar *)bytes, size);
        if (g_strcmp0(hash, "7688a18263bb1c999a7a17c5868822e0f32147e8817f8ed4878ae080efffc50d")) {
            error_report("Z50_IIP_PHASE_FILE calibration hash mismatch");
            exit(1);
        }
        memcpy(s->iip_video->delta_y, bytes, size);
        s->iip_video->phase_band = true;
        fprintf(stderr, "Z50_IIP_PHASE_TEMPLATE sha256=%s synthetic=1\n", hash);
    }
    bool linear = ldl_le_p(s->frame_video + 28) & 1;
    for (unsigned i = 0; i < 4096; ++i) {
        double x = i / 4095.0;
        if (linear) { x = x <= 0.0031308 ? 12.92*x : 1.055*pow(x, 1.0/2.4)-0.055; }
        s->iip_video->tone[i] = (uint8_t)(x * 255 + 0.5);
    }
    fprintf(stderr, "Z50_IIP_VIDEO input=%ux%u frames=%u linear=%u deferred=1\n",
            s->frame_video_w, s->frame_video_h, s->frame_video_frames, linear);
}

static void z50_iip_video_window(Z50LabState *s, uint32_t addr, uint32_t value)
{
    unsigned n = (addr - 0x20100400u) / 64;
    uint32_t *reg = s->iip_video->window[n];
    reg[(addr & 63) / 4] = value;
    if ((addr & 63) == 40 && (s->iip_video->dumps++ < 16 ||
         (s->engine_regs[4] & 0x80 && (n == 3 || n == 1) && s->iip_video->slot_log < 32))) {
        fprintf(stderr, "Z50_IIP_VIDEO_WINDOW n=%u ctrl=%08x pitch=%x/%x size=%08x base=%08x uv=%08x\n",
                n, reg[0], reg[4], reg[5], reg[8], reg[9], reg[10]);
    }
}

static bool z50_iip_readout(Z50LabState *s, unsigned width, unsigned *top, unsigned *count,
                            Z50IipColumns *columns)
{
    unsigned start = s->v6.sensor_window_y0, rows = s->v6.sensor_window_rows;
    *columns = (Z50IipColumns){0, 1, 1};
    (void)width;
#ifdef Z50_ISP_RESIZER_WORDS
    if (width >= 3000 && (rows == 3174 || rows == 3780)) {
        /* C2.60: observe the programmed T2 and the matching ISP geometry.
         * ISP offsets are half-resolution. Never fit all 3780 wire rows
         * into the active 3728-row scene. */
        uint32_t cfg[8];
        const uint32_t *t = s->v6.isp_resizer_regs;
        unsigned in = t[0x178/4] >> 16, out = t[0x1d4/4] & 65535;
        unsigned num = t[0x1e8/4] & 65535, den = (t[0x1ec/4] >> 1) & 32767;
        cpu_physical_memory_read(0xc18fa850u, cfg, sizeof(cfg));
        for (unsigned i = 0; i < 8; ++i) { cfg[i] = ldl_le_p(cfg+i); }
        /* S196: the software table is restored before EndMovieRec. A
         * submitted movie frame still uses the programmed T2/IMP geometry.
         * Only reuse a previously validated row within this recording,
         * during the exact transition to the stock preview table. Never
         * infer a new frame, its addresses or its geometry from a slot. */
        static const uint32_t preview[8] = {4000,2268,6,8,3976,2236,3976,2236};
        Z50IipVideo *v = s->iip_video;
        /* WI 4096 reads the W2 or Guard source at the measured IMP origin.
         * It can test an enlarged output, never extra sensor detail. */
        bool wide = (width == 4096 || width == 4128 || width == 4176 || width == 4224) && rows == 3780;
        bool drain = v->recording && (width == 3840 || wide) && rows == 3780 &&
                     (out == 2688 || out == 2816) && v->movie_row[1] == out &&
                     !memcmp(cfg, preview, sizeof(cfg));
        if (drain) { memcpy(cfg, v->movie_row, sizeof(cfg)); }
        /* Validate the 16-slot donor against the native serializer. The
         * 4/3 geometry is an experiment, not a measured ISP timing model. */
        unsigned iw = t[0x170/4] & 65535, ow = t[0x170/4] >> 16;
        unsigned x = 2*cfg[2], y = 2*cfg[3];
        bool imp = rows == 3780;
        bool ready = !imp || (s->v6.imp_model &&
            z50_imp_movie_origin(s->v6.imp[0].regs, s->v6.imp[1].regs, cfg, &x, &y));
        bool donor_crop = (cfg[2] == 5 && cfg[4] == 4180 && x == 10) ||
                          (width == 4176 && cfg[2] == 3 && cfg[4] == 4188 && x == 6);
        bool donor = ow == 4200 && t[0x174/4] == 0x90810 && in == 3780 &&
                     out == 2816 && num == 4 && den == 3 && start == 26 &&
                     donor_crop && cfg[3] == 8 && cfg[5] == 2792 && y == 6 && (wide || width == 3840);
        bool base = ow == 4000 && (t[0x174/4] & 255) == 14;
        bool valid = ready && iw == 5600 && (base || donor) &&
                     in == rows && cfg[0] == ow && cfg[1] == out &&
                     cfg[2] <= ow/2 && cfg[4] <= ow-2*cfg[2] &&
                     (donor || (wide ? (cfg[3] == 8 && cfg[5] == 2656 && y == 4 && out == 2688 &&
                              ((cfg[2] == 5 && cfg[4] == 3980 && x == 10) ||
                               (cfg[2] == 3 && cfg[4] == 3988 && x == 6)))
                           : cfg[4] >= width)) &&
                     cfg[6] == cfg[4] &&
                     cfg[5] == cfg[7] && cfg[3] <= 8 && cfg[5] <= out && cfg[5] + 2*cfg[3] <= out &&
                     z50_readout_window(start, rows, num, den, y/2, cfg[5], imp ? 2 : 0, top, count);
        if (valid) { *columns = (Z50IipColumns){x, cfg[4], ow}; }
        if (v->recording && (width == 3840 || wide)) {
            if (valid && imp && !drain) {
                memcpy(v->movie_row, cfg, sizeof(cfg));
            } else if (!valid || !imp) {
                memset(v->movie_row, 0, sizeof(v->movie_row));
            }
            if (drain) {
                fprintf(stderr, "Z50_IIP_MOVIE_DRAIN seq=%u height=%u valid=%u\n",
                        s->ppc_frame_seq, cfg[5], valid);
            }
        }
        if (s->iip_video->crop_log++ < 10) {
            if (imp) {
                fprintf(stderr, "Z50_IIP_IMP ready=%u origin=%u/%u rect=%08x/%08x other=%08x/%08x\n",
                        ready, x, y, s->v6.imp[0].regs[0x400/4], s->v6.imp[0].regs[0x40c/4],
                        s->v6.imp[1].regs[0x400/4], s->v6.imp[1].regs[0x40c/4]);
            }
            fprintf(stderr, "Z50_IIP_CROP sensor=%u+%u T2=%u/%u in=%u out=%u ISP=%u/%u/%u/%u valid=%u T1=%u/%u cycle=%u offX=%u width=%u\n",
                    start, rows, num, den, in, out, cfg[0], cfg[1], cfg[3], cfg[5], valid,
                    iw, ow, t[0x174/4] & 255, cfg[2], cfg[4]);
        }
        return valid;
    }
#endif
    return z50_readout_span(start, rows, top, count);
}

/* S190, WI C2 25p only. DSC_0298/0299: changing the quarter/eighth
 * dimensions moves the lower noise band from row 2188 to 2549.
 * A fitted 12-line margin before the final scaler predicts 2188/2548.
 * Do not extrapolate to other offsets, modes or pool capacities. */
static bool z50_iip_noise_start(unsigned *start)
{
    uint32_t a, b, q, e;
    cpu_physical_memory_read(0x10125c4c, &a, 4);
    cpu_physical_memory_read(0x10126068, &b, 4);
    uint32_t table = ldl_le_p(&a);
    if (table != ldl_le_p(&b) || (table != 0x11369084 && table != 0xd038e800)) {
        return false;
    }
    cpu_physical_memory_read(table + 0x64, &q, 4);
    cpu_physical_memory_read(table + 0xdc, &e, 4);
    q = ldl_le_p(&q);
    e = ldl_le_p(&e);
    if ((q & 65535) != 1000 || (e & 65535) != 500) { return false; }
    q >>= 16;
    e >>= 16;
    if (!((q == 567 && e == 284) || (q == 660 && e == 330))) { return false; }
    *start = ((MIN(q * 4, e * 8) - 12) * 2560 + 1320) / 2640;
    return true;
}

static void z50_iip_video_row(Z50LabState *s, unsigned ch, unsigned row, const uint32_t *cfg)
{
    Z50IipVideo *v = s->iip_video;
    if (!v->recording) { z50_iip_video_mode(s); }
    if (!(s->engine_regs[4] & 0x80)) { return; }
    if (ch == 1) { z50_iip_probe(s, cfg); }
    bool submitted = ch == 2;
    if (!submitted && (v->row_log++ < 64 || !(s->ppc_frame_seq % 60))) {
        fprintf(stderr, "Z50_IIP_VIDEO_ROW seq=%u ch=%u row=%u mask=%x slots=%x/%x/%x/%x/%x/%x/%x/%x/%x sensor=%u+%u raw=%08x/%08x\n",
                s->ppc_frame_seq, ch, row, cfg[6], cfg[16], cfg[17], cfg[18], cfg[19],
                cfg[20], cfg[21], cfg[22], cfg[23], cfg[24], s->v6.sensor_window_y0,
                s->v6.sensor_window_rows, s->v6.raw_win_xy, s->v6.raw_win_wh);
    }
    for (unsigned n = 0; n < 9; ++n) {
        /* A rescanned row is not a new picture. WI queues four slots in
         * order, later reads triples in 2,0,1 order (ctts = 3003,0,0).
         * Keep one source index per submitted picture, including wrap. */
        const uint32_t *w = v->window[n];
        uint32_t y = cfg[16 + n], pitch = w[4] & 0x1ffff;
        unsigned width = w[8] & 0x7fff, height = (w[8] >> 16) & 0x3fff;
        /* WI 101271c4: UHD descriptor +0x0e is the horizontal byte
         * offset, +0x14/+0x18 are the two allocation bases. Both
         * encoder addresses advance by 128, inside the 3984-byte pitch.
         * Require the complete slot-1 layout before applying the offset. */
        bool uhd = n == 1 && width == 3840 && pitch == 3984 &&
                   (height == 2160 || height == 2560);
        /* S228 camera step 4096p (s228_wide.py): pitch 4096, x origin 0,
         * UV at pitch*(h+20). Same source as lab-guard-4096, no 128 offset. */
        bool flat = n == 1 && width == 4096 && height == 2736 && pitch == 4096 &&
                    (w[5] & 0x1ffff) == pitch;
        if (flat) { uhd = true; }
        if (n == 1 && !flat && (width == 4096 || width == 4128 || width == 4176 || width == 4224)) {
            /* Preserve WI's 128-byte origin and the extra 16-byte tail.
             * Reject mismatched submissions before any pixel writes. */
            /* WI width controls rescale the same validated IMP source.
             * Only the output planes shrink. Keep both pitch checks. */
            bool short_test = width == 4176 && (height == 2176 || height == 1984);
            bool mb256 = width == 4096 && height == 2688;
            if ((!short_test && !mb256 && height != (width == 4096 ? 2736 : width / 3 * 2)) ||
                pitch != width + 144 || (w[5] & 0x1ffff) != pitch) {
                continue;
            }
            uhd = true;
        }
        /* The first WI UHD bank is programmed before REC. Count its
         * four row scans once, then continue with explicit slot writes. */
        /* S222: on a new take WI can queue the first bank before IMP
         * has installed the new crop. Retry that exact Y on its first
         * channel-0 scan, not on an AVC request or a later ring lap. */
        bool restart = v->epoch_guard && v->after_avc_stop && n == 1 &&
                       row < 4 && width == 4176 && uhd;
        bool retry = restart && ch == 0 && y && v->deferred_y[row] == y &&
                     s->ppc_frame_seq - v->deferred_seq[row] < 8;
        /* A slot write carries only that slot's address. In particular,
         * WI writes slot 3 between a deferred slot 1 and its CH0 scan.
         * Only a new slot 1 write or the full scan consumes the retry. */
        if (n == 1 && row < 4 && ((submitted && y) || ch == 0)) {
            v->deferred_y[row] = 0;
        }
        bool preload = uhd && !v->uhd_written && ch == 0 &&
                       row < 4 && row == v->serial[n];
        if (!submitted && !preload && !retry && (uhd || v->serial[n])) { continue; }
        if (uhd) {
            if (w[10] != ((pitch * (height + 20) + 255u) & ~255u) ||
                y < 0x80000000u || (y & 1023) || y > UINT32_MAX - 128u) { continue; }
            if (!flat) { y += 128; }
        }
        if (!(cfg[6] & (1u << n)) || !(w[0] & 1) ||
            y < 0x80000000 || (y & 127) || width < 2 || height < 2 ||
            ((width | height) & 1) || width > 8192 || height > 8192 ||
            pitch < width || pitch > 8192 || (w[5] & 0x1ffff) != pitch ||
            w[10] < pitch * height || w[10] > UINT32_MAX - y ||
            !z50_copy_ram_range(y, pitch * height) ||
            !z50_copy_ram_range(y + w[10], pitch * (height / 2))) { continue; }
        /* S112 sensor modes 13 and 15 both cover 3174 physical rows.
         * Sensor row 32 corresponds to the start of the active image.
         * A missing sensor packet cannot establish a valid crop. */
        unsigned rows = s->v6.sensor_window_rows;
        unsigned top = 0, count = 0;
        Z50IipColumns columns;
        if (!z50_iip_readout(s, width, &top, &count, &columns)) {
            if (restart && submitted) {
                v->deferred_y[row] = cfg[17];
                v->deferred_seq[row] = s->ppc_frame_seq;
                fprintf(stderr, "Z50_IIP_DEFER seq=%u row=%u y=%08x\n",
                        s->ppc_frame_seq, row, y);
            }
            continue;
        }
        unsigned noise_start = 0;
        if (v->phase_band && uhd) {
            unsigned first;
            if (height != 2560 || rows != 3780 || top != 16 || count != 3696 ||
                columns.left != 12 || columns.span != 3976 ||
                !z50_iip_noise_start(&first) || first != 2548) {
                fprintf(stderr, "Z50_IIP_NOISE_ERROR phase calibration outside C2\n");
                continue;
            }
        }
        if (v->pyramid_noise && uhd) {
            if (height != 2560 || rows != 3780 || top != 16 || count != 3696 ||
                !z50_iip_noise_start(&noise_start)) {
                fprintf(stderr, "Z50_IIP_NOISE_ERROR unsupported geometry or pyramid\n");
                continue;
            }
        }
        bool replaced = false;
        if (retry) {
            fprintf(stderr, "Z50_IIP_RESCAN seq=%u row=%u y=%08x\n",
                    s->ppc_frame_seq, row, y);
        }
        if (submitted || retry) {
            if (uhd) { v->uhd_written = true; }
            for (unsigned i = 0; i < MIN(v->next, ARRAY_SIZE(v->pending)); ++i) {
                Z50IipPicture *old = &v->pending[(v->next - 1 - i) % ARRAY_SIZE(v->pending)];
                if ((old->submitted || uhd) && old->win == n && old->y == y) {
                    replaced = !old->reads;
                    if (replaced && n == 1 && v->epoch_guard) {
                        fprintf(stderr, "Z50_IIP_OVERWRITE seq=%u old=%u order=%u prev=%u y=%08x\n",
                                s->ppc_frame_seq, old->seq, v->serial[n], old->source, y);
                    }
                    break;
                }
            }
        }
        Z50IipPicture *p = &v->pending[v->next++ % ARRAY_SIZE(v->pending)];
        *p = (Z50IipPicture){ y, y + w[10], pitch, width, height, s->ppc_frame_seq, n,
                             top, count, rows, s->v6.raw_win_xy, s->v6.raw_win_wh, submitted || retry,
                             (submitted || retry || preload) ? v->serial[n]++ : s->ppc_frame_seq, 0, replaced,
                             noise_start, columns };
    }
}

/* WI writes four descriptors as a bank. An encoder-bound slot may already
 * have been replaced by the time the LV clock scans that row. Like the
 * encoder-only sweep in expeed6_iip.c:168-173, retain submitted destinations
 * independently of the IRQ cursor. Never infer addresses from the encoder. */
static void z50_iip_video_submit(Z50LabState *s, unsigned row, unsigned slot, uint32_t y)
{
    Z50IipVideo *v = s->iip_video;
    if (slot >= 9 || !y || !(s->engine_regs[4] & 0x80)) { return; }
    uint32_t cfg[25] = {0};
    cfg[6] = (s->image_command_config[0][6] | s->image_command_config[1][6]) & (1u << slot);
    cfg[16 + slot] = y;
    if ((slot == 3 || (slot == 1 && ((v->window[slot][4] & 0x1ffff) == 3984 ||
                                     (v->window[slot][4] & 0x1ffff) == 4240 ||
                                     (v->window[slot][4] & 0x1ffff) == 4272 ||
                                     (v->window[slot][4] & 0x1ffff) == 4320 ||
                                     (v->window[slot][4] & 0x1ffff) == 4368))) &&
        v->slot_log++ < (v->epoch_guard ? 16384u : 192u)) {
        fprintf(stderr, "Z50_IIP_VIDEO_SLOT seq=%u row=%u slot=%u mask=%x y=%08x delta=%08x\n",
                s->ppc_frame_seq, row, slot, cfg[6], y, v->window[slot][10]);
    }
    z50_iip_video_row(s, 2, row, cfg);
}

/* Interpolate each Bayer sub-lattice at the same physical pixel centre.
 * Keep RGGB phase across odd source offsets, average the two green sites
 * and subsample chroma from four independent luma samples. */
typedef struct Z50IipAxis {
    unsigned a[2], b[2], frac[2];
} Z50IipAxis;

static Z50IipAxis z50_iip_center(unsigned src, int center)
{
    Z50IipAxis u;
    for (unsigned k = 0; k < 2; ++k) {
        unsigned pos = MAX(0, center - (int)k * 128);
        u.a[k] = MIN(src - 2, (pos >> 8) * 2) + k;
        u.b[k] = MIN(src - 2 + k, u.a[k] + 2);
        u.frac[k] = pos & 255;
    }
    return u;
}

static Z50IipAxis z50_iip_axis(unsigned i, unsigned size, unsigned src,
                               unsigned start, unsigned span, unsigned full)
{
    int center = (int)(((uint64_t)start * 2 * size + (2 * i + 1) * span)
                        * src * 64 / ((uint64_t)size * full)) - 64;
    return z50_iip_center(src, center);
}

/* WI grid edges are in Q8 coordinates of the decimated readout. Map
 * output pixel centres into the supplied full-field RGGB sub-lattices.
 * Width/height are bounded by the caller, intermediate values fit u64. */
static void z50_iip_grid_axis(Z50IipAxis *out, unsigned n, unsigned tile, unsigned src,
                              unsigned start, unsigned span, unsigned full,
                              unsigned active, unsigned lo, unsigned hi)
{
    uint64_t den = (uint64_t)tile * 512 * active;
    for (unsigned i = 0; i < n; ++i) {
        uint64_t q = (uint64_t)lo * 2 * tile + (2*i+1) * (hi-lo);
        int center = (int)(((start * den + q * span) * src * 128) / (den * full)) - 64;
        out[i] = z50_iip_center(src, center);
    }
}

/* WI 0x11dbfff4 graph nodes 3->4->5->6->7. Unit 0x2d (block
 * 0x900) uses 40-byte tiles as in qemu-expeed 663416a iip_model.c:
 * 271-364. This mode accepts only separable, positive, bounded grids.
 * Validate the complete table including coded padding before either DMA.
 * Read the active command at consumption, as for deferred plane writes. */
static bool z50_iip_grid_axes(Z50LabState *s, const Z50IipPicture *p,
                              Z50IipAxis *xs, Z50IipAxis *ys)
{
    uint32_t u[22], list = s->iip_video->lists[8];
    unsigned aw = s->v6.sensor_active_width, ah = p->sensor_rows;
    if (p->win != 3 || !aw || aw > 8192 || !ah || ah > 8192 ||
        !z50_iip_unit_words(list, u)) { return false; }
    uint32_t addr = u[21];
    unsigned cols = u[20] & 65535, rows = u[20] >> 16;
    if (!cols || !rows || cols > 256 || rows > 256 ||
        addr < 0x80000000u || (addr & 3) ||
        !z50_copy_ram_range(addr, (uint64_t)cols*rows*40)) { return false; }
    g_autofree uint32_t *tiles = g_new(uint32_t, cols*rows*10);
    cpu_physical_memory_read(addr, tiles, cols*rows*40);
    for (unsigned i = 0; i < cols*rows*10; ++i) { tiles[i] = ldl_le_p(tiles+i); }
    unsigned width = 0, height = 0;
    for (unsigned y = 0; y < rows; ++y) {
        const uint32_t *left = tiles + y*cols*10;
        for (unsigned x = 0; x < cols; ++x) {
            const uint32_t *top = tiles + x*10, *e = left + x*10;
            unsigned lw = e[8] & 15, lh = (e[8] >> 8) & 15;
            if (lw < 2 || lw > 8 || lh < 2 || lh > 8 ||
                e[0] != e[4] || e[2] != e[6] || e[1] != e[3] || e[5] != e[7] ||
                e[0] >= e[2] || e[1] >= e[5] || e[2] > aw*256 || e[5] > ah*256 ||
                e[0] != top[0] || e[2] != top[2] || e[1] != left[1] || e[5] != left[5] ||
                lw != (top[8] & 15) || lh != ((left[8] >> 8) & 15)) { return false; }
            if (y == 0) {
                unsigned tile = 1u << lw;
                if (width < p->width) {
                    z50_iip_grid_axis(xs+width, MIN(tile, p->width-width), tile, s->frame_video_w,
                                      p->columns.left, p->columns.span, p->columns.full,
                                      aw, e[0], e[2]);
                }
                width += tile;
            }
            if (x == 0) {
                unsigned tile = 1u << lh;
                if (height < p->height) {
                    z50_iip_grid_axis(ys+height, MIN(tile, p->height-height), tile, s->frame_video_h,
                                      p->top, p->rows, 3728, ah, e[1], e[5]);
                }
                height += tile;
            }
        }
    }
    if (width < p->width || height < p->height) { return false; }
    const uint32_t *last = tiles + (cols*rows-1)*10;
    fprintf(stderr, "Z50_IIP_VIDEO_GRID order=%u list=%08x addr=%08x tiles=%ux%u grid=%ux%u dst=%ux%u active=%ux%u first_q8=%u/%u last_q8=%u/%u separable=1 deferred=1\n",
            p->source, list, addr, cols, rows, width, height, p->width, p->height, aw, ah,
            tiles[0], tiles[1], last[6], last[7]);
    return true;
}

static inline unsigned z50_iip_sample(const uint8_t *a, const uint8_t *b,
                                       const Z50IipAxis *x, unsigned k, unsigned fy)
{
    unsigned l = x->a[k] * 2, r = x->b[k] * 2, fx = x->frac[k];
    unsigned p = (lduw_le_p(a+l) & 4095) * (256-fx) + (lduw_le_p(a+r) & 4095) * fx;
    unsigned q = (lduw_le_p(b+l) & 4095) * (256-fx) + (lduw_le_p(b+r) & 4095) * fx;
    return (p * (256-fy) + q * fy + 32768) >> 16;
}

/* Difference between 567/284 and 660/330 from paired static takes
 * 0298/0299 and 0300/0301, expressed in full-range luma codes.
 * Interpolation in unobserved tones (notably 25..105) is speculative.
 * Fade toward clipping. Input and output here are studio range. */
static int z50_iip_luma_delta(unsigned y)
{
    static const int knots[][2] = {
        {0, 0}, {5, -3}, {15, -6}, {25, -13}, {105, 28}, {125, 37},
        {145, 43}, {175, 47}, {195, 46}, {215, 41}, {255, 0}
    };
    int x = ((int)y - 16) * 255 / 219;
    for (unsigned i = 1; i < ARRAY_SIZE(knots); ++i) {
        const int *a = knots[i-1], *b = knots[i];
        if (x <= b[0]) {
            int delta = a[1] + (b[1]-a[1]) * (x-a[0]) / (b[0]-a[0]);
            return (delta * 219 + (delta < 0 ? -127 : 127)) / 255;
        }
    }
    return 0;
}

/* Phenomenological residuals in luma, before x264. A deterministic
 * mix of fixed hot pixels and changing specks, not a denoising filter.
 * Equal seeds for A/B clips. No noise in the default geometry test. */
static void z50_iip_noise(const Z50IipPicture *p, uint8_t *y, bool luma)
{
    uint32_t fixed = 0x97a45b01u, moving = 0xa2f37badu ^ (p->source * 0x9e3779b9u);
    int lut[256] = {0};
    if (luma) {
        for (unsigned i = 16; i <= 235; ++i) { lut[i] = z50_iip_luma_delta(i); }
    }
    for (unsigned j = 0; j < p->height; ++j) {
        unsigned threshold = j < p->noise_start ? 10 : 68;
        int blend = (int)j - (int)p->noise_start + (p->noise_start == 2188 ? 8 : 10);
        blend = blend < 0 ? 0 : blend > 12 ? 12 : blend;
        for (unsigned i = 0; i < p->width; ++i, ++y) {
            fixed = 1664525u * fixed + 1013904223u;
            moving ^= moving << 13;
            moving ^= moving >> 17;
            moving ^= moving << 5;
            int value = *y + (int)((moving >> 8) & 15) - (int)((moving >> 16) & 15);
            if (luma) { value += lut[*y] * blend / 12; }
            if ((!luma || *y < 100) &&
                ((fixed >> 16) < threshold / 2 || (moving >> 16) < threshold / 2)) {
                value += 76 + (fixed & 31);
            }
            *y = value < 16 ? 16 : value > 235 ? 235 : value;
        }
    }
    if (luma) { fprintf(stderr, "Z50_IIP_LUMA order=%u synthetic=1\n", p->source); }
    fprintf(stderr, "Z50_IIP_NOISE order=%u first=%u rows=%u synthetic=1\n",
            p->source, p->noise_start, p->height - p->noise_start);
}

/* Measured luma residual for a flat field near full-range Y=92. Apply
 * in display order, before x264. Chroma and the unobserved high frequency
 * texture within each 80-column bin are outside this calibration. */
static void z50_iip_phase_band(const Z50IipVideo *v, unsigned order, uint8_t *y)
{
    unsigned phase = order % 3;
    for (unsigned j = 0; j < 32; ++j) {
        uint8_t *line = y + (2528 + j) * 3840;
        for (unsigned b = 0; b < 48; ++b) {
            int value = v->delta_y[phase][j][b] * 219;
            int delta = (value + (value < 0 ? -127 : 127)) / 255;
            for (unsigned k = 0; k < 80; ++k, ++line) {
                *line = CLAMP((int)*line + delta, 16, 235);
            }
        }
    }
    fprintf(stderr, "Z50_IIP_PHASE order=%u phase=%u first=2528 rows=32 synthetic=1\n",
            order, phase);
}

static bool z50_iip_render(Z50LabState *s, const Z50IipPicture *p, uint8_t *y, uint8_t *uv)
{
    const uint8_t *tone = s->iip_video->tone;
    unsigned step = s->frame_video_stride;
    const uint8_t *src = (const uint8_t *)s->frame_video + 32 +
        (size_t)(p->source % s->frame_video_frames) * step * s->frame_video_h;
    g_autofree Z50IipAxis *xs = g_new(Z50IipAxis, p->width);
    g_autofree Z50IipAxis *ys = NULL;
    g_autofree int *cb = g_new0(int, p->width);
    if (s->iip_video->grid) {
        ys = g_new(Z50IipAxis, p->height);
        if (!z50_iip_grid_axes(s, p, xs, ys)) { return false; }
    } else {
        for (unsigned i = 0; i < p->width; ++i) {
            xs[i] = z50_iip_axis(i, p->width, s->frame_video_w,
                                 p->columns.left, p->columns.span, p->columns.full);
        }
    }
    for (unsigned j = 0; j < p->height; ++j) {
        Z50IipAxis v = ys ? ys[j] : z50_iip_axis(j, p->height, s->frame_video_h, p->top, p->rows, 3728);
        const uint8_t *a = src + (size_t)v.a[0] * step, *b = src + (size_t)v.b[0] * step;
        const uint8_t *c = src + (size_t)v.a[1] * step, *d = src + (size_t)v.b[1] * step;
        for (unsigned i = 0; i < p->width; ++i) {
            const Z50IipAxis *x = &xs[i];
            int red = tone[z50_iip_sample(a, b, x, 0, v.frac[0])];
            int green = tone[(z50_iip_sample(a, b, x, 1, v.frac[0]) +
                              z50_iip_sample(c, d, x, 0, v.frac[1]) + 1) >> 1];
            int blue = tone[z50_iip_sample(c, d, x, 1, v.frac[1])];
            y[j*p->width+i] = 16 + ((47*red + 157*green + 16*blue + 128) >> 8);
            unsigned k = i & ~1u;
            cb[k] += -26*red - 86*green + 112*blue;
            cb[k+1] += 112*red - 102*green - 10*blue;
            if (i & j & 1) {
                uv[(j/2)*p->width + k] = (131584 + cb[k]) >> 10;
                uv[(j/2)*p->width + k+1] = (131584 + cb[k+1]) >> 10;
                cb[k] = cb[k+1] = 0;
            }
        }
    }
    if (p->noise_start) { z50_iip_noise(p, y, s->iip_video->pyramid_luma); }
    if (s->iip_video->phase_band) {
        if (p->width != 3840 || p->height != 2560 || p->win != 1 ||
            p->top != 16 || p->rows != 3696 || p->sensor_rows != 3780) {
            return false;
        }
        z50_iip_phase_band(s->iip_video, p->source, y);
    }
    /* Outside the supplied scene no texture is known. Blank the overlapping
     * 4:2:0 pair instead of extending the last Bayer sample as valid detail. */
    if (p->top + p->rows > Z50_SCENE_ROWS) {
        unsigned first = ((Z50_SCENE_ROWS - p->top) * p->height / p->rows) & ~1u;
        unsigned pixels = (p->height - first) * p->width;
        memset(y + first*p->width, 16, pixels);
        memset(uv + first/2*p->width, 128, pixels/2);
        fprintf(stderr, "Z50_IIP_BLANK order=%u first=%u rows=%u synthetic=1\n",
                p->source, first, p->height - first);
    }
    return true;
}

static void z50_iip_plane(uint32_t base, unsigned pitch, unsigned w, unsigned h, const uint8_t *buf)
{
    if (pitch == w) {
        cpu_physical_memory_write(base, buf, (size_t)w * h);
    } else {
        for (unsigned j = 0; j < h; j++) {
            cpu_physical_memory_write(base + j * pitch, buf + j * w, w);
        }
    }
}

/* Newest submission wins, even if its geometry subsequently fails validation. */
static inline Z50IipPicture *z50_iip_latest(Z50IipVideo *v, uint32_t y)
{
    for (unsigned i = 0; i < MIN(v->next, ARRAY_SIZE(v->pending)); i++) {
        Z50IipPicture *p = &v->pending[(v->next - 1 - i) % ARRAY_SIZE(v->pending)];
        if (p->y == y) { return p; }
    }
    return NULL;
}

static inline bool z50_iip_check_input(Z50LabState *s, uint32_t y, uint32_t uv,
                                       unsigned width, unsigned height, unsigned pitch)
{
    Z50IipVideo *v = s->iip_video;
    if (!v) { return true; }
    Z50IipPicture *p = z50_iip_latest(v, y);
    if (p) {
        if (uv != p->uv || pitch != p->pitch || width > p->width ||
            height > p->height || !width || !height) {
            fprintf(stderr, "Z50_IIP_VIDEO_STALE seq=%u win=%u y=%08x uv=%08x pitch=%u size=%ux%u\n",
                    p->seq, p->win, y, p->uv, p->pitch, p->width, p->height);
            goto miss;
        }
        if (!p->reads) {
            size_t plane = (size_t)p->width * p->height;
            g_autofree uint8_t *buf = g_malloc(plane + plane / 2);
            if (!z50_iip_render(s, p, buf, buf + plane)) {
                fprintf(stderr, "Z50_IIP_VIDEO_GRID_ERROR order=%u list=%08x win=%u invalid_or_unsupported=1\n",
                        p->source, v->lists[8], p->win);
                return false;
            }
            z50_iip_plane(y, pitch, p->width, p->height, buf);
            z50_iip_plane(uv, pitch, p->width, p->height / 2, buf + plane);
        }
        v->after_avc_stop = false;
        fprintf(stderr, "Z50_IIP_VIDEO_DMA n=%u seq=%u input=%u win=%u y=%08x uv=%08x size=%ux%u pitch=%u top=%u rows=%u sensor=%u raw=%08x/%08x deferred=1 submitted=%u order=%u age=%u repeat=%u replaced_unread=%u\n",
                ++v->copied, p->seq, p->source % s->frame_video_frames, p->win, y, uv, p->width,
                p->height, pitch, p->top, p->rows, p->sensor_rows, p->raw_xy, p->raw_wh, p->submitted,
                p->source, s->ppc_frame_seq-p->seq, p->reads++, p->replaced_unread);
        return true;
    }
miss:
    fprintf(stderr, "Z50_IIP_VIDEO_MISS n=%u candidates=%u y=%08x uv=%08x size=%ux%u pitch=%u\n",
            ++v->misses, v->next, y, uv, width, height, pitch);
    return false;
}

#endif
