/* SPDX-License-Identifier: GPL-2.0-or-later
 * WI M3DSP transport hypothesis. No M3 code execution, focus computation or
 * guest RAM patches. Compare Arne Baeyens, qemu-expeed 663416a2, expeed6_dsp.c
 * (unit 1, SPIs 195/196, reply mailbox 7). WI 100da388 starts the peer,
 * 100de5f0 waits for its initial event, 100da21c handles the two channels.
 */
#ifndef NIKON_Z50_M3_IPCU_H
#define NIKON_Z50_M3_IPCU_H

typedef struct Z50M3Ipcu {
    uint32_t regs[0x1000/4];
    QEMUTimer *timer;
    unsigned pending, count, log;
    bool boot;
} Z50M3Ipcu;

static void z50_m3_irq(Z50LabState *s, unsigned channel, bool level)
{
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 195 + channel), level);
}

static void z50_m3_tick(void *opaque)
{
    Z50LabState *s = opaque;
    Z50M3Ipcu *m = s->m3;
    uint32_t *r = m->regs;
    uint32_t *reply = r + 0x480/4;
    unsigned off = m->pending;
    if (reply[0] || (!m->boot && !off)) {
        return;
    }
    if (off) {
        uint32_t *request = r + off/4;
        request[0x38/4] |= 4;
        request[0x18/4] &= ~4u;
        r[0x80/4] = off;
        z50_m3_irq(s, 0, true);
    }
    /* WI reads nine words, consumes the first at 100de554. Empty result
     * conveys no AF measurements. Never claim validity for a focus map. */
    reply[0] = 4;
    memset(reply + 0x40/4, 0, 9 * sizeof(uint32_t));
    reply[0x18/4] = 2;
    r[0x84/4] = 0x480;
    r[0x900/4] |= 0x80;
    m->count++;
    if (m->count <= 12 || !(m->count % 50)) {
        fprintf(stderr, "Z50_M3_REPLY n=%u boot=%u mb=%x empty=1 af_model=0 hypothesis=1\n",
                m->count, m->boot, off);
    }
    m->pending = 0;
    m->boot = false;
    z50_m3_irq(s, 1, true);
}

static void z50_m3_init(Z50LabState *s)
{
    if (g_strcmp0(getenv("Z50_M3_IPCU"), "1") == 0) {
        s->m3 = g_new0(Z50M3Ipcu, 1);
        s->m3->timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_m3_tick, s);
    }
}

static bool z50_m3_access(Z50LabState *s, hwaddr addr, unsigned size, bool write, uint64_t *value)
{
    Z50M3Ipcu *m = s->m3;
    uint32_t *r = m->regs;
    if (size != 4 || (addr & 3)) {
        return false;
    }
    if (write && addr == 0x24060014 && *value == 0x8030c000) {
        m->boot = true;
        timer_mod(m->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
        return false; /* retain the ordinary configuration register */
    }
    if (addr < 0x24061000 || addr >= 0x24062000) {
        return false;
    }
    unsigned off = addr - 0x24061000;
    uint32_t v = write ? *value : r[off/4];
    if (m->log++ < 60) {
        fprintf(stderr, "Z50_M3_IPCU %c +%03x=%08x\n", write ? 'W' : 'R', off, v);
    }
    if (!write) {
        *value = v;
        return true;
    }
    if (off < 0x100 || off >= 0x500) {
        return true;
    }
    unsigned base = off & ~127u;
    uint32_t *mb = r + base/4;
    unsigned bit = 1u << ((base - 0x100) >> 7);
    switch (off - base) {
    case 0:
        mb[0] = v;
        if (v) {
            r[0x900/4] |= bit;
        } else {
            r[0x900/4] &= ~bit;
        }
        break;
    case 8:
        if ((v & 1) && mb[0] == 1 && mb[1] == 3 && mb[6] == 4 &&
            base != 0x480 && !m->pending && !m->boot) {
            m->pending = base;
            timer_mod(m->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 50000);
        } else {
            fprintf(stderr, "Z50_M3_UNSUPPORTED mb=%x send=%x\n", base, v);
        }
        break;
    case 0x10:
        mb[6] |= v;
        break;
    case 0x14:
        mb[6] &= ~v;
        if (base == 0x480 && !mb[6]) {
            mb[0] = 0;
            r[0x900/4] &= ~bit;
            z50_m3_irq(s, 1, false);
            if (m->pending || m->boot) {
                timer_mod(m->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 50000);
            }
        }
        break;
    case 0x34:
        mb[0x38/4] &= ~v;
        if (!mb[0x38/4]) {
            z50_m3_irq(s, 0, false);
        }
        break;
    default:
        r[off/4] = v;
    }
    return true;
}
#endif
