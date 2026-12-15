/* SPDX-License-Identifier: GPL-3.0-or-later
 * QEMU self-test of the message path of z50_audio.h (no sound hardware is touched): two commands the sound
 * driver refuses in its idle state 1 are sent through audio_send, the driver must call our reply function.
 * Writes A:\WDHELLO.BIN (64 bytes): 'AUD1', driver state before, then for 0x102 and 0x105: audio_send result,
 * answer code, polls of 2 ms it took, result word of the command; driver state after; audio.dead.
 */
#include <stdint.h>
#include "z50.h"
#include "z50_audio.h"

static uint32_t out[16];

int32_t audtest_main(const app_api_t *api, uint32_t argc, const char *arg)
{
    (void)argc; (void)arg;
    out[0] = 0x31445541;
    out[1] = AUDIO_STATE;
    if (AUDIO_STATE == 1) {
        static const uint32_t CODE[2] = { 0x42040102u, 0x42040105u };
        for (uint32_t i = 0; i < 2u; i++) {
            uint32_t before = z50_ms();
            audio_clear(api);
            audio.parameters[1] = audio.parameters[3] = 0x55u;
            out[2 + i * 4] = (uint32_t)audio_send(api, CODE[i], 1);
            out[3 + i * 4] = audio.answer;
            out[4 + i * 4] = z50_ms() - before;
            out[5 + i * 4] = i ? audio.parameters[1] : audio.parameters[3];
        }
    }
    out[10] = AUDIO_STATE;
    out[11] = audio.dead;
    return z50_save(api, "A:\\WDHELLO.BIN", out, sizeof out) ? 0x600d : -1;
}
