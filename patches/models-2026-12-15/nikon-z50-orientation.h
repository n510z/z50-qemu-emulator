/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef NIKON_Z50_ORIENTATION_H
#define NIKON_Z50_ORIENTATION_H
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
/* MMA8452Q-compatible polling subset, NXP Rev.10 (04/2016).
 * Z50 101afa96 reads 6 BE bytes at 1 and divides signed samples by 16.
 * Exact camera part identity is unmeasured. Synthetic pose: X=+1g, Y=Z=0.
 * No motion, pulse, auto-sleep or external sensor interrupt simulation.
 * Unsupported filtered/self-test/sleep modes reject transactions explicitly.
 */
typedef struct Z50Orientation {
    uint8_t reg[0x32], pointer, unread, overwritten;
    bool initialized;
    int64_t next_sample;
} Z50Orientation;

static inline void z50_orientation_reset(Z50Orientation *d)
{
    memset(d, 0, sizeof(*d));
    d->initialized = true;
    d->reg[0x0d] = 0x2a;
    d->reg[0x11] = 0x80;
    d->reg[0x13] = 0x44;
    d->reg[0x14] = 0x84;
}

static inline int64_t z50_orientation_period(const Z50Orientation *d)
{
    static const int64_t ns[] = {1250000, 2500000, 5000000, 10000000,
                               20000000, 80000000, 160000000, 640000000};
    return ns[(d->reg[0x2a] >> 3) & 7];
}

static inline void z50_orientation_tick(Z50Orientation *d, int64_t now)
{
    if (!(d->reg[0x2a] & 1) || now < d->next_sample) { return; }
    int64_t period = z50_orientation_period(d);
    int64_t count = 1 + (now - d->next_sample) / period;
    d->overwritten |= count > 1 ? 7 : d->unread;
    d->unread = 7;
    d->next_sample += count * period;
    unsigned range = d->reg[0x0e] & 3;
    uint16_t sample = (1024U >> range) << 4;
    d->reg[1] = sample >> 8;
    d->reg[2] = sample;
    memset(d->reg + 3, 0, 4);
}

static inline bool z50_orientation_writable(unsigned r)
{
    return r == 0x0e || r == 0x0f || r == 0x11 || r == 0x12 ||
           r == 0x15 || r == 0x17 || r == 0x18 || r == 0x1d ||
           r == 0x1f || r == 0x20 || r == 0x21 || (r >= 0x23 && r <= 0x31);
}

static inline bool z50_orientation_write(Z50Orientation *d, const uint8_t *data,
                                          unsigned length, int64_t now)
{
    if (!d->initialized) { z50_orientation_reset(d); }
    if (!length || data[0] >= sizeof(d->reg)) { return false; }
    Z50Orientation next = *d; /* Unsupported burst must not partly commit. */
    unsigned r = data[0];
    next.pointer = r;
    for (unsigned i = 1; i < length; i++, r++) {
        uint8_t v = data[i];
        /* RO bytes can be crossed by a burst (Nikon writes 1d..20).
         * They acknowledge but cannot alter the source/status registers. */
        if (r <= 6 || (r >= 0x0b && r <= 0x0d) || r == 0x10 ||
            r == 0x13 || r == 0x14 || r == 0x16 || r == 0x1e || r == 0x22) {
            continue;
        }
        if (!z50_orientation_writable(r)) { return false; }
        if (r >= 0x2f && v) { return false; } /* offset calibration not modeled */
        if (r == 0x0e && ((v & ~3U) || (v & 3) == 3)) { return false; }
        if (r == 0x2b && (v & 0xbc)) { return false; } /* ST, sleep, reserved */
        if (r == 0x2b && (v & 0x40)) {
            z50_orientation_reset(&next);
            continue;
        }
        if ((next.reg[0x2a] & 1) && r != 0x2a) { return false; }
        if (r == 0x2a) {
            if ((next.reg[r] & 1) && ((next.reg[r] ^ v) & ~1U)) { return false; }
            if ((next.reg[r] ^ v) & 1) {
                next.unread = next.overwritten = 0;
                next.next_sample = now + z50_orientation_period(&next);
            }
        }
        next.reg[r] = v;
        if (r == 0x2a && (v & 1)) {
            next.next_sample = now + z50_orientation_period(&next);
        }
    }
    *d = next;
    return true;
}

static inline bool z50_orientation_read(Z50Orientation *d, uint8_t *data,
                                         unsigned length, int64_t now)
{
    if (!d->initialized) { z50_orientation_reset(d); }
    z50_orientation_tick(d, now);
    unsigned r = d->pointer;
    for (unsigned i = 0; i < length; i++) {
        if (r >= sizeof(d->reg) || (r >= 7 && r <= 10)) { return false; }
        if (r == 0) {
            data[i] = d->unread | (d->unread ? 8 : 0) |
                      (d->overwritten << 4) | (d->overwritten ? 0x80 : 0);
        } else if (r == 0x0b) { data[i] = d->reg[0x2a] & 1; }
        else if (r == 0x0c) { data[i] = (d->unread && (d->reg[0x2d] & 1)) ? 1 : 0; }
        else { data[i] = d->reg[r]; }
        if (r == 1 || r == 3 || r == 5) {
            unsigned bit = 1U << ((r - 1) / 2);
            d->unread &= ~bit;
            d->overwritten &= ~bit;
        }
        if (r == 6 || (r == 5 && (d->reg[0x2a] & 2))) { r = 0; }
        else if (r == 0x31) { r = 0x0d; }
        else { r += ((r == 1 || r == 3) && (d->reg[0x2a] & 2)) ? 2 : 1; }
    }
    return true;
}
#endif
