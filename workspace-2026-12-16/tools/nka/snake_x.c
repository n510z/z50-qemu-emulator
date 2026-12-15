/* SPDX-License-Identifier: GPL-3.0-or-later
 * SNAKE.NKA, exclusive variant: the camera UI tasks are suspended while the game runs (exclusive.h), so the
 * keys reach only the game and nothing repaints the overlay. Started from the camera menu; the menu picture
 * is saved and put back on exit. Keys: arrows steer, OK pauses, MENU quits; touching the screen also quits.
 *
 * NOT verified on the camera: what the suspended tasks do with the key messages queued for them meanwhile.
 */
#include <stdint.h>
#include "z50.h"
#include "apps/snake.h"

static snake_t game;
static int32_t ui[UI_TASK_COUNT];

static int draw(const app_api_t *api)
{
    z50_osd_t s;
    if (!z50_osd(api, &s) || s.w < SNAKE_W * 4 || s.h < SNAKE_H * 4) { return 0; }
    osd_surface_t surface = { s.color, s.alpha, s.w, s.h, s.color_stride, s.alpha_stride };
    snake_render(&game, &surface);
    for (uint32_t y = 0; y < s.h; y++) {                          /* opaque: no live view behind the field */
        uint8_t *row = s.alpha + y * s.alpha_stride;
        for (uint32_t x = 0; x < s.w; x++) { row[x] = 255; }
    }
    z50_osd_flush(api, &s);
    return 1;
}

int32_t snake_main(const app_api_t *api, uint32_t argc, const char *arg)
{
    z50_osd_save_t saved;
    (void)argc; (void)arg;
    if (api->version < NKA_API_VERSION) { return -1; }
    api->tk_dly_tsk(300);                                         /* the menu handler that started us returns first */
    if (!z50_osd(api, &saved.s)) { api->log("snake: overlay state not recognised"); return -2; }
    ui_suspend(ui);
    z50_osd_save(api, &saved);
    for (int i = 0; i < 90 && z50_keys(api); i++) { api->tk_dly_tsk(33); }   /* OK that chose the row is released */

    snake_init(&game, (uint32_t)(uintptr_t)&game ^ z50_ms());
    uint32_t touch = api->touch[0];
    while (game.state != SNAKE_QUIT && !*api->stop_request && api->touch[0] == touch) {
        api->tk_dly_tsk(33);
        snake_tick(&game, (uint16_t)(z50_keys(api) & 0x3fu));
        if (!draw(api)) { break; }
    }
    for (int i = 0; i < 60 && (z50_keys(api) & Z50_MENU); i++) { api->tk_dly_tsk(33); }

    z50_osd_restore(api, &saved);
    ui_resume(ui);
    api->log("snake: exit");
    return (int32_t)game.score;
}
