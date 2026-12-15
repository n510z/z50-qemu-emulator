/* SPDX-License-Identifier: GPL-3.0-or-later
 * Host harness of the NES core (tools/test_nes_host.py).
 *   nes_host run ROM.nes FRAMES PADS.txt OUT.ppm [RATE OUT.raw]   PADS.txt: lines "first_frame last_frame mask";
 *                                                     OUT.raw: the sound, signed 16-bit mono at RATE Hz
 *   nes_host cpu MEMORY.bin STEPS TRACE.bin            (NES_FLAT_BUS build) regs from MEMORY.bin tail
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nes_core.h"

static nes_t nes;
#ifdef NES_FLAT_BUS
extern uint8_t nes_flat[0x10000];
#endif

int main(int argc, char **argv)
{
    if (argc == 5 && !strcmp(argv[1], "cpu")) {
#ifdef NES_FLAT_BUS
        uint8_t regs[8];
        FILE *f = fopen(argv[2], "rb"), *out = fopen(argv[4], "wb");
        if (!f || !out || fread(nes_flat, 1, 0x10000, f) != 0x10000 || fread(regs, 1, 7, f) != 7) { return 2; }
        nes.pc = (uint16_t)(regs[0] | (regs[1] << 8));
        nes.a = regs[2]; nes.x = regs[3]; nes.y = regs[4]; nes.s = regs[5]; nes.p = regs[6];
        for (int i = atoi(argv[3]); i > 0; i--) {
            uint8_t cycles = (uint8_t)nes_step(&nes);
            uint8_t record[8] = { (uint8_t)nes.pc, (uint8_t)(nes.pc >> 8), nes.a, nes.x, nes.y, nes.s, nes.p, cycles };
            fwrite(record, 1, 8, out);
        }
        fwrite(nes_flat, 1, 0x10000, out);
        fclose(out);
        return 0;
#else
        return 3;
#endif
    }
    if ((argc != 6 && argc != 8) || strcmp(argv[1], "run")) { fprintf(stderr, "usage\n"); return 1; }
    FILE *sound = argc == 8 ? fopen(argv[7], "wb") : 0;
    FILE *f = fopen(argv[2], "rb");
    if (!f) { return 2; }
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *rom = malloc((size_t)size);
    if (fread(rom, 1, (size_t)size, f) != (size_t)size) { return 2; }
    fclose(f);
    int result = nes_load(&nes, rom, (uint32_t)size);
    if (result) { printf("{\"load\": %d}\n", result); return 4; }
    if (sound) { nes_audio(&nes, (uint32_t)atoi(argv[6])); }
    int frames = atoi(argv[3]), first[256], last[256], mask[256], rows = 0;
    FILE *pads = fopen(argv[4], "r");
    while (pads && rows < 256 && fscanf(pads, "%d %d %d", &first[rows], &last[rows], &mask[rows]) == 3) { rows++; }
    for (int i = 0; i < frames; i++) {
        uint8_t pad = 0;
        for (int k = 0; k < rows; k++) { if (i >= first[k] && i <= last[k]) { pad |= (uint8_t)mask[k]; } }
        nes_frame(&nes, pad, 1);
        if (sound) { fwrite(nes.audio, 2, nes.audio_count, sound); }
    }
    if (sound) { fclose(sound); }
    FILE *out = fopen(argv[5], "wb");
    fprintf(out, "P6\n%d %d\n255\n", NES_W, NES_H);
    for (int i = 0; i < NES_W * NES_H; i++) { fwrite(NES_RGB[nes.fb[i]], 1, 3, out); }
    fclose(out);
    printf("{\"load\": 0, \"mapper\": %d, \"frames\": %u, \"cycles\": %u, \"pc\": %d, \"mask\": %d, \"ctrl\": %d}\n",
           nes.mapper, nes.frame, nes.cycles, nes.pc, nes.mask, nes.ctrl);
    return 0;
}
