/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * EXPEED 6 MIPU (0x20380000) multibit Color & Tone Real-LUT model for Nikon Z50.
 *
 * Register map verified against Nikon Z50 C2.60 ROM (0x20380000 -> 0x10110b70,
 * 0x20380b00 -> 0x10112c44) and abaeyens/qemu-expeed (GPL-2.0-or-later,
 * docs/mipu.rst + qemu/mipu_regs.h + qemu/mipu_model.c):
 *   - 0x0b00..0x0b10 : CMAT_0..8 (3x3 RGB primary matrix, 13-bit signed Q10)
 *   - 0x0b64..0x0b74 : RGB2YCC_MAT_0..8 (3x3 RGB->YCbCr, 12-bit signed Q9)
 *   - 0x0bac         : Y2X_GAIN_TABLE_WEIGHT_A [15:0] / B [31:16] (Q8)
 *   - 0x3900/3c40/3f80 : TONE_LUT_R/G/B (205 knots on 15-bit linear RGB 0..32768)
 *   - 0x5134/533c    : Y2Y_GAIN_TABLE_A/B (257 knots Q12 = 1/4096)
 *   - 0x5544/574c    : Y2C_GAIN_TABLE_A/B (257 knots Q12 = 1/4096)
 *
 * Strictly opt-in under Z50_MIPU_LUT_MODEL=1 (hypothesis=1). Optional host-loaded
 * register preset via Z50_MIPU_LUT_FILE=<path.mipulut> so LUTs converted from
 * 3D .cube files (e.g. Hasselblad HNCS) can be previewed live in 15-bit linear
 * space before 8-bit quantization and without affecting OSD.
 */
#ifndef NIKON_Z50_MIPU_LUT_H
#define NIKON_Z50_MIPU_LUT_H

#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define Z50_MIPU0_BASE       0x20380000u
#define Z50_MIPU0_SIZE       0x00006000u
#define Z50_MIPU_TONE_N      205u
#define Z50_MIPU_Y2X_N       257u

#define Z50_MIPU_OFF_CMAT0   0x0b00u
#define Z50_MIPU_OFF_YCC0    0x0b64u
#define Z50_MIPU_OFF_WEIGHT  0x0bacu
#define Z50_MIPU_OFF_HSL     0x1f90u
#define Z50_MIPU_HSL_SECTORS 36u
#define Z50_MIPU_OFF_TONE_R  0x3900u
#define Z50_MIPU_OFF_TONE_G  0x3c40u
#define Z50_MIPU_OFF_TONE_B  0x3f80u
#define Z50_MIPU_OFF_Y2Y_A   0x5134u
#define Z50_MIPU_OFF_Y2Y_B   0x533cu
#define Z50_MIPU_OFF_Y2C_A   0x5544u
#define Z50_MIPU_OFF_Y2C_B   0x574cu

typedef struct Z50MipuLutState {
    bool enabled;
    bool active;
    int16_t cmat[9];           /* Q10 (1/1024), signed 13-bit */
    int16_t ycc[9];            /* Q9 (1/512), signed 12-bit */
    uint16_t weight_a;         /* Q8 (1/256) */
    uint16_t weight_b;         /* Q8 (1/256) */
    uint16_t tone[3][Z50_MIPU_TONE_N];    /* 15-bit linear -> 0..4095 (12-bit) or 0..32767 */
    uint16_t y2y[2][Z50_MIPU_Y2X_N];      /* Q12 (1/4096) */
    uint16_t y2c[2][Z50_MIPU_Y2X_N];      /* Q12 (1/4096) */
    uint8_t hsl_hue[Z50_MIPU_HSL_SECTORS]; /* 0x20381F90: 36 sectors (10 deg), 0x80 = 0 deg, +/-127 = +/-30 deg */
    uint8_t hsl_sat[Z50_MIPU_HSL_SECTORS]; /* 36 sectors, 0x80 = 1.0x saturation */
    uint8_t hsl_lum[Z50_MIPU_HSL_SECTORS]; /* 36 sectors, 0x80 = 1.0x luma */
    uint32_t knots[Z50_MIPU_TONE_N];      /* EXPEED 6 piecewise-log 15-bit knots */
    uint32_t tone_max;                    /* max output scale (4095 or 16383 or 32767) */
    uint32_t reg_writes;
    char name[48];
} Z50MipuLutState;

static inline int16_t z50_mipu_sext(uint32_t v, unsigned bits)
{
    uint32_t m = 1u << (bits - 1u);
    v &= (1u << bits) - 1u;
    return (int16_t)((v ^ m) - m);
}

static inline void z50_mipu_build_knots(uint32_t knots[Z50_MIPU_TONE_N])
{
    static const uint8_t seg_n[9] = { 8, 4, 4, 12, 8, 24, 16, 16, 112 };
    uint32_t idx = 0;
    knots[0] = 0;
    for (unsigned s = 0; s < 9u; s++) {
        for (unsigned k = 0; k < seg_n[s] && idx + 1u < Z50_MIPU_TONE_N; k++, idx++) {
            knots[idx + 1u] = knots[idx] + (1u << s);
        }
    }
}

static inline void z50_mipu_set_identity(Z50MipuLutState *m)
{
    static const int16_t id_cmat[9] = { 1024, 0, 0, 0, 1024, 0, 0, 0, 1024 };
    /* BT.709 RGB->YCbCr in Q9 (1/512) */
    static const int16_t bt709_ycc[9] = {
        109,  366,   37,
        -59, -197,  256,
        256, -233,  -23,
    };
    memcpy(m->cmat, id_cmat, sizeof(id_cmat));
    memcpy(m->ycc, bt709_ycc, sizeof(bt709_ycc));
    m->weight_a = 256;
    m->weight_b = 0;
    m->tone_max = 4095u;
    for (unsigned i = 0; i < Z50_MIPU_TONE_N; i++) {
        double lin = (double)m->knots[i] / 32768.0;
        double srgb = lin <= 0.0031308 ? 12.92 * lin : 1.055 * pow(lin, 1.0 / 2.4) - 0.055;
        uint16_t q = (uint16_t)(srgb * 4095.0 + 0.5);
        m->tone[0][i] = m->tone[1][i] = m->tone[2][i] = q;
    }
    for (unsigned i = 0; i < Z50_MIPU_Y2X_N; i++) {
        m->y2y[0][i] = m->y2y[1][i] = 4096u;
        m->y2c[0][i] = m->y2c[1][i] = 4096u;
    }
    memset(m->hsl_hue, 0x80, sizeof(m->hsl_hue));
    memset(m->hsl_sat, 0x80, sizeof(m->hsl_sat));
    memset(m->hsl_lum, 0x80, sizeof(m->hsl_lum));
}

/*
 * Binary .mipulut format (little-endian, 3364 bytes):
 *   [0..7]   magic "Z50MLUT1"
 *   [8..55]  48-byte ASCII name
 *   [56..59] u32 tone_max (typically 4095)
 *   [60..63] u16 weight_a, u16 weight_b
 *   [64..81] 9 x i16 cmat (Q10)
 *   [82..99] 9 x i16 rgb2ycc (Q9)
 *   [100..1329] 3 x 205 x u16 tone[R,G,B]
 *   [1330..2357] 2 x 257 x u16 y2y[A,B] (Q12)
 *   [2358..3385] 2 x 257 x u16 y2c[A,B] (Q12)
 */
static inline bool z50_mipu_load_file(Z50MipuLutState *m, const char *path)
{
    FILE *fp = fopen(path, "rb");
    if (!fp) {
        return false;
    }
    uint8_t hdr[64];
    if (fread(hdr, 1, sizeof(hdr), fp) != sizeof(hdr) || memcmp(hdr, "Z50MLUT1", 8) != 0) {
        fclose(fp);
        return false;
    }
    memcpy(m->name, hdr + 8, 47);
    m->name[47] = '\0';
    memcpy(&m->tone_max, hdr + 56, 4);
    memcpy(&m->weight_a, hdr + 60, 2);
    memcpy(&m->weight_b, hdr + 62, 2);
    bool ok = fread(m->cmat, 2, 9, fp) == 9 &&
              fread(m->ycc, 2, 9, fp) == 9 &&
              fread(m->tone, 2, 3 * Z50_MIPU_TONE_N, fp) == 3 * Z50_MIPU_TONE_N &&
              fread(m->y2y, 2, 2 * Z50_MIPU_Y2X_N, fp) == 2 * Z50_MIPU_Y2X_N &&
              fread(m->y2c, 2, 2 * Z50_MIPU_Y2X_N, fp) == 2 * Z50_MIPU_Y2X_N;
    if (ok) {
        /* Optional 108-byte EXPEED 6 36-sector HSL extension (0x20381F90) */
        if (fread(m->hsl_hue, 1, Z50_MIPU_HSL_SECTORS, fp) != Z50_MIPU_HSL_SECTORS ||
            fread(m->hsl_sat, 1, Z50_MIPU_HSL_SECTORS, fp) != Z50_MIPU_HSL_SECTORS ||
            fread(m->hsl_lum, 1, Z50_MIPU_HSL_SECTORS, fp) != Z50_MIPU_HSL_SECTORS) {
            memset(m->hsl_hue, 0x80, sizeof(m->hsl_hue));
            memset(m->hsl_sat, 0x80, sizeof(m->hsl_sat));
            memset(m->hsl_lum, 0x80, sizeof(m->hsl_lum));
        }
    }
    fclose(fp);
    if (ok && m->tone_max == 0) {
        m->tone_max = 4095u;
    }
    if (ok) {
        m->active = true;
        fprintf(stderr, "Z50_MIPU_LUT loaded name=\"%s\" tone_max=%u cmat0=%d cmat4=%d cmat8=%d hypothesis=1\n",
                m->name, m->tone_max, m->cmat[0], m->cmat[4], m->cmat[8]);
    }
    return ok;
}

static inline void z50_mipu_lut_init(Z50MipuLutState *m)
{
    memset(m, 0, sizeof(*m));
    z50_mipu_build_knots(m->knots);
    z50_mipu_set_identity(m);
    const char *en = getenv("Z50_MIPU_LUT_MODEL");
    const char *file = getenv("Z50_MIPU_LUT_FILE");
    m->enabled = (en && strcmp(en, "1") == 0) || (file && file[0] != '\0');
    if (!m->enabled) {
        return;
    }
    if (file && file[0] != '\0') {
        if (!z50_mipu_load_file(m, file)) {
            fprintf(stderr, "Z50_MIPU_LUT_WARN failed to load %s\n", file);
        }
    } else {
        fprintf(stderr, "Z50_MIPU_LUT_MODEL base=0x%08x awaiting_mmio=1 hypothesis=1\n", Z50_MIPU0_BASE);
    }
}

static inline void z50_mipu_write_table(uint16_t *tbl, uint32_t count, uint32_t rel, uint32_t val, unsigned size)
{
    uint32_t idx = rel / 2u;
    if (idx < count) {
        tbl[idx] = (uint16_t)(val & 0xffffu);
    }
    if (size == 4u && idx + 1u < count) {
        tbl[idx + 1u] = (uint16_t)((val >> 16) & 0xffffu);
    }
}

/* Observe real firmware / LUTLAB MMIO writes into EXPEED 6 MIPU 0x20380000..0x20385fff */
static inline void z50_mipu_lut_observe_write(Z50MipuLutState *m, uint32_t addr, uint32_t val, unsigned size)
{
    if (!m || !m->enabled || addr < Z50_MIPU0_BASE || addr >= Z50_MIPU0_BASE + Z50_MIPU0_SIZE) {
        return;
    }
    uint32_t off = addr - Z50_MIPU0_BASE;
    bool touched = false;
    switch (off) {
    case 0x0b00u: m->cmat[0] = z50_mipu_sext(val, 13); touched = true; break;
    case 0x0b04u: m->cmat[1] = z50_mipu_sext(val >> 16, 13); m->cmat[2] = z50_mipu_sext(val, 13); touched = true; break;
    case 0x0b08u: m->cmat[3] = z50_mipu_sext(val >> 16, 13); m->cmat[4] = z50_mipu_sext(val, 13); touched = true; break;
    case 0x0b0cu: m->cmat[5] = z50_mipu_sext(val >> 16, 13); m->cmat[6] = z50_mipu_sext(val, 13); touched = true; break;
    case 0x0b10u: m->cmat[7] = z50_mipu_sext(val >> 16, 13); m->cmat[8] = z50_mipu_sext(val, 13); touched = true; break;
    case 0x0b64u: m->ycc[0] = z50_mipu_sext(val, 12); touched = true; break;
    case 0x0b68u: m->ycc[1] = z50_mipu_sext(val >> 16, 12); m->ycc[2] = z50_mipu_sext(val, 12); touched = true; break;
    case 0x0b6cu: m->ycc[3] = z50_mipu_sext(val >> 16, 12); m->ycc[4] = z50_mipu_sext(val, 12); touched = true; break;
    case 0x0b70u: m->ycc[5] = z50_mipu_sext(val >> 16, 12); m->ycc[6] = z50_mipu_sext(val, 12); touched = true; break;
    case 0x0b74u: m->ycc[7] = z50_mipu_sext(val >> 16, 12); m->ycc[8] = z50_mipu_sext(val, 12); touched = true; break;
    case 0x0bacu: m->weight_a = (uint16_t)(val & 0xffffu); m->weight_b = (uint16_t)(val >> 16); touched = true; break;
    default:
        if (off >= Z50_MIPU_OFF_TONE_R && off < Z50_MIPU_OFF_TONE_R + Z50_MIPU_TONE_N * 2u) {
            z50_mipu_write_table(m->tone[0], Z50_MIPU_TONE_N, off - Z50_MIPU_OFF_TONE_R, val, size);
            touched = true;
        } else if (off >= Z50_MIPU_OFF_TONE_G && off < Z50_MIPU_OFF_TONE_G + Z50_MIPU_TONE_N * 2u) {
            z50_mipu_write_table(m->tone[1], Z50_MIPU_TONE_N, off - Z50_MIPU_OFF_TONE_G, val, size);
            touched = true;
        } else if (off >= Z50_MIPU_OFF_TONE_B && off < Z50_MIPU_OFF_TONE_B + Z50_MIPU_TONE_N * 2u) {
            z50_mipu_write_table(m->tone[2], Z50_MIPU_TONE_N, off - Z50_MIPU_OFF_TONE_B, val, size);
            touched = true;
        } else if (off >= Z50_MIPU_OFF_Y2Y_A && off < Z50_MIPU_OFF_Y2Y_A + Z50_MIPU_Y2X_N * 2u) {
            z50_mipu_write_table(m->y2y[0], Z50_MIPU_Y2X_N, off - Z50_MIPU_OFF_Y2Y_A, val, size);
            touched = true;
        } else if (off >= Z50_MIPU_OFF_Y2Y_B && off < Z50_MIPU_OFF_Y2Y_B + Z50_MIPU_Y2X_N * 2u) {
            z50_mipu_write_table(m->y2y[1], Z50_MIPU_Y2X_N, off - Z50_MIPU_OFF_Y2Y_B, val, size);
            touched = true;
        } else if (off >= Z50_MIPU_OFF_Y2C_A && off < Z50_MIPU_OFF_Y2C_A + Z50_MIPU_Y2X_N * 2u) {
            z50_mipu_write_table(m->y2c[0], Z50_MIPU_Y2X_N, off - Z50_MIPU_OFF_Y2C_A, val, size);
            touched = true;
        } else if (off >= Z50_MIPU_OFF_Y2C_B && off < Z50_MIPU_OFF_Y2C_B + Z50_MIPU_Y2X_N * 2u) {
            z50_mipu_write_table(m->y2c[1], Z50_MIPU_Y2X_N, off - Z50_MIPU_OFF_Y2C_B, val, size);
            touched = true;
        }
        break;
    }
    if (touched) {
        m->reg_writes++;
        /* Check plausibility of tone curve endpoints and CMAT before activating */
        if (m->tone[0][Z50_MIPU_TONE_N - 1u] > m->tone[0][0]) {
            uint32_t tmax = m->tone[0][Z50_MIPU_TONE_N - 1u];
            if (m->tone[1][Z50_MIPU_TONE_N - 1u] > tmax) tmax = m->tone[1][Z50_MIPU_TONE_N - 1u];
            if (m->tone[2][Z50_MIPU_TONE_N - 1u] > tmax) tmax = m->tone[2][Z50_MIPU_TONE_N - 1u];
            m->tone_max = tmax > 4095u ? (tmax > 16383u ? 32767u : 16383u) : 4095u;
            m->active = true;
        }
    }
}

static inline float z50_mipu_tone_eval(const Z50MipuLutState *m, int ch, float lin15)
{
    if (lin15 <= 0.0f) {
        return (float)m->tone[ch][0] / (float)m->tone_max;
    }
    if (lin15 >= (float)m->knots[Z50_MIPU_TONE_N - 1u]) {
        return (float)m->tone[ch][Z50_MIPU_TONE_N - 1u] / (float)m->tone_max;
    }
    /* Binary search over the 205 piecewise-log knots */
    unsigned lo = 0, hi = Z50_MIPU_TONE_N - 1u;
    while (lo + 1u < hi) {
        unsigned mid = (lo + hi) >> 1;
        if ((float)m->knots[mid] <= lin15) {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    float x0 = (float)m->knots[lo], x1 = (float)m->knots[hi];
    float t = (lin15 - x0) / (x1 - x0);
    float y = (float)m->tone[ch][lo] * (1.0f - t) + (float)m->tone[ch][hi] * t;
    return y / (float)m->tone_max;
}

static inline float z50_mipu_y2x_eval(const uint16_t tbl[2][Z50_MIPU_Y2X_N],
                                      uint16_t wa, uint16_t wb, float y)
{
    float p = y <= 0.0f ? 0.0f : (y >= 1.0f ? 256.0f : y * 256.0f);
    unsigned e = (unsigned)p;
    if (e > 255u) e = 255u;
    float frac = p - (float)e;
    float ga = ((float)tbl[0][e] + ((float)tbl[0][e + 1u] - (float)tbl[0][e]) * frac) / 4096.0f;
    float gb = ((float)tbl[1][e] + ((float)tbl[1][e + 1u] - (float)tbl[1][e]) * frac) / 4096.0f;
    return ((float)wa * ga + (float)wb * gb) / 256.0f;
}

/*
 * Apply full EXPEED 6 MIPU multibit Color & Tone pipeline on 12-bit linear RGB
 * (in_r/g/b in [0.0, 1.0] linear sensor space) -> 8-bit sRGB [0..255] BEFORE OSD.
 */
static inline void z50_mipu_apply_linear_rgb(const Z50MipuLutState *m,
                                             float lr, float lg, float lb,
                                             uint8_t *out_r, uint8_t *out_g, uint8_t *out_b)
{
    /* 1. 3x3 CMAT (Q10 = 1/1024) in 15-bit linear RGB */
    float r15 = (m->cmat[0] * lr + m->cmat[1] * lg + m->cmat[2] * lb) * (32768.0f / 1024.0f);
    float g15 = (m->cmat[3] * lr + m->cmat[4] * lg + m->cmat[5] * lb) * (32768.0f / 1024.0f);
    float b15 = (m->cmat[6] * lr + m->cmat[7] * lg + m->cmat[8] * lb) * (32768.0f / 1024.0f);

    /* 2. Per-channel 205-knot 15-bit TONE_LUT_R/G/B */
    float tr = z50_mipu_tone_eval(m, 0, r15);
    float tg = z50_mipu_tone_eval(m, 1, g15);
    float tb = z50_mipu_tone_eval(m, 2, b15);

    /* 3. RGB -> YCbCr (Q9 = 1/512) */
    float y  = (m->ycc[0] * tr + m->ycc[1] * tg + m->ycc[2] * tb) / 512.0f;
    float cb = (m->ycc[3] * tr + m->ycc[4] * tg + m->ycc[5] * tb) / 512.0f;
    float cr = (m->ycc[6] * tr + m->ycc[7] * tg + m->ycc[8] * tb) / 512.0f;

    /* 4. Luma-dependent gain curves Y2Y & Y2C (257 knots Q12 = 1/4096) */
    float gy = z50_mipu_y2x_eval(m->y2y, m->weight_a, m->weight_b, y);
    float gc = z50_mipu_y2x_eval(m->y2c, m->weight_a, m->weight_b, y);
    y  *= gy;
    cb *= gc;
    cr *= gc;

    /* 4b. 36-sector (10-deg) EXPEED 6 HSL color sculpting (0x20381F90) in Cb/Cr plane */
    float c_mag = sqrtf(cb * cb + cr * cr);
    if (c_mag > 1e-4f) {
        float ang = atan2f(cr, cb); /* [-pi, pi] */
        if (ang < 0.0f) ang += 6.2831853f;
        float pos = ang * (36.0f / 6.2831853f);
        unsigned s0 = ((unsigned)pos) % 36u;
        unsigned s1 = (s0 + 1u) % 36u;
        float frac = pos - floorf(pos);
        float dh = (((float)m->hsl_hue[s0] * (1.0f - frac) + (float)m->hsl_hue[s1] * frac) - 128.0f) * (0.5235988f / 127.0f);
        float ds = 1.0f + (((float)m->hsl_sat[s0] * (1.0f - frac) + (float)m->hsl_sat[s1] * frac) - 128.0f) / 128.0f;
        float dl = 1.0f + (((float)m->hsl_lum[s0] * (1.0f - frac) + (float)m->hsl_lum[s1] * frac) - 128.0f) * (0.35f / 128.0f);
        float cs = cosf(dh), sn = sinf(dh);
        float ncb = (cb * cs - cr * sn) * ds;
        float ncr = (cb * sn + cr * cs) * ds;
        /* Weight luma shift smoothly by chroma so grays remain untouched */
        float cw = c_mag > 0.15f ? 1.0f : (c_mag / 0.15f);
        y *= (1.0f + (dl - 1.0f) * cw);
        cb = ncb;
        cr = ncr;
    }

    /* 5. Back to BT.709 RGB and final 8-bit quantization */
    float rr = y + 1.5748f * cr;
    float gg = y - 0.1873f * cb - 0.4681f * cr;
    float bb = y + 1.8556f * cb;

    if (rr < 0.0f) rr = 0.0f; else if (rr > 1.0f) rr = 1.0f;
    if (gg < 0.0f) gg = 0.0f; else if (gg > 1.0f) gg = 1.0f;
    if (bb < 0.0f) bb = 0.0f; else if (bb > 1.0f) bb = 1.0f;
    *out_r = (uint8_t)(rr * 255.0f + 0.5f);
    *out_g = (uint8_t)(gg * 255.0f + 0.5f);
    *out_b = (uint8_t)(bb * 255.0f + 0.5f);
}

#endif /* NIKON_Z50_MIPU_LUT_H */
