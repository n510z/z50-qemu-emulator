/* Z50 port: device behavior and address comments inherited from Z30;
 * validate each against Z50 traces before treating it as Z50 evidence. */
/* Ported from WonderLantern Z7 C3.80: hardware semantics are
 * compatibility hypotheses until observed with Z50 C1.20. See NOTICE.md. */
/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pure functional pixel conversion/cache; no guest memory, IRQ or GUI access.
 * Identity is a full byte comparison, including RAW row padding. Every input
 * change invalidates all three output geometries. Bounded to one RAW frame
 * and three NV12 images; destinations are intentionally not part of this cache.
 */
#include <math.h>

typedef struct Z50ISPOutput {
    unsigned width, height, stride;
    uint8_t *data;
} Z50ISPOutput;
typedef struct Z50ISPImages {
    uint8_t *raw;
    /* Source geometry: RGGB cells and byte row stride of LE-u16 samples. */
    size_t raw_bytes;
    unsigned cells_w, cells_h, raw_stride;
    uint8_t tone[4096];
    char *sha;
    Z50ISPOutput output[3];
    uint64_t hits, misses;
    bool disable_cache;
} Z50ISPImages;

static Z50ISPImages *z50_isp_images_new(bool disable_cache)
{
    Z50ISPImages *p = g_new0(Z50ISPImages, 1);
    p->disable_cache = disable_cache;
    for (unsigned i = 0; i < 4096; i++) {
        double v = CLAMP(((double)i - 64) / (4095 - 64), 0, 1);
        v = v <= 0.0031308 ? 12.92 * v : 1.055 * pow(v, 1.0 / 2.4) - 0.055;
        p->tone[i] = CLAMP(lrint(v * 255), 0, 255);
    }
    return p;
}

static void z50_isp_images_input(Z50ISPImages *p, const uint8_t *raw, size_t bytes,
                                 unsigned cells_w, unsigned cells_h, unsigned raw_stride)
{
    if (p->raw && p->raw_bytes == bytes && p->cells_w == cells_w &&
        p->cells_h == cells_h && p->raw_stride == raw_stride &&
        !memcmp(p->raw, raw, bytes)) { return; }
    g_free(p->raw);
    p->raw = g_memdup2(raw, bytes);
    p->raw_bytes = bytes;
    p->cells_w = cells_w; p->cells_h = cells_h; p->raw_stride = raw_stride;
    g_free(p->sha);
    p->sha = g_compute_checksum_for_data(G_CHECKSUM_SHA256, raw, bytes);
    for (unsigned i = 0; i < 3; i++) {
        g_clear_pointer(&p->output[i].data, g_free);
    }
}

static const uint8_t *z50_isp_images_output(Z50ISPImages *p, unsigned channel,
                                         unsigned w, unsigned h, unsigned stride)
{
    if (!p->raw || channel >= 3 || !w || !h || (w & 1) || (h & 1) ||
        w > 1920 || h > 1280 || stride < w || stride > 2048) { return NULL; }
    Z50ISPOutput *out = &p->output[channel];
    if (!p->disable_cache && out->data && out->width == w && out->height == h && out->stride == stride) {
        p->hits++; return out->data;
    }
    p->misses++;
    g_free(out->data);
    size_t ybytes = (size_t)stride * h;
    out->data = g_malloc(ybytes + ybytes / 2);
    out->width = w; out->height = h; out->stride = stride;
    uint8_t *yp = out->data, *uvp = out->data + ybytes;
    memset(yp, 16, ybytes); memset(uvp, 128, ybytes / 2);
    /* Hoist integer resampling divisions out of the per-pixel loop. Exact
     * same RGGB-cell selection and rounding as the original implementation. */
    unsigned xmap[1920], ymap[1280];
    const unsigned rs = p->raw_stride;
    for (unsigned x = 0; x < w; x++) { xmap[x] = MIN(p->cells_w - 1, (uint64_t)x * p->cells_w / w) * 4; }
    for (unsigned y = 0; y < h; y++) { ymap[y] = MIN(p->cells_h - 1, (uint64_t)y * p->cells_h / h) * 2 * rs; }
    for (unsigned y = 0; y < h; y += 2) {
        for (unsigned x = 0; x < w; x += 2) {
            unsigned sum_r = 0, sum_g = 0, sum_b = 0;
            for (unsigned dy = 0; dy < 2; dy++) {
                for (unsigned dx = 0; dx < 2; dx++) {
                    const uint8_t *q = p->raw + ymap[y+dy] + xmap[x+dx];
                    unsigned red = p->tone[lduw_le_p(q) & 4095];
                    unsigned green = p->tone[((lduw_le_p(q+2) & 4095) + (lduw_le_p(q+rs) & 4095) + 1) / 2];
                    unsigned blue = p->tone[lduw_le_p(q+rs+2) & 4095];
                    yp[(y+dy)*stride+x+dx] = CLAMP(((66*red+129*green+25*blue+128)>>8)+16,16,235);
                    sum_r += red; sum_g += green; sum_b += blue;
                }
            }
            int red = (sum_r+2)/4, green = (sum_g+2)/4, blue = (sum_b+2)/4;
            uvp[(y/2)*stride+x] = CLAMP(((-38*red-74*green+112*blue+128)>>8)+128,16,240);
            uvp[(y/2)*stride+x+1] = CLAMP(((112*red-94*green-18*blue+128)>>8)+128,16,240);
        }
    }
    return out->data;
}

static void G_GNUC_UNUSED z50_isp_images_free(Z50ISPImages *p)
{
    if (!p) { return; }
    for (unsigned i = 0; i < 3; i++) { g_free(p->output[i].data); }
    g_free(p->raw); g_free(p->sha); g_free(p);
}
