/* SPDX-License-Identifier: GPL-3.0-or-later
 * SNAKE.NKA entry for the Z50 loader. Game core: firewere/firmware/src/apps/snake/snake_core.c (host-tested).
 *
 * NOT verified on the camera: drawing into the GUI overlay (planes read from the LCD controller
 * registers, format 0x107 is a model) and the keys while the camera UI also receives them.
 * Keys: polled from the decoded MCU state 0xc25565e8 (camera-verified by USB polling, E-01).
 *
 * Flow: started from the camera menu, so the game first waits until MENU was pressed and released
 * (the user leaves the menu) or 8 s passed. Then: arrows steer, OK pauses, MENU quits.
 */
#include <stdint.h>
#include "fw/app_api.h"
#include "fw/exmcu.h"
#include "hw/hw_map_ext.h"
#include "apps/snake.h"
#ifdef NKA_EXCLUSIVE
#include "exclusive.h"
/* Camera UI tasks (object names read on the camera, reports/s137/tasks-playback.jsonl): they take the
 * key messages and repaint the overlay. Suspended while the game runs, resumed in reverse order. */
static const char *const UI_TASKS[] = { "APPIDLE", "APPMENU", "APPPLAY", "APPLV", "APPMSG", "APPTHUMB" };
#define UI_COUNT (sizeof UI_TASKS / sizeof UI_TASKS[0])
static int32_t ui_id[UI_COUNT];
#endif

static snake_t game;

static uint16_t read_keys(const app_api_t *api)
{
    const exmcu_keymap_t *map = (const exmcu_keymap_t *)api->keymap;
    uint16_t keys = 0;
    for (uint32_t i = 0; i < api->keymap_count; i++) {
        if (map[i].word < 2 && ((api->buttons[map[i].word] >> map[i].bit) & 1u)) { keys |= map[i].key; }
    }
    return keys;
}

static uint32_t lcd(const app_api_t *api, uint32_t off) { return api->disp_lcd[off / 4]; }

/* Current overlay planes; 0 when the controller state is not the one this code was written for. */
static int surface(const app_api_t *api, osd_surface_t *s)
{
    uint32_t size = lcd(api, DISP_OSD_SIZE);
    uint32_t color = lcd(api, DISP_OSD_COLOR), alpha = lcd(api, DISP_OSD_ALPHA);
    s->w = (uint16_t)(size & 0xffffu);
    s->h = (uint16_t)(size >> 16);
    s->color_stride = (uint16_t)lcd(api, DISP_OSD_COLOR_STR);
    s->alpha_stride = (uint16_t)lcd(api, DISP_OSD_ALPHA_STR);
    s->color = (uint8_t *)(uintptr_t)color;
    s->alpha = (uint8_t *)(uintptr_t)alpha;
    return (lcd(api, DISP_OSD_ENABLE) & 1u) && (lcd(api, DISP_OSD_FORMAT) & 0xffu) == 0x06u
        && s->w >= SNAKE_W * 4 && s->w <= 1024 && !(s->w & 1u) && s->h >= SNAKE_H * 4 && s->h <= 768
        && s->color_stride >= s->w * 2u && s->color_stride <= 4096 && s->alpha_stride >= s->w && s->alpha_stride <= 2048
        && color >= 0x40000000u && alpha >= 0x40000000u && !(color & 3u) && !(alpha & 3u);
}

static int draw(const app_api_t *api)
{
    osd_surface_t s;
    if (!surface(api, &s)) { return 0; }
    snake_render(&game, &s);
    api->cache_clean(s.color, (uint32_t)s.color_stride * s.h);   /* the display reads by DMA, past the CPU cache */
    api->cache_clean(s.alpha, (uint32_t)s.alpha_stride * s.h);
    return 1;
}

int32_t snake_main(const app_api_t *api, uint32_t argc, const char *arg)
{
    (void)argc; (void)arg;
    if (api->version < NKA_API_VERSION || !api->keymap_count) { return -1; }

    int seen_menu = 0;
    for (int i = 0; i < 240 && !*api->stop_request; i++) {
        api->tk_dly_tsk(33);
        uint16_t keys = read_keys(api);
        if (seen_menu && !(keys & KEY_MENU)) { break; }
        if (keys & KEY_MENU) { seen_menu = 1; }
    }
    for (int i = 0; i < 20; i++) { api->tk_dly_tsk(33); }

    snake_init(&game, (uint32_t)(uintptr_t)&game ^ api->buttons[0] ^ lcd(api, DISP_OSD_COLOR));
    if (!draw(api)) { api->log("snake: overlay state not recognised"); return -2; }

#ifdef NKA_EXCLUSIVE
    for (uint32_t i = 0; i < UI_COUNT; i++) {
        ui_id[i] = task_by_name(UI_TASKS[i]);
        if (ui_id[i] > 0 && tk_sus_tsk(ui_id[i]) < 0) { ui_id[i] = 0; }
    }
    uint32_t touch = api->touch[0];
#endif
    while (game.state != SNAKE_QUIT && !*api->stop_request) {
        api->tk_dly_tsk(33);
        snake_tick(&game, read_keys(api));
        draw(api);                                    /* every frame: the GUI repaints over us (S138 camera report) */
#ifdef NKA_EXCLUSIVE
        if (api->touch[0] != touch) { break; }        /* way out if the keys stop arriving: touch the screen */
#endif
    }
#ifdef NKA_EXCLUSIVE
    for (uint32_t i = UI_COUNT; i-- > 0;) {
        if (ui_id[i] > 0) { tk_rsm_tsk(ui_id[i]); }
    }
#endif

    osd_surface_t s;
    if (surface(api, &s)) {                                       /* transparent overlay; the GUI repaints itself */
        api->bzero(s.alpha, (uint32_t)s.alpha_stride * s.h);
        api->cache_clean(s.alpha, (uint32_t)s.alpha_stride * s.h);
    }
    api->log("snake: exit");
    return (int32_t)game.score;
}
