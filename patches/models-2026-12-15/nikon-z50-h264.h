/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * Nikon Z50 (EXPEED 6) H.264 encoder model at 0x24070000 (GIC IRQ 110).
 *
 * Register protocol ported from abaeyens/qemu-expeed (expeed6_h264.c, GPL-2.0+,
 * Copyright (c) 2026 Arne Baeyens) and verified against Z50 C2.60 driver:
 *   - IRQ 110 (0x6e): handler 0x102bed12 reads 0xC28, acks via 0xC30, mask 0xC24
 *   - Frame input descriptors: 0x438 index, 0x43C address (even=Y, odd=UV)
 *   - Bitstream banks: 0x470/0x474 (fallback 0x490/0x498), sizes 0x494/0x49C
 *   - NAL rings: 0x4B0/0x4B4, sizes 0x4C4/0x4C8, 8-byte entries {addr, len24, type<<3|len_hi}
 *   - Coded geometry: 0xE00 = 0x8000|W, 0xE04 = H, 0xC80 = MBs, 0xD08 = (h_mb-1)<<8|(w_mb-1)
 *   - Start/enable: 0x454=1/2, 0x440 bit 0; stop: 0xC00=0x2000 -> status bit 15, 0x4AC=off
 *
 * Z50 Open Gate & Video enhancements (opt-in Z50_H264_MODEL=1):
 *   - Dynamic SPS/PPS/slice geometry from 0xE00/0xE04 (1080p, 4K, 3840x2560 OG, 5K, etc.)
 *   - Exact SPS frame_cropping_flag for non-16-aligned dimensions (1080, 1380, etc.)
 *   - Bank-1 fallback 0x498 (prevents 4K/Open Gate bank wrap corruption)
 *   - Bank-safe bitstream fallback (I_PCM when bank fits; valid I_16x16_2_0_0 if tiny bank)
 *   - Optional Z50_H264_ALL_INTRA=1 to encode moving virtual-sensor frames on every tick
 *   - Optional Z50_H264_X264=1 to encode continuous NV12 input using host libx264
 *   - EXPEED 6 hardware budget telemetry (1.31M MB/s silicon ceiling & >3840 width warning)
 *
 * Note: Emulated host encoding validates firmware register setup, ring/bank/IRQ/muxer
 * contracts and produces playable MOV/MP4 files; it does NOT prove physical silicon
 * throughput or real-camera stability.
 */
#ifndef NIKON_Z50_H264_H
#define NIKON_Z50_H264_H
#include <math.h>
#ifdef Z50_HAVE_X264
#include <x264.h>
#endif

#define Z50_H264_BASE     0x24070000u
#define Z50_H264_SIZE     0x1000u
#define Z50_H264_GIC_IRQ  110u

#define Z50_H264_STATUS   0x0c28u
#define Z50_H264_ACK      0x0c30u
#define Z50_H264_IRQ_EN   0x0c24u
#define Z50_H264_ENABLE   0x0454u
#define Z50_H264_CMD      0x0c00u
#define Z50_H264_ST_SYNC  0x0080u

/* Camera-measured Z50 EXPEED 6 H.264 ceiling (mv10/apps/enctest2 [CAM]) */
#define Z50_H264_MAX_MBS_PER_SEC_SILICON 1310000u
#define Z50_H264_MAX_MBS_PER_SEC_L51      983040u

typedef struct Z50H264State {
    bool enabled;
    bool encode;
    bool all_intra;
    uint32_t reg[Z50_H264_SIZE / 4];
    uint32_t status;
    QEMUTimer *sync_timer;
    int64_t frame_ns;
    bool oneshot;
    bool stream_model;
    bool continuous;
    bool use_x264, encoder_failed;
    bool uhd25, uhd30, uhd40;
#ifdef Z50_HAVE_X264
    x264_t *encoder;
    uint32_t encoder_w, encoder_h, encoder_gop;
#endif
    bool flow_control;
    bool serial_banks;
    bool trace_picture_clock;
    bool waiting_input;
    bool wait_iip;
    bool wi_pace_bank;
    int64_t wi_bank_deadline;
    int64_t iip_deadline;
    uint32_t wait_y, wait_uv;
    uint32_t input_mask[2];
    unsigned stalls;
    bool drain_group;
    const uint8_t *preview;
    uint32_t preview_w, preview_h, preview_stride, preview_count;
    uint8_t preview_tone[4096];
    bool sync_only;
    bool ending;
    uint32_t frames;
    uint32_t bank_off, ring_off;
    uint32_t bank_b, ring_b;
    uint32_t in_addr[64];
    uint32_t coded_w, coded_h;
    uint32_t w_mb, h_mb;
} Z50H264State;

typedef struct Z50H264Nal {
    uint32_t off, len;
    uint8_t type;
} Z50H264Nal;

typedef struct Z50H264Bits {
    GByteArray *b;
    uint32_t acc;
    int n;
} Z50H264Bits;

static void z50_h264_u(Z50H264Bits *w, uint32_t v, int bits)
{
    for (int i = bits - 1; i >= 0; i--) {
        w->acc = (w->acc << 1) | ((v >> i) & 1u);
        if (++w->n == 8) {
            uint8_t c = (uint8_t)w->acc;
            g_byte_array_append(w->b, &c, 1);
            w->acc = 0;
            w->n = 0;
        }
    }
}

static void z50_h264_ue(Z50H264Bits *w, uint32_t v)
{
    uint64_t x = (uint64_t)v + 1u;
    int len = 0;
    while ((x >> len) > 1u) {
        len++;
    }
    z50_h264_u(w, 0, len);
    z50_h264_u(w, (uint32_t)x, len + 1);
}

static void z50_h264_se(Z50H264Bits *w, int32_t v)
{
    z50_h264_ue(w, v <= 0 ? (uint32_t)(-2 * v) : (uint32_t)(2 * v - 1));
}

static void z50_h264_align_zero(Z50H264Bits *w)
{
    while (w->n) {
        z50_h264_u(w, 0, 1);
    }
}

static void z50_h264_trailing(Z50H264Bits *w)
{
    z50_h264_u(w, 1, 1);
    z50_h264_align_zero(w);
}

static void z50_h264_nal(GByteArray *out, uint8_t header, const GByteArray *rbsp)
{
    static const uint8_t sc[4] = { 0, 0, 0, 1 };
    g_byte_array_append(out, sc, 4);
    g_byte_array_append(out, &header, 1);
    int zeros = 0;
    for (guint i = 0; i < rbsp->len; i++) {
        uint8_t c = rbsp->data[i];
        if (zeros >= 2 && c <= 3) {
            static const uint8_t ep = 3;
            g_byte_array_append(out, &ep, 1);
            zeros = 0;
        }
        g_byte_array_append(out, &c, 1);
        zeros = c ? 0 : zeros + 1;
    }
}

static void z50_h264_resolve_geometry(Z50H264State *h, uint32_t *out_w, uint32_t *out_h,
                                      uint32_t *out_w_mb, uint32_t *out_h_mb)
{
    uint32_t w = h->reg[0x0e00u / 4] & 0x7fffu;
    uint32_t ht = h->reg[0x0e04u / 4] & 0x7fffu;
    if (w < 64u || w > 8192u) {
        w = 1920u;
    }
    if (ht < 64u || ht > 8192u) {
        ht = 1080u;
    }
    uint32_t w_mb = (w + 15u) / 16u;
    uint32_t h_mb = (ht + 15u) / 16u;
    h->coded_w = w;
    h->coded_h = ht;
    h->w_mb = w_mb;
    h->h_mb = h_mb;
    /* Firmware restart path 0x104d5af8 reads 0xD08 as ((h_mb-1)<<8) | (w_mb-1) */
    h->reg[0x0d08u / 4] = ((w_mb - 1u) & 0xffu) | (((h_mb - 1u) & 0xffu) << 8);
    if (out_w) { *out_w = w; }
    if (out_h) { *out_h = ht; }
    if (out_w_mb) { *out_w_mb = w_mb; }
    if (out_h_mb) { *out_h_mb = h_mb; }
}

static void z50_h264_sps_rbsp(Z50H264Bits *w, uint32_t pic_w, uint32_t pic_h,
                              uint32_t w_mb, uint32_t h_mb)
{
    uint32_t mbs = w_mb * h_mb;
    uint32_t level_idc = (mbs > 36864u) ? 52u : (mbs > 8192u) ? 51u : 40u;
    uint32_t crop_right = (w_mb * 16u > pic_w) ? ((w_mb * 16u - pic_w) / 2u) : 0u;
    uint32_t crop_bottom = (h_mb * 16u > pic_h) ? ((h_mb * 16u - pic_h) / 2u) : 0u;
    bool cropping = (crop_right != 0u || crop_bottom != 0u);

    z50_h264_u(w, 100, 8);        /* profile_idc: High */
    z50_h264_u(w, 0, 8);          /* constraint_set flags */
    z50_h264_u(w, level_idc, 8);  /* level_idc: 4.0 / 5.1 / 5.2 */
    z50_h264_ue(w, 0);            /* seq_parameter_set_id */
    z50_h264_ue(w, 1);            /* chroma_format_idc: 4:2:0 */
    z50_h264_ue(w, 0);            /* bit_depth_luma_minus8 */
    z50_h264_ue(w, 0);            /* bit_depth_chroma_minus8 */
    z50_h264_u(w, 0, 1);          /* qpprime_y_zero_transform_bypass_flag */
    z50_h264_u(w, 0, 1);          /* seq_scaling_matrix_present_flag */
    z50_h264_ue(w, 0);            /* log2_max_frame_num_minus4 */
    z50_h264_ue(w, 0);            /* pic_order_cnt_type */
    z50_h264_ue(w, 4);            /* log2_max_pic_order_cnt_lsb_minus4 */
    z50_h264_ue(w, 1);            /* max_num_ref_frames */
    z50_h264_u(w, 0, 1);          /* gaps_in_frame_num_value_allowed_flag */
    z50_h264_ue(w, w_mb - 1u);    /* pic_width_in_mbs_minus1 */
    z50_h264_ue(w, h_mb - 1u);    /* pic_height_in_map_units_minus1 */
    z50_h264_u(w, 1, 1);          /* frame_mbs_only_flag */
    z50_h264_u(w, 1, 1);          /* direct_8x8_inference_flag */
    z50_h264_u(w, cropping ? 1u : 0u, 1);
    if (cropping) {
        z50_h264_ue(w, 0);
        z50_h264_ue(w, crop_right);
        z50_h264_ue(w, 0);
        z50_h264_ue(w, crop_bottom);
    }
    z50_h264_u(w, 0, 1);          /* vui_parameters_present_flag */
    z50_h264_trailing(w);
}

static void z50_h264_pps_rbsp(Z50H264Bits *w)
{
    z50_h264_ue(w, 0);            /* pic_parameter_set_id */
    z50_h264_ue(w, 0);            /* seq_parameter_set_id */
    z50_h264_u(w, 0, 1);          /* entropy_coding_mode_flag: CAVLC */
    z50_h264_u(w, 0, 1);          /* bottom_field_pic_order_in_frame_present_flag */
    z50_h264_ue(w, 0);            /* num_slice_groups_minus1 */
    z50_h264_ue(w, 0);            /* num_ref_idx_l0_default_active_minus1 */
    z50_h264_ue(w, 0);            /* num_ref_idx_l1_default_active_minus1 */
    z50_h264_u(w, 0, 1);          /* weighted_pred_flag */
    z50_h264_u(w, 0, 2);          /* weighted_bipred_idc */
    z50_h264_se(w, 0);            /* pic_init_qp_minus26 */
    z50_h264_se(w, 0);            /* pic_init_qs_minus26 */
    z50_h264_se(w, 0);            /* chroma_qp_index_offset */
    z50_h264_u(w, 1, 1);          /* deblocking_filter_control_present_flag */
    z50_h264_u(w, 0, 1);          /* constrained_intra_pred_flag */
    z50_h264_u(w, 0, 1);          /* redundant_pic_cnt_present_flag */
    z50_h264_trailing(w);
}

static void z50_h264_slice_rbsp(Z50H264Bits *w, uint32_t k, uint32_t idr_id,
                                uint32_t pic_w, uint32_t pic_h, uint32_t w_mb, uint32_t h_mb,
                                uint32_t stride, const uint8_t *y, const uint8_t *c,
                                bool use_pcm)
{
    z50_h264_ue(w, 0);                  /* first_mb_in_slice */
    z50_h264_ue(w, k ? 5u : 7u);        /* slice_type: all P (5) / all I (7) */
    z50_h264_ue(w, 0);                  /* pic_parameter_set_id */
    z50_h264_u(w, k ? 1u : 0u, 4);      /* frame_num */
    if (!k) {
        z50_h264_ue(w, idr_id & 0xffffu);
    }
    z50_h264_u(w, (2u * k) & 0xffu, 8); /* pic_order_cnt_lsb */
    if (k) {
        z50_h264_u(w, 0, 1);            /* num_ref_idx_active_override_flag */
        z50_h264_u(w, 0, 1);            /* ref_pic_list_modification_flag_l0 */
    } else {
        z50_h264_u(w, 0, 1);            /* no_output_of_prior_pics_flag */
        z50_h264_u(w, 0, 1);            /* long_term_reference_flag */
    }
    z50_h264_se(w, 0);                  /* slice_qp_delta */
    z50_h264_ue(w, 1);                  /* disable_deblocking_filter_idc: off */
    if (k) {
        z50_h264_ue(w, w_mb * h_mb);    /* mb_skip_run: full picture */
        z50_h264_trailing(w);
        return;
    }
    if (!use_pcm || !y || !c) {
        /* Compact valid Intra_16x16_DC (CBP=0) when bitstream bank cannot hold I_PCM */
        uint32_t total = w_mb * h_mb;
        for (uint32_t i = 0; i < total; i++) {
            z50_h264_ue(w, 3);          /* I_16x16_2_0_0 (DC, cbp_c=0, cbp_l=0) */
            z50_h264_ue(w, 0);          /* intra_chroma_pred_mode = DC */
            z50_h264_se(w, 0);          /* mb_qp_delta = 0 */
            z50_h264_u(w, 1, 1);        /* Intra16x16DCLevel: CAVLC TotalCoeff=0 (nC=0 -> '1') */
        }
        z50_h264_trailing(w);
        return;
    }
    for (uint32_t my = 0; my < h_mb; my++) {
        for (uint32_t mx = 0; mx < w_mb; mx++) {
            z50_h264_ue(w, 25);         /* mb_type = I_PCM */
            z50_h264_align_zero(w);
            uint8_t mb[384];
            for (uint32_t r = 0; r < 16u; r++) {
                uint32_t yy = MIN(my * 16u + r, pic_h - 1u);
                for (uint32_t col = 0; col < 16u; col++) {
                    uint32_t xx = MIN(mx * 16u + col, pic_w - 1u);
                    mb[r * 16u + col] = y[(size_t)yy * stride + xx];
                }
            }
            uint32_t ch = pic_h / 2u;
            for (uint32_t r = 0; r < 8u; r++) {
                uint32_t cy = MIN(my * 8u + r, ch ? ch - 1u : 0u);
                for (uint32_t col = 0; col < 8u; col++) {
                    uint32_t cx = MIN(mx * 8u + col, (pic_w / 2u) ? (pic_w / 2u) - 1u : 0u);
                    mb[256u + r * 8u + col] = c[(size_t)cy * stride + cx * 2u];
                    mb[320u + r * 8u + col] = c[(size_t)cy * stride + cx * 2u + 1u];
                }
            }
            g_byte_array_append(w->b, mb, sizeof(mb));
        }
    }
    z50_h264_trailing(w);
}

static void z50_h264_irq_update(Z50LabState *s)
{
    Z50H264State *h = s->h264;
    if (!h) { return; }
    uint32_t en = h->reg[Z50_H264_IRQ_EN / 4];
    int level = (h->status & (en ? en : ~0u)) != 0;
    if (s->priv) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), Z50_H264_GIC_IRQ - 32u), level);
    }
}

static void z50_h264_put_ram(uint32_t addr, const void *buf, uint32_t len)
{
    if (len && z50_copy_ram_range(addr, len)) {
        cpu_physical_memory_write(addr, buf, len);
    }
}

static uint32_t z50_h264_other(const uint32_t *base, uint32_t cur)
{
    return base[cur ^ 1u] ? (cur ^ 1u) : cur;
}

/* Optional host-side fixture for an empty encoder input, never written back
 * to guest RAM. The crop is chosen from the coded aspect, not sensor evidence.
 * Samples are RGGB12 from the validated Z50V input used by the LCD. */
static void z50_h264_bind_preview(Z50H264State *h, const uint8_t *video,
                                  unsigned w, unsigned height, unsigned stride,
                                  unsigned count, bool linear)
{
    if (!h || !video || w < 2 || height < 2 || !count ||
        (uint64_t)w * 2 > stride || (uint64_t)stride * height > SIZE_MAX / count) {
        return;
    }
    h->preview = video;
    h->preview_w = w;
    h->preview_h = height;
    h->preview_stride = stride;
    h->preview_count = count;
    for (unsigned i = 0; i < 4096; i++) {
        double x = i / 4095.0;
        if (linear) { x = x <= 0.0031308 ? 12.92*x : 1.055*pow(x, 1.0/2.4)-0.055; }
        h->preview_tone[i] = (uint8_t)(x * 255 + 0.5);
    }
}

static bool z50_preview_plane(Z50H264State *h, uint8_t *y, uint8_t *c,
                                   unsigned width, unsigned height, unsigned stride, unsigned frame)
{
    if (!h || !h->preview || !width || !height || ((width | height) & 1) ||
        stride < width) { return false; }
    for (size_t i = 0; i < (size_t)stride * height; i++) {
        if (y[i]) { return false; }
    }
    for (size_t i = 0; i < (size_t)stride * (height / 2); i++) {
        if (c[i]) { return false; }
    }
    unsigned sw = h->preview_w, sh = h->preview_h, step = h->preview_stride;
    unsigned cw = MIN(sw, (uint64_t)sh * width / height);
    unsigned ch = MIN(sh, (uint64_t)sw * height / width);
    unsigned index = frame % h->preview_count;
    const uint8_t *src = h->preview + (size_t)index * sh * step;
    for (unsigned j = 0; j < height; j += 2) {
        unsigned sy = MIN(sh - 2, (sh - ch)/2 + (uint64_t)j * ch / height) & ~1u;
        const uint8_t *row = src + (size_t)sy * step;
        for (unsigned i = 0; i < width; i += 2) {
            unsigned sx = MIN(sw - 2, (sw - cw)/2 + (uint64_t)i * cw / width) & ~1u;
            const uint8_t *p = row + 2*sx;
            int r = h->preview_tone[lduw_le_p(p) & 4095];
            int g = h->preview_tone[((lduw_le_p(p+2) & 4095) + (lduw_le_p(p+step) & 4095)) / 2];
            int b = h->preview_tone[lduw_le_p(p+step+2) & 4095];
            /* BT.709 limited range, 2x2 luma cells and interleaved UV. */
            size_t yi = (size_t)j*stride + i, ci = (size_t)(j/2)*stride + i;
            uint8_t luma = 16 + ((47*r + 157*g + 16*b + 128) >> 8);
            y[yi] = y[yi+1] = y[yi+stride] = y[yi+stride+1] = luma;
            c[ci] = (32896 - 26*r - 86*g + 112*b) >> 8;
            c[ci+1] = (32896 + 112*r - 102*g - 10*b) >> 8;
        }
    }
    fprintf(stderr, "Z50_H264_PREVIEW frame=%u source=%u crop=%ux%u synthetic_isp=1\n",
            frame, index, cw, ch);
    return true;
}

static bool z50_h264_preview_plane(Z50H264State *h, uint8_t *y, uint8_t *c,
                                   unsigned width, unsigned height, unsigned stride)
{
    return h->continuous && z50_preview_plane(h, y, c, width, height, stride, h->frames);
}

static void z50_h264_close_stream(Z50H264State *h)
{
#ifdef Z50_HAVE_X264
    if (h->encoder) {
        x264_encoder_close(h->encoder);
        h->encoder = NULL;
    }
#endif
}

/* Retire exactly one firmware descriptor per tick. WI takes SPS/PPS from
 * the ring for avcC and expects a four-byte prefix and one slice per frame.
 * The host encoder must not reorder, delay or invent descriptor completions. */
static inline unsigned z50_h264_input_index(uint32_t frame)
{
    return ((frame / 3u) & 1u) * 32u + (frame % 3u) * 4u;
}

/* Keep the x264 VUI and budget log on the same explicit WI test profile.
 * Short frames isolate line width at approximately the UHD block count. */
static bool z50_h264_pal_geometry(unsigned w, unsigned h)
{
    return (w == 3840 && (h == 2160 || h == 2560)) ||
           (w == 4096 && (h == 2032 || h == 2688 || h == 2736)) ||
           (w == 4128 && h == 2752) || (w == 4160 && h == 2000) ||
           (w == 4176 && (h == 1984 || h == 2176 || h == 2784)) ||
           (w == 4224 && h == 2816);
}

static bool z50_h264_nv12(Z50LabState *s, uint32_t gop, uint32_t stride,
                          GByteArray *au, Z50H264Nal nal[4], uint32_t *count)
{
#ifdef Z50_HAVE_X264
    Z50H264State *h = s->h264;
    unsigned idx = z50_h264_input_index(h->frames);
    uint32_t ya = h->in_addr[idx], ca = h->in_addr[idx + 1];
    uint32_t pic_w = h->coded_w, pic_h = h->coded_h;
    size_t bytes = (size_t)stride * pic_h;
    bool idr = !(h->frames % gop);
    if (((pic_w | pic_h | stride) & 1u) || stride < pic_w ||
        !ya || !ca || !z50_copy_ram_range(ya, bytes) ||
        !z50_copy_ram_range(ca, bytes / 2)) {
        return false;
    }
#ifdef NIKON_Z50_IIP_VIDEO_H
    if (!z50_iip_check_input(s, ya, ca, pic_w, pic_h, stride)) {
        return false;
    }
#endif
    if (!h->encoder) {
        x264_param_t p;
        if (h->frames || x264_param_default_preset(&p, "veryfast", "zerolatency") < 0) {
            return false;
        }
        p.i_width = pic_w;
        p.i_height = pic_h;
        p.i_csp = X264_CSP_NV12;
        p.i_bitdepth = 8;
        p.i_threads = 1;
        p.i_slice_count = 1;
        p.i_bframe = 0;
        p.i_keyint_max = gop;
        p.i_scenecut_threshold = 0;
        p.b_repeat_headers = 1;
        p.b_annexb = 0; /* length prefixes give a consistent four bytes */
        p.b_vfr_input = 0;
        /* Z50_H264_FPS controls the emulator timer, independently of
         * the WI movie clock. Explicit 25p fixture for stock and C2b. */
        bool pal = h->uhd25 && z50_h264_pal_geometry(pic_w, pic_h);
        bool test40 = h->uhd40 && pic_w == 3840 && pic_h == 2160;
        p.i_fps_num = test40 ? 40 : pal ? 25 : (pic_h <= 1080 ? 60000 : 30000);
        p.i_fps_den = (pal || test40) ? 1 : 1001;
        fprintf(stderr, "Z50_H264_TIMING coded=%ux%u fps=%u/%u\n",
                pic_w, pic_h, p.i_fps_num, p.i_fps_den);
        p.vui.i_colorprim = p.vui.i_transfer = p.vui.i_colmatrix = 1;
        p.vui.b_fullrange = 0;
        p.rc.i_rc_method = X264_RC_CRF;
        p.rc.f_rf_constant = 18;
        p.i_log_level = X264_LOG_WARNING;
        h->encoder = x264_encoder_open(&p);
        x264_param_cleanup(&p);
        if (!h->encoder) {
            return false;
        }
        h->encoder_w = pic_w;
        h->encoder_h = pic_h;
        h->encoder_gop = gop;
    }
    if (pic_w != h->encoder_w || pic_h != h->encoder_h || gop != h->encoder_gop) {
        return false;
    }
    g_autofree uint8_t *buf = g_malloc(bytes + bytes / 2);
    cpu_physical_memory_read(ya, buf, bytes);
    cpu_physical_memory_read(ca, buf + bytes, bytes / 2);
    x264_picture_t in, out;
    x264_picture_init(&in);
    in.i_pts = h->frames;
    in.i_type = idr ? X264_TYPE_IDR : X264_TYPE_P;
    in.img.i_csp = X264_CSP_NV12;
    in.img.i_plane = 2;
    in.img.plane[0] = buf;
    in.img.plane[1] = buf + bytes;
    in.img.i_stride[0] = in.img.i_stride[1] = stride;
    x264_nal_t *units;
    int n;
    if (x264_encoder_encode(h->encoder, &units, &n, &in, &out) <= 0 ||
        out.i_pts != in.i_pts || x264_encoder_delayed_frames(h->encoder)) {
        return false;
    }
    static const uint8_t sc[] = {0, 0, 0, 1};
    static const int idr_types[] = {NAL_SPS, NAL_PPS, NAL_SLICE_IDR};
    for (int i = 0; i < n; i++) {
        const x264_nal_t *u = &units[i];
        if (u->i_type == NAL_SEI) {
            continue; /* exclude the host library's version string */
        }
        if (*count >= (idr ? 4u : 2u) || u->i_payload < 5 ||
            u->i_type != (idr ? idr_types[*count - 1] : NAL_SLICE)) {
            return false;
        }
        nal[*count] = (Z50H264Nal) {au->len, u->i_payload, u->i_type};
        (*count)++;
        g_byte_array_append(au, sc, sizeof(sc));
        g_byte_array_append(au, u->p_payload + 4, u->i_payload - 4);
    }
    if (h->frames < 6 || !(h->frames % 30)) {
        fprintf(stderr, "Z50_H264_NV12 frame=%u y=%08x uv=%08x stride=%u"
                " pitch480=%08x e08=%08x sample=%u/%u/%u bytes=%u\n",
                h->frames, ya, ca, stride, h->reg[0x480 / 4], h->reg[0xe08 / 4],
                buf[0], buf[bytes], buf[bytes+1], au->len);
    }
    return *count == (idr ? 4u : 2u);
#else
    fprintf(stderr, "Z50_H264_X264 unavailable: rebuild with libx264\n");
    return false;
#endif
}

static void z50_h264_encode_frame(Z50LabState *s)
{
    static const uint8_t aud[6] = { 0, 0, 0, 1, 0x09, 0xf0 };
    Z50H264State *h = s->h264;
    if (!h) { return; }
    uint32_t bank[2] = {
        h->reg[0x0470u / 4] ? h->reg[0x0470u / 4] : h->reg[0x0490u / 4],
        h->reg[0x0474u / 4] ? h->reg[0x0474u / 4] : h->reg[0x0498u / 4]
    };
    uint32_t bank_size[2] = { h->reg[0x0494u / 4], h->reg[0x049cu / 4] };
    uint32_t ring[2] = { h->reg[0x04b0u / 4], h->reg[0x04b4u / 4] };
    uint32_t ring_size[2] = { h->reg[0x04c4u / 4], h->reg[0x04c8u / 4] };
    uint32_t gop = h->all_intra ? 1u : (h->reg[0x0e10u / 4] & 0xfffu);
    if (!bank[0] || !bank_size[0] || !ring[0] || !ring_size[0]) {
        return;
    }
    if (!bank_size[1]) { bank[1] = 0; }
    if (!ring_size[1]) { ring[1] = 0; }
    if (!bank[h->bank_b] || h->bank_off >= bank_size[h->bank_b]) {
        h->bank_b = 0;
        h->bank_off = 0;
    }
    if (!ring[h->ring_b]) {
        h->ring_b = 0;
        h->ring_off = 0;
    }
    if (!gop) { gop = 15u; }

    uint32_t pic_w, pic_h, w_mb, h_mb;
    z50_h264_resolve_geometry(h, &pic_w, &pic_h, &w_mb, &h_mb);
    uint32_t total_mbs = w_mb * h_mb;
    uint64_t pcm_est = (uint64_t)total_mbs * 386u + 1024u;
    uint64_t bank_cap = (uint64_t)bank_size[0] + (bank[1] ? (uint64_t)bank_size[1] : 0u);
    bool use_pcm = (pcm_est <= bank_cap) && (g_strcmp0(getenv("Z50_H264_COMPACT"), "1") != 0);

    bool idr = (h->frames % gop) == 0u;
    uint32_t k = h->frames % gop;
    g_autoptr(GByteArray) au = g_byte_array_new();
    Z50H264Nal nal[4];
    uint32_t n = 0;

    g_byte_array_append(au, aud, sizeof(aud));
    nal[n].off = 0; nal[n].len = sizeof(aud); nal[n].type = 9; n++;

    g_autofree uint8_t *y = NULL;
    g_autofree uint8_t *c = NULL;
    uint32_t stride = (pic_w + 15u) & ~15u;
    /* Match Z50 stock 4K stride (3984) if input plane is wider */
    if (pic_w == 3840u && h->reg[0x0e08u / 4] >= 3840u && h->reg[0x0e08u / 4] <= 8192u) {
        stride = h->reg[0x0e08u / 4];
    }

    bool nv12 = h->use_x264 && h->continuous;
    if (nv12) {
        uint32_t pitch = h->reg[0x0480u / 4] & 0xffffu;
        if (pitch >= pic_w && pitch <= 8192u) {
            stride = pitch;
        }
        if (!z50_h264_nv12(s, gop, stride, au, nal, &n)) {
            fprintf(stderr, "Z50_H264_ERROR frame=%u size=%ux%u stride=%u input_or_codec=1\n",
                    h->frames, pic_w, pic_h, stride);
            h->encoder_failed = true;
            z50_h264_close_stream(h);
            return;
        }
    } else if (idr) {
        for (int t = 0; t < 2; t++) {
            g_autoptr(GByteArray) rb = g_byte_array_new();
            Z50H264Bits bw = { rb, 0, 0 };
            uint32_t at = au->len;
            if (t == 0) {
                z50_h264_sps_rbsp(&bw, pic_w, pic_h, w_mb, h_mb);
                z50_h264_nal(au, 0x67, rb);
            } else {
                z50_h264_pps_rbsp(&bw);
                z50_h264_nal(au, 0x68, rb);
            }
            nal[n].off = at; nal[n].len = au->len - at; nal[n].type = t ? 8 : 7; n++;
        }
        if (use_pcm) {
            uint32_t idx = ((h->frames / 3u) & 1u) * 0x20u + 4u * (h->frames % 3u);
            uint32_t ya = h->in_addr[idx & 0x3fu];
            uint32_t ca = h->in_addr[(idx + 1u) & 0x3fu];
            size_t ybytes = (size_t)stride * pic_h;
            size_t cbytes = (size_t)stride * (pic_h / 2u);
            y = g_malloc0(ybytes);
            c = g_malloc0(cbytes);
            if (ya && ca && z50_copy_ram_range(ya, ybytes) && z50_copy_ram_range(ca, cbytes)) {
                cpu_physical_memory_read(ya, y, ybytes);
                cpu_physical_memory_read(ca, c, cbytes);
                z50_h264_preview_plane(h, y, c, pic_w, pic_h, stride);
            } else {
                memset(c, 0x80, cbytes);
            }
        }
    }

    if (!nv12) {
        g_autoptr(GByteArray) rb = g_byte_array_new();
        Z50H264Bits bw = { rb, 0, 0 };
        uint32_t at = au->len;
        z50_h264_slice_rbsp(&bw, k, h->frames / gop, pic_w, pic_h, w_mb, h_mb,
                            stride, y, c, use_pcm);
        z50_h264_nal(au, idr ? 0x65 : 0x01, rb);
        nal[n].off = at; nal[n].len = au->len - at; nal[n].type = idr ? 5 : 1; n++;
    }

    uint32_t first = MIN(au->len, bank_size[h->bank_b] - h->bank_off);
    uint32_t other = z50_h264_other(bank, h->bank_b);
    if (au->len > bank_cap || au->len - first > bank_size[other] ||
        (nv12 && ((uint64_t)bank[h->bank_b] + h->bank_off > UINT32_MAX ||
                  !z50_copy_ram_range(bank[h->bank_b] + h->bank_off, first) ||
                  (au->len > first && !z50_copy_ram_range(bank[other], au->len - first))))) {
        fprintf(stderr, "Z50_H264_ERROR frame=%u bytes=%u invalid_output_bank=1\n",
                h->frames, au->len);
        h->encoder_failed = true;
        z50_h264_close_stream(h);
        return;
    }
    uint32_t a = bank[h->bank_b] + h->bank_off;
    z50_h264_put_ram(a, au->data, first);
    h->bank_off += first;
    uint32_t prev_bank = h->bank_b;
    uint32_t next = h->bank_b;
    if (h->bank_off == bank_size[h->bank_b]) {
        next = z50_h264_other(bank, h->bank_b);
        h->bank_off = 0;
        if (next != prev_bank) {
            h->status |= prev_bank ? 0x400u : 0x200u;
        }
    }
    h->bank_b = next;
    if (first < au->len) {
        z50_h264_put_ram(bank[next], au->data + first, au->len - first);
        h->bank_off = au->len - first;
    }

    for (uint32_t i = 0; i < n; i++) {
        uint8_t rec[8];
        uint32_t nal_addr = (nal[i].off < first) ? (a + nal[i].off) : (bank[next] + (nal[i].off - first));
        stl_le_p(rec, nal_addr);
        rec[4] = nal[i].len & 0xffu;
        rec[5] = (nal[i].len >> 8) & 0xffu;
        rec[6] = (nal[i].len >> 16) & 0xffu;
        rec[7] = (uint8_t)((nal[i].type << 3) | ((nal[i].len >> 24) & 7u));
        if (h->ring_off + 8u > ring_size[h->ring_b]) {
            h->ring_b = z50_h264_other(ring, h->ring_b);
            h->ring_off = 0;
        }
        z50_h264_put_ram(ring[h->ring_b] + h->ring_off, rec, sizeof(rec));
        h->ring_off += 8u;
    }

    h->reg[0x0ea4u / 4] = n;
    h->status |= 0x1000u;
    if (h->frames % 3u == 2u) {
        h->status |= ((h->frames / 3u) & 1u) ? 0x20000u : 0x10000u;
    }

    if (h->frames == 0u || (h->frames % 30u) == 0u) {
        double fps = h->frame_ns > 0 ? (1e9 / (double)h->frame_ns) : 29.97;
        if (h->uhd25 && z50_h264_pal_geometry(pic_w, pic_h)) {
            fps = 25.0;
        } else if (h->uhd40 && pic_w == 3840 && pic_h == 2160) {
            fps = 40.0;
        } else if (h->uhd30) {
            fps = 30000.0 / 1001.0;
        }
        uint64_t mbs_sec = (uint64_t)((double)total_mbs * fps + 0.5);
        bool silicon_ok = (mbs_sec <= Z50_H264_MAX_MBS_PER_SEC_SILICON) && (pic_w <= 3840u);
        fprintf(stderr,
                "Z50_H264_ENCODE frame=%u size=%ux%u mb=%u mbs_sec=%" PRIu64
                " au_bytes=%u mode=%s silicon_budget=%s%s hypothesis=1\n",
                h->frames, pic_w, pic_h, total_mbs, mbs_sec, au->len,
                nv12 ? (idr ? "X264_IDR" : "X264_P") :
                    (idr ? (use_pcm ? "IDR_PCM" : "IDR_DC") : "P_SKIP"),
                silicon_ok ? "OK" : "OVER_LIMIT",
                pic_w > 3840u ? " width_gt_3840_camera_crash_risk=1" : "");
    }
    h->frames++;
}

/* WI 10293114..10293220 replaces one bank of three Y/UV pairs at
 * a time. Do not consume the same programming twice, even if the
 * addresses themselves are intentionally reused. A frame completion
 * is a level bit: two unacknowledged pictures would collapse into one.
 * This optional timing hypothesis uses device registers only. */
static bool z50_h264_blocked(const Z50H264State *h)
{
    if (!h->flow_control || !h->continuous || !h->encode) {
        return false;
    }
    unsigned bank = (h->frames / 3u) & 1u;
    /* WI 1029323c consumes a single bank notification byte at c1d774c4.
     * Permit two pictures in parallel with the previous refill, but don't
     * overwrite that notification with another until the other bank has
     * been programmed. STOP needs no future bank for the last triple. */
    bool previous_pending = h->serial_banks && !h->drain_group &&
        h->frames >= 5 && h->frames % 3u == 2u &&
        (h->input_mask[bank ^ 1u] & 0x333u) != 0x333u;
    return (h->status & 0x1000u) ||
           (h->input_mask[bank] & 0x333u) != 0x333u || previous_pending;
}

static void z50_h264_resume(Z50H264State *h)
{
    if (h->waiting_input && !z50_h264_blocked(h)) {
        h->waiting_input = false;
        /* Defer completion beyond the register write and the ISR's
         * second ACK. The original picture deadline has already passed. */
        timer_mod(h->sync_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000LL);
    }
}

#ifdef NIKON_Z50_IIP_VIDEO_H
/* S218: WI-specific counterfactual, not a hardware register. Only read
 * producer/consumer indices. Never edit the ring or inject a new IRQ.
 * A finite timeout falls back to WI's own policy (possibly a repeat). */
static bool z50_h264_pace_bank(Z50LabState *s)
{
    Z50H264State *h = s->h264;
    if (!h->wi_pace_bank || !h->continuous || !h->encode || h->sync_only ||
        h->ending || h->drain_group || h->frames % 3u != 2 || h->frame_ns <= 0) {
        h->wi_bank_deadline = 0;
        return false;
    }
    uint8_t state, indices[8];
    cpu_physical_memory_read(0xc180a7c4u, &state, 1);
    if (state != 4) {
        h->wi_bank_deadline = 0;
        return false;
    }
    cpu_physical_memory_read(0xc1d774bcu, indices, sizeof(indices));
    unsigned w = ldl_le_p(indices), r = ldl_le_p(indices + 4);
    if (w >= 30 || r >= 30) {
        h->wi_bank_deadline = 0;
        fprintf(stderr, "Z50_H264_ERROR frame=%u invalid_wi_ring=%u/%u\n", h->frames, w, r);
        h->encoder_failed = true;
        z50_h264_close_stream(h);
        return true;
    }
    unsigned depth = (w + 30 - r) % 30;
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    if (!h->wi_bank_deadline && depth < 3) {
        h->wi_bank_deadline = now + 4 * h->frame_ns;
        fprintf(stderr, "Z50_H264_PACE wait=%u depth=%u ns=%" PRId64 "\n",
                h->frames, depth, now);
    }
    if (!h->wi_bank_deadline) { return false; }
    if (depth >= 3 || now >= h->wi_bank_deadline) {
        fprintf(stderr, "Z50_H264_PACE resume=%u depth=%u ns=%" PRId64 "\n",
                h->frames, depth, now);
        h->wi_bank_deadline = 0;
        return false;
    }
    timer_mod(h->sync_timer, MIN(now + 1000000LL, h->wi_bank_deadline));
    return true;
}

/* S217 hypothesis: bank ACK and IIP publication can arrive out of order.
 * Defer only missing slots, before SYNC, DMA, ring or codec side effects.
 * A published but invalid pair must still fail the normal input checks. */
static bool z50_h264_defer_iip(Z50LabState *s)
{
    Z50H264State *h = s->h264;
    if (!h->wait_iip || !h->continuous || !h->encode || h->ending ||
        h->sync_only || !s->iip_video || h->frame_ns <= 0) { return false; }
    unsigned idx = z50_h264_input_index(h->frames);
    uint32_t y = h->in_addr[idx], uv = h->in_addr[idx + 1];
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    bool ready = z50_iip_latest(s->iip_video, y) != NULL;
    if (!h->iip_deadline) {
        if (ready || !y || !uv) { return false; }
        h->wait_y = y;
        h->wait_uv = uv;
        h->iip_deadline = now + 2 * h->frame_ns;
        fprintf(stderr, "Z50_AVC_IIP_WAIT frame=%u y=%08x uv=%08x ns=%" PRId64 "\n",
                h->frames, y, uv, now);
    }
    if (y != h->wait_y || uv != h->wait_uv) {
        fprintf(stderr, "Z50_H264_ERROR frame=%u input_changed_during_wait=1\n", h->frames);
        h->iip_deadline = 0;
        h->encoder_failed = true;
        z50_h264_close_stream(h);
        return true;
    }
    if (ready || now >= h->iip_deadline) {
        fprintf(stderr, "Z50_AVC_IIP_%s frame=%u ns=%" PRId64 "\n",
                ready ? "READY" : "TIMEOUT", h->frames, now);
        h->iip_deadline = 0;
        return false;
    }
    timer_mod(h->sync_timer, MIN(now + 1000000LL, h->iip_deadline));
    return true;
}
#endif

static void z50_h264_sync_tick(void *opaque)
{
    Z50LabState *s = opaque;
    Z50H264State *h = s->h264;
    if (!h) { return; }
    if (z50_h264_blocked(h)) {
        h->waiting_input = true;
        if (++h->stalls <= 16) {
            fprintf(stderr, "Z50_H264_WAIT frames=%u status=%x banks=%x/%x hypothesis=1\n",
                    h->frames, h->status, h->input_mask[0], h->input_mask[1]);
        }
        return;
    }
#ifdef NIKON_Z50_IIP_VIDEO_H
    if (z50_h264_pace_bank(s)) { return; }
    if (z50_h264_defer_iip(s)) { return; }
#endif
    h->status |= Z50_H264_ST_SYNC;
    if (h->sync_only) {
        h->sync_only = false;
    } else if (h->ending) {
        z50_h264_close_stream(h);
        h->reg[0x04acu / 4] = h->bank_off;
        h->reg[0x04a4u / 4] = h->bank_b ? 0x20u : 0u;
        h->status |= 0x8000u;
        h->ending = false;
#ifdef NIKON_Z50_IIP_VIDEO_H
        if (s->iip_video && h->frames && s->iip_video->epoch_guard) {
            s->iip_video->after_avc_stop = true;
        }
#endif
        fprintf(stderr, "Z50_H264_STOP frames=%u bank=%u bank_off=0x%x hypothesis=1\n",
                h->frames, h->bank_b, h->bank_off);
    } else if (h->encode) {
        if (h->continuous && h->trace_picture_clock) {
            fprintf(stderr, "Z50_H264_PICTURE n=%u ns=%" PRId64 " draining=%u\n",
                    h->frames + 1u, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL),
                    (unsigned)h->drain_group);
        }
        z50_h264_encode_frame(s);
        if (h->encoder_failed) {
            return;
        }
        if (h->flow_control && h->continuous && h->frames && !(h->frames % 3u)) {
            h->input_mask[((h->frames / 3u) - 1u) & 1u] = 0;
        }
        if (h->drain_group && !(h->frames % 3u)) {
            h->drain_group = h->continuous = false;
            h->ending = h->oneshot = true;
            memset(h->in_addr, 0, sizeof(h->in_addr));
            z50_h264_irq_update(s);
            timer_mod(h->sync_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + h->frame_ns);
            return;
        }
    }
    z50_h264_irq_update(s);
    if (h->oneshot) {
        h->oneshot = false;
        return;
    }
    if (h->frame_ns > 0) {
        timer_mod(h->sync_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + h->frame_ns);
    }
}

static void z50_h264_init(Z50LabState *s)
{
    s->h264 = NULL;
    if (g_strcmp0(getenv("Z50_H264_MODEL"), "1") != 0) {
        return;
    }
    Z50H264State *h = g_new0(Z50H264State, 1);
    s->h264 = h;
    h->enabled = true;
    h->encode = g_strcmp0(getenv("Z50_H264_ENCODE"), "0") != 0;
    h->all_intra = g_strcmp0(getenv("Z50_H264_ALL_INTRA"), "1") == 0;
    h->stream_model = g_strcmp0(getenv("Z50_H264_STREAM"), "1") == 0;
    h->use_x264 = g_strcmp0(getenv("Z50_H264_X264"), "1") == 0;
    h->wait_iip = h->use_x264 && g_strcmp0(getenv("Z50_AVC_WAIT_IIP"), "1") == 0;
    h->wi_pace_bank = h->wait_iip && g_strcmp0(getenv("Z50_WI_PACE_BANK"), "1") == 0;
    h->uhd40 = h->use_x264 && g_strcmp0(getenv("Z50_UHD40"), "1") == 0;
    h->uhd30 = h->use_x264 && !h->uhd40 && g_strcmp0(getenv("Z50_UHD30"), "1") == 0;
    h->uhd25 = h->use_x264 && !h->uhd40 && !h->uhd30 && g_strcmp0(getenv("Z50_UHD25"), "1") == 0;
    h->serial_banks = g_strcmp0(getenv("Z50_H264_SERIAL_BANKS"), "1") == 0;
    h->trace_picture_clock = g_strcmp0(getenv("Z50_H264_TRACE_CLOCK"), "1") == 0;
    h->flow_control = h->serial_banks || g_strcmp0(getenv("Z50_H264_FLOW"), "1") == 0;
    const char *fps_env = getenv("Z50_H264_FPS");
    double fps = (fps_env && strtod(fps_env, NULL) > 0.0) ? strtod(fps_env, NULL) : 29.97;
    h->frame_ns = (int64_t)(1e9 / fps);
    h->sync_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_h264_sync_tick, s);
    fprintf(stderr,
            "Z50_H264_MODEL base=0x%08x irq=%u encode=%u all_intra=%u fps=%.2f hypothesis=1\n",
            Z50_H264_BASE, Z50_H264_GIC_IRQ, h->encode, h->all_intra, fps);
}

static bool z50_h264_mmio_access(Z50LabState *s, hwaddr addr, unsigned size,
                                 bool write, uint64_t *value)
{
    Z50H264State *h = s->h264;
    if (!h || !h->enabled || addr < Z50_H264_BASE || addr >= Z50_H264_BASE + Z50_H264_SIZE ||
        size != 4 || (addr & 3)) {
        return false;
    }
    uint32_t off = (uint32_t)(addr - Z50_H264_BASE);
    if (!write) {
        if (off == Z50_H264_STATUS) {
            *value = h->status;
        } else if (off == 0x0d08u) {
            z50_h264_resolve_geometry(h, NULL, NULL, NULL, NULL);
            *value = h->reg[off / 4];
            if (h->coded_w >= 4096) {
                fprintf(stderr, "Z50_H264_RESTART_READ width=%u mb=%u encoded=%u\n",
                        h->coded_w, h->w_mb, (unsigned)(*value & 255u) + 1u);
            }
        } else if (off == 0x04f0u || off == 0x04f4u) {
            *value = 0;
        } else {
            *value = h->reg[off / 4];
        }
        return true;
    }

    uint32_t val = (uint32_t)*value;
    h->reg[off / 4] = val;
    if (off == 0x043cu) {
        unsigned idx = h->reg[0x0438u / 4] & 0x3fu;
        h->in_addr[idx] = val;
        uint32_t bit = 1u << (idx & 31);
        if (val) {
            h->input_mask[idx >> 5] |= bit;
        } else {
            h->input_mask[idx >> 5] &= ~bit;
        }
        z50_h264_resume(h);
    } else if (off == 0x04fcu && (val & 0x1000u)) {
        h->reg[0x04fcu / 4] |= 0x8000u;
    } else if (off == 0x04b0u) {
        /* Ring 0 base programmed during stream setup -> reset stream counters */
        z50_h264_close_stream(h);
        h->encoder_failed = false;
        h->frames = 0;
        h->bank_b = h->ring_b = 0;
        h->bank_off = h->ring_off = 0;
    } else if (off == 0x0e00u && (val & 0x8000u)) {
        z50_h264_close_stream(h);
        h->encoder_failed = false;
        h->frames = 0;
        h->bank_b = h->ring_b = 0;
        h->bank_off = h->ring_off = 0;
        z50_h264_resolve_geometry(h, NULL, NULL, NULL, NULL);
        z50_v6_finish_start(&s->v6);
        fprintf(stderr, "Z50_FINISH_CHAIN event=start coded_w=%u coded_h=%u state=%s\n",
                h->coded_w, h->coded_h, z50_v6_finish_state_name(&s->v6));
    } else if (off == 0x0e04u) {
        z50_h264_resolve_geometry(h, NULL, NULL, NULL, NULL);
    } else if (off == Z50_H264_ACK) {
        h->status &= ~val;
        z50_h264_irq_update(s);
        z50_h264_resume(h);
    } else if (off == Z50_H264_IRQ_EN) {
        z50_h264_irq_update(s);
    } else if (off == Z50_H264_ENABLE && (val == 2u || val == 1u)) {
        /* 0x102bf4c4 (val=2, called at start, after each frame by 0x104d57c8, AND right after
         * 0xC00=0x2000 stop by 0x104d6142) and 0x102bf4e8 (val=1, per-frame arm by 0x104d6062).
         * Keep h->ending intact if 0xC00=0x2000 just armed stream stop! */
        h->drain_group = h->continuous = false;
        h->iip_deadline = 0;
        h->waiting_input = false;
        h->oneshot = true;
        if (!h->ending) {
            h->sync_only = true;
        }
        timer_mod(h->sync_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 200000LL);
    } else if (off == Z50_H264_CMD && val == 0x8000u) {
        /* WI 104d61c8 starts a stream after 440=02003003 without 454.
         * 104d60aa instead uses a 454 handshake before each picture. */
        h->oneshot = !h->continuous;
        h->waiting_input = false;
        h->drain_group = false;
        h->sync_only = false;
        h->ending = false;
        timer_mod(h->sync_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) +
                  (h->continuous ? h->frame_ns : 1000000LL));
    } else if (off == 0x0440u && (val & 1u)) {
        z50_h264_close_stream(h);
        h->encoder_failed = false;
        h->wi_bank_deadline = 0;
        h->iip_deadline = 0;
        h->continuous = h->stream_model && (val & 2u);
        h->waiting_input = false;
        h->input_mask[0] = h->input_mask[1] = h->stalls = 0;
        h->drain_group = false;
        h->oneshot = false;
        h->sync_only = false;
        h->ending = false;
        h->frames = 0;
        h->bank_b = h->ring_b = 0;
        h->bank_off = h->ring_off = 0;
        if (h->continuous) {
            /* The banks and NAL ring are still being programmed. Await C00. */
            timer_del(h->sync_timer);
            fprintf(stderr, "Z50_H264_STREAM setup=0x%08x period_ns=%" PRId64 " hypothesis=1\n",
                    val, h->frame_ns);
        } else {
            timer_mod(h->sync_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + h->frame_ns);
        }
    } else if (off == Z50_H264_CMD && val == 0x2000u) {
        /* WI retires inputs three at a time on bits 16/17. Drain the active
         * group before STOP; otherwise the last 1-2 pictures retain the bank. */
        if (h->continuous && h->encode && h->frames % 3u) {
            h->drain_group = true;
            fprintf(stderr, "Z50_H264_DRAIN frames=%u remaining=%u hypothesis=1\n",
                    h->frames, 3u - h->frames % 3u);
            if (h->serial_banks) {
                z50_h264_resume(h);
            }
            return true;
        }
        h->continuous = false;
        h->iip_deadline = 0;
        h->waiting_input = false;
        h->oneshot = true;
        h->sync_only = false;
        h->ending = true;
        memset(h->in_addr, 0, sizeof(h->in_addr));
        timer_mod(h->sync_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000LL);
    }
    return true;
}

#endif
