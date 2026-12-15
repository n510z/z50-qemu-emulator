/* SPDX-License-Identifier: GPL-3.0-or-later
 * QEMU self-test of the directory listing call 0x102e38ba(path, attribute mask, callback) (z50.h z50_list).
 * Creates three files, lists A:\ twice (files; files and folders) and writes A:\WDHELLO.BIN (0x1000 bytes):
 * 'DIR1', result and entry count of both listings, the three create results, then per entry 0x60 bytes:
 * entry[0..0x40) and entry[0x200..0x220).
 */
#include <stdint.h>
#include "fw/app_api.h"

static const app_api_t *volatile services;
static uint8_t *out;
static uint32_t seen, base;

static int32_t entry(const uint8_t *e)
{
    if (seen < 20) {
        services->memcpy(out + base + seen * 0x60, e, 0x40);
        services->memcpy(out + base + seen * 0x60 + 0x40, e + 0x200, 0x20);
    }
    seen++;
    return 0;
}

static uint32_t create(const app_api_t *api, const char *path)
{
    uint32_t ctx[12], put = 0;
    api->bzero(ctx, sizeof ctx);
    api->file_path(ctx, path);
    uint32_t r = (uint32_t)api->file_open(ctx, 0x301, 0);
    if (r != 0x04390080u) { return r; }
    api->file_write((int32_t)ctx[2], out, 0x123, &put);
    api->file_close(ctx);
    return r;
}

int32_t dirtest_main(const app_api_t *api, uint32_t argc, const char *arg)
{
    uint32_t ctx[12], put = 0;
    uint32_t (*list)(const char *, uint32_t, int32_t (*)(const uint8_t *)) = (void *)0x102e38bbu;
    (void)argc; (void)arg;
    services = api;
    out = api->malloc(0x1000, 0);
    if (!out) { return -1; }
    api->bzero(out, 0x1000);
    uint32_t *w = (uint32_t *)out;
    w[0] = 0x31524944;
    w[5] = create(api, "A:\\MARIO.NES");
    w[6] = create(api, "A:\\Long Game Name (U).nes");
    w[7] = create(api, "A:\\NES.CFG");
    base = 0x40; seen = 0;
    w[1] = list("A:\\", 0x27, entry);
    w[2] = seen;
    base = 0x40 + 20 * 0x60; seen = 0;
    w[3] = list("A:\\", 0x37, entry);
    w[4] = seen;
    w[8] = ((uint32_t (*)(const char *))0x102e3913u)("A:\\NOSUCH\\");
    w[9] = ((uint32_t (*)(const char *))0x102e3913u)("A:\\DCIM\\");
    w[10] = list("A:\\NOSUCH\\", 0x27, entry);
    api->bzero(ctx, sizeof ctx);
    api->file_path(ctx, "A:\\WDHELLO.BIN");
    if ((uint32_t)api->file_open(ctx, 0x301, 0) != 0x04390080u) { return -2; }
    api->cache_clean(out, 0x1000);
    api->file_write((int32_t)ctx[2], out, 0x1000, &put);
    api->file_close(ctx);
    api->free(out);
    return 0x600d;
}
