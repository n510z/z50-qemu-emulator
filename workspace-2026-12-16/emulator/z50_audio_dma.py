# SPDX-License-Identifier: GPL-2.0-or-later
"""Optional paced silent microphone for the Z50 C2.60 board generator."""

FIELDS = """    QEMUTimer *audio_rx_timer;
    uint8_t audio_rx_queue[8];
    unsigned audio_rx_count;
    uint32_t audio_rx_completed;
    int64_t audio_frame_ns;
    bool audio_uhd25, audio_uhd30, audio_uhd40;
"""

CODE = r"""
/* WI 100d7aec selects HDMAC resources 132..139, mapped in 11d12ce4 to
 * GIC 142..149. 100d8090 requests words; 100d8274/100d82c8 use triggers
 * 5 and 6 on the same input. Pace the two requests as one 48 kHz stereo
 * stream (hypothesis, cf. abaeyens/qemu-expeed 663416a expeed6_audio.c).
 * No host microphone, playback, or codec simulation. */
static uint32_t z50_audio_rx_bytes(Z50LabState *s, unsigned ch)
{
    uint32_t *r = s->peripheral_dma_regs[1][ch];
    unsigned trigger = (r[0] >> 24) & 31;
    uint32_t len = ((r[0] & 0xffff) + 1) * 4;
    if (!(s->driver_control[1] & 0x80000000u) ||
        !(r[0] & 0x80000000u) || (r[0] & 0x200f0000u) ||
        (trigger != 5 && trigger != 6) ||
        (r[1] & 0x0f070000u) != 0x0a000000u ||
        (r[2] != 0x2c080100 && r[2] != 0x2c080130) ||
        (r[3] & 3) || r[3] < 0x80000000u || !z50_copy_ram_range(r[3], len)) {
        return 0;
    }
    return len;
}

static void z50_audio_rx_irq(Z50LabState *s, unsigned ch)
{
    uint32_t b = s->peripheral_dma_regs[1][ch][1];
    if (s->priv) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 142 + ch - 32),
                     (b & 0x180000u) && (b & 0x70000u));
    }
}

static void z50_audio_rx_schedule(Z50LabState *s)
{
    if (s->audio_rx_count) {
        unsigned ch = s->audio_rx_queue[0];
        uint32_t len = z50_audio_rx_bytes(s, ch);
        /* WI FHD 60000/1001 has 96096 bytes per 30 pictures. UHD 25p
         * has 192000 bytes per 25 pictures. Scale only the delay using
         * the actual DMA byte count, including partial pictures. */
        int64_t duration = (int64_t)len * 1000000000 / 192000;
        if (s->audio_frame_ns) {
            /* UHD30 has 15 pictures per 96096 bytes of 48 kHz stereo PCM. */
            /* Exact 40 Hz uses 1200 stereo s16 samples per picture. */
            duration = s->audio_uhd40 ? (int64_t)len * s->audio_frame_ns / 4800 :
                s->audio_uhd25 ?
                (int64_t)len * 25 * s->audio_frame_ns / 192000 :
                (int64_t)len * (s->audio_uhd30 ? 15 : 30) * s->audio_frame_ns / 96096;
        }
        timer_mod(s->audio_rx_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + duration);
    }
}

static void z50_audio_rx_remove(Z50LabState *s, unsigned i)
{
    --s->audio_rx_count;
    memmove(s->audio_rx_queue + i, s->audio_rx_queue + i + 1,
            s->audio_rx_count - i);
    if (!i) {
        timer_del(s->audio_rx_timer);
        z50_audio_rx_schedule(s);
    }
}

static void z50_audio_rx_complete(void *opaque)
{
    Z50LabState *s = opaque;
    static const uint8_t silence[4096];
    if (!s->audio_rx_count) { return; }
    unsigned ch = s->audio_rx_queue[0];
    uint32_t *r = s->peripheral_dma_regs[1][ch];
    uint32_t len = z50_audio_rx_bytes(s, ch);
    z50_audio_rx_remove(s, 0);
    if (!len) { return; }
    for (uint32_t pos = 0; pos < len; pos += sizeof(silence)) {
        cpu_physical_memory_write(r[3] + pos, silence, MIN(len - pos, sizeof(silence)));
    }
    r[0] &= ~0x80000000u;
    r[1] = (r[1] & ~0x70000u) | 0x50000u;
    z50_audio_rx_irq(s, ch);
    if (++s->audio_rx_completed <= 8 || !(s->audio_rx_completed % 128)) {
        fprintf(stderr, "Z50_AUDIO_DMA done=%u ch=%u dst=0x%08x bytes=%u silent=1\n",
                s->audio_rx_completed, ch, r[3], len);
    }
}

static void z50_audio_rx_write(Z50LabState *s, unsigned ch, unsigned reg, uint32_t old)
{
    uint32_t *r = s->peripheral_dma_regs[1][ch];
    if (!s->audio_rx_timer) { return; }
    if (reg == 1) { z50_audio_rx_irq(s, ch); }
    /* Acknowledge or mask interrupts without delaying an active transfer.
     * A changed descriptor cancels it. Reuse requires a fresh enable edge. */
    if (old == r[reg] || (reg == 1 && !((old ^ r[1]) & ~0x180000u))) { return; }
    for (unsigned i = 0; i < s->audio_rx_count; ++i) {
        if (s->audio_rx_queue[i] == ch) {
            z50_audio_rx_remove(s, i);
            break;
        }
    }
    if (!reg && !(old & 0x80000000u) && z50_audio_rx_bytes(s, ch)) {
        s->audio_rx_queue[s->audio_rx_count++] = ch;
        if (s->audio_rx_count == 1) { z50_audio_rx_schedule(s); }
    }
}

"""


def apply(text):
    """Insert the model into the generated board, failing on a changed layout."""
    def insert(anchor, replacement):
        nonlocal text
        if text.count(anchor) != 1:
            raise ValueError(f'Unexpected Z50 audio DMA anchor {anchor!r}')
        text = text.replace(anchor, replacement)

    regs = '    uint32_t peripheral_dma_regs[2][8][4];\n'
    insert(regs, regs + FIELDS)
    start = 'static bool z50_peripheral_dma_access('
    insert(start, CODE + start)
    write = '        s->peripheral_dma_regs[bank][ch][i] = *value;\n'
    insert(write, '        uint32_t prior = s->peripheral_dma_regs[bank][ch][i];\n' + write +
           '        if (bank == 1) { z50_audio_rx_write(s, ch, i, prior); }\n')
    ctrl = '            s->driver_control[index] = *value;\n'
    insert(ctrl, ctrl + '''            if (index == 1 && s->audio_rx_timer && !(*value & 0x80000000u)) {
                timer_del(s->audio_rx_timer);
                s->audio_rx_count = 0;
            }
''')
    init = '        z50_h264_init(s);\n'
    insert(init, init + '''        if (g_strcmp0(getenv("Z50_AUDIO_DMA"), "1") == 0) {
            s->audio_rx_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_audio_rx_complete, s);
            if (s->h264 && (s->h264->uhd25 || s->h264->uhd30 || s->h264->uhd40 ||
                           g_strcmp0(getenv("Z50_AUDIO_FHD60_PACE"), "1") == 0) &&
                s->h264->frame_ns >= 8333333 && s->h264->frame_ns <= 100000000) {
                s->audio_frame_ns = s->h264->frame_ns;
                s->audio_uhd25 = s->h264->uhd25;
                s->audio_uhd30 = s->h264->uhd30;
                s->audio_uhd40 = s->h264->uhd40;
                fprintf(stderr, "Z50_AUDIO_%s_PACE frame_ns=%" PRId64 " hypothesis=1\\n",
                        s->audio_uhd40 ? "UHD40" : s->audio_uhd25 ? "UHD25" : s->audio_uhd30 ? "UHD30" : "FHD60",
                        s->audio_frame_ns);
            }
            fprintf(stderr, "Z50_AUDIO_DMA enabled=1 rate=48000 stereo=1 silent=1 hypothesis=1\\n");
        }
''')
    return text
