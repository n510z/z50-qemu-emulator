// SPDX-License-Identifier: GPL-2.0-or-later
/* Experimental JDSDISP3A LCD scanout, instance 1 only. All addresses below
 * are offsets from 0x20144000. Host sampling never writes a guest buffer. */
#ifndef NIKON_Z50_JDSDISP_H
#define NIKON_Z50_JDSDISP_H

/* Integer placement on a 60 Hz grid. Don't accumulate a rounded period or
 * replay missed interrupt pulses after a long pause. */
static inline int64_t z50_jds_next_tick(int64_t now)
{
    int64_t sec = now / 1000000000;
    int64_t frame = ((now % 1000000000) * 60) / 1000000000 + 1;
    return sec * 1000000000 + (frame * 1000000000 + 59) / 60;
}

static inline bool z50_jds_vsync(uint32_t *r)
{
    /* INTF cause, interface routing and its W1C acknowledgment stay in the
     * existing display controller. No interrupt on a disabled interface. */
    const uint32_t vf = 1u << 16;
    if (!(r[0x1100/4] & 3) || !(r[0x1210/4] & vf) || (r[0x1214/4] & vf)) {
        return false;
    }
    r[0x1214/4] |= vf;
    return true;
}

typedef struct Z50JdsAxis {
    unsigned m, n, span;
} Z50JdsAxis;

static inline bool z50_jds_axis(Z50JdsAxis *a, unsigned length, uint32_t reg)
{
    /* linux3/tools/lch_probe.py and linux3/docs/02: scale M/N, 1/2..8.
     * The all-zero reset pair is treated as bypass. */
    a->m = reg & 31;
    a->n = (reg >> 8) & 31;
    if (!reg) {
        a->m = a->n = 1;
    }
    if (!length || !a->n || 2*a->m < a->n || a->m > 8*a->n) {
        return false;
    }
    a->span = length*a->m / a->n;
    return a->span != 0;
}

typedef struct Z50JdsLive {
    Z50JdsAxis x, y;
    unsigned width, height, pitch, cpitch, rows, left, top;
    uint32_t luma, chroma;
    bool nv12, bilinear;
} Z50JdsLive;

static inline bool z50_jds_live(Z50JdsLive *v, const uint32_t *r)
{
    uint32_t fmt = r[0x200/4] & ~0x100u;
    unsigned bank = (r[0x260/4] >> 8) & 3;
    v->width = r[0x204/4] & 0xffff;
    v->height = r[0x204/4] >> 16;
    v->left = r[0x600/4] & 0xffff;
    v->top = r[0x600/4] >> 16;
    v->pitch = r[0x240/4];
    v->cpitch = r[0x250/4];
    v->luma = r[0x210/4 + bank];
    v->chroma = r[0x220/4 + bank];
    v->nv12 = fmt == 0x300004;
    v->rows = v->nv12 ? v->height/2 : v->height;
    v->bilinear = r[0x400/4] & 1;
    return (r[0x110/4] & 1) && (v->nv12 || fmt == 0x300000) &&
        !(v->width & 1) && v->rows && v->width <= 1440 && v->height <= 960 &&
        v->pitch >= v->width && v->pitch <= 8192 &&
        v->cpitch >= v->width && v->cpitch <= 8192 &&
        z50_jds_axis(&v->x, v->width, r[0x404/4]) &&
        z50_jds_axis(&v->y, v->height, r[0x408/4]) &&
        v->left + v->x.span <= 720 && v->top + v->y.span <= 480;
}

/* Top-left sample phase and chroma siting are hypotheses. Clip adjacent taps
 * at the visible edge, never sample pitch padding or a missing odd UV row. */
static inline uint8_t z50_jds_sample(const uint8_t *src, unsigned pitch, unsigned step,
                                     unsigned w, unsigned h, unsigned x, unsigned y,
                                     bool bilinear)
{
    unsigned i = MIN(x >> 8, w-1), j = MIN(y >> 8, h-1);
    const uint8_t *p = src + (size_t)j*pitch + i*step;
    if (!bilinear) {
        return p[0];
    }
    unsigned dx = i+1 < w ? step : 0, dy = j+1 < h ? pitch : 0;
    unsigned fx = x & 255, fy = y & 255;
    unsigned a = (256-fx)*p[0] + fx*p[dx];
    unsigned b = (256-fx)*p[dy] + fx*p[dy+dx];
    return ((256-fy)*a + fy*b + 32768) >> 16;
}

static inline void z50_jds_fetch(const Z50JdsLive *v, const uint8_t *yp, const uint8_t *up,
                                 unsigned x, unsigned y, uint8_t *p)
{
    unsigned sx = (x-v->left)*v->x.n*256/v->x.m;
    unsigned sy = (y-v->top)*v->y.n*256/v->y.m;
    p[0] = z50_jds_sample(yp, v->pitch, 1, v->width, v->height, sx, sy, v->bilinear);
    /* Keep each chroma pair intact at unity. Interpolate chroma only along
     * resized axes, at the same normalized position as the luma sample. */
    unsigned cx = v->x.n == v->x.m ? (sx/2 & ~255u) : sx/2;
    unsigned cy = v->nv12 ? sy/2 : sy;
    if (v->y.n == v->y.m) {
        cy &= ~255u;
    }
    for (unsigned c = 0; c < 2; ++c) {
        p[1+c] = z50_jds_sample(up+c, v->cpitch, 2, v->width/2, v->rows,
                                 cx, cy, v->bilinear);
    }
}

static inline bool z50_jds_overlay(const uint32_t *g)
{
    /* Camera's full 720x480 YYUV422A single region. Region mosaics and
     * non-zero offsets require additional descriptors and are not inferred. */
    return (g[0x110/4] & 1) && (g[0x200/4] == 0x30006 || g[0x200/4] == 0x30016) &&
        g[0x204/4] == (480u << 16 | 720u) && !g[0x580/4] &&
        (!g[0x400/4] || g[0x400/4] == g[0x204/4]) &&
        g[0x500/4] == 1440 && g[0x540/4] == 720;
}

static inline void z50_jds_blend(uint8_t *p, const uint8_t *color, unsigned index,
                                 unsigned alpha, unsigned global)
{
    unsigned a = (alpha*global+127)/255;
    const uint8_t *q = color + (index & ~1u)*2;
    for (unsigned c = 0; c < 3; ++c) {
        unsigned value = q[c ? c+1 : (index & 1)];
        p[c] = (a*value + (255-a)*p[c] + 127)/255;
    }
}

/* Stock C2.60 at 0x1063a7f4 contains {16384,0,23040,...}, a full-range
 * signed Q14 YCbCr->RGB matrix. Two register words per output component.
 * Approximate composition in YCbCr; no claim about internal precision. */
static inline void z50_jds_csc(const uint32_t *m, uint8_t *p)
{
    int y = p[0], u = p[1]-128, v = p[2]-128;
    for (unsigned c = 0; c < 3; ++c) {
        int a = (int16_t)m[2*c], b = (int16_t)(m[2*c] >> 16), d = (int16_t)m[2*c+1];
        int value = (a*y + b*u + d*v + 8192) >> 14;
        p[c] = CLAMP(value, 0, 255);
    }
}
#endif
