/* SPDX-License-Identifier: GPL-3.0-or-later
 * QEMU self-test of nka/exclusive.h and the kernel clock: a worker task counts, the main task suspends and
 * resumes it. Writes A:\WDHELLO.BIN (64 bytes): 'SUS1', id from tk_cre_tsk, id found by name, tk_sus_tsk
 * result, tk_rsm_tsk result, counter before suspend, right after, 400 ms later, 400 ms after resume,
 * id of a missing name, worker exit flag, then tk_get_otm 0x10036174: SYSTIM {hi, lo} before and after the
 * 400 ms wait, and its return code.
 */
#include <stdint.h>
#include "fw/app_api.h"
#include "exclusive.h"

static const app_api_t *volatile services;
static volatile uint32_t counter, quit;
static uint32_t out[16];

static void worker(int32_t stacd, void *exinf)
{
    (void)stacd; (void)exinf;
    while (!quit) { counter++; services->tk_dly_tsk(20); }
    quit = 2;
    services->tk_exd_tsk();
}

int32_t sustest_main(const app_api_t *api, uint32_t argc, const char *arg)
{
    uint32_t ctsk[14], ctx[12], put = 0;
    int32_t (*tk_get_otm)(uint32_t *) = (int32_t (*)(uint32_t *))0x10036174u;
    (void)argc; (void)arg;
    services = api;
    api->bzero(ctsk, sizeof ctsk);
    ctsk[1] = 0x41; ctsk[2] = (uint32_t)worker; ctsk[3] = 0x27; ctsk[4] = 0x2000;
    ctsk[12] = 0x57414b4e; ctsk[13] = 0x00004b52;                    /* "NKAWRK" */
    int32_t id = api->tk_cre_tsk(ctsk);
    out[0] = 0x31535553; out[1] = (uint32_t)id;
    if (id > 0 && api->tk_sta_tsk(id, 0) >= 0) {
        api->tk_dly_tsk(300);
        out[2] = (uint32_t)task_by_name("NKAWRK");
        out[5] = counter;
        out[3] = (uint32_t)tk_sus_tsk(id);
        out[6] = counter;
        out[15] = (uint32_t)tk_get_otm(&out[11]);
        api->tk_dly_tsk(400);
        tk_get_otm(&out[13]);
        out[7] = counter;
        out[4] = (uint32_t)tk_rsm_tsk(id);
        api->tk_dly_tsk(400);
        out[8] = counter;
        out[9] = (uint32_t)task_by_name("NOSUCH");
        quit = 1;
        for (int i = 0; i < 50 && quit != 2; i++) { api->tk_dly_tsk(20); }
        out[10] = quit;
    }
    api->bzero(ctx, sizeof ctx);
    api->file_path(ctx, "A:\\WDHELLO.BIN");
    if ((uint32_t)api->file_open(ctx, 0x301, 0) != 0x04390080u) { return -1; }
    api->cache_clean(out, sizeof out);
    api->file_write((int32_t)ctx[2], out, sizeof out, &put);
    api->file_close(ctx);
    return 0x600d;
}
