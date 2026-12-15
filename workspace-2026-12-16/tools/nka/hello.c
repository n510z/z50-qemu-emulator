/* SPDX-License-Identifier: GPL-3.0-or-later
 * Loader self-test application (QEMU): proves relocation, zeroed bss, the API table and execution
 * from heap memory by writing A:\WDHELLO.BIN (64 bytes).
 *   +0  'HELO'   +4 api->version   +8 bss word (must be 0)   +12 text reached through a relocated pointer
 *   +44 address of the image-relative table entry after relocation - address of the text (must be 0)
 */
#include <stdint.h>
#include "fw/app_api.h"

static const char MESSAGE[] = "relocated pointer ok";
static const char *const TABLE[] = { MESSAGE };
static const char *volatile indirect = MESSAGE;       /* .data word with an absolute relocation */
static uint32_t bss_word;
static uint8_t out[64];

int32_t hello_main(const app_api_t *api, uint32_t argc, const char *arg)
{
    uint32_t ctx[12], put = 0;
    (void)argc; (void)arg;
    out[0] = 'H'; out[1] = 'E'; out[2] = 'L'; out[3] = 'O';
    out[4] = (uint8_t)api->version;
    out[8] = (uint8_t)bss_word; out[9] = (uint8_t)(bss_word >> 8);
    const char *text = indirect;
    for (int i = 0; i < 31 && text[i]; i++) { out[12 + i] = (uint8_t)text[i]; }
    uint32_t delta = (uint32_t)TABLE[0] - (uint32_t)MESSAGE;
    out[44] = (uint8_t)delta; out[45] = (uint8_t)(delta >> 8); out[46] = (uint8_t)(delta >> 16); out[47] = (uint8_t)(delta >> 24);
    bss_word = 0x12345678;
    api->bzero(ctx, sizeof ctx);
    api->file_path(ctx, "A:\\WDHELLO.BIN");
    if ((uint32_t)api->file_open(ctx, 0x301, 0) != 0x04390080u) { return -1; }
    api->cache_clean(out, sizeof out);
    api->file_write((int32_t)ctx[2], out, sizeof out, &put);
    api->file_close(ctx);
    return 0x600d;
}
