/* SPDX-License-Identifier: GPL-3.0-or-later
 * NKA1 application loader for the Nikon Z50 C2.60 EG image (appended code, linked at its final address).
 *
 * The image is read-only for the CPU: no .data / .bss here, state lives in four RAM words.
 * Runs only in movie mode (setting 0x158e == 1). Nothing here is called from the photo path.
 * File read: open mode 0 + 0x102e37b8, proven in native QEMU (reports/s138/read-probe.json).
 */
#include <stdint.h>
#include "fw/app_api.h"
#include "fw/exmcu.h"

#define FILE_OK      0x04390080u
#define RUN_MAGIC    0x314e5552u                      /* 'RUN1' */
#define STATE        ((volatile uint32_t *)NKA_STATE) /* [0] run flag, [1] stop request, [2] last result, [3] last log */
#define MOVIE_SETTING 0x158eu

typedef struct { uint32_t w[12]; } file_ctx_t;       /* +0 path, +4 mode, +8 handle */

/* firmware entry points: Thumb = odd, ARM = even */
#define fw_bzero        ((void (*)(void *, uint32_t))0x10173019u)
#define fw_malloc       ((void *(*)(uint32_t, uint32_t))0x10172349u)
#define fw_free         ((void (*)(void *))0x1017235bu)
#define fw_memcpy       ((void *(*)(void *, const void *, uint32_t))0x10172fb4u)
#define fw_cache_ci     ((void (*)(void *, uint32_t))0x101db081u)
#define fw_cache_clean  ((void (*)(void *, uint32_t))0x101db011u)
#define fw_cache_inval  ((void (*)(void *, uint32_t))0x101db04du)
#define fw_cre_tsk      ((int32_t (*)(const void *))0x10035fdcu)
#define fw_sta_tsk      ((int32_t (*)(int32_t, int32_t))0x10036444u)
#define fw_del_tsk      ((int32_t (*)(int32_t))0x10036048u)
#define fw_dly_tsk      ((int32_t (*)(int32_t))0x10036094u)
#define fw_ext_tsk      ((void (*)(void))0x100360e4u)
#define fw_exd_tsk      ((void (*)(void))0x1005223cu)
#define fw_path         ((void (*)(void *, const char *))0x102e3643u)
#define fw_open         ((int32_t (*)(void *, uint32_t, uint32_t))0x102e3647u)
#define fw_read_ctx     ((uint32_t (*)(void *, void *, uint32_t, uint32_t *))0x102e37b9u)
#define fw_read         ((int32_t (*)(int32_t, void *, uint32_t, uint32_t *))0x102924cbu)
#define fw_write        ((int32_t (*)(int32_t, const void *, uint32_t, uint32_t *))0x102924fbu)
#define fw_close        ((int32_t (*)(void *))0x102e36d3u)
#define fw_setting      ((uint32_t (*)(uint32_t, uint32_t, uint32_t, uint32_t))0x10172413u)

static uint32_t setting_get(uint32_t id) { return fw_setting(id, 0, 0, 0); }
static void app_log(const char *message) { STATE[3] = (uint32_t)message; }

static const char APP_PATH[] = "A:\\SNAKE.NKA";

static const app_api_t API = {
    .version = NKA_API_VERSION, .size = sizeof(app_api_t),
    .malloc = fw_malloc, .free = fw_free, .memcpy = fw_memcpy, .bzero = fw_bzero,
    .cache_clean_inval = fw_cache_ci, .cache_clean = fw_cache_clean, .cache_inval = fw_cache_inval,
    .tk_cre_tsk = fw_cre_tsk, .tk_sta_tsk = fw_sta_tsk, .tk_dly_tsk = fw_dly_tsk,
    .tk_ext_tsk = fw_ext_tsk, .tk_exd_tsk = fw_exd_tsk,
    .file_path = fw_path, .file_open = fw_open, .file_read = fw_read, .file_write = fw_write, .file_close = fw_close,
    .settings_get = setting_get,
    .buttons = (volatile const uint32_t *)EXMCU_KEYS_STATE,
    .disp_lcd = (volatile uint32_t *)0x20144000u,
    .keymap = EXMCU_KEYMAP_Z50, .keymap_count = EXMCU_KEYMAP_Z50_COUNT,
    .log = app_log,
    .stop_request = (volatile uint32_t *)(NKA_STATE + 4),
    .touch = (volatile const uint32_t *)0xc18171a4u,
};

/* Read into heap memory only. The lines of the buffer leave the CPU cache first: whether the card
 * driver copies or uses DMA into the caller's buffer is not known (S28: stale cache vs SD DMA). */
static int read_exact(file_ctx_t *f, void *buffer, uint32_t length)
{
    uint32_t got = 0;
    fw_cache_ci(buffer, length);
    return fw_read_ctx(f, buffer, length, &got) == FILE_OK && got == length;
}

static int header_ok(const nka_header_t *h)
{
    return h->magic == NKA_MAGIC && h->hdr_size == sizeof(nka_header_t) && h->api_version <= NKA_API_VERSION
        && h->image_size && h->image_size <= NKA_MAX_IMAGE && h->bss_size <= NKA_MAX_IMAGE
        && (h->entry_off & ~1u) < h->image_size && !(h->reloc_off & 3u) && !(h->image_size & 3u)
        && h->reloc_off <= h->image_size && h->reloc_count <= (h->image_size - h->reloc_off) / 4u;
}

/* Load one NKA1 file and run its entry in the calling task. Result < 0: loader error. */
int32_t nka_run(const char *path)
{
    file_ctx_t f;
    nka_header_t h;
    int32_t result = -10;
    fw_bzero(&f, sizeof f);
    fw_path(&f, path);
    if ((uint32_t)fw_open(&f, 0, 0) != FILE_OK) { return result; }
    uint8_t *image = 0;
    nka_header_t *head = fw_malloc(64, 0);
    result = -11;
    if (head && read_exact(&f, head, sizeof h)) {
        h = *head;
        result = -12;
        if (header_ok(&h)) {
            image = fw_malloc(h.image_size + h.bss_size, 0);
            result = -13;
            if (image && read_exact(&f, image, h.image_size)) {
                result = nka_crc16(image, h.image_size) == h.crc16 ? 0 : -14;
            }
        }
    }
    if (head) { fw_free(head); }
    fw_close(&f);
    if (result == 0) {
        const uint32_t *reloc = (const uint32_t *)(image + h.reloc_off);
        for (uint32_t i = 0; i < h.reloc_count && result == 0; i++) {
            if ((reloc[i] & 3u) || reloc[i] > h.image_size - 4u) { result = -15; }
        }
        for (uint32_t i = 0; i < h.reloc_count && result == 0; i++) {
            *(uint32_t *)(image + reloc[i]) += (uint32_t)image;
        }
        if (result == 0) {
            fw_bzero(image + h.image_size, h.bss_size);
            fw_cache_ci(image, h.image_size + h.bss_size);
            result = ((nka_entry_t)(image + h.entry_off))(&API, 0, 0);
        }
    }
    if (image) { fw_free(image); }
    return result;
}

static void app_task(int32_t stacd, void *exinf)
{
    (void)stacd; (void)exinf;
    STATE[2] = (uint32_t)nka_run(APP_PATH);
    STATE[0] = 0;
    fw_exd_tsk();
}

/* Start the application task (S27 recipe: attr 0x41, priority 0x26, object name at +0x30).
 * A second call while the application runs asks it to stop. */
int32_t nka_spawn(void)
{
    uint32_t ctsk[14];
    if (STATE[0] == RUN_MAGIC) { STATE[1] = 1; return 1; }
    fw_bzero(ctsk, sizeof ctsk);
    ctsk[1] = 0x41;
    ctsk[2] = (uint32_t)app_task;
    ctsk[3] = 0x26;
    ctsk[4] = 0x4000;
    ctsk[12] = 0x41414b4e;                            /* "NKAAPP" */
    ctsk[13] = 0x00005050;
    STATE[1] = 0;
    STATE[2] = 0;
    STATE[0] = RUN_MAGIC;
    int32_t id = fw_cre_tsk(ctsk);
    if (id <= 0) { STATE[0] = 0; STATE[2] = (uint32_t)id; return id; }
    int32_t started = fw_sta_tsk(id, 0);
    if (started < 0) { fw_del_tsk(id); STATE[0] = 0; STATE[2] = (uint32_t)started; return started; }
    return 0;
}

/* Menu row handler. */
int32_t nka_menu(void)
{
    if (setting_get(MOVIE_SETTING) == 1) { nka_spawn(); }
    return 0;
}
