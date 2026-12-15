/* SPDX-License-Identifier: GPL-2.0-or-later */
/* S174: disconnected device, C2.60 init 103697ca/10369890. No host,
 * packets, enumeration, DMA or transfer completion. Unknown accesses fall
 * through to the normal unmodeled-device stop. Reset defaults hypothetical. */
#ifndef NIKON_Z50_USB_IDLE_H
#define NIKON_Z50_USB_IDLE_H
typedef struct {
    uint32_t mux, wrapper_cfg, phy[2], regs[0x820/4];
    unsigned configured, resources;
    bool setup_pending;
    unsigned trace;
} Z50UsbIdle;

/* 103695a6 writes PAR0, PAR1, PAR2. 10369578 submits the command and
 * 10369584 polls CMDACT (bit 10). Limit this to the boot sequence seen on
 * physical endpoints 0 and 1. No TRB is fetched or completed. */
static bool z50_usb_idle_ep_cmd(Z50UsbIdle *u, unsigned ep, uint32_t cmd)
{
    uint32_t *p = &u->regs[(0x800 + ep * 16)/4];
    unsigned mask = 1u << ep;
    switch (cmd) {
    case 0x409: /* DEPSTARTCFG */
        if (ep || u->setup_pending) { return false; }
        u->configured = u->resources = 0;
        break;
    case 0x401: /* DEPCFG: control endpoint */
        if (p[2] != 0x1000 || p[1] != (0x500u | (ep << 25)) || p[0] ||
            u->setup_pending) { return false; }
        u->configured |= mask;
        u->resources &= ~mask;
        break;
    case 0x402: /* DEPXFERCFG: one resource */
        if (!(u->configured & mask) || p[2] != 1 || p[1] || p[0] ||
            u->setup_pending) { return false; }
        u->resources |= mask;
        break;
    case 0x406: /* EP0 OUT waiting for SETUP. No cable, so it stays pending. */
        if (ep || !(u->resources & mask) || u->setup_pending ||
            p[2] || !p[1] || (p[1] & 15) || p[0]) { return false; }
        u->setup_pending = true;
        /* 1036970c reads the resource index. One slot, index 1 (hypothesis). */
        cmd |= 1u << 16;
        break;
    default: return false;
    }
    p[3] = cmd & ~(1u << 10);
    return true;
}

static bool z50_usb_idle_access(Z50UsbIdle *u, uint64_t addr, unsigned size,
                                bool write, uint64_t *value)
{
    uint32_t *reg;
    if (size != 4 || (addr & 3)) { return false; }
    switch (addr) {
    case 0x2aa20000: reg = &u->mux; break;
    case 0x2aa20008: reg = &u->wrapper_cfg; break; /* 10369858..1036988c */
    case 0x2aa31080: case 0x2aa31084:
        reg = &u->phy[(addr - 0x2aa31080) / 4]; break;
    case 0x2aa0c100: case 0x2aa0c104: case 0x2aa0c10c:
    case 0x2aa0c110: case 0x2aa0c11c: case 0x2aa0c12c: case 0x2aa0c200: case 0x2aa0c2c0:
    case 0x2aa0c400: case 0x2aa0c404: case 0x2aa0c408:
    case 0x2aa0c700: case 0x2aa0c704: case 0x2aa0c708: case 0x2aa0c720:
    case 0x2aa0c800: case 0x2aa0c804: case 0x2aa0c808:
    case 0x2aa0c810: case 0x2aa0c814: case 0x2aa0c818:
    case 0x2aa0c80c: case 0x2aa0c81c:
        reg = &u->regs[(addr - 0x2aa0c000)/4]; break;
    case 0x2aa0c70c: /* DSTS link state sampled at 10369536 */
        if (write) { return false; }
        reg = &u->regs[0x70c/4]; break;
    case 0x2aa0c714: /* DGCMD: 103694aa..103694b4 polls bit 10 */
        if (write && *value != 0x40a) { return false; }
        reg = &u->regs[0x714/4]; break;
    case 0x2aa0c40c: /* event byte count: no host, no queued events */
        if (write && *value) { return false; }
        reg = &u->regs[0x40c/4]; break;
    default: return false;
    }
    if (write) {
        if (addr == 0x2aa0c704 && (*value & (1u << 30))) {
            /* DCTL.CSFTRST resets the device block, not global PHY config. */
            memset(&u->regs[0x700/4], 0, sizeof(u->regs) - 0x700);
            u->configured = u->resources = 0;
            u->setup_pending = false;
            *reg = (uint32_t)*value & ~((1u << 30) | (1u << 31));
        } else if (addr == 0x2aa0c714) {
            *reg = (uint32_t)*value & ~(1u << 10);
        } else if (addr == 0x2aa0c80c || addr == 0x2aa0c81c) {
            if (!z50_usb_idle_ep_cmd(u, addr == 0x2aa0c81c, *value)) { return false; }
        } else {
            *reg = *value;
        }
    } else {
        *value = *reg;
    }
    if (u->trace++ < 96) {
        fprintf(stderr, "Z50_USB_IDLE %c %08x value=%08x hypothesis=1\n",
                write ? 'W' : 'R', (unsigned)addr, (unsigned)*value);
    }
    return true;
}
#endif
