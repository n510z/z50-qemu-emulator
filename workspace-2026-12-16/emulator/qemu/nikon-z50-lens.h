/* SPDX-License-Identifier: GPL-2.0-or-later
 * Z50 C2.60 SPI3. Packet lengths: EG 0x11df2188, stride 24.
 * Virtual 50 mm F2.8 profile adapted from nightglasses/z7ii-qemu
 * baa8aa78e7d36dcec20c7c08b8c6b092840eafce, hw/nikon/devices/lens.c
 * (GPL-2.0-or-later). These parameters are simulated, not Nikon lens data.
 */
#ifndef NIKON_Z50_LENS_H
#define NIKON_Z50_LENS_H
#include <stdint.h>
#include <stdbool.h>
#include <string.h>

typedef struct {
    int start, current, target;
    int64_t begin, duration;
} Z50LensMotor;

typedef struct {
    Z50LensMotor iris, focus;
    uint8_t header[8], in[7426], out[7426], config[12], anchor[4];
    unsigned offset, length, packets, reply_length;
    bool waiting, configured, streaming, ftz;
    unsigned history_frames;
    uint8_t probe, mode, requested;
    int64_t config_due, mode_due;
} Z50Lens;

typedef enum {
    Z50_LENS_MORE, Z50_LENS_HEADER, Z50_LENS_PACKET,
    Z50_LENS_BAD_HEADER, Z50_LENS_BAD_DATA, Z50_LENS_BUSY, Z50_LENS_REQUEST
} Z50LensEvent;

static inline unsigned z50_lens_size(unsigned cmd, unsigned sub)
{
    if (cmd == 0x24) { return sub == 0 ? 7426 : sub == 16 ? 3468 : 0; }
    if (cmd == 0x20) { return sub == 0 ? 258 : sub == 1 ? 24 : 0; }
    if (cmd == 0xa0) { return sub < 8 ? 24 : 0; }
    if (cmd == 0xa3) { return sub < 2 ? 4 : 0; }
    if (cmd == 0x78) { return sub < 3 ? 4 : 0; }
    if (sub) { return 0; }
    switch (cmd) {
    case 0x10: return 28;
    case 0x11: return 74;
    case 0x12: return 66;
    case 0xa1: return 10;
    case 0x13: case 0x70: case 0x71: return 14;
    case 0x15: case 0x21: case 0x25: case 0x26: case 0x27: return 6;
    case 0x16: case 0x1f: case 0x50: case 0x51: return 4;
    default: return 0;
    }
}

/* C2.60 WI 11df3518, 16 bytes per row. Header length describes
 * only the request. 1008e41a clocks TX then 1008e468 clocks RX. */
static inline unsigned z50_ftz_reply_size(unsigned sub)
{
    switch (sub) {
    case 0x40: case 0x26: return 14;
    case 0x41: return 8;
    case 0x28: return 50;
    case 0xc2: return 10;
    case 0xe7: case 0xea: return 6;
    default: return 0;
    }
}

/* S178, FTZ/Sigma 18-35. C2.60 WI table at 11df2188.
 * Use only observed subcommands. 70:28 and 70:c2 have variable
 * lengths and are distinct from the native Z 70:00 focus motor. */
static inline unsigned z50_lens_wire_size(const Z50Lens *l, unsigned cmd, unsigned sub)
{
    if (l->ftz) {
        if (cmd == 0x74 || cmd == 0x75) { return sub ? 0 : 8; }
        if (cmd == 0x76) { return sub ? 0 : 12; }
        if (cmd == 0x7e) {
            switch (sub) {
            case 0: case 1: return 4;
            case 2: return 16;
            case 6: return 14;
            default: return 0;
            }
        }
        if (cmd == 0x70 && sub) {
            if (!z50_ftz_reply_size(sub)) { return 0; }
            return sub == 0x40 ? 12 : (sub == 0xe7 || sub == 0xea) ? 8 : 6;
        }
    }
    return z50_lens_size(cmd, sub);
}

static inline uint8_t z50_lens_checksum(const uint8_t *buf, unsigned len)
{
    uint8_t sum = 0;
    for (unsigned i = 0; i < len; ++i) { sum -= buf[i]; }
    return sum;
}

static inline void z50_lens_put(uint8_t *dst, uint16_t word)
{
    dst[0] = word;
    dst[1] = word >> 8;
}

static inline void z50_lens_put32(uint8_t *dst, uint32_t word)
{
    z50_lens_put(dst, word);
    z50_lens_put(dst + 2, word >> 16);
}

static inline void z50_lens_motor_tick(Z50LensMotor *m, int64_t now)
{
    if (!m->duration) { return; }
    int64_t elapsed = now - m->begin;
    if (elapsed >= m->duration) {
        m->current = m->target;
        m->duration = 0;
    } else if (elapsed > 0) {
        m->current = m->start + (m->target - m->start) * elapsed / m->duration;
    }
}

/* Virtual travel time: 20 ms per 192 iris units, 100 us per focus step. */
static inline bool z50_lens_move(Z50LensMotor *m, int target, int64_t now, bool iris)
{
    if (m->duration) { return false; }
    int distance = target > m->current ? target - m->current : m->current - target;
    if (!distance) { return true; }
    m->start = m->current;
    m->target = target;
    m->begin = now;
    m->duration = iris ? (20000000LL * distance + 191) / 192 : 100000LL * distance;
    if (m->duration < 2000000) { m->duration = 2000000; }
    return true;
}

static inline void z50_lens_advance(Z50Lens *l, int64_t now)
{
    z50_lens_motor_tick(&l->focus, now);
    z50_lens_motor_tick(&l->iris, now);
    if (l->config_due && now >= l->config_due) {
        l->config_due = 0;
        l->configured = true;
    }
    if (l->mode_due && now >= l->mode_due) {
        l->mode_due = 0;
        l->mode = l->requested;
    }
}

/* Freeze the reply at header time. TX data arrive simultaneously with RX. */
static inline void z50_lens_response(Z50Lens *l)
{
    uint8_t *b = l->out;
    memset(b, 0, l->length);
    b[0] = 0x55;
    switch (l->header[3]) {
    case 0x16:
        /* S177 observed varying byte 1. Using the history index is
         * provisional. No constant is inferred from a single sample. */
        b[1] = l->ftz ? (uint8_t)l->history_frames : 15;
        break;
    case 0x1f: b[2] = 1; break;
    case 0x10:
        if (l->ftz) {
            /* s177-usb/lens-slots.json, 1000.rx1. Getter 1007ec2e
             * reads bit 7 of byte 9; 10133f40 selects step 1e. */
            static const uint8_t id[] = {
                5,0,0,3,0x10,1,1,0,0x80,0,0,0,0,0xfe,0xff,0xff,0xff,0,0x24,0x83,0x1d,0x49
            };
            memcpy(b + 1, id, sizeof(id));
            break;
        }
        z50_lens_put(b + 1, 0x7ffe);
        b[3] = 1;
        b[12] = 3;
        break;
    case 0x12:
        z50_lens_put(b + 1, 960);
        z50_lens_put(b + 3, 960);
        b[7] = b[11] = 50;
        b[25] = 1;
        break;
    case 0x15:
        b[1] = !!l->config_due;
        b[2] = !l->configured;
        break;
    case 0x20:
        z50_lens_put(b + 1, 960);
        if (l->header[4]) {
            z50_lens_put(b + 3, 960);
            b[7] = 50;
        } else {
            z50_lens_put(b + 9, 960 + l->iris.current);
            z50_lens_put(b + 15, 960);
            z50_lens_put(b + 162, 960);
            z50_lens_put(b + 164, 960);
            b[169] = l->configured ? 0x40 : 0x20;
            z50_lens_put(b + 197, l->iris.current);
            z50_lens_put(b + 199, 1152);
            z50_lens_put(b + 201, l->focus.current);
            b[203] = (l->config_due ? 8 : 0) | (l->iris.duration ? 0x18 : 0) |
                     (l->focus.duration ? 2 : 0);
            b[216] = 3; /* Non-retracting optics. */
        }
        break;
    case 0x24:
        if (!l->header[4]) { b[7385] = 1; }
        break;
    case 0x25: case 0x26:
        /* 100818d0, 1008192a and 10081948 consume LE32. Stationary
         * profile has no optional change flags or events to report. */
        break;
    case 0x27: memcpy(b + 1, l->anchor, 4); break;
    case 0x74:
        b[1] = 1; b[2] = 0x23; b[4] = 3; b[5] = 1;
        break;
    case 0x76:
        /* First measured status. Byte 5 varies across captures. */
        b[1] = 2; b[2] = 2; b[3] = 0x80; b[4] = 0x40; b[5] = 8; b[6] = 4;
        break;
    case 0x7e:
        if (l->header[4] == 2) { b[2] = 0x10; }
        if (l->header[4] == 6) { b[5] = 0x19; }
        break;
    case 0x70:
        /* S181: WI Z50 + FTZ + Sigma 18-35, measured responses from
         * hardware-evidence/camera/s181-lens70-{valid,extra}.json. Static replay
         * at one lens position. The 28 and c2 replies vary in live use.
         * Marker and checksum are supplied by the framing code. */
        if (l->ftz) {
            switch (l->header[4]) {
            case 0x40: {
                static const uint8_t data[] = {
                    0x00,0x0f,0x07,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x01,0x00
                };
                if (l->length == sizeof(data) + 2) { memcpy(b + 1, data, sizeof(data)); }
                break;
            }
            case 0x41: {
                static const uint8_t data[] = {
                    0x00,0x05,0x02,0x00,0x02,0x66
                };
                if (l->length == sizeof(data) + 2) { memcpy(b + 1, data, sizeof(data)); }
                break;
            }
            case 0xc2: {
                static const uint8_t data[] = {
                    0x00,0x0b,0x04,0x00,0x90,0x80,0x40,0x40
                };
                if (l->length == sizeof(data) + 2) { memcpy(b + 1, data, sizeof(data)); }
                break;
            }
            case 0xe7: case 0xea: { /* Both confirmed on WI */
                static const uint8_t data[] = {
                    0x00,0x04,0x00,0x00
                };
                if (l->length == sizeof(data) + 2) { memcpy(b + 1, data, sizeof(data)); }
                break;
            }
            case 0x28: {
                static const uint8_t data[] = {
                    0x00,0x48,0x2c,0x00,0x0e,0x15,0xff,0xff,0x7f,0xf9,0x00,0x88,
                    0x00,0x8d,0x33,0x00,0x66,0x49,0x00,0x00,0x2d,0x14,0x8b,0x4c,
                    0x2d,0x44,0x14,0x14,0x4b,0x14,0x00,0x10,0x44,0x0a,0x04,0xf4,
                    0x0e,0x4b,0x10,0x4b,0x00,0x01,0x00,0xf2,0x00,0x00,0x2d,0x00
                };
                if (l->length == sizeof(data) + 2) { memcpy(b + 1, data, sizeof(data)); }
                break;
            }
            }
        }
        break;
    case 0x71:
        b[1] = l->focus.duration ? 2 : 0;
        z50_lens_put32(b + 2, l->focus.current);
        break;
    case 0x51: b[1] = l->mode_due ? 0x80 : 0; break;
    }
    b[l->length - 1] = z50_lens_checksum(b, l->length - 1);
}

static inline bool z50_lens_apply(Z50Lens *l, int64_t now)
{
    const uint8_t *b = l->in;
    if (b[0] != 0x55 || z50_lens_checksum(b, l->length)) { return false; }
    switch (l->header[3]) {
    case 0x16:
        if (b[1] > 1 || b[2]) { return false; }
        l->streaming = b[1] != 0;
        break;
    case 0x1f:
        if ((b[1] != 1 && b[1] != 2) || b[2]) { return false; }
        l->probe = b[1];
        break;
    case 0x13:
        if (l->config_due || (b[1] & 0xe0) || (b[4] & 0xc0)) { return false; }
        memcpy(l->config, b + 1, sizeof(l->config));
        l->config_due = now + 2000000;
        break;
    case 0x21: memcpy(l->anchor, b + 1, sizeof(l->anchor)); break;
    case 0xa0: case 0xa1: case 0xa3: {
        unsigned target = b[1] | b[2] << 8;
        if (!l->configured || l->config_due || target > 1152) { return false; }
        if (l->header[3] == 0xa1) {
            unsigned rate = b[3] | b[4] << 8;
            if (rate != 0xffff && (rate || target || l->iris.current)) { return false; }
        }
        unsigned tail = l->header[3] == 0xa1 ? 5 : 3;
        for (unsigned i = tail; i < l->length - 1; i++) {
            if (b[i]) { return false; }
        }
        return z50_lens_move(&l->iris, target, now, true);
    }
    case 0x70: {
        if (l->ftz && l->header[4]) { break; }
        if (!l->configured || l->config_due || b[1] > 3) { return false; }
        const uint8_t *p = b + ((b[1] & 2) ? 6 : 2);
        int64_t target = (int32_t)(p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24);
        if (b[1] & 1) { target += l->focus.current; }
        if (target < -4096 || target > 4096) { return false; }
        return z50_lens_move(&l->focus, (int)target, now, false);
    }
    case 0x71: case 0x78:
        if (l->ftz && l->header[3] == 0x78 && !l->header[4] && b[1] == 1 && !b[2]) {
            break; /* measured 550100aa during initialization */
        }
        if (!l->configured || l->config_due) { return false; }
        if (l->header[3] == 0x78) {
            l->focus.duration = 0;
            l->focus.target = l->focus.current;
        }
        break;
    case 0x50:
        if (l->mode_due || b[1] > 2 || b[2]) { return false; }
        l->requested = b[1];
        l->mode_due = now + 2000000;
        break;
    }
    return true;
}

/* A burst may be a fragment. Only complete, valid phases request a GPIO edge. */
static inline Z50LensEvent z50_lens_shift(Z50Lens *l, uint16_t tx, int64_t now,
                                         uint16_t *rx)
{
    unsigned i = l->offset;
    *rx = 0;
    if (l->waiting) { return Z50_LENS_BUSY; }
    z50_lens_advance(l, now);
    if (!l->length) {
        uint8_t *h = l->header;
        z50_lens_put(h + i, tx);
        l->offset += 2;
        if (l->offset < 8) { return Z50_LENS_MORE; }
        l->offset = 0;
        unsigned n = 2 + 2 * (h[5] | (h[6] << 8));
        if (h[0] != 0x55 || z50_lens_checksum(h, 8) ||
            n != z50_lens_wire_size(l, h[3], h[4]) ||
            (h[3] == 0x1f ? h[2] != 0xff : h[2] > 1)) {
            return Z50_LENS_BAD_HEADER;
        }
        l->length = n;
        l->reply_length = l->ftz && h[3] == 0x70 ? z50_ftz_reply_size(h[4]) : 0;
        /* C2.60 uses c296f8c0 as scratch during 7e:06 TX. The
         * command table assigns a separate 8-byte receive buffer. */
        if (l->ftz && h[3] == 0x7e) {
            if (h[4] == 2) { l->reply_length = 6; }
            if (h[4] == 6) { l->reply_length = 8; }
        }
        if (l->reply_length) {
            memset(l->out, 0, n); /* request is clocked into a scratch buffer */
        } else {
            z50_lens_response(l);
        }
        l->waiting = true;
        return Z50_LENS_HEADER;
    }
    *rx = l->out[i] | (l->out[i + 1] << 8);
    z50_lens_put(l->in + i, tx);
    l->offset += 2;
    if (l->offset < l->length) { return Z50_LENS_MORE; }
    bool accepted = z50_lens_apply(l, now);
    l->offset = l->length = 0;
    if (!accepted) {
        l->reply_length = 0;
        return Z50_LENS_BAD_DATA;
    }
    if (l->reply_length) {
        l->length = l->reply_length;
        l->reply_length = 0;
        z50_lens_response(l);
        l->waiting = true;
        return Z50_LENS_REQUEST;
    }
    ++l->packets;
    l->waiting = true;
    return Z50_LENS_PACKET;
}
#endif
