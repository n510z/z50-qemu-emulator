/* SPDX-License-Identifier: GPL-2.0-or-later
 * C2.60 101c2b82 selects HDMAC resources 12c/12d. Table 11d12ce4
 * maps bank 0 channels 2/3 to IRQ152/153. See also nightglasses/z7ii-qemu
 * baa8aa78, hw/nikon/devices/hdmac.c (completion status and beat width).
 * Paired SPI3 command transfers and the independent SPI2 history ring.
 */
#ifndef NIKON_Z50_LENS_DMA_H
#define NIKON_Z50_LENS_DMA_H

static void z50_lens_dma_irq(Z50LabState *s, unsigned channel)
{
    uint32_t cb = s->peripheral_dma_regs[0][channel][1];
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 150 + channel - 32),
                 (cb & 0xf0000) == 0xd0000);
}

/* C2.60 1008e680 requests 21000 halfwords. 1008e7b4 checks a
 * 42-byte frame; 1008e846 consumes byte 1 and a signed coordinate.
 * One motor sample per virtual ms, batched instead of timed bits.
 * Counter, fixed TX source and destination come from s176-hot. */
static void z50_lens_history(Z50LabState *s)
{
    uint32_t *tx = s->peripheral_dma_regs[0][0];
    uint32_t *rx = s->peripheral_dma_regs[0][1];
    unsigned left = (rx[0] & 0xfffff) + 1;
    uint8_t sample[42] = {0x55, (uint8_t)s->lens.history_frames};
    if (!s->lens_enabled || !s->lens.streaming || !s->serial_sink[2].active ||
        !(s->driver_control[0] & 0x80000000) || left > 21000 || left % 21 ||
        tx[0] != (0x87000000 | (left - 1)) || rx[0] != (0x88000000 | (left - 1)) ||
        (tx[1] & 0x0f070000) != 0x07000000 || (rx[1] & 0x0f070000) != 0x06000000 ||
        tx[3] != 0x2c0a0200 || rx[2] != 0x2c0a0204 || ((tx[2] | rx[3]) & 1) ||
        !z50_display_ram_range(tx[2], 2) || !z50_display_ram_range(rx[3], left * 2)) {
        return;
    }
    z50_lens_advance(&s->lens, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    int pos = s->lens.focus.current;
    z50_lens_put32(sample + 2, pos);
    sample[7] = pos == 4096 ? 1 : pos == -4096 ? 2 : 0;
    sample[41] = z50_lens_checksum(sample, 41);
    cpu_physical_memory_write(rx[3], sample, sizeof(sample));
    rx[3] += sizeof(sample);
    if (!(s->lens.history_frames++ % 1000)) {
        fprintf(stderr, "Z50_LENS_HISTORY frame=%u left=%u focus=%d hypothesis=1\n",
                s->lens.history_frames, left, pos);
    }
    if (left > 21) {
        tx[0] -= 21;
        rx[0] -= 21;
        timer_mod(s->serial_sink[2].timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
    } else {
        for (unsigned ch = 0; ch <= 1; ch++) {
            uint32_t *r = s->peripheral_dma_regs[0][ch];
            r[0] &= ~0x800fffffU;
            r[1] = (r[1] & ~0x70000U) | 0x50000;
            z50_lens_dma_irq(s, ch);
        }
    }
}

static void z50_lens_dma(Z50LabState *s)
{
    uint32_t *tx = s->peripheral_dma_regs[0][2];
    uint32_t *rx = s->peripheral_dma_regs[0][3];
    unsigned len = s->lens.length;
    if (!s->lens_enabled || !len || s->lens.waiting || s->lens.offset ||
        !(s->driver_control[0] & 0x80000000) ||
        !(s->serial_config[3][3] & 0x400) ||
        !(tx[0] & rx[0] & 0x80000000)) {
        return;
    }
    /* 100695b6 sets the fixed peripheral addresses. CB width 1 means
     * halfwords. Never dereference an arbitrary peripheral as a RAM buffer. */
    if ((tx[0] & 0xdfffffff) != (0x89000000 | (len / 2 - 1)) ||
        (rx[0] & 0xdfffffff) != (0x8a000000 | (len / 2 - 1)) ||
        (tx[1] & 0x0f070000) != 0x05000000 ||
        (rx[1] & 0x0f070000) != 0x06000000 ||
        tx[3] != 0x2c0a0300 || rx[2] != 0x2c0a0304 ||
        ((tx[2] | rx[3]) & 1) || len > sizeof(s->lens.in) ||
        !z50_display_ram_range(tx[2], len) || !z50_display_ram_range(rx[3], len)) {
        fprintf(stderr, "Z50_LENS_DMA_REJECT len=%u tx=%x/%x/%x/%x rx=%x/%x/%x/%x\n",
                len, tx[0], tx[1], tx[2], tx[3], rx[0], rx[1], rx[2], rx[3]);
        return;
    }

    /* Complete full-duplex transfer on the serial timer, independent of the
     * later GPIO edge. A rejected payload still consumed the actual clocks. */
    uint8_t data[7426];
    cpu_physical_memory_read(tx[2], data, len);
    for (unsigned i = 0; i < len; i += 2) {
        uint16_t miso = z50_lens_word(s, data[i] | (data[i + 1] << 8));
        z50_lens_put(data + i, miso);
    }
    cpu_physical_memory_write(rx[3], data, len);
    fprintf(stderr, "Z50_LENS_DMA bytes=%u src=%08x dst=%08x rx=%02x%02x%02x%02x\n",
            len, tx[2], rx[3], data[0], data[1], data[2], data[3]);
    tx[2] += len;
    rx[3] += len;
    for (unsigned ch = 2; ch <= 3; ch++) {
        uint32_t *r = s->peripheral_dma_regs[0][ch];
        r[0] &= ~0x800fffffU;
        r[1] = (r[1] & ~0x70000U) | 0x50000;
        z50_lens_dma_irq(s, ch);
    }
}
#endif
