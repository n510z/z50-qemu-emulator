/* SPDX-License-Identifier: GPL-2.0-or-later */
/* S175: explicit, frozen replay of camera/toneprobe/stdW1.json, not an ISP.
 * See mv10/evidence/camera/toneprobe, regions.isp, base 0x20068000.
 * No samples derived from the current frame, no frame acknowledgements,
 * DMA or interrupt changes. Caller must opt in via Z50_ISP_STATS_MODEL. */
#ifndef NIKON_Z50_ISP_STATS_H
#define NIKON_Z50_ISP_STATS_H

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

typedef struct {
    uint32_t pc, filter_mode;
    unsigned bank_reads, result_reads, journal_reads, requests;
} Z50IspStats;

static bool z50_isp_stats_access(Z50IspStats *s, uint64_t addr, unsigned size,
                                 bool write, uint64_t *value)
{
    /* C2.60 101160d6: deinterleave four triplets. The first two words
     * of each six-word group hold signed 24-bit values, extended by EG. */
    static const uint32_t bank[] = {
        0x0000ff, 0x00012f, 0x2ce0, 0x261e, 0x23, 0x1e,
        0x000030, 0x00008c, 0x17f2, 0x1ba6, 0x15, 0x17
    };
    /* C2.60 1011708c indexes the four addresses at 1062ae8c. */
    static const uint32_t result[] = {0xb6783, 0x748f5, 0xc49fa, 0x647a0};
    unsigned *count;
    if (size != 4 || (addr & 3)) { return false; }
    if (write) {
        /* 10116542..10116554: issue a command only in mode 1 (2006b3c0).
         * Log submission only. There is no evidence for a completion bit. */
        if (addr != 0x2006b400 || *value != 1 || s->filter_mode != 1) {
            return false;
        }
        count = &s->requests;
    } else if (addr >= 0x2006bf00 && addr <= 0x2006bf2c) {
        *value = bank[(addr - 0x2006bf00)/4];
        count = &s->bank_reads;
    } else if (addr >= 0x2006a3e0 && addr <= 0x2006a3ec) {
        *value = result[(addr - 0x2006a3e0)/4];
        count = &s->result_reads;
    } else if (addr == 0x20068140 && (s->pc == 0x11e15690 || s->pc == 0x11e1567c)) {
        /* EG1630WO tag 5 journal only (load PC or TCG block start). Real busy states vary (0x1bb,
         * 0x1bf, 0x1ff). Never replay this sample to a status poller. */
        *value = 0x1bb;
        count = &s->journal_reads;
    } else {
        return false;
    }
    if (++*count <= 12 || !(*count % 1024)) {
        fprintf(stderr, "Z50_ISP_STATS %c addr=%08x value=%08x pc=%08x count=%u "
                "replay=stdW1 measured_this_frame=0 completed=0 hypothesis=1\n",
                write ? 'W' : 'R', (unsigned)addr, (unsigned)*value, s->pc, *count);
    }
    return true;
}

#endif
