/* SPDX-License-Identifier: GPL-3.0-or-later
 * Application-side helpers for the Nikon Z50 C2.60 (NKA applications, docs/research/APPS-PLATFORM-RU.md).
 *
 * The loader's table app_api_t (API version 1) is fixed in the flashed image. Everything an application
 * needs beyond it lives here as direct C2.60 addresses, so a new helper needs no reflash.
 * Evidence: [К] camera, [Q] native QEMU, [S] static (stock bytes), [М] model.
 */
#ifndef NKA_Z50_H
#define NKA_Z50_H
#include <stdint.h>
#include "fw/app_api.h"
#include "hw/hw_map_ext.h"
#include "exclusive.h"

/* ---------- keys: decoded state of the stock key codec 0x10245fd6, three words at api->buttons ----------
 * Arrows, OK, MENU: [К E-01]. The rest: [S] the codec run in Unicorn (reports/s140/keymap-codec.json),
 * frame offsets of docs/KEYMAP-Z50-RU.md map to these bits; the six camera-verified ones come out the same. */
enum {
    Z50_UP = 1u << 0, Z50_DOWN = 1u << 1, Z50_LEFT = 1u << 2, Z50_RIGHT = 1u << 3, Z50_OK = 1u << 4, Z50_MENU = 1u << 5,
    Z50_FN1 = 1u << 6, Z50_FN2 = 1u << 7, Z50_I = 1u << 8, Z50_AEL = 1u << 9, Z50_ISO = 1u << 10, Z50_EXPCOMP = 1u << 11,
    Z50_DELETE = 1u << 12, Z50_REC = 1u << 13, Z50_SHUTTER_HALF = 1u << 14, Z50_SHUTTER_FULL = 1u << 15,
};
static const uint8_t Z50_KEYMAP[16][2] = {       /* {word, bit} in the order of the Z50_* bits */
    {0, 5}, {0, 4}, {0, 6}, {0, 7}, {1, 0}, {1, 15}, {0, 14}, {2, 14}, {1, 10}, {0, 13}, {1, 29}, {0, 10},
    {1, 14}, {1, 13}, {0, 31}, {0, 30},
};

static uint32_t z50_keys(const app_api_t *api)
{
    uint32_t keys = 0;
    for (uint32_t i = 0; i < 16; i++) {
        if ((api->buttons[Z50_KEYMAP[i][0]] >> Z50_KEYMAP[i][1]) & 1u) { keys |= 1u << i; }
    }
    return keys;
}

/* ---------- time: tk_get_otm 0x10036174 (ARM wrapper [S]; milliseconds since boot [Q S140]) ---------- */
static uint32_t z50_ms(void)
{
    uint32_t systim[2] = { 0, 0 };                /* SYSTIM { W hi; UW lo; } */
    ((int32_t (*)(uint32_t *))0x10036174u)(systim);
    return systim[1];
}

/* ---------- files: the calls the loader itself uses to read the application ([Q S138], [К] S138 loads) ---------- */
typedef struct { uint32_t w[12]; } z50_file_t;   /* +0 path, +4 mode, +8 handle */
#define Z50_FILE_OK 0x04390080u

static int z50_open_read(const app_api_t *api, z50_file_t *f, const char *path)
{
    api->bzero(f, sizeof *f);
    api->file_path(f, path);
    return (uint32_t)api->file_open(f, 0, 0) == Z50_FILE_OK;
}

/* Sequential read into HEAP memory (api->malloc); returns the bytes read. 16 KiB per call. */
static uint32_t z50_read(const app_api_t *api, z50_file_t *f, void *buffer, uint32_t length)
{
    uint32_t total = 0;
    while (total < length) {
        uint32_t part = length - total > 0x4000u ? 0x4000u : length - total, got = 0;
        uint8_t *at = (uint8_t *)buffer + total;
        api->cache_clean_inval(at, part);         /* the card driver may fill the buffer past the CPU cache */
        if (((uint32_t (*)(void *, void *, uint32_t, uint32_t *))0x102e37b9u)(f, at, part, &got) != Z50_FILE_OK) { break; }
        total += got;
        if (got != part) { break; }
    }
    return total;
}

/* Whole file from heap memory (api->malloc or the application's own data); 1 = written. Open mode 0x301 [К S20]. */
static int z50_save(const app_api_t *api, const char *path, const void *data, uint32_t length)
{
    z50_file_t f;
    uint32_t put = 0;
    api->bzero(&f, sizeof f);
    api->file_path(&f, path);
    if ((uint32_t)api->file_open(&f, 0x301, 0) != Z50_FILE_OK) { return 0; }
    api->cache_clean((void *)(uintptr_t)data, length);
    api->file_write((int32_t)f.w[2], data, length, &put);
    api->file_close(&f);
    return put == length;
}

/* ---------- folders: 0x102e38ba(folder, attribute mask, callback) ----------
 * [Q S142] native QEMU, reports/s142/dir-probe.json: the callback gets every entry of the folder (0x220 bytes:
 * +0 "NAME.EXT" with a zero at the end, +0x20e attributes, +0x218 size) and returns 0 to go on; the call
 * returns 0x04390084 at the end of the folder, also for a folder that does not exist. Mask 0x27 = files
 * (0x37 leaves out files without attributes). Names are the short 8.3 ones: a file with a long name is listed
 * as LONGNA~1.EXT. The callback runs in the file service task: copy what is needed and return.
 * [S] the stock caller 0x102b18fe lists "A:\NIKON\IPTC\" the same way. */
#define Z50_ENTRY_ATTRIBUTES 0x20eu
#define Z50_ENTRY_SIZE       0x218u
#define Z50_LIST_END         0x04390084u
typedef int32_t (*z50_entry_fn)(const uint8_t *entry);

static uint32_t z50_list(const char *folder, z50_entry_fn each)
{
    return ((uint32_t (*)(const char *, uint32_t, z50_entry_fn))0x102e38bbu)(folder, 0x27u, each);
}

/* ---------- screen: the GUI overlay of the LCD controller ([К] S138 Snake draws there) ----------
 * Colour plane: pairs of pixels [Y0, Y1, U, V]; alpha plane: one byte per pixel (0 = live view shows). */
typedef struct {
    uint8_t *color, *alpha;
    uint16_t w, h, color_stride, alpha_stride;
} z50_osd_t;

static int z50_osd(const app_api_t *api, z50_osd_t *s)
{
    volatile uint32_t *lcd = api->disp_lcd;
    uint32_t size = lcd[DISP_OSD_SIZE / 4], color = lcd[DISP_OSD_COLOR / 4], alpha = lcd[DISP_OSD_ALPHA / 4];
    s->w = (uint16_t)size;
    s->h = (uint16_t)(size >> 16);
    s->color_stride = (uint16_t)lcd[DISP_OSD_COLOR_STR / 4];
    s->alpha_stride = (uint16_t)lcd[DISP_OSD_ALPHA_STR / 4];
    s->color = (uint8_t *)(uintptr_t)color;
    s->alpha = (uint8_t *)(uintptr_t)alpha;
    return (lcd[DISP_OSD_ENABLE / 4] & 1u) && (lcd[DISP_OSD_FORMAT / 4] & 0xffu) == 0x06u
        && s->w >= 64 && s->w <= 1024 && !(s->w & 1u) && s->h >= 64 && s->h <= 768
        && s->color_stride >= s->w * 2u && s->color_stride <= 4096 && !(s->color_stride & 3u)
        && s->alpha_stride >= s->w && s->alpha_stride <= 2048
        && color >= 0x40000000u && alpha >= 0x40000000u && !(color & 3u) && !(alpha & 3u);
}

static void z50_osd_flush(const app_api_t *api, const z50_osd_t *s)
{
    api->cache_clean(s->color, (uint32_t)s->color_stride * s->h);   /* the display reads by DMA */
    api->cache_clean(s->alpha, (uint32_t)s->alpha_stride * s->h);
}

/* One colour as the word written for a pair of pixels. */
static uint32_t z50_yuv_pair(uint8_t r, uint8_t g, uint8_t b)
{
    int y = ((66 * r + 129 * g + 25 * b + 128) >> 8) + 16;
    int u = ((-38 * r - 74 * g + 112 * b + 128) >> 8) + 128;
    int v = ((112 * r - 94 * g - 18 * b + 128) >> 8) + 128;
    return (uint32_t)y | (uint32_t)y << 8 | (uint32_t)u << 16 | (uint32_t)v << 24;
}

/* The camera picture under the application: saved before drawing, put back on exit. 0 when no memory. */
typedef struct { uint8_t *copy; z50_osd_t s; } z50_osd_save_t;

static void z50_osd_save(const app_api_t *api, z50_osd_save_t *k)
{
    uint32_t color = (uint32_t)k->s.color_stride * k->s.h, alpha = (uint32_t)k->s.alpha_stride * k->s.h;
    k->copy = api->malloc(color + alpha, 0);
    if (k->copy) { api->memcpy(k->copy, k->s.color, color); api->memcpy(k->copy + color, k->s.alpha, alpha); }
}

static void z50_osd_restore(const app_api_t *api, z50_osd_save_t *k)
{
    uint32_t color = (uint32_t)k->s.color_stride * k->s.h, alpha = (uint32_t)k->s.alpha_stride * k->s.h;
    if (k->copy) {
        api->memcpy(k->s.color, k->copy, color);
        api->memcpy(k->s.alpha, k->copy + color, alpha);
        api->free(k->copy);
        k->copy = 0;
    } else {
        api->bzero(k->s.alpha, alpha);
    }
    z50_osd_flush(api, &k->s);
}
#endif
