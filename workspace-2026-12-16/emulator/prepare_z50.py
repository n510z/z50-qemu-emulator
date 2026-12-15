# SPDX-License-Identifier: GPL-2.0-or-later
"""Prepare an explicitly experimental Z50 board from the Z30 device model.

Shared peripheral behavior is a starting hypothesis, not Z50 validation.
Firmware-specific host entry points are deliberately NOT copied from Z30.
"""
from pathlib import Path
import hashlib
import json
import shutil
import textwrap

ROOT=Path(__file__).resolve().parent
UPSTREAM=ROOT.parent/'upstream/z30-qemu'
SOURCE=ROOT/'.build/qemu-10.2.4'


def z50_bootloader_mode(text):
    """Opt-in Z50_BOOTLOADER=<HWBOOT dump>: run the camera's own DSC BootLoader.

    The loader runs at 0 (reset 0x12650), keeps its stack in on-chip SRAM 0x04000000 and its
    data in 0x7f000000; the dump also backs NOR 0x10000000-0x1001ffff. Its GIC/timer come from
    CBAR and the ARM generic timer (already modeled). GPIO 0x0428201c bit 9 is the service-boot
    pin (held by the button combo on the camera); DDR/PLL status polls answer "ready".
    Without the variable nothing changes.
    """
    edits = {
        '    bool recovery_profile;\n':
        '    bool recovery_profile;\n    bool bootloader;            /* Z50_BOOTLOADER */\n',
        '    memory_region_add_subregion(sysmem, 0x10020000, &s->main_rom);\n':
        '''    memory_region_add_subregion(sysmem, 0x10020000, &s->main_rom);
    {
        const char *bl = getenv("Z50_BOOTLOADER");
        if (bl) {
            g_autofree gchar *bl_data = NULL;
            gsize bl_len = 0;
            if (!g_file_get_contents(bl, &bl_data, &bl_len, NULL) || bl_len < 0x20000 || bl_len > 0x40000) {
                error_report("Z50_BOOTLOADER: cannot read a 128-256 KiB boot dump"); exit(1);
            }
            MemoryRegion *lo = g_new0(MemoryRegion, 1), *nor = g_new0(MemoryRegion, 1);
            MemoryRegion *ocram = g_new0(MemoryRegion, 1), *sram = g_new0(MemoryRegion, 1);
            memory_region_init_ram(lo, NULL, "z50-boot-low", 0x40000, &error_fatal);
            memory_region_add_subregion(sysmem, 0, lo);
            memory_region_init_ram(nor, NULL, "z50-boot-nor", 0x20000, &error_fatal);
            memory_region_add_subregion(sysmem, 0x10000000, nor);
            memory_region_init_ram(ocram, NULL, "z50-boot-ocram", 0x10000, &error_fatal);
            memory_region_add_subregion(sysmem, 0x04000000, ocram);
            memory_region_init_ram(sram, NULL, "z50-boot-sram", 0x1000000, &error_fatal);
            memory_region_add_subregion(sysmem, 0x7f000000, sram);
            rom_add_blob_fixed("z50-boot-low", bl_data, bl_len, 0);
            rom_add_blob_fixed("z50-boot-nor", bl_data, 0x20000, 0x10000000);
            s->bootloader = true;
            fprintf(stderr, "Z50_BOOTLOADER path=%s bytes=%u gate_0428201c_bit9=1 ddr_pll_polls=ready\\n",
                    bl, (unsigned)bl_len);
        }
    }
''',
        'static uint64_t z50_unknown_read(void *opaque, hwaddr addr, unsigned size)\n{\n    Z50LabState *s = opaque;\n':
        '''static uint64_t z50_unknown_read(void *opaque, hwaddr addr, unsigned size)
{
    Z50LabState *s = opaque;
    if (s->bootloader && size == 4) {
        if (addr == 0x0428201c) { return 0x200; }   /* service-boot pin held */
        unsigned lo12 = addr & 0xfff;
        if (((addr >= 0x20022000 && addr < 0x20025000) || (addr >= 0x20042000 && addr < 0x20045000)) &&
            (lo12 == 0x300 || lo12 == 0x318)) { return 0xffffffff; }   /* PLL/clock ready */
        if (((addr >= 0x20028000 && addr < 0x2002d000) || (addr >= 0x20048000 && addr < 0x2004d000)) &&
            (lo12 == 0x030 || lo12 == 0x830 || lo12 == 0xc30)) { return 0xffffffff; }   /* DDR ready */
        if (addr == 0x2002e300 || addr == 0x2004e300) { return 0xffffffff; }
    }
''',
        'static void z50_unknown_write(void *opaque, hwaddr addr, uint64_t value, unsigned size)\n{\n    Z50LabState *s = opaque;\n':
        '''static void z50_unknown_write(void *opaque, hwaddr addr, uint64_t value, unsigned size)
{
    Z50LabState *s = opaque;
    if (s->bootloader && (addr == 0x04282020 || addr == 0x04282028) && size == 4 && (value & 0x02000000)) {
        fprintf(stderr, "Z50_BOOT_GPIO %s=%u pc=0x%08x\\n", addr == 0x04282020 ? "card_led_0x89" : "gpio_0xa9",
                (unsigned)((value >> 9) & 1), current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0);
    }
''',
    }
    for old, new in edits.items():
        if new in text:
            continue
        assert text.count(old) == 1, old[:60]
        text = text.replace(old, new)
    return text


def z50_orientation_variant(text):
    """Hardware strap, inferred from camera descriptor 0xc1803d14 and ctx byte.

    Only variant 1 is opt-in. This selects a driver, not successful I2C replies.
    Keep the independent bootloader service pin (bit 9) when both are enabled.
    """
    old = '    if (s->bootloader && size == 4) {\n'
    new = '''    if (addr == 0x0428201c && size == 4 &&
        g_strcmp0(getenv("Z50_ORIENTATION_VARIANT"), "1") == 0) {
        uint32_t pins = 0x400 | (s->bootloader ? 0x200 : 0);
        z50_mmio_trace(addr, size, false, pins);
        return pins;
    }
''' + old
    if new in text:
        return text
    assert text.count(old) == 1
    return text.replace(old, new)


def z50_orientation_device(text):
    """Attach the documented polling accelerometer subset to I2C2/0x1d."""
    edits = {
        '#include "nikon-z50-v6-models.h"\n': '#include "nikon-z50-v6-models.h"\n#include "nikon-z50-orientation.h"\n',
        '    unsigned i2c_tx_count[4];\n': '''    unsigned i2c_tx_count[4];
    uint8_t orientation_rx[16];
    unsigned orientation_rx_count, orientation_rx_head;
    Z50Orientation orientation;
''',
        '        /* Empty bus: no slave acknowledges an address, so report NACK.\n': '''        if (ch == 2 && s->i2c_regs[ch][2] == 0x1d &&
            g_strcmp0(getenv("Z50_ORIENTATION_MODEL"), "1") == 0) {
            uint32_t *r = s->i2c_regs[ch];
            bool ok;
            unsigned n = (r[0] & 1) ? r[5] : s->i2c_tx_count[ch];
            /* Nikon writes CTRL=b3e, TX bytes present, IER=2e7 (SLV_RDY
             * masked). Bit5 cannot suppress that data transaction as in
             * the generic Cadence hypothesis. Monitor only empty requests. */
            if ((r[0] & 0x20) && !n) {
                r[4] |= 0x10; /* slave-monitor: addressed slave is present */
                z50_i2c_irq(s, ch);
                continue;
            }
            if (r[0] & 1) {
                ok = n > 0 && n <= sizeof(s->orientation_rx) &&
                    z50_orientation_read(&s->orientation, s->orientation_rx, n, now);
                if (ok) {
                    s->orientation_rx_head = 0;
                    s->orientation_rx_count = n;
                    r[1] |= 0x20; /* RXDV */
                    r[5] = 0;    /* requested bytes have reached the FIFO */
                }
            } else {
                ok = z50_orientation_write(&s->orientation, s->i2c_tx[ch], n, now);
                s->i2c_tx_count[ch] = 0;
                r[1] &= ~0x40U;
            }
            r[4] |= ok ? 1 : 4;
            fprintf(stderr, "Z50_ORIENTATION_%s dir=%c reg=0x%x n=%u pose=x_plus_1g hypothesis=1\\n",
                    ok ? "TRANSFER" : "UNSUPPORTED", (r[0] & 1) ? 'R' : 'W',
                    s->orientation.pointer, n);
            z50_i2c_irq(s, ch);
            continue;
        }
        /* Empty bus: no slave acknowledges an address, so report NACK.
''',
        '                s->i2c_tx_count[ch] = 0; r[5] = 0; r[1] &= ~0x140U;\n': '''                s->i2c_tx_count[ch] = 0; r[5] = 0; r[1] &= ~0x160U;
                if (ch == 2) { s->orientation_rx_count = s->orientation_rx_head = 0; }
''',
        '        if (i == 3) { return false; } /* No RX data exists on an empty bus. */\n': '''        if (i == 3) {
            if (ch != 2 || !s->orientation_rx_count) { return false; }
            *value = s->orientation_rx[s->orientation_rx_head++];
            if (!--s->orientation_rx_count) { r[1] &= ~0x20U; }
            z50_mmio_trace(addr, size, false, *value);
            return true;
        }
''',
    }
    for old, new in edits.items():
        assert text.count(old) == 1, old[:80]
        text = text.replace(old, new)
    start = text.index('static bool z50_i2c_access(')
    end = text.index('\nstatic void z50_copy_irq(', start)
    part = text[start:end]
    old = '    z50_mmio_trace(addr, size, write, *value);\n'
    new = '''    if (ch == 2 && write && getenv("Z50_ORIENTATION_TRACE")) {
        fprintf(stderr, "Z50_I2C2_WRITE off=%x value=%" PRIx64 " ctrl=%x isr=%x imr=%x tx=%u\\n",
                off, *value, r[0], r[4], r[8], s->i2c_tx_count[ch]);
    }
''' + old
    assert part.count(old) == 1
    text = text[:start] + part.replace(old, new) + text[end:]
    return text


def z50_vclock_pause(text):
    """S163 opt-in Z50_VPAUSE_MS=<n>: pause the VM every n VIRTUAL milliseconds.

    Idea taken from abaeyens/qemu-expeed EMU_PAUSE_AT (GPL-2.0+): with -icount the guest
    sees virtual time, so host load must not change what a test observes. Each pause logs
    Z50_VCLOCK_PAUSE and stops like a debugger interrupt (gdb stop reply T02); session_z50
    resumes it. No device or guest state is touched. Without the variable nothing changes.
    """
    old = 'static void z50_common_init(MachineState *machine, bool boot_profile, bool gic_v1,\n'
    new = r"""/* S163 virtual-time pause (idea: qemu-expeed EMU_PAUSE_AT). */
static QEMUTimer *z50_vpause_timer;
static int64_t z50_vpause_period_ns;
static unsigned z50_vpause_count;

static void z50_vpause_cb(void *opaque)
{
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    z50_vpause_count++;
    fprintf(stderr, "Z50_VCLOCK_PAUSE n=%u virtual_ms=%" PRId64 "\n", z50_vpause_count, now / 1000000);
    fflush(stderr);
    timer_mod(z50_vpause_timer, now + z50_vpause_period_ns);
    vm_stop(RUN_STATE_PAUSED);
}

static void z50_vpause_init(void)
{
    const char *spec = getenv("Z50_VPAUSE_MS");
    if (!spec) { return; }
    char *end;
    long long ms = strtoll(spec, &end, 0);
    if (end == spec || *end || ms <= 0) {
        error_report("Z50_VPAUSE_MS: '%s' is not a positive number of ms", spec); exit(1);
    }
    z50_vpause_period_ns = ms * 1000000LL;
    z50_vpause_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_vpause_cb, NULL);
    timer_mod(z50_vpause_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + z50_vpause_period_ns);
    fprintf(stderr, "Z50_VCLOCK_PAUSE_ARMED period_ms=%lld\n", ms);
}

""" + old
    if 'z50_vpause_init' in text:
        return text
    assert text.count(old) == 1
    text = text.replace(old, new)
    old = '    Z50LabState *s = g_new0(Z50LabState, 1);\n'
    assert text.count(old) == 1
    return text.replace(old, old + '    z50_vpause_init();\n')


def z50_ppc_frame_model(text):
    """S173 opt-in Z50_PPC_FRAME_MODEL=1: per-frame FE/PPC ISP bank-0 edges.

    Camera evidence S92 (movie LV, 104 frames): bank0 enabled-status cycle per
    frame 0x21, 0x08, 0x10, 0x40, four separate interrupts each acked by the ISR
    (IRQ94 decoder 0x101165e0). Reference Z6II model abaeyens/qemu-expeed
    expeed6_sif.c (frame tick ~33 ms, PPC bank0 0x69, bank7 0x1, SDES 0x20065508
    |= 3 -> IRQ92). Timing within the frame is a hypothesis: four fixed slots of
    period/4, independent of whether the previous edge was acked (status is a
    W1C latch; z50_isp_irq is level = enable & status). Only enabled bits are
    set. Sub-flags: Z50_PPC_FRAME_BANK7=1 (bank7 |= 1 & enable per frame, Z6II)
    and Z50_PPC_FRAME_SDES=1 (needs Z50_SDES_MODEL=1 and an armed SDES model:
    0x20065508 |= 3 & enable per frame through the existing SDES status/W1C/IRQ92
    path while the firmware's LAST WRITE to 0x20065504 has bits 0xc000; the
    emulator read-back of 0x20065504 is consumed to 0 by S113, the camera S70R
    reads 0xc000 with 0x2006550c=0xf3). Without Z50_PPC_FRAME_MODEL nothing changes.
    """
    if 'z50_ppc_frame_tick' in text:
        return text
    edits = (
        ('    bool sdes_armed; /* S112: passive until first real mode request */\n',
         '    bool sdes_armed; /* S112: passive until first real mode request */\n'
         '    bool sdes_mode_submitted; /* distinguish initial stream from explicit stop */\n'
         '    uint32_t sdes_mode_written; /* S173: last firmware write to 0x20065504 */\n'
         '    bool ppc_frame_model, ppc_frame_bank7, ppc_frame_sdes, ppc_frame_running, ppc_frame_channels, ppc_frame_edge;\n'
         '    QEMUTimer *ppc_frame_timer;\n'
         '    bool ppc_pair_tg, ppc_drain_model, ppc_drain_active, ppc_drain_stopped;\n'
         '    bool imp_stream, imp_active[2], imp_pair, imp_uhd; unsigned imp_log;\n'
         '    bool dafi_model; unsigned dafi_log; uint32_t dafi_regs[1024]; QEMUTimer *dafi_timer;\n'
         '    bool sflt_model, sflt_running; unsigned sflt_log;\n'
         '    uint32_t sflt_regs[1024]; QEMUTimer *sflt_timer;\n'
         '    bool idmac_error_irq; unsigned idmac_errors;\n'
         '    bool iip_lv_clock, iip_fe_sync, iip_fresh_rows, iip_row_input;\n'
         '    struct Z50IipVideo *iip_video;\n'
         '    struct Z50M3Ipcu *m3;\n'
         '    uint16_t iip_dirty[2][8];\n'
         '    unsigned iip_latency[2], iip_warmup[2];\n'
         '    unsigned iip_row_log;\n'
         '    QEMUTimer *iip_direct_timer;\n'
         '    uint32_t iip_direct_busy;\n'
         '    uint32_t iip_frame_count;\n'
         '    unsigned iip_ticks[2], iip_log, iip_output_divisor;\n'
         '    unsigned iip_rec_hold, iip_rec_tick, iip_rec_bursts;\n'
         '    bool iip_recover; unsigned iip_late_channels, iip_late_seq;\n'
         '    unsigned ppc_frame_phase, ppc_frame_seq, ppc_frame_sdes_count, ppc_stream_period_ns;\n'
         '    unsigned ppc_preroll_ns, ppc_preview_ns, ppc_lv_frames, lv_cpu_shift, ppc_uhd_row;\n'
         '    bool ppc_lv_pace, ppc_record_pace;\n'
         '    bool ppc_encoder_seen, ppc_preroll_active;\n'),
        ('''    if (s->capture_drain_pending && s->capture_native0_frames &&
        !(s->capture_isp_gate[1] & 0xeff) &&
        (!s->capture_control[2] || (s->capture_control[0] & 3))) {
        s->capture_drain_pending = false;''',
         '''    /* C2.60 bank0 bit7 -> 100c7d2a. Remember a TG stop across
     * the deferred engine-stop IRQ, but never across a new active frame.
     * This reports end of sequence only, not a successful pixel DMA. */
    bool idle = !s->capture_control[2] || (s->capture_control[0] & 3);
    bool ppc_idle = s->ppc_drain_model && s->ppc_drain_active &&
                    (idle || s->ppc_drain_stopped);
    if (s->capture_drain_pending && !(s->capture_isp_gate[1] & 0xeff) &&
        ((s->capture_native0_frames && idle) || ppc_idle)) {
        s->capture_drain_pending = false;
        s->ppc_drain_active = s->ppc_drain_stopped = false;'''),
        ('            if (off == 0 || off == 8) {\n                s->capture_isp_stop_pending',
         '''            if (s->ppc_drain_model && (off == 0 || off == 8) && (*value & 1)) {
                s->ppc_drain_active = s->ppc_drain_stopped = false;
                if (!s->capture_native0_frames) { s->capture_drain_pending = false; }
            }
            if (off == 0 || off == 8) {
                s->capture_isp_stop_pending'''),
        ('qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 33333333);',
         'qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + z50_tg_start_delay_ns(s));'),
        ('qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + s->capture_period_ns);',
         '''qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) +
              ((s->ppc_pair_tg && s->capture_periodic_paired_test &&
                s->ppc_stream_period_ns && s->sdes_mode_submitted &&
                (s->sdes_mode_written & 0xc000)) ?
               (s->ppc_preroll_active ? s->ppc_preroll_ns :
                (s->ppc_preview_ns && !s->ppc_encoder_seen ? s->ppc_preview_ns : s->ppc_stream_period_ns)) / 2 :
               s->capture_period_ns));'''),
        ('        s->sdes_mode_regs[bank] = *value;\n        unsigned mode = (*value >> 14) & 3;\n',
         '        s->sdes_mode_regs[bank] = *value;\n'
         '        if (bank) { s->sdes_mode_written = *value; s->sdes_mode_submitted = true; }\n'
         '        unsigned mode = (*value >> 14) & 3;\n'),
        # Continuous timer IRQs can write over a million identical
        # lines per boot. Quiet mode still logs starts and finite ends.
        (r'''        fprintf(stderr, "Z50_COUNTER_TERMINAL channel=%u pending=0x%x irq=%u\n",
                ch, s->channel_pending[ch], 172 + ch);''',
         r'''        static int quiet_counter = -1;
        if (quiet_counter < 0) { quiet_counter = getenv("Z50_MMIO_QUIET") != NULL; }
        if (!quiet_counter || (s->channel_pending[ch] & 8)) {
            fprintf(stderr, "Z50_COUNTER_TERMINAL channel=%u pending=0x%x irq=%u\n",
                    ch, s->channel_pending[ch], 172 + ch);
        }'''),
        ('static void z50_capture_test_update(Z50LabState *s)\n{\n',
         r'''/* S173 opt-in per-frame FE/PPC interrupt source (Z50_PPC_FRAME_MODEL=1).
 * Camera S92: bank0 cycle 0x21 -> 0x08 -> 0x10 -> 0x40 each frame (IRQ94).
 * Slot timing (period/4 apart) and the Z6II bank7/SDES extras are hypotheses. */
static bool z50_sdes_int_ready(Z50LabState *s, int intno);
static void z50_sdes_sequence_irq(Z50LabState *s);

/* S175. The C2.60 FE worker 100c7504 waits for a boundary on each
 * selected path. ROM callbacks 100c7fc0, 100c7f54 and 100c7e48 map
 * bank3 bits 5/0 and bank4 bit 7 to channels 8/40/200. The order
 * relative to the measured bank0 edges is a timing hypothesis.
 * 100c824e..100c82a4 translates logical 0x8/40/200 to gates 0x10/20/200.
 * No descriptor movement, DMA completion or guest flag injection. */
static void z50_ppc_channels(Z50LabState *s, unsigned phase)
{
    if (!s->ppc_frame_channels || phase != 2 || s->capture_isp_boundary_test ||
        (!s->frame_video && !s->frame_scene)) { return; }
    uint32_t active = s->capture_isp_gate[1] & s->capture_isp_gate[2] & ~s->capture_isp_gate[0];
    uint32_t b3 = ((active & 0x10) ? 0x20 : 0) | ((active & 0x20) ? 1 : 0);
    uint32_t b4 = (active & 0x200) ? 0x80 : 0;
    /* WI UHD enables bank 4 bit 16. 100c7dd4 -> FE event 0x400000,
     * selected by mask bit 2 at 100c751e (200 ms wait, 100c7550).
     * 100c8260 maps logical bit 2 to gate 0x800. Phase is experimental.
     * The separate bit 17 callback is not a frame completion. */
    if (s->ppc_frame_edge && (active & 0x800)) {
        b4 |= 0x10000;
        /* 100c7dee -> event 8000 -> 100caa76. The handler refills a
         * bank of four destinations at 20069350/360 via 10116280. */
        s->ppc_uhd_row = (s->ppc_uhd_row + 1) & 3;
        if (!s->ppc_uhd_row) { b4 |= 0x20000; }
    } else {
        s->ppc_uhd_row = 0;
    }
    /* S176. C2.60 100c7fc4 routes bank3 bit7 to FE flag 80, consumed
     * at 100c7962. Its association with the 0x10 gate is experimental. */
    if (s->ppc_frame_edge && (active & 0x10)) { b3 |= 0x80; }
    b3 &= s->capture_isp_irq_enable[3];
    b4 &= s->capture_isp_irq_enable[4];
    s->capture_isp_irq_status[3] |= b3;
    s->capture_isp_irq_status[4] |= b4;
    if (s->ppc_frame_seq < 8 || !(s->ppc_frame_seq % 60)) {
        fprintf(stderr, "Z50_PPC_CHANNELS seq=%u gates=%x/%x/%x enable=%x/%x set=%x/%x dma_completed=0 hypothesis=1\n",
                s->ppc_frame_seq, s->capture_isp_gate[0], s->capture_isp_gate[1], s->capture_isp_gate[2],
                s->capture_isp_irq_enable[3], s->capture_isp_irq_enable[4], b3, b4);
    }
}

/* Paired TG emits two independent edges. Permit a different PPC frame
 * cadence after an explicit SDES start. Keep the boot handshakes at the
 * original rate and never infer a successful frame from elapsed time. */
static uint64_t z50_ppc_period_ns(const Z50LabState *s)
{
    if (s->ppc_stream_period_ns && s->sdes_mode_submitted && (s->sdes_mode_written & 0xc000)) {
        if (s->ppc_preroll_active) { return s->ppc_preroll_ns; }
        if (s->ppc_preview_ns && !s->ppc_encoder_seen) { return s->ppc_preview_ns; }
        return s->ppc_stream_period_ns;
    }
    return s->capture_period_ns ? s->capture_period_ns : 33333333;
}

/* The C2.60 mode wait at 1010d2fa expires after 50 ms. A full 33ms
 * pre-roll before the first of two edges races that wait. Start at
 * half a base TG interval in paired experiments, including restarts.
 * Phase relative to the initial PPC frame is not measured. */
static uint64_t z50_tg_start_delay_ns(const Z50LabState *s)
{
    return s->ppc_pair_tg && s->capture_periodic_paired_test && s->capture_period_ns ?
           s->capture_period_ns / 2 : 33333333;
}

/* C2.60 1018c5f8 acknowledges IRQ102 at 20100018/1c/20.
 * Ring layout and bank events from abaeyens/qemu-expeed 663416a,
 * expeed6_iip.c:73-80,151-185 and iip_model.c:446-454 (Arne Baeyens,
 * GPL-2.0-or-later). Pixel DMA is separate and opt-in.
 * W1C and interrupt masking are handled by z50_engine_access. */
static void z50_engine_irq(Z50LabState *s);
/* WI 1019017c -> 1018c83c: independent START for output units
 * 31..38 (table 1062a908). These jobs can outlive the LV clock.
 * See also abaeyens/qemu-expeed 2a29e30 expeed6_iip.c:185-211.
 * Control/IRQ experiment only. No pixel DMA or measured latency. */
static void z50_iip_direct_done(void *opaque)
{
    Z50LabState *s = opaque;
    uint32_t done = s->iip_direct_busy;
    if (!done) { return; }
    s->iip_direct_busy = 0;
    s->engine_regs[7] |= done;
    z50_engine_irq(s);
    fprintf(stderr, "Z50_IIP_DIRECT_DONE mask=%x enabled=%x seq=%u pixel_dma=0\n",
            done, s->engine_regs[4], s->ppc_frame_seq);
}

static bool z50_iip_direct_access(Z50LabState *s, uint64_t addr, unsigned size,
                                  bool write, uint64_t *value)
{
    if (!s->iip_direct_timer || size != 4 || (addr & 31)) { return false; }
    unsigned unit;
    if (addr >= 0x20100940 && addr <= 0x201009e0) {
        unit = (addr - 0x20100940) >> 5;
    } else if (addr == 0x20100ba0 || addr == 0x20100bc0) {
        unit = addr == 0x20100ba0 ? 6 : 7;
    } else {
        return false;
    }
    uint32_t bit = 1u << unit;
    if (!write) {
        *value = (s->iip_direct_busy & bit) ? 3 : 0;
        return true;
    }
    if (*value != 1) { return false; }
    if (!s->iip_direct_busy) {
        timer_mod(s->iip_direct_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
    }
    s->iip_direct_busy |= bit;
    fprintf(stderr, "Z50_IIP_DIRECT_START unit=%u seq=%u\n", unit, s->ppc_frame_seq);
    return true;
}

static void z50_iip_lv_step(Z50LabState *s, bool late)
{
    if (!s->iip_lv_clock || (!s->frame_scene && !s->frame_video)) { return; }
    unsigned pending = s->iip_late_channels;
    s->iip_late_channels = 0;
    if (late && (!pending || !(s->engine_regs[4] & 0x80) ||
                 s->ppc_frame_seq != s->iip_late_seq + 1)) { return; }
#ifdef NIKON_Z50_IIP_VIDEO_H
    if (s->iip_video) { z50_iip_video_mode(s); }
#endif
    /* Optional FE-synchronous mode, following the Z6 II LV clock:
     * input timing remains active between channel programming jobs.
     * No completed output unit is signalled for a disabled channel. */
    uint32_t events = 0, outputs = 0;
    if (s->iip_fe_sync && !late) {
        s->iip_frame_count++;
        events = 0x400;
    }
    /* S215 fault injection. Unlike OUTPUT_DIVISOR, hold the command
     * cursor as well as its result IRQ. Never throttle LV or the FE.
     * Warm up both AVC banks, then constrain the two processing channels
     * for 30 input periods. No guest memory or queue feedback. */
    bool hold_row = false;
    if (s->iip_rec_hold && !late) {
        /* A later switch to photo also sets output bit 7. Arm only once
         * per diagnostic boot, after a qualifying 15-tick episode. */
        bool movie = (s->engine_regs[4] & 0x80) != 0;
        if (!movie && s->iip_rec_tick >= 15) {
            s->iip_rec_hold = 0;
        }
        unsigned tick = movie ? ++s->iip_rec_tick : (s->iip_rec_tick = 0);
        /* S222: repeat the same disturbance every 60 FE ticks. Keep
         * absolute tick numbers so the trace can prove the clean gaps. */
        if (tick >= 15 && (tick - 15) / 60 < s->iip_rec_bursts &&
            (tick - 15) % 60 < 30) {
            hold_row = (tick - 14) % s->iip_rec_hold != 0;
            fprintf(stderr, "Z50_IIP_REC_LIMIT tick=%u seq=%u divisor=%u hold=%u\n",
                    tick, s->ppc_frame_seq, s->iip_rec_hold, (unsigned)hold_row);
        }
    }
    for (unsigned ch = 0; ch < 2; ++ch) {
        uint32_t *cfg = s->image_command_config[ch];
        if (late && !(pending & (1u << ch))) { continue; }
        if (!(cfg[0] & 1) || !(s->image_sequence_config[16 * ch + 2] & 0xff)) {
            if (late) { continue; }
            cfg[0] &= ~2u;
            s->iip_ticks[ch] = 0;
            s->iip_warmup[ch] = 0;
            if (s->iip_fe_sync) {
                memset(cfg + 16, 0, 9 * sizeof(uint32_t));
                events |= 0x154u << ch;
            }
            continue;
        }
        /* Optional whole-frame latency before this pipeline receives
         * its first input. Keep the FE clock and unrelated sync bits.
         * Do not consume command rows or emit output for an empty stage. */
        if (hold_row) {
            if (s->iip_recover && s->iip_warmup[ch] >= s->iip_latency[ch]) {
                s->iip_late_channels |= 1u << ch;
                s->iip_late_seq = s->ppc_frame_seq;
            }
            events |= 0x110u << ch;
            continue;
        }
        /* Do not merge a second completion into an unacknowledged one. */
        if (late && (s->engine_regs[8] & (0x44u << ch))) { continue; }
        if (s->iip_warmup[ch] < s->iip_latency[ch]) {
            s->iip_warmup[ch]++;
            events |= 0x110u << ch;
            continue;
        }
        unsigned row = s->iip_ticks[ch]++ & 7;
        memcpy(cfg + 16, s->image_command_lists[row / 4] + 16 * (row & 3), 9 * sizeof(uint32_t));
        cfg[0] |= 2;
        /* WI 1018c948 updates selected slots of four rows at a time.
         * Experimental: a slot write supplies at most one completion
         * per channel, even if the clock keeps scanning an old bank.
         * The window mask at CH+18 and timing need hardware verification. */
        bool fresh = true;
        if (s->iip_fresh_rows) {
            uint32_t valid = 0;
            for (unsigned i = 0; i < 9; ++i) {
                if (cfg[16 + i]) { valid |= 1u << i; }
            }
            fresh = (s->iip_dirty[ch][row] & valid & cfg[6]) != 0;
            if (s->iip_row_log < 96) {
                fprintf(stderr, "Z50_IIP_ROW seq=%u ch=%u bank=%u row=%u mask=%x valid=%x dirty=%x fresh=%d\n",
                        s->ppc_frame_seq, ch, cfg[1] & 1, row, cfg[6], valid,
                        s->iip_dirty[ch][row], fresh);
                s->iip_row_log++;
            }
            s->iip_dirty[ch][row] = 0;
        }
        /* C2.60 table 1062a908: output units 31..36 occupy
         * 20100940..9e0, 37..38 occupy 20100ba0..bc0. The eight
         * corresponding status bits at +1c feed 42183082. */
        /* C2.60: result events feed 100ab66a/100ab696. 100b1fa8
         * and 100b226a discard queued descriptors if completion
         * outruns processing. Optional output cadence experiment:
         * leave FE input timing intact. No guest queue inspection. */
        if (fresh && (!s->iip_output_divisor || !(s->iip_ticks[ch] % s->iip_output_divisor))) {
#ifdef NIKON_Z50_IIP_VIDEO_H
            if (s->iip_video) { z50_iip_video_row(s, ch, row, cfg); }
#endif
            outputs |= ((cfg[4] >> 10) & 0x3f) | ((cfg[4] >> 23) & 0xc0);
        }
        /* WI 1018c612 -> 101905ca: +20 bits 2/3 become channel
         * event 1. Keep sync, bank and disabled-channel timing separate.
         * In this experiment, empty / repeated rows have no new input. */
        if (!late) { events |= 0x110u << ch; }
        if (!s->iip_row_input || fresh) { events |= 4u << ch; }
        if ((row & 3) == 3) { events |= 0x40u << ch; }
    }
    if (late) {
        fprintf(stderr, "Z50_IIP_RECOVER seq=%u from=%u pending=%x events=%x out=%x fe=%u ns=%" PRIu64 "\n",
                s->ppc_frame_seq, s->iip_late_seq, pending, events,
                outputs & s->engine_regs[4], s->iip_frame_count,
                (uint64_t)qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL));
    }
    if (events) {
        outputs &= s->engine_regs[4];
        s->engine_regs[7] |= outputs;
        s->engine_regs[8] |= events;
        z50_engine_irq(s);
    }
    if (s->ppc_frame_seq < 6 || !(s->ppc_frame_seq % 30)) {
        fprintf(stderr, "Z50_IIP_CLOCK seq=%u start=%x/%x mode=%x/%x irq_en=%x/%x/%x status20=%x status1c=%x pixel_dma=0\n",
                s->ppc_frame_seq, s->image_command_config[0][0], s->image_command_config[1][0],
                s->image_sequence_config[2], s->image_sequence_config[18],
                s->engine_regs[3], s->engine_regs[4], s->engine_regs[5], events, outputs);
    }
}

#ifndef Z50_NO_BUS_WAIT
#include "exec/icount.h"
#include "qemu/seqlock.h"
#include "system/cpu-timers-internal.h"
/* Experimental CPU clock transition for single-thread TCG with fixed
 * -icount shift=5. Run once on a timer boundary after LV has settled.
 * Preserve virtual time, including the existing bias, as in QEMU
 * accel/tcg/icount-common.c:icount_adjust. No change to guest state. */
static void z50_lv_cpu_clock(unsigned shift)
{
    if (icount_enabled() != ICOUNT_PRECISE || shift < 2 || shift > 4) { return; }
    seqlock_write_lock(&timers_state.vm_clock_seqlock, &timers_state.vm_clock_lock);
    int old = qatomic_read(&timers_state.icount_time_shift);
    if (old == 5) {
        int64_t count = qatomic_read_i64(&timers_state.qemu_icount);
        int64_t bias = qatomic_read_i64(&timers_state.qemu_icount_bias);
        qatomic_set_i64(&timers_state.qemu_icount_bias,
                        bias + (count << old) - (count << shift));
        qatomic_set(&timers_state.icount_time_shift, shift);
    }
    seqlock_write_unlock(&timers_state.vm_clock_seqlock, &timers_state.vm_clock_lock);
    fprintf(stderr, "Z50_PPC_CPU old_shift=%d requested=%u applied=%u\n", old, shift, old == 5);
}
#else
#define z50_lv_cpu_clock(n) ((void)0)
#endif

static void z50_ppc_frame_tick(void *opaque)
{
    static const uint32_t edges[4] = {0x21, 0x08, 0x10, 0x40};
    Z50LabState *s = opaque;
    if (!s->ppc_frame_running) { return; }
    /* WI enables IIP output 7 for video (71 -> f1) before the H.264
     * input path is ready. Optional front-end pacing during that window.
     * Change both paired clocks only at a frame boundary. Keep the latch
     * through encoder drain until the output is taken down. */
    if (s->ppc_preroll_ns && !s->ppc_frame_phase && s->h264) {
        /* WI uses output 6 in FHD LV (71), absent in UHD LV (31).
         * Output 7 indicates the movie window in either layout. */
        unsigned outputs = s->engine_regs[4] & 0xffu;
        bool video = outputs == 0xf1u || outputs == 0xb1u;
        if (!(s->engine_regs[4] & 0x80u)) {
            s->ppc_encoder_seen = false;
        } else if (s->h264->continuous) {
            s->ppc_encoder_seen = true;
        }
        /* Give lower-priority RTOS services (including LNKMAIN) time
         * between frames. Leave boot and initial mode setup untouched. */
        if (outputs != 0x71u && outputs != 0x31u) {
            s->ppc_lv_frames = 0;
        } else if (s->ppc_lv_frames < 32) {
            s->ppc_lv_frames++;
        }
        if (s->lv_cpu_shift && s->ppc_lv_frames == 32) {
            z50_lv_cpu_clock(s->lv_cpu_shift);
            s->lv_cpu_shift = 0;
        }
        bool pace = (video && (!s->ppc_encoder_seen || s->ppc_record_pace)) ||
                    (s->ppc_lv_pace && s->ppc_lv_frames == 32);
        if (pace != s->ppc_preroll_active) {
            s->ppc_preroll_active = pace;
            fprintf(stderr, "Z50_PPC_PREROLL active=%u seq=%u period_ns=%" PRIu64 " hypothesis=1\n",
                    pace, s->ppc_frame_seq, z50_ppc_period_ns(s));
        }
    }
    uint64_t period = z50_ppc_period_ns(s);
    unsigned phase = s->ppc_frame_phase;
    s->ppc_frame_phase = (phase + 1) & 3;
    if (phase == 0) { s->ppc_frame_seq++; }
    if (s->ppc_drain_model && phase == 3 && (s->frame_scene || s->frame_video) &&
        (s->capture_isp_gate[1] & 1)) {
        s->ppc_drain_active = true;
        s->ppc_drain_stopped = false;
    }
    bool log = s->ppc_frame_seq == 1 || !(s->ppc_frame_seq % 30);
    uint32_t unacked = s->capture_isp_irq_status[0] & s->capture_isp_irq_enable[0];
    uint32_t bits = edges[phase] & s->capture_isp_irq_enable[0];
    s->capture_isp_irq_status[0] |= bits;
    uint32_t bank7 = 0;
    if (phase == 0 && s->ppc_frame_bank7) {
        bank7 = 1 & s->capture_isp_irq_enable[7];
        s->capture_isp_irq_status[7] |= bank7;
    }
    if (phase == 2) { z50_dafi_tick(s); z50_sflt_tick(s); z50_imp_stream_tick(s); }
    /* S218 capacity experiment. One previously held command may finish
     * half a period late, with no second FE event or new sensor sample. */
    if (phase == 1 && s->iip_late_channels) { z50_iip_lv_step(s, true); }
    if (phase == 3) { z50_iip_lv_step(s, false); }
    z50_ppc_channels(s, phase);
    z50_isp_irq(s);
    if (log) {
        fprintf(stderr, "Z50_PPC_FRAME seq=%u phase=%u bank0_edge=0x%x set=0x%x enable0=0x%x unacked_before=0x%x bank7=0x%x hypothesis=1\n",
                s->ppc_frame_seq, phase, edges[phase], bits, s->capture_isp_irq_enable[0], unacked, bank7);
    }
    /* S178: C2.60 1010d638 waits for sequence end (IRQ92 bit 1)
     * before the first explicit stop/start. The running PPC stream
     * already has a sequence enable mask at that point. Never resume
     * an explicitly stopped stream on a configuration-only write. */
    bool initial_stream = s->sdes_transitions && !s->sdes_mode_submitted &&
                          (s->sdes_sequence_enable & 2);
    if (phase == 0 && s->ppc_frame_sdes && s->sdes_model && s->sdes_armed &&
        (initial_stream || (s->sdes_mode_written & 0xc000))) {
        if (z50_sdes_int_ready(s, 92)) {
            uint32_t seq = 3 & s->sdes_sequence_enable;
            s->sdes_sequence_status |= seq;
            z50_sdes_sequence_irq(s);
            s->ppc_frame_sdes_count++;
            if (log) {
                fprintf(stderr, "Z50_PPC_FRAME_SDES seq=%u n=%u status_set=0x%x enable=0x%x mode_written=0x%x irq92 hypothesis=1\n",
                        s->ppc_frame_seq, s->ppc_frame_sdes_count, seq, s->sdes_sequence_enable, s->sdes_mode_written);
            }
        } else if (log) {
            fprintf(stderr, "Z50_PPC_FRAME_SDES_SKIPPED seq=%u int92_unregistered hypothesis=1\n", s->ppc_frame_seq);
        }
    }
    timer_mod(s->ppc_frame_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + period / 4);
}

static void z50_ppc_frame_update(Z50LabState *s)
{
    if (!s->ppc_frame_model || !s->ppc_frame_timer) { return; }
    bool running = s->capture_control[2] && !(s->capture_control[0] & 3);
    if (running && !s->ppc_frame_running) {
        uint64_t period = z50_ppc_period_ns(s);
        z50_iip_new_capture(s->iip_video, s->ppc_frame_seq);
        s->ppc_frame_phase = 0;
        s->ppc_uhd_row = 0;
        timer_mod(s->ppc_frame_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + period / 4);
        fprintf(stderr, "Z50_PPC_FRAME_START seq=%u period_ns=%" PRIu64 " enable0=0x%x enable7=0x%x sdes_mode_written=0x%x hypothesis=1\n",
                s->ppc_frame_seq, period, s->capture_isp_irq_enable[0], s->capture_isp_irq_enable[7], s->sdes_mode_written);
    } else if (!running && s->ppc_frame_running) {
        if (s->ppc_drain_active) { s->ppc_drain_stopped = true; }
        timer_del(s->ppc_frame_timer);
        fprintf(stderr, "Z50_PPC_FRAME_STOP seq=%u hypothesis=1\n", s->ppc_frame_seq);
    }
    s->ppc_frame_running = running;
}

static void z50_capture_test_update(Z50LabState *s)
{
    z50_ppc_frame_update(s);
'''),
        ('        z50_frame_init(s);\n',
         '        z50_frame_init(s);\n'
         '        z50_iip_video_init(s);\n'
         '        z50_m3_init(s);\n'
         r'''        if (s->frame_video && g_strcmp0(getenv("Z50_H264_PREVIEW"), "1") == 0) {
            z50_h264_bind_preview(s->h264, (const uint8_t *)s->frame_video + 32,
                                  s->frame_video_w, s->frame_video_h, s->frame_video_stride,
                                  s->frame_video_frames, ldl_le_p(s->frame_video + 28) & 1);
        }
'''
         '        s->ppc_frame_model = g_strcmp0(getenv("Z50_PPC_FRAME_MODEL"), "1") == 0;\n'
         '        if (s->ppc_frame_model) {\n'
         r'''            const char *interval = getenv("Z50_PPC_STREAM_PERIOD_NS");
            const char *divisor = getenv("Z50_IIP_OUTPUT_DIVISOR");
            if (divisor) {
                uint64_t n;
                if (qemu_strtou64(divisor, NULL, 10, &n) || n < 1 || n > 8) {
                    error_report("Z50_IIP_OUTPUT_DIVISOR must be 1..8");
                    exit(2);
                }
                s->iip_output_divisor = n;
            }
            const char *rec_hold = getenv("Z50_IIP_REC_HOLD");
            if (rec_hold) {
                uint64_t n;
                if (divisor || qemu_strtou64(rec_hold, NULL, 10, &n) || n < 1 || n > 8) {
                    error_report("Z50_IIP_REC_HOLD must be 1..8 without Z50_IIP_OUTPUT_DIVISOR");
                    exit(2);
                }
                s->iip_rec_hold = n;
            }
            s->iip_recover = g_strcmp0(getenv("Z50_IIP_RECOVER"), "1") == 0;
            s->iip_rec_bursts = 1;
            const char *bursts = getenv("Z50_IIP_REC_BURSTS");
            if (bursts) {
                uint64_t n;
                if (!s->iip_recover || qemu_strtou64(bursts, NULL, 10, &n) || n < 2 || n > 16) {
                    error_report("Z50_IIP_REC_BURSTS requires recovery and 2..16 episodes");
                    exit(2);
                }
                s->iip_rec_bursts = n;
            }
            if (s->iip_recover && (s->iip_rec_hold != 2 ||
                    g_strcmp0(getenv("Z50_IIP_FE_SYNC"), "1") != 0)) {
                error_report("Z50_IIP_RECOVER requires FE sync and REC_HOLD=2");
                exit(2);
            }
            for (unsigned ch = 0; ch < 2; ch++) {
                const char *name = ch ? "Z50_IIP_CH1_LATENCY" : "Z50_IIP_CH0_LATENCY";
                const char *value = getenv(name);
                uint64_t frames;
                if (!value) { continue; }
                if (qemu_strtou64(value, NULL, 10, &frames) || frames > 4) {
                    error_report("%s must be 0..4 frames", name);
                    exit(2);
                }
                s->iip_latency[ch] = frames;
            }
            s->idmac_error_irq = g_strcmp0(getenv("Z50_IDMAC_ERROR_IRQ"), "1") == 0;
            s->imp_stream = g_strcmp0(getenv("Z50_IMP_STREAM"), "1") == 0;
            s->sflt_model = g_strcmp0(getenv("Z50_SFLT_MODEL"), "1") == 0;
            s->dafi_model = g_strcmp0(getenv("Z50_DAFI_MODEL"), "1") == 0;
            if (s->dafi_model) {
                s->dafi_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_dafi_done, s);
            }
            s->imp_uhd = g_strcmp0(getenv("Z50_UHD25"), "1") == 0 ||
                         g_strcmp0(getenv("Z50_UHD30"), "1") == 0 ||
                         g_strcmp0(getenv("Z50_UHD40"), "1") == 0;
            if (s->sflt_model) {
                s->sflt_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_sflt_done, s);
            }
            s->iip_row_input = g_strcmp0(getenv("Z50_IIP_ROW_INPUT"), "1") == 0;
            s->iip_fresh_rows = s->iip_row_input || g_strcmp0(getenv("Z50_IIP_FRESH_ROWS"), "1") == 0;
            s->iip_fe_sync = g_strcmp0(getenv("Z50_IIP_FE_SYNC"), "1") == 0;
            s->iip_lv_clock = s->iip_fe_sync || g_strcmp0(getenv("Z50_IIP_LV_CLOCK"), "1") == 0;
            if (s->iip_lv_clock && g_strcmp0(getenv("Z50_IIP_DIRECT_IRQ"), "1") == 0) {
                s->iip_direct_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_iip_direct_done, s);
            }
            s->ppc_drain_model = g_strcmp0(getenv("Z50_PPC_DRAIN_MODEL"), "1") == 0;
            s->ppc_pair_tg = g_strcmp0(getenv("Z50_PPC_PAIR_TG"), "1") == 0;
            if (interval) {
                uint64_t ns;
                if (qemu_strtou64(interval, NULL, 10, &ns) || ns < 8333333 || ns > 100000000) {
                    error_report("Z50_PPC_STREAM_PERIOD_NS must be 8333333..100000000");
                    exit(2);
                }
                s->ppc_stream_period_ns = ns;
            }
            const char *preroll = getenv("Z50_PPC_PREROLL_NS");
            if (preroll) {
                uint64_t ns;
                if (!s->ppc_stream_period_ns || qemu_strtou64(preroll, NULL, 10, &ns) ||
                    ns < s->ppc_stream_period_ns || ns > 100000000) {
                    error_report("Z50_PPC_PREROLL_NS requires a stream period and must be between it and 100000000");
                    exit(2);
                }
                s->ppc_preroll_ns = ns;
                /* Separate the LV startup workload from the movie period.
                 * Switch both paired clocks on the same PPC phase boundary. */
                const char *preview = getenv("Z50_PPC_PREVIEW_NS");
                if (preview) {
                    if (qemu_strtou64(preview, NULL, 10, &ns) ||
                        ns < s->ppc_stream_period_ns || ns > 100000000) {
                        error_report("Z50_PPC_PREVIEW_NS outside stream period..100000000");
                        exit(2);
                    }
                    s->ppc_preview_ns = ns;
                }
                s->ppc_lv_pace = g_strcmp0(getenv("Z50_PPC_LV_PACE"), "1") == 0;
                s->ppc_record_pace = g_strcmp0(getenv("Z50_PPC_RECORD_PACE"), "1") == 0;
                const char *shift = getenv("Z50_LV_CPU_SHIFT");
                if (shift && strcmp(shift, "4") && strcmp(shift, "3") && strcmp(shift, "2")) {
                    error_report("Z50_LV_CPU_SHIFT must be 2, 3 or 4");
                    exit(1);
                }
                s->lv_cpu_shift = shift ? shift[0] - '0' : 0;
            }
'''
         '            s->ppc_frame_edge = g_strcmp0(getenv("Z50_PPC_FRAME_EDGE"), "1") == 0;\n'
         '            s->ppc_frame_channels = g_strcmp0(getenv("Z50_PPC_FRAME_CHANNELS"), "1") == 0;\n'
         '            s->ppc_frame_bank7 = g_strcmp0(getenv("Z50_PPC_FRAME_BANK7"), "1") == 0;\n'
         '            s->ppc_frame_sdes = g_strcmp0(getenv("Z50_PPC_FRAME_SDES"), "1") == 0;\n'
         '            s->ppc_frame_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_ppc_frame_tick, s);\n'
         '            fprintf(stderr, "Z50_PPC_FRAME_MODEL source=camera_s92_bank0_cycle+z6ii_expeed6_sif bank0=21,08,10,40 slots=period/4 bank7=%u sdes=%u sdes_model=%u hypothesis=1\\n",\n'
         '                    s->ppc_frame_bank7, s->ppc_frame_sdes, s->sdes_model);\n'
         '        }\n'),
    )
    for old, new in edits:
        assert text.count(old) == 1, old[:70]
        text = text.replace(old, new)
    return text



def z50_s176_lens(text):
    """SPI3 with a separate GPIO phase input, sharing the native EXMCU IRQ bank."""
    edits = (
        ('#include "nikon-z50-isp-stats.h"', '#include "nikon-z50-isp-stats.h"\n#include "nikon-z50-lens.h"'),
        ('    Z50IspStats isp_stats;', """    Z50IspStats isp_stats;
    Z50Lens lens;
    QEMUTimer *lens_timer;
    bool lens_enabled, lens_high;
    unsigned lens_edges;"""),
        ('    if (s->spi3_fifo) {', r"""    s->lens_enabled = g_strcmp0(getenv("Z50_VIRTUAL_LENS"), "1") == 0 &&
        g_strcmp0(getenv("Z50_EXMCU_TEST_DEVICE"), "1") == 0 &&
        g_strcmp0(getenv("Z50_EXMCU_NO_LENS"), "1") != 0;
    if (s->lens_enabled) {
        s->spi3_idle = false;
        s->spi3_fifo = true;
        s->lens_high = false; /* idle low, high only while shifting */
        s->lens_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_lens_phase, s);
        s->lens.ftz = g_strcmp0(getenv("Z50_LENS_PROFILE"), "ftz") == 0;
        fprintf(stderr, "Z50_VIRTUAL_LENS spi=3 gpio=96 irq=74 profile=%s hypothesis=1\n",
                s->lens.ftz ? "ftz_18_35" : "50mm_f2.8");
    } else if (s->spi3_fifo) {"""),
        ('        if (off == 0x7004) { s->setup_regs[i] &= ~*value; }', r"""        /* C2.60 1008e4d0 configures resource 6d then asserts it at
         * 101af16c. A powered idle lens signals readiness on EXTINT9. */
        if (s->lens_enabled && off == 0x221c && (*value & 1) &&
            !(s->setup_regs[i] & 1) && (s->setup_regs[0x231c / 4] & 1) &&
            !s->lens.waiting && !s->lens.length && !s->lens.offset) {
            s->lens_high = true;
            s->lens.waiting = true;
            timer_mod(s->lens_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
            fprintf(stderr, "Z50_LENS_WAKE request=6d edge=96 hypothesis=1\n");
        }
        if (off == 0x7004) { s->setup_regs[i] &= ~*value; }"""),
        ('static void z50_exmcu_irq(Z50LabState *s)\n{', r"""static void z50_exmcu_irq(Z50LabState *s)
{
    if (s->lens_enabled) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 74 - 32),
                     (s->exmcu_gpio_pending & ~s->exmcu_gpio_mask & 0x200) != 0);
    }"""),
        ('            *value = (*value & ~0x8000ULL) | (s->exmcu_tx_ack', r"""            if (s->lens_enabled) {
                *value = (*value & ~1ULL) | s->lens_high;
            }
            *value = (*value & ~0x8000ULL) | (s->exmcu_tx_ack"""),
        ('static void z50_panel_complete(void *opaque)', r"""/* C2.60 1008e258 selects resource 5d (port 6 bit 0), EXTINT9.
 * 101af224 sets edge mode and polarity, 101af35a handles pending + W1C. */
static void z50_lens_phase(void *opaque)
{
    Z50LabState *s = opaque;
    s->lens.waiting = false;
    if (!s->lens_high) { return; }
    s->lens_high = false;
    if (s->exmcu_gpio_mode & ~s->exmcu_gpio_polarity & 0x200) {
        s->exmcu_gpio_pending |= 0x200;
        z50_exmcu_irq(s);
    }
    if (++s->lens_edges <= 32) {
        fprintf(stderr, "Z50_LENS_EDGE n=%u mask=%x mode=%x pol=%x pending=%x\n",
                s->lens_edges, s->exmcu_gpio_mask, s->exmcu_gpio_mode,
                s->exmcu_gpio_polarity, s->exmcu_gpio_pending);
    }
}

static uint16_t z50_lens_word(Z50LabState *s, uint16_t word)
{
    Z50Lens *l = &s->lens;
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    uint16_t rx;
    s->lens_high = true;
    Z50LensEvent ev = z50_lens_shift(l, word, now, &rx);
    if (ev == Z50_LENS_MORE) { return rx; }
    if (ev == Z50_LENS_PACKET && l->header[3] == 0x16) {
        if (l->streaming) {
            timer_mod(s->serial_sink[2].timer, now + 1000000);
        } else {
            timer_del(s->serial_sink[2].timer);
        }
    }
    if (ev == Z50_LENS_HEADER || ev == Z50_LENS_PACKET || ev == Z50_LENS_REQUEST) {
        timer_mod(s->lens_timer, now + 1000000);
    }
    fprintf(stderr, "Z50_LENS_%s seq=%u mode=%02x cmd=%02x:%02x len=%u packets=%u "
            "event=%d in=%02x%02x%02x%02x out=%02x%02x%02x%02x\n",
            ev == Z50_LENS_HEADER ? "HEADER" : ev == Z50_LENS_PACKET ? "PACKET" :
            ev == Z50_LENS_REQUEST ? "REQUEST" : "REJECT",
            l->header[1], l->header[2], l->header[3], l->header[4],
            2 + 2 * (l->header[5] | (l->header[6] << 8)), l->packets, ev,
            l->in[0], l->in[1], l->in[2], l->in[3],
            l->out[0], l->out[1], l->out[2], l->out[3]);
    return rx;
}

#include "nikon-z50-lens-dma.h"

static void z50_panel_complete(void *opaque)"""),
        ('    if (!p->active) { return; }\n    if (p->count) {', """    if (!p->active) { return; }
    if (p->channel == 2 && p->owner->lens_enabled) {
        z50_lens_history(p->owner);
        return;
    }
    if (p->channel == 3 && p->owner->lens_enabled && !p->count &&
        (p->owner->serial_config[3][3] & 0x400)) {
        z50_lens_dma(p->owner);
        return;
    }
    if (p->count) {"""),
        ('            p->active = *value & 1;\n', r"""            p->active = *value & 1;
            if (ch == 3 && s->lens_enabled && p->active && !(s->serial_config[3][3] & 0x400) &&
                !s->lens.waiting && s->lens.length && !s->lens.offset) {
                /* C2.60 retries abandoned two-phase commands with a new PIO header. */
                fprintf(stderr, "Z50_LENS_RESTART seq=%u cmd=%02x\n", s->lens.header[1], s->lens.header[3]);
                s->lens.length = s->lens.reply_length = 0;
            }
            if (ch == 3 && s->lens_enabled && p->active && (s->serial_config[3][3] & 0x400)) {
                timer_mod(p->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000);
            }
"""),
        ('        s->peripheral_dma_regs[bank][ch][i] = *value;\n', """        s->peripheral_dma_regs[bank][ch][i] = *value;
        if (s->lens_enabled && !bank && ch <= 3 && i == 1) {
            z50_lens_dma_irq(s, ch);
        }
"""),
        ('        if (p->channel == 8) {\n            p->rx_fifo[index] = z50_v9_sensor_shift',
         """        if (p->channel == 3 && p->owner->lens_enabled) {
            p->rx_fifo[index] = z50_lens_word(p->owner, p->fifo[i]);
        }
        if (p->channel == 8) {
            p->rx_fifo[index] = z50_v9_sensor_shift"""),
    )
    for old, new in edits:
        if text.count(old) != 1:
            raise ValueError(f'S176 lens anchor: {old}')
        text = text.replace(old, new)
    return text


def z50_s179_mvd(text):
    """Opt-in C2.60 MVD command sequencer, independent of the old boundary test."""
    edits = (
        ('    bool mvd_complete_test;', '''    bool mvd_complete_test, mvd_model;
    uint32_t mvd_pending;'''),
        ('    s->mvd_status |= 1;', r'''    if (s->mvd_model) {
        uint32_t bits = s->mvd_pending;
        s->mvd_pending = 0;
        if (!bits) { return; }
        s->mvd_status |= bits;
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 116 - 32), 1);
        if (++s->mvd_completions <= 16 || !(s->mvd_completions % 60)) {
            fprintf(stderr, "Z50_MVD_STAGE seq=%u bits=%x status=%x irq=116 vectors=0 hypothesis=1\n",
                    s->mvd_completions, bits, s->mvd_status);
        }
        return;
    }
    s->mvd_status |= 1;'''),
        ('        s->mvd_complete_test = g_strcmp0', '''        s->mvd_model = g_strcmp0(getenv("Z50_MVD_MODEL"), "1") == 0;
        s->mvd_complete_test = !s->mvd_model && g_strcmp0'''),
        ('    /* Original 1010861a..10108854:', r'''    if (s->iip_fe_sync && size == 4 && addr == 0x20100044) {
        if (write) { s->iip_frame_count = *value; } else { *value = s->iip_frame_count; }
        return true;
    }
    if (s->iip_lv_clock && size == 4 && !(addr & 3) &&
        addr >= 0x20102000 && addr < 0x20102694) {
        unsigned off = addr - 0x20102000;
        uint32_t *reg = NULL;
        if (off < 0x200 && (off & 255) < 0xa8) {
            reg = &s->image_command_config[off >> 8][(off & 255) / 4];
        } else if (off >= 0x200 && off < 0x400) {
            reg = &s->image_command_lists[(off - 0x200) >> 8][(off & 255) / 4];
            if (write && s->iip_video) {
                z50_iip_video_submit(s, (off - 0x200) >> 6, (off & 63) >> 2, *value);
            }
            if (write && s->iip_fresh_rows) {
                unsigned row = (off - 0x200) >> 6;
                uint16_t slot = 1u << ((off & 63) >> 2);
                s->iip_dirty[0][row] |= slot;
                s->iip_dirty[1][row] |= slot;
            }
        } else if (off >= 0x600) {
            reg = &s->image_sequence_config[(off - 0x600) / 4];
        }
        if (reg) {
            if (write) { *reg = *value; } else { *value = *reg; }
            if ((off < 0x200 || off >= 0x600) && s->iip_log < 128) {
                fprintf(stderr, "Z50_IIP_MMIO %c %08x value=%08x n=%u\n",
                        write ? 'W' : 'R', (unsigned)addr, (unsigned)*value, ++s->iip_log);
            }
            return true;
        }
    }
    /* Original 1010861a..10108854:'''),
        ('    /* Original 1010861a..10108854:', r'''    /* C2.60: 10113898 acknowledges +2c, 101138fc registers IRQ116.
     * 10113bd4 submits input, 10113bf0 starts processing. Timing and
     * status masks follow abaeyens/qemu-expeed 663416a expeed6_mvd.c
     * (Arne Baeyens, GPL-2.0-or-later). No motion vector calculation. */
    if (s->mvd_model && size == 4 && !(addr & 3) &&
        addr >= 0x20201000 && addr <= 0x202011a0) {
        unsigned off = addr - 0x20201000;
        uint32_t *reg = &s->image_worker_config[off / 4];
        if (off == 0x2c) {
            if (write) {
                s->mvd_status &= ~(uint32_t)*value;
                qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 116 - 32), s->mvd_status != 0);
            } else {
                *value = s->mvd_status;
            }
        } else if (!write) {
            *value = *reg;
        } else {
            *reg = (uint32_t)*value;
            if (!off && (*value & 1)) {
                timer_del(s->mvd_timer);
                s->mvd_pending = s->mvd_status = 0;
                memset(s->image_worker_config, 0, sizeof(s->image_worker_config));
                qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 116 - 32), 0);
            } else if ((off == 4 || off == 0x14) && (*value & 1)) {
                s->mvd_pending |= off == 4 ? 4 : 0x13b;
                if (!timer_pending(s->mvd_timer)) {
                    timer_mod(s->mvd_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
                }
            }
        }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* Original 1010861a..10108854:'''),
    )
    for old, new in edits:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def z50_s174_devices(text):
    """Opt-in SDES mode transition semantics, USB device reset and fault tracing."""
    edits = (
        ('    bool sdes_armed; /* S112:', """    bool sdes_transitions, usb_idle, spi3_idle, spi3_fifo, trace_faults;
    unsigned trace_fault_count;
    Z50UsbIdle usb;
    bool isp_stats_replay;
    Z50IspStats isp_stats;
    bool sdes_armed; /* S112:"""),
        ('    z50_vpause_init();\n', r"""    z50_vpause_init();
    s->sdes_transitions = g_strcmp0(getenv("Z50_SDES_TRANSITIONS"), "1") == 0;
    s->trace_faults = g_strcmp0(getenv("Z50_TRACE_UNMODELED"), "1") == 0;
    s->isp_stats_replay = g_strcmp0(getenv("Z50_ISP_STATS_MODEL"), "1") == 0;
    if (s->isp_stats_replay) {
        fprintf(stderr, "Z50_ISP_STATS_MODEL replay=stdW1 measured_this_frame=0 hypothesis=1\n");
    }
    s->spi3_idle = g_strcmp0(getenv("Z50_SPI3_IDLE_MODEL"), "1") == 0;
    s->spi3_fifo = g_strcmp0(getenv("Z50_SPI3_FIFO_MODEL"), "1") == 0;
    if (s->spi3_fifo) {
        s->spi3_idle = false;
        fprintf(stderr, "Z50_SPI3_FIFO_MODEL disconnected_miso=high device_reply=0 hypothesis=1\n");
    }
    if (s->spi3_idle) {
        fprintf(stderr, "Z50_SPI3_IDLE_MODEL rx_empty=1 transfer=0 hypothesis=1\n");
    }
    s->usb_idle = g_strcmp0(getenv("Z50_USB_IDLE_MODEL"), "1") == 0;
    if (s->usb_idle) {
        fprintf(stderr, "Z50_USB_IDLE_MODEL cable=0 transfer=0 hypothesis=1\n");
    }
"""),
        ('static bool z50_panel_access(Z50LabState *s, hwaddr addr, unsigned size,',
         r"""/* Stock C2.60: 100697ca clears pending causes, 1006925c checks RX
 * before draining. Empty RX and idle TX match the shared serial FIFO reset
 * state. No transfer, data-register read or interrupt is synthesized. */
static bool z50_spi3_idle(unsigned off, bool write, uint64_t *value)
{
    if (off == 0x28 && write && !(*value & ~0x1ffULL)) { return true; }
    if (off == 0x14 && !write) { *value = 0x20 | 4; return true; }
    return false;
}

static bool z50_panel_access(Z50LabState *s, hwaddr addr, unsigned size,"""),
        ('    if ((ch > 1 && ch != 6 && ch != 8 && ch != 9) || !s->serial_initialized[ch]) { return false; }',
         r"""    if (ch == 3 && s->spi3_idle && s->serial_initialized[ch] &&
        z50_spi3_idle(off, write, value)) {
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    if ((ch > 1 && ch != 6 && ch != 8 && ch != 9 && !(ch == 3 && s->spi3_fifo) && !(ch == 2 && s->lens_enabled)) ||
        !s->serial_initialized[ch]) { return false; }"""),
        ('            if (ch > 1 && ch != 6 && ch != 8 && ch != 9) { continue; }',
         '            if (ch > 1 && ch != 6 && ch != 8 && ch != 9 && !(ch == 3 && s->spi3_fifo) && !(ch == 2 && s->lens_enabled)) { continue; }'),
        ('    if (!s->faulted) {\n', r"""    if (s->trace_faults && s->trace_fault_count < 2048) {
        fprintf(stderr, "Z50_TRACE_UNMODELED %c %08x size=%u value=%08x pc=%08x seq=%u\n",
                write ? 'W' : 'R', (unsigned)addr, size, (unsigned)value,
                ARM_CPU(current_cpu)->env.regs[15], ++s->trace_fault_count);
    }
    if (!s->faulted) {
"""),
        ('    if (z50_exmcu_access(s, addr, size, false, &fill_value))',
         r"""    if (s->isp_stats_replay && addr >= 0x20068000 && addr < 0x2006c000) {
        s->isp_stats.pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
        s->isp_stats.filter_mode = s->capture_filter2_config[0xb0 / 4];
        if (z50_isp_stats_access(&s->isp_stats, addr, size, false, &fill_value)) {
            z50_mmio_trace(addr, size, false, fill_value);
            return fill_value;
        }
    }
"""
         '    if (s->usb_idle && z50_usb_idle_access(&s->usb, addr, size, false, &fill_value)) { return fill_value; }\n'
         '    if (z50_exmcu_access(s, addr, size, false, &fill_value))'),
        ('    if (z50_exmcu_access(s, addr, size, true, &value))',
         r"""    if (s->isp_stats_replay && addr >= 0x20068000 && addr < 0x2006c000) {
        s->isp_stats.pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
        s->isp_stats.filter_mode = s->capture_filter2_config[0xb0 / 4];
        if (z50_isp_stats_access(&s->isp_stats, addr, size, true, &value)) {
            z50_mmio_trace(addr, size, true, value);
            return;
        }
    }
"""
         '    if (s->usb_idle && z50_usb_idle_access(&s->usb, addr, size, true, &value)) { return; }\n'
         '    if (z50_exmcu_access(s, addr, size, true, &value))'),
        ('    if (!s->sdes_armed) {\n', r'''    if (!s->sdes_armed) {
        /* S175: 10109cac sets 0x2006550c before the first 65504 write.
         * Mirror the enable mask only. Preserve passive boot reads, normal
         * register dispatch and the IRQ registration gate until armed. */
        if (s->sdes_transitions && write && addr == 0x2006550c) {
            s->sdes_sequence_enable = (uint32_t)*value;
            fprintf(stderr, "Z50_SDES_PREARM enable=%x irq=0 hypothesis=1\n",
                    s->sdes_sequence_enable);
        }
'''),
        ('    s->sdes_mode_regs[1] = 0;   /* accepted: no pending request bits remain */',
         '    s->sdes_mode_regs[1] &= s->sdes_transitions ? ~0xc000u : 0;'),
        ('        s->sdes_mode_regs[bank] = *value;\n', r"""        /* On C2.60 100d9bd6 updates bit 0 by RMW, including after a
         * command has self-cleared. 100d99e2 explicitly submits mode bits,
         * even for a second stop/start of the same mode. For unknown callers
         * retain S174 transition detection. PC-specific decoding is opt-in. */
        uint32_t pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
        /* TCG may report the translation block start instead of the store. */
        bool mode_write = pc >= 0x100d99d6 && pc <= 0x100d99e2;
        bool config_write = pc >= 0x100d9bce && pc <= 0x100d9bd6;
        if (bank && s->sdes_transitions && !mode_write &&
            (config_write || !((s->sdes_mode_written ^ *value) & 0xc000))) {
            s->sdes_mode_regs[bank] = (s->sdes_mode_regs[bank] & 0xc000) | (*value & ~0xc000u);
            fprintf(stderr, "Z50_SDES_CONFIG value=%x pc=%08x mode_unchanged=1 hypothesis=1\n",
                    (unsigned)*value, pc);
            return true;
        }
        s->sdes_mode_regs[bank] = *value;
"""),
    )
    for old, new in edits:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text.replace('#include "nikon-z50-v6-models.h"',
                        '#include "nikon-z50-v6-models.h"\n#include "nikon-z50-usb-idle.h"\n#include "nikon-z50-isp-stats.h"')


def main():
    overlay=ROOT/'qemu';overlay.mkdir(exist_ok=True)
    # Canonical device model lives outside generated output. Rebuilding an empty
    # overlay must reproduce the header and record its identity in the manifest.
    shutil.copyfile(ROOT/'models/nikon-z50-v6-models.h', overlay/'nikon-z50-v6-models.h')
    shutil.copyfile(ROOT/'models/nikon-z50-frame-device.h', overlay/'nikon-z50-frame-device.h')
    shutil.copyfile(ROOT/'models/nikon-z50-h264.h', overlay/'nikon-z50-h264.h')
    shutil.copyfile(ROOT/'models/nikon-z50-mipu-lut.h', overlay/'nikon-z50-mipu-lut.h')
    shutil.copyfile(ROOT/'models/nikon-z50-orientation.h', overlay/'nikon-z50-orientation.h')
    shutil.copyfile(ROOT/'models/nikon-z50-bus-wait.h', overlay/'nikon-z50-bus-wait.h')
    shutil.copyfile(ROOT/'models/nikon-z50-jdsdisp.h', overlay/'nikon-z50-jdsdisp.h')
    files=['nikon-z30-display.c','nikon-z30-gpu.h','nikon-z30-isp.h',
           'nikon-z30-isp-pixels.h','z30-display-map.h']
    manifest={'port_status':'experimental shared-device hypothesis; not a validated Z50 camera',
              'upstream':'WonderLantern/z30-qemu','sources':{}}
    for name in files:
        raw=(UPSTREAM/'qemu'/name).read_bytes()
        manifest['sources'][name]=hashlib.sha256(raw).hexdigest()
        text=raw.decode().replace('z30','z50').replace('Z30','Z50')
        text='/* Z50 port: device behavior and address comments inherited from Z30;\n * validate each against Z50 traces before treating it as Z50 evidence. */\n'+text
        if name.endswith('display.c'):
            # S132 USB evidence: S131 LCD uses NV12 720x480, stride768,
            # independently confirmed by native10266c76 (s132_display_probe.py).
            # This admits the captured layout only; it does not invent scaling.
            # S162: newer z30-qemu already admits 720x480 with any even stride
            # >= width (lcd720) and format 0x300104; keep S132 only for the old copy.
            old = '!((w == 1024 && h == 682) || z50_preview) || ys != w || us != w ||'
            if text.count(old) == 1:
                o2 = '    unsigned uvh = nv12 ? h/2 : h;'
                assert text.count(o2) == 1
                text = text.replace(o2, '''    bool z50_camera_nv12 = nv12 && w == 720 && h == 480 && ys == 768 && us == 768;
    unsigned uvh = nv12 ? h/2 : h;''')
                text = text.replace(old, '''(!z50_camera_nv12 &&
         (!((w == 1024 && h == 682) || z50_preview) || ys != w || us != w)) ||''')
            else:
                assert text.count('bool lcd720 = w == 720 && h == 480;') == 1
            # S154 camera LCD layout (USB reads of the controller on a camera,
            # mv10/docs/04-USB-RU.md 8.8-8.9 [K]): the GUI overlay 720x480,
            # format 0x30006 ([Y0,Y1,U,V] per pixel pair + alpha plane) is the
            # whole screen; the live layer is 720x404 NV12 (format 0x300004,
            # stride 768) placed at LCD +0x0600 = y<<16|x (0x00260000, 38 rows
            # down). The overlay is shown even with the live layer off (menus).
            # Older layouts (live as large as the overlay) keep their path.
            marker = '/* Read only the native LCD source/overlay descriptors.'
            assert text.count(marker) == 1
            text = text.replace(marker, '''/* Apply 32-entry 12-bit JDSDISP3A LCH gamma table (LTBLASET 0x201444C0) from
 * real EXPEED 6 display LUT SRAM (0x24052000 GTBLA / 0x24052100 GTBLB, Inst 1)
 * to one 8-bit RGB channel BEFORE OSD compositing. */
static inline uint8_t z50_apply_lch_gamma(const uint32_t *lut_words, unsigned bank_off,
                                          unsigned chan, uint8_t val)
{
    unsigned base_hw = (bank_off + chan * 64u) / 2u; /* halfword index */
    unsigned idx = val >> 3;          /* 0..31 */
    unsigned frac = val & 7u;         /* 0..7 */
    unsigned h0 = base_hw + idx;
    unsigned h1 = base_hw + (idx < 31u ? idx + 1u : 31u);
    uint16_t v0 = (uint16_t)((lut_words[h0 >> 1] >> ((h0 & 1u) * 16u)) & 0x0fffu);
    uint16_t v1 = (idx < 31u)
        ? (uint16_t)((lut_words[h1 >> 1] >> ((h1 & 1u) * 16u)) & 0x0fffu)
        : 0x0fffu;
    unsigned interp = ((v0 * (8u - frac) + v1 * frac + 4u) >> 3);
    return (uint8_t)MIN(255u, interp >> 4);
}

#include "nikon-z50-jdsdisp.h"

static void z50_lcd_publish(Z50LabState *s, DisplaySurface *surface, unsigned w, unsigned h)
{
    uint8_t *out = surface_data(surface);
    dpy_gfx_update(s->gpu->console, 0, 0, w, h);
    const char *frame_dir = getenv("Z50_FRAME_DIR");
    if (frame_dir) {
        g_autofree char *path = g_strdup_printf("%s/gui-latest.ppm", frame_dir);
        GString *ppm = g_string_new(NULL);
        g_string_append_printf(ppm, "P6\\n%u %u\\n255\\n", w, h);
        for (unsigned y = 0; y < h; y++) {
            for (unsigned x = 0; x < w; x++) {
                uint32_t pixel = ldl_p(out + y*surface_stride(surface) + x*4);
                char rgb[3] = {(pixel>>16)&255, (pixel>>8)&255, pixel&255};
                g_string_append_len(ppm, rgb, 3);
            }
        }
        g_file_set_contents(path, ppm->str, ppm->len, NULL); g_string_free(ppm, true);
    }
}

/* S174: firmware-owned buffers only. GR0/GR1 priority follows BLDCTL
 * (0x2310 on Z50). The legacy test bridge never feeds this path. */
static void z50_jds_present(Z50LabState *s, uint32_t *r)
{
    const unsigned w = 720, h = 480;
    Z50JdsLive v = {0};
    bool live = z50_jds_live(&v, r) &&
        z50_gpu_range(v.luma, (size_t)v.pitch*v.height, false) &&
        z50_gpu_range(v.chroma, (size_t)v.cpitch*v.rows, false);
    g_autofree uint8_t *yp = NULL, *up = NULL;
    if (live) {
        yp = g_malloc((size_t)v.pitch*v.height);
        up = g_malloc((size_t)v.cpitch*v.rows);
        cpu_physical_memory_read(v.luma, yp, (size_t)v.pitch*v.height);
        cpu_physical_memory_read(v.chroma, up, (size_t)v.cpitch*v.rows);
    }
    g_autofree uint8_t *c0 = NULL, *c1 = NULL, *a0 = NULL, *a1 = NULL;
    uint8_t **colors[2] = { &c0, &c1 }, **alphas[2] = { &a0, &a1 };
    unsigned global[2] = {0};
    for (unsigned k = 0; k < 2; ++k) {
        const uint32_t *g = r + (0x2000+k*0x1000)/4;
        uint32_t ca = g[0x440/4], aa = g[0x4c0/4];
        if (!z50_jds_overlay(g) || !z50_gpu_range(ca, w*h*2, false) ||
            !z50_gpu_range(aa, w*h, false)) {
            continue;
        }
        global[k] = g[0x880/4] & 255;
        *colors[k] = g_malloc(w*h*2);
        *alphas[k] = g_malloc(w*h);
        cpu_physical_memory_read(ca, *colors[k], w*h*2);
        cpu_physical_memory_read(aa, *alphas[k], w*h);
    }
    if (!live && !c0 && !c1) {
        if (((r[0x110/4] | r[0x2110/4] | r[0x3110/4]) & 1) && !(s->jds_ticks % 60)) {
            fprintf(stderr, "Z50_JDSDISP_UNSUPPORTED fmt=%08x size=%08x gr0=%08x gr1=%08x hypothesis=1\\n",
                    r[0x200/4], r[0x204/4], r[0x2200/4], r[0x3200/4]);
        }
        return;
    }
    const uint32_t *matrix = r + 0x14f0/4;
    bool csc = (matrix[0] | matrix[1] | matrix[2] | matrix[3] | matrix[4] | matrix[5]) != 0;
    unsigned order = r[0x1480/4];
    bool gr1_top = false;
    for (unsigned n = 0; n < 4; ++n) {
        unsigned layer = (order >> (n*4)) & 3;
        if (layer >= 2) {
            gr1_top = layer == 3;
        }
    }
    bool lut = s->disp_lut_model && (r[0x4c0/4] & 0x200);
    unsigned offset = r[0x4c0/4] & 0x400 ? 0x2100 : 0x2000;
    DisplaySurface *surface = qemu_console_surface(s->gpu->console);
    if (!s->gpu->lcd_scanout || surface_width(surface) != w || surface_height(surface) != h) {
        s->gpu->lcd_scanout = true;
        qemu_console_resize(s->gpu->console, w, h);
        surface = qemu_console_surface(s->gpu->console);
    }
    uint8_t *out = surface_data(surface);
    for (unsigned y = 0; y < h; ++y) {
        for (unsigned x = 0; x < w; ++x) {
            uint8_t p[3] = {csc ? 0 : 16, 128, 128};
            if (live && x >= v.left && x < v.left+v.x.span &&
                y >= v.top && y < v.top+v.y.span) {
                z50_jds_fetch(&v, yp, up, x, y, p);
                if (lut) {
                    uint8_t rgb[3];
                    z50_yuv_rgb(p[0], p[1], p[2], rgb);
                    for (unsigned c = 0; c < 3; ++c) {
                        rgb[c] = z50_apply_lch_gamma(s->display_lut[1], offset, c, rgb[c]);
                    }
                    z50_rgb_yuv(rgb, p);
                }
            }
            unsigned i = y*w+x;
            for (unsigned j = 0; j < 2; ++j) {
                unsigned k = gr1_top ? j : 1-j;
                if (*colors[k]) {
                    z50_jds_blend(p, *colors[k], i, (*alphas[k])[i], global[k]);
                }
            }
            if (csc) {
                z50_jds_csc(matrix, p);
            } else {
                z50_yuv_rgb(p[0], p[1], p[2], p);
            }
            stl_p(out + y*surface_stride(surface) + x*4, (p[0]<<16) | (p[1]<<8) | p[2]);
        }
    }
    z50_lcd_publish(s, surface, w, h);
    if (!(s->lcd_frames++ % 30)) {
        fprintf(stderr, "Z50_LCD_SCANOUT frame=%u layout=jdsdisp live=%u live_y=%08x live_uv=%08x "
                "source=%ux%u dest=%ux%u gr0=%u gr1=%u csc=%u bridge=0 hypothesis=1\\n",
                s->lcd_frames, live, v.luma, v.chroma, v.width, v.height, v.x.span,
                v.y.span, c0 != NULL, c1 != NULL, csc);
    }
}

/* S154+OpenGate: camera layout (see prepare_z50.py). Supports both 16:9
 * letterbox (lh < h) and 3:2 Open Gate / Photo full-height (lh <= h) NV12/NV16,
 * plus opt-in LCH View-LUT (LTBLASET 0x201444C0) on the video layer only. */
static bool z50_lcd_present_camera(Z50LabState *s, uint32_t *r)
{
    unsigned w = r[0x2204/4] & 0xffff, h = r[0x2204/4] >> 16;
    unsigned lw = r[0x204/4] & 0xffff, lh = r[0x204/4] >> 16;
    /* S162: C1.20 (z30-qemu) also submits ISP channel4 as 0x300104 (NV12).
     * Z50 C2.60 also submits 3:2 720x480 as 0x300000 / 0x300100 (NV16). */
    bool live_on = r[0x110/4] & 1;
    bool nv12 = r[0x200/4] == 0x300004 || r[0x200/4] == 0x300104;
    bool nv16 = r[0x200/4] == 0x300000 || r[0x200/4] == 0x300100;
    if (!(r[0x2110/4] & 1) || r[0x2200/4] != 0x30006 || w != 720 || h != 480 ||
        r[0x2500/4] != w*2 || r[0x2540/4] != w) { return false; }
    if (live_on && !((nv12 || nv16) && lh <= h)) { return false; }
    uint32_t ca = r[0x2440/4], aa = r[0x24c0/4];
    if (!z50_gpu_range(ca, (uint64_t)w*h*2, false) || !z50_gpu_range(aa, (uint64_t)w*h, false)) {
        return false;
    }
    unsigned bank = (r[0x260/4] >> 8) & 3;
    uint32_t ya = r[0x210/4 + bank], ua = r[0x220/4 + bank];
    unsigned ys = r[0x240/4], us = r[0x250/4];
    unsigned x0 = r[0x600/4] & 0xffff, y0 = r[0x600/4] >> 16;
    unsigned uvh = nv12 ? (lh / 2) : lh;
    bool live = live_on && lw && lh && ys >= lw && us >= lw && x0 + lw <= w && y0 + lh <= h &&
        z50_gpu_range(ya, (uint64_t)ys*lh, false) && z50_gpu_range(ua, (uint64_t)us*uvh, false);
    g_autofree uint8_t *cp = g_malloc((size_t)w*h*2), *ap = g_malloc((size_t)w*h);
    g_autofree uint8_t *yp = live ? g_malloc((size_t)ys*lh) : NULL;
    g_autofree uint8_t *up = live ? g_malloc((size_t)us*uvh) : NULL;
    cpu_physical_memory_read(ca, cp, (size_t)w*h*2);
    cpu_physical_memory_read(aa, ap, (size_t)w*h);
    if (live) {
        cpu_physical_memory_read(ya, yp, (size_t)ys*lh);
        cpu_physical_memory_read(ua, up, (size_t)us*uvh);
    }
    /* Optional live preview bridge: if firmware turned LCD live layer on (live=1)
     * with a blank Y plane (ISP/capture DMA not yet active) and a virtual video/RAW
     * scene is attached under Z50_LCD_LIVE_BRIDGE=1, demosaic the active sensor crop
     * (3:2 full-height for 720x480 Open Gate vs 16:9 center-crop for 720x404) so the
     * user sees moving video + real EXPEED 6 View-LUT behind the real Nikon Z50 OSD. */
    bool bridge_direct = false;
    const uint8_t *vframe = NULL;
    uint32_t vw = 0, vh = 0, vstride = 0;
    if (live && s->lcd_live_bridge && (s->frame_video || s->frame_scene)) {
        uint8_t first_y = yp[0];
        bool blank = (first_y <= 0x12u);
        if (blank) {
            for (size_t i = 64; i < (size_t)ys * lh; i += 64) {
                if (yp[i] != first_y) { blank = false; break; }
            }
        }
        if (blank) {
            /* Do not substitute live video behind opaque full-screen UI (e.g. MENU/Setup) */
            size_t opaque = 0, samples = 0;
            for (size_t i = 0; i < (size_t)w * h; i += 16) {
                samples++;
                if (ap[i] >= 0xe0u) { opaque++; }
            }
            if (samples && opaque * 10 > samples * 6) { blank = false; }
        }
        if (blank) {
            if (s->frame_video && s->frame_video_frames) {
                uint32_t fidx = s->lcd_frames % s->frame_video_frames;
                vw = s->frame_video_w;
                vh = s->frame_video_h;
                vstride = s->frame_video_stride;
                vframe = (const uint8_t *)s->frame_video + 32u + (size_t)fidx * vstride * vh;
                bridge_direct = true;
            } else if (s->frame_scene) {
                vw = 5600u; vh = 3728u; vstride = 5600u * 2u;
                vframe = (const uint8_t *)s->frame_scene;
                bridge_direct = true;
            }
        }
    }
    /* Compute vertical crop window matching firmware's active LCD live aspect (3:2 vs 16:9) */
    uint32_t src_y0 = 0, src_h = vh;
    if (bridge_direct && lw && lh) {
        /* Full sensor is ~3:2 (vw/vh ~= 1.5). If firmware sets 16:9 (lh < 460), crop vertically! */
        uint32_t target_h = (uint32_t)(((uint64_t)vw * lh) / lw) & ~1u;
        if (target_h >= 2u && target_h < vh) {
            src_h = target_h;
            src_y0 = ((vh - src_h) / 2u) & ~1u;
        }
    }
    /* Check JDSDISP3A LCH LTBLASET (0x201444C0): bit 9 GMEN, bit 10 GMTSL */
    uint32_t ltblaset = r[0x4c0/4];
    bool use_lch_lut = s->disp_lut_model && ((ltblaset >> 9) & 1u);
    unsigned lut_bank_off = ((ltblaset >> 10) & 1u) ? 0x2100u : 0x2000u;
    /* S162 (from z30-qemu): resize whenever the raster changes, not only once. */
    DisplaySurface *surface = qemu_console_surface(s->gpu->console);
    if (!s->gpu->lcd_scanout || surface_width(surface) != w || surface_height(surface) != h) {
        s->gpu->lcd_scanout = true;
        qemu_console_resize(s->gpu->console, w, h);
        surface = qemu_console_surface(s->gpu->console);
    }
    uint8_t *out = surface_data(surface);
    for (unsigned y = 0; y < h; y++) {
        for (unsigned x = 0; x < w; x++) {
            uint8_t pixel[4] = {0, 0, 0, 255}, top[4];
            if (live && x >= x0 && x < x0 + lw && y >= y0 && y < y0 + lh) {
                unsigned lx = x - x0, ly = y - y0;
                if (bridge_direct) {
                    uint32_t sx = (uint32_t)(((uint64_t)lx * vw) / lw) & ~1u;
                    uint32_t sy = (src_y0 + (uint32_t)(((uint64_t)ly * src_h) / lh)) & ~1u;
                    if (sx + 1u >= vw) { sx = vw - 2u; }
                    if (sy + 1u >= vh) { sy = vh - 2u; }
                    const uint8_t *row0 = vframe + (size_t)sy * vstride;
                    const uint8_t *row1 = vframe + (size_t)(sy + 1u) * vstride;
                    uint32_t r12  = lduw_le_p(row0 + sx * 2u) & 0xfffu;
                    uint32_t g112 = lduw_le_p(row0 + (sx + 1u) * 2u) & 0xfffu;
                    uint32_t g212 = lduw_le_p(row1 + sx * 2u) & 0xfffu;
                    uint32_t b12  = lduw_le_p(row1 + (sx + 1u) * 2u) & 0xfffu;
                    if (s->mipu_lut.enabled && s->mipu_lut.active) {
                        z50_mipu_apply_linear_rgb(&s->mipu_lut,
                                                  (float)r12 / 4095.0f,
                                                  (float)((g112 + g212) >> 1) / 4095.0f,
                                                  (float)b12 / 4095.0f,
                                                  &pixel[0], &pixel[1], &pixel[2]);
                    } else {
                        pixel[0] = (uint8_t)(r12 >> 4);
                        pixel[1] = (uint8_t)(((g112 + g212) >> 1) >> 4);
                        pixel[2] = (uint8_t)(b12 >> 4);
                    }
                } else {
                    size_t uv = (size_t)(nv12 ? (ly/2) : ly)*us + (lx & ~1U);
                    z50_yuv_rgb(yp[(size_t)ly*ys+lx], up[uv], up[uv+1], pixel);
                }
                if (use_lch_lut) {
                    pixel[0] = z50_apply_lch_gamma(s->display_lut[1], lut_bank_off, 0, pixel[0]);
                    pixel[1] = z50_apply_lch_gamma(s->display_lut[1], lut_bank_off, 1, pixel[1]);
                    pixel[2] = z50_apply_lch_gamma(s->display_lut[1], lut_bank_off, 2, pixel[2]);
                }
            }
            z50_gpu_pixel_read(cp, ap, 0x107, false, (size_t)y*w+x, top);
            for (unsigned c = 0; c < 3; c++) {
                pixel[c] = (top[c]*top[3] + pixel[c]*(255-top[3]) + 127)/255;
            }
            stl_p(out + y*surface_stride(surface) + x*4, (pixel[0]<<16) | (pixel[1]<<8) | pixel[2]);
        }
    }
    z50_lcd_publish(s, surface, w, h);
    r[0x1214/4] |= 1U << 16;
    z50_display_irq_update(s);
    if (!(s->lcd_frames++ % 30)) {
        fprintf(stderr, "Z50_LCD_SCANOUT frame=%u layout=camera overlay=0x%08x alpha=0x%08x size=%ux%u "
                "live=%u live_y=0x%08x live_uv=0x%08x live_size=%ux%u position=%u,%u bit_accurate=0\\n",
                s->lcd_frames, ca, aa, w, h, live, ya, ua, lw, lh, x0, y0);
    }
    return true;
}

''' + marker)
            old = '''    if (!s->lcd_scanout_test) { return; }
    timer_mod(s->lcd_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000000);
'''
            assert text.count(old) == 1
            text = text.replace(old, r'''    z50_exmcu_key_tick(s);
    if (s->jdsdisp_model) {
        timer_mod(s->lcd_timer, z50_jds_next_tick(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)));
        if (z50_jds_vsync(r)) {
            z50_display_irq_update(s);
            if (!(s->jds_vsyncs++ % 60)) {
                fprintf(stderr, "Z50_JDSDISP_VSYNC count=%u mode=%u hypothesis=1\n",
                        s->jds_vsyncs, r[0x1100/4] & 3);
            }
        }
        /* Decimate only host rendering, never the firmware's VF clock. */
        if (!(++s->jds_ticks % 6)) {
            z50_jds_present(s, r);
        }
        return;
    }
''' + old + '    if (z50_lcd_present_camera(s, r)) { return; }\n')
            init = '        s->lcd_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_lcd_present, s);\n        if (s->lcd_scanout_test) {'
            assert text.count(init) == 1
            text = text.replace(init, r'''        s->lcd_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_lcd_present, s);
        s->jdsdisp_model = g_strcmp0(getenv("Z50_JDSDISP_MODEL"), "1") == 0;
        if (s->jdsdisp_model) {
            fprintf(stderr, "Z50_JDSDISP_MODEL instance=1 vf_hz=60 host_hz=10 bridge=0 hypothesis=1\n");
            timer_mod(s->lcd_timer, z50_jds_next_tick(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)));
        } else if (s->lcd_scanout_test) {''')
            # Z50 10053a3e..10053af8 performs read/modify/write on two pin
            # configuration words absent from the Z30 startup whitelist.
            # Zero reset remains a hypothesis; writes retain their value.
            old='    bool config = off == 0x30 || off == 0x34 || off == 0x38 || off == 0x44 ||'
            assert text.count(old)==1
            text=text.replace(old,'''    bool z50_extra_config = (off == 0x3c || off == 0x40) &&
        !getenv("Z50_NO_EXTRA_SETUP");
    bool config = z50_extra_config || off == 0x30 || off == 0x34 || off == 0x38 || off == 0x44 ||''')
            old='if (!s->setup_written[i] && off != 0x34 && off != 0x38 && off != 0x44 && !runtime_gate &&'
            assert text.count(old)==1
            text=text.replace(old,'if (!s->setup_written[i] && !z50_extra_config && off != 0x34 && off != 0x38 && off != 0x44 && !runtime_gate &&')
            text=text.replace('0x1207e03a','0x11e1343a')
            text=text.replace('"8a99ced2d8220729ba067587b0624bf30c81757abc5d728768134b1c7fd457fa"',
                              '"57e834fac8f921c18c99abe0b1469edbaca71cb1957794bb9f138bd223d30fc1"')
            text=text.replace('gsize expected_length = 33939514;', 'gsize expected_length = 31404090;')
            start=text.index('        if (version) {',text.index('const char *version = g_getenv'))
            end=text.index('        if (length != expected_length',start)
            text=text[:start]+'''        const char *research_hash = g_getenv("Z50_RESEARCH_SHA256");
        const char *research_length = g_getenv("Z50_RESEARCH_LENGTH");
        if (research_hash && research_length) {
            expected_length = g_ascii_strtoull(research_length, NULL, 10);
            if (strlen(research_hash) != 64 ||
                strspn(research_hash, "0123456789abcdef") != 64 ||
                expected_length < 31404090 || expected_length > 32 * 1024 * 1024) {
                error_report("Invalid Z50 research identity"); exit(1);
            }
            expected = research_hash;
            fprintf(stderr,"Z50_RESEARCH_IMAGE sha256=%s flash_verified=0\\n", expected);
        } else if (version) {
            expected_length=31405114;
            if (!strcmp(version, "video-v3")) {
                expected="73d9175f681bb95a0fe30c8c32989b262dfa9d34a88fc14937635ffb30db155a";
            } else if (!strcmp(version, "video-v4")) {
                expected="491aaf539cfda6eee9f966dc9e127373dd90f35eabcfff92edfa3bb35476c909";
            } else if (!strcmp(version, "video-v5")) {
                expected="76ae9d2d0f3b83cb1e8d0b3677093b59167a9f926019fc057b2caccba8a36880";
                expected_length=31406138;
            } else if (!strcmp(version, "video-v6")) {
                expected="58a4b0da28cd4ee9a7e3952f486df2b915095d3a0e722c5f2bba1b3d179f0609";
                expected_length=31406138;
            } else if (!strcmp(version, "video-v7")) {
                expected="2942a033af40b8667abf67c07e50f53a80a65705b62be4c1447140e6cdf15cb0";
                expected_length=31406138;
            } else {
                error_report("Unknown Z50 experimental image"); exit(1);
            }
            fprintf(stderr,"Z50_RESEARCH_IMAGE %s flash_verified=0\\n", version);
        }
'''+text[end:]
            # Counter channels: Z30 clocks only config byte 0x31 (1 tick/us).
            # Z50 movie start arms channel 10 through 100de7a2 -> 1005b88a with
            # config byte 0 and terminal 0x1974ec (period 1668333 ticks); the
            # encoder (0x10276b32 -> event 0x10) waits for that callback.
            # 1668333 ticks = 1/29.97 s at 50 MHz. Byte 0 is clocked only when
            # Z50_TIMER_CLOCK0_HZ is set; the rate is a logged hypothesis.
            edits={
                '''        *value = 0;
        z50_mmio_trace(addr, size, false, *value);
        return true;
    }
    if (write && addr == 0x28000000''':
                '''        static bool reported;
        const char *input = getenv("Z50_STORAGE_INPUTS");
        *value = input ? g_ascii_strtoull(input, NULL, 0) : 0;
        if (input && !reported) {
            fprintf(stderr, "Z50_STORAGE_INPUT_HYPOTHESIS value=0x%08" PRIx64 " reg=0x2b000010 discovery_only=1\\n", *value);
            reported = true;
        }
        z50_mmio_trace(addr, size, false, *value);
        return true;
    }
    if (write && addr == 0x28000000''',
                'static uint32_t z50_channel_count(Z50LabState *s, unsigned ch, int64_t now)\n':
                '''static uint64_t z50_channel_tick(Z50LabState *s, unsigned ch)
{
    static int64_t clock0_hz = -1;
    if (clock0_hz < 0) {
        const char *hz = getenv("Z50_TIMER_CLOCK0_HZ");
        clock0_hz = hz ? g_ascii_strtoll(hz, NULL, 10) : 0;
        if (clock0_hz < 0 || clock0_hz > 1000000000) { clock0_hz = 0; }
        if (clock0_hz) {
            fprintf(stderr, "Z50_TIMER_HYPOTHESIS config0_hz=%" PRId64 " source=frame_timer_period_1668333\\n", clock0_hz);
        }
    }
    switch (s->channel_config[ch][1][1]) {
    case 0x31: return 1000000;                       /* picoseconds per tick */
    case 0x00: return clock0_hz ? 1000000000000LL / clock0_hz : 0;
    default: return 0;
    }
}

static uint32_t z50_channel_count(Z50LabState *s, unsigned ch, int64_t now)\n''',
                '    return s->channel_counter[ch] + (s->channel_clocked[ch] ?\n            (now - s->channel_epoch[ch]) / 1000 : 0);':
                '    return s->channel_counter[ch] + (s->channel_clocked[ch] ?\n            (uint32_t)(((uint64_t)(now - s->channel_epoch[ch]) * 1000) / z50_channel_tick(s, ch)) : 0);',
                '        s->channel_deadline[ch] += ((uint64_t)s->channel_config[ch][1][2] + 1) * 1000;':
                '        s->channel_deadline[ch] += ((uint64_t)s->channel_config[ch][1][2] + 1) * z50_channel_tick(s, ch) / 1000;',
                '                        s->channel_config[ch][1][1] == 0x31 &&\n                        z50_channel_count(s, ch, now) > s->channel_config[ch][1][2]) {':
                '                        z50_channel_tick(s, ch) &&\n                        z50_channel_count(s, ch, now) > s->channel_config[ch][1][2]) {',
                '                    if ((*value & (1U << ch)) && s->channel_config[ch][1][1] == 0x31) {':
                '                    if ((*value & (1U << ch)) && z50_channel_tick(s, ch)) {',
                '                        s->channel_deadline[ch] = now + ((uint64_t)terminal - s->channel_counter[ch] + 1) * 1000;':
                '                        s->channel_deadline[ch] = now + ((uint64_t)terminal - s->channel_counter[ch] + 1) * z50_channel_tick(s, ch) / 1000;',
                '"Z50_COUNTER_START channel=%u initial=0x%x terminal=0x%x tick_ns=1000 hypothesis=1\\n",\n                                ch, s->channel_counter[ch], terminal);':
                '"Z50_COUNTER_START channel=%u initial=0x%x terminal=0x%x config=0x%x tick_ps=%" PRIu64 " hypothesis=1\\n",\n                                ch, s->channel_counter[ch], terminal, s->channel_config[ch][1][1], z50_channel_tick(s, ch));',
            }
            # H.264 encoder register block 0x24070000 (driver accessors near
            # 0x102bed04/0x102bed0a, string H264EV1 0x102bee20). Opt-in traced
            # register file for protocol discovery ONLY: writes are retained,
            # reads return the last written word (0 if never written), every
            # access is logged as Z50_H264_TRACE. It encodes nothing and must
            # never be reported as a working encoder.
            edits['static void z50_unknown_access(Z50LabState *s, hwaddr addr, unsigned size, bool write,\n']='''static bool z50_h264_trace_access(hwaddr addr, unsigned size, bool write, uint64_t *value)
{
    static int enabled = -1;
    static uint32_t regs[0x10000 / 4];
    if (enabled < 0) {
        enabled = getenv("Z50_H264_TRACE") != NULL;
        if (enabled) {
            fprintf(stderr, "Z50_H264_TRACE_MODEL base=0x24070000 size=0x10000 retains_writes=1 encodes=0 discovery_only=1\\n");
        }
    }
    if (!enabled || addr < 0x24070000 || addr >= 0x24080000 || size != 4 || (addr & 3)) { return false; }
    /* 24074000..24074800 is the modeled platform save window (z50_platform_access). */
    if (addr >= 0x24074000 && addr < 0x24074800) { return false; }
    unsigned index = (addr - 0x24070000) / 4;
    if (write) { regs[index] = *value; } else { *value = regs[index]; }
    uint32_t pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
    fprintf(stderr, "Z50_H264_TRACE %c off=0x%04x value=0x%08" PRIx64 " pc=0x%08x\\n",
            write ? 'W' : 'R', (unsigned)(addr - 0x24070000), *value, pc);
    return true;
}

static void z50_unknown_access(Z50LabState *s, hwaddr addr, unsigned size, bool write,\n'''
            edits['    if (z50_copy_access(s, addr, size, false, &fill_value)) { return fill_value; }\n']='''    if (z50_card_gpio_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_h264_trace_access(addr, size, false, &fill_value)) { return fill_value; }
    if (z50_capture_trace_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_copy_access(s, addr, size, false, &fill_value)) { return fill_value; }\n'''
            # Card detect: GPIO resource 0x5b = 04282014 bit 14 (descriptor
            # 11c29b9c), active low. Same resource/bit as nikon-z62-qemu (Z6 II,
            # EXPEED 6) found for its SD slot. The Z30-derived model always
            # returned bit 14 = 1 ("no card"), so the SD stack never started.
            # Driven from the actual SD drive on controller 0, logged once.
            edits['''            !(s->recovery_profile && (off == 0x7008 || off == 0x700c))) { return false; }
        *value = s->setup_regs[i];
''']='''            !(s->recovery_profile && (off == 0x7008 || off == 0x700c))) { return false; }
        *value = s->setup_regs[i];
        if (off == 0x2014) {
            static int card = -1;
            if (card < 0) {
                card = drive_get(IF_SD, 0, 0) != NULL;
                fprintf(stderr, "Z50_CARD_DETECT gpio_resource=0x5b reg=04282014 bit=14 active_low=1 card=%d source=z62_qemu_analogue\\n", card);
            }
            *value = (*value & ~0x4000ULL) | (card ? 0 : 0x4000);
        }
        /* TFTTILT Hall sensor: GPIO resource 0x5f = 04282018 bit 2 (0x10252722 / 0x10252760).
         * Active-low self-portrait (0 -> flipped 180 deg down, mirrors OSD and locks out MENU/i;
         * 1 -> normal rear monitor position). Opt-in via Z50_TFT_TILT_NORMAL=1. */
        if (off == 0x2018) {
            static int tft_normal = -1;
            if (tft_normal < 0) {
                const char *env = getenv("Z50_TFT_TILT_NORMAL");
                tft_normal = env && !strcmp(env, "1");
                if (tft_normal) {
                    fprintf(stderr, "Z50_TFT_TILT gpio_resource=0x5f reg=04282018 bit=2 active_low_selfie=1 normal=1 hypothesis=1\\n");
                }
            }
            if (tft_normal) {
                *value |= 0x0004ULL;
            }
        }
'''
            # GPIO interrupt controller 0x0426f000 (+0 mask, +8 pending, +0x10
            # W1C, +0x14 polarity, +0x18 mode; index N -> IRQ 65+N), outside the
            # EX MCU test device. Card detect pin 0x5b descriptor: irq-capable,
            # index 7, IRQ 0x48. With an SD drive attached, the first unmask of
            # index 7 schedules one insertion edge (pending bit 7) 10 ms later.
            edits['''            if (s->exmcu_capture_sync_test) {
                *value = (*value & ~0x80ULL) | (s->exmcu_capture_sync_level ? 0x80 : 0);
            }
        } else { *value = (*value & ~0x8000ULL) | (s->exmcu_tx_ack ? 0x8000 : 0); }''']='''            if (s->exmcu_capture_sync_test) {
                *value = (*value & ~0x80ULL) | (s->exmcu_capture_sync_level ? 0x80 : 0);
            }
            /* EX MCU serial data line (GPIO 0x04282014 bit 6). Native receiver
             * 0x102f9a8d samples this bit every 0x14 ticks into a 64-bit shift
             * register and fires its callback after 50+ consecutive 1-samples:
             * the firmware waits for the line to idle HIGH. A stuck-low line
             * stalls the post-dialog wait (StartLV 0x1e). Idling high without
             * frames is an unverified hypothesis; Z50_EXMCU_SERIAL_IDLE_TEST
             * enables it. */
            static int serial_idle = -1;
            if (serial_idle < 0) {
                serial_idle = getenv("Z50_EXMCU_SERIAL_IDLE_TEST") != NULL;
                if (serial_idle) {
                    fprintf(stderr, "Z50_EXMCU_SERIAL_IDLE_TEST reg=04282014 bit=6 value=1 hypothesis=1 native_rx=0x102f9a8d\\n");
                }
            }
            if (serial_idle) { *value |= 0x40; }
        } else {
            *value = (*value & ~0x8000ULL) | (s->exmcu_tx_ack ? 0x8000 : 0);
            static int tft_normal = -1;
            if (tft_normal < 0) {
                const char *env = getenv("Z50_TFT_TILT_NORMAL");
                tft_normal = env && !strcmp(env, "1");
                if (tft_normal) {
                    fprintf(stderr, "Z50_TFT_TILT gpio_resource=0x5f reg=04282018 bit=2 active_low_selfie=1 normal=1 hypothesis=1\\n");
                }
            }
            if (tft_normal) { *value |= 0x0004ULL; }
        }'''
            edits['static bool z50_h264_trace_access(hwaddr addr, unsigned size, bool write, uint64_t *value)\n']='''static Z50LabState *z50_card_owner;
static uint32_t z50_card_gpio[7];   /* 0x0426f000..0x0426f018 by word */
static QEMUTimer *z50_card_timer;
static bool z50_card_edge_done;

static void z50_card_gpio_irq(void)
{
    uint32_t live = z50_card_gpio[2] & ~z50_card_gpio[0];
    qemu_set_irq(qdev_get_gpio_in(DEVICE(z50_card_owner->priv), 65 + 7 - 32), (live & 0x80) != 0);
}

static void z50_card_insert_edge(void *opaque)
{
    z50_card_gpio[2] |= 0x80;
    fprintf(stderr, "Z50_CARD_INSERT_EDGE gpio_index=7 irq=72 pending=0x%x mask=0x%x polarity=0x%x mode=0x%x model=1\\n",
            z50_card_gpio[2], z50_card_gpio[0], z50_card_gpio[5], z50_card_gpio[6]);
    z50_card_gpio_irq();
}

static bool z50_card_gpio_access(Z50LabState *s, hwaddr addr, unsigned size, bool write, uint64_t *value)
{
    static int card = -1;
    if (card < 0) { card = drive_get(IF_SD, 0, 0) != NULL; }
    if (!card || s->exmcu_test_device || addr < 0x0426f000 || addr > 0x0426f018 ||
        (addr & 3) || size != 4) { return false; }
    unsigned i = (addr - 0x0426f000) / 4;
    z50_card_owner = s;
    if (write) {
        if (i == 4) { z50_card_gpio[2] &= ~*value; }      /* +0x10 W1C */
        else if (i != 2) { z50_card_gpio[i] = *value; }
        if (i == 0 && !(*value & 0x80) && !z50_card_edge_done) {
            z50_card_edge_done = true;
            if (!z50_card_timer) { z50_card_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_card_insert_edge, s); }
            timer_mod(z50_card_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 10000000);
        }
    } else {
        *value = i == 4 ? z50_card_gpio[2] : z50_card_gpio[i];
    }
    fprintf(stderr, "Z50_CARD_GPIO %c off=0x%02x value=0x%08" PRIx64 " pc=0x%08x lr=0x%08x\\n", write ? 'W' : 'R',
            (unsigned)(addr - 0x0426f000), *value,
            current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0,
            current_cpu ? ARM_CPU(current_cpu)->env.regs[14] : 0);
    z50_card_gpio_irq();
    return true;
}

static bool z50_h264_trace_access(hwaddr addr, unsigned size, bool write, uint64_t *value)\n'''
            edits['    z50_card_gpio_irq();\n    return true;\n}\n']='''    z50_card_gpio_irq();
    return true;
}
static bool z50_tg_model_enabled(void)
{
    static int enabled = -1;
    if (enabled < 0) {
        const char *option = getenv("Z50_TG_MODEL");
        enabled = option && !strcmp(option, "1");
        if (option && strcmp(option, "0") && strcmp(option, "1")) {
            error_report("Z50_TG_MODEL must be 0 or 1"); exit(1);
        }
        if (enabled) {
            fprintf(stderr, "Z50_TG_MODEL readback=0x20060000-0x2006ffff source=accepted_mmio_writes hypothesis=1\\n");
        }
    }
    return enabled;
}

static void z50_tg_retain_write(Z50LabState *s, hwaddr addr, unsigned size, uint64_t value)
{
    /* Early SDES/RAW handlers used to bypass the separate read-back array.
     * Retain accepted writes AFTER dispatch without changing handler priority. */
    if (!s->faulted && !s->debug_rejected && size == 4 && !(addr & 3) &&
        addr >= 0x20060000 && addr < 0x20070000 && z50_tg_model_enabled()) {
        s->tg_retained[(addr - 0x20060000) / 4] = (uint32_t)value;
    }
}

static bool z50_capture_trace_access(Z50LabState *s, hwaddr addr, unsigned size, bool write, uint64_t *value)
{
    /* Legacy late-dispatch hook. It supplies one boot status reply and opt-in
     * TG read-back, and logs writes not consumed by earlier device handlers.
     * Keep its position: moving it changes dispatch priority. The separate
     * Z50_CAPTURE_OBSERVE logger sees actual post-dispatch transactions. */
    static int enabled = -1;
    if (enabled < 0) {
        enabled = getenv("Z50_CAPTURE_TRACE") != NULL;
        if (enabled) {
            fprintf(stderr, "Z50_CAPTURE_TRACE_MODEL legacy_late_dispatch=1 tg_readback_separate=1 raises_irq=0 hypothesis=1\\n");
        }
    }
    int ok = (addr >= 0x20000000 && addr < 0x20080000)
          || (addr >= 0x24000000 && addr < 0x24080000 && !(addr >= 0x24074000 && addr < 0x24074800))
          || (addr >= 0x20100000 && addr < 0x20110000)
          || (addr >= 0x20380000 && addr < 0x203d0000);
    if (!ok || size != 4 || (addr & 3)) { return false; }
    /* TG status 0x20022300: the poll at 0x100208e0 (caller 0x10020840) waits
     * for bit 0 = 1 with mask 1 after the class-config write. The model
     * returns bit 0 set after any write to the TG block Р В Р’В Р вЂ™Р’В Р В РІР‚в„ўР вЂ™Р’В Р В Р’В Р Р†Р вЂљРІвЂћСћР В РІР‚в„ўР вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В РІР‚в„ўР вЂ™Р’В Р В Р’В Р В РІР‚В Р В Р’В Р Р†Р вЂљРЎв„ўР В РІР‚в„ўР вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В РІР‚в„ўР вЂ™Р’В Р В Р’В Р Р†Р вЂљРІвЂћСћР В РІР‚в„ўР вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В Р’В Р Р†Р вЂљР’В Р В Р’В Р вЂ™Р’В Р В Р вЂ Р В РІР‚С™Р РЋРІвЂћСћР В Р’В Р В Р вЂ№Р В Р вЂ Р Р†Р вЂљРЎвЂєР РЋРЎвЂєР В Р’В Р вЂ™Р’В Р В РІР‚в„ўР вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В Р вЂ Р В РІР‚С™Р вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В РІР‚в„ўР вЂ™Р’В Р В Р’В Р В РІР‚В Р В Р’В Р Р†Р вЂљРЎв„ўР В Р Р‹Р Р†РІР‚С›РЎС›Р В Р’В Р вЂ™Р’В Р В Р’В Р В РІР‚в„–Р В Р’В Р В Р вЂ№Р В Р Р‹Р Р†РІР‚С›РЎС› an explicit
     * hypothesis that the TG config-apply completes immediately. */
    if (!write && addr == 0x20022300) {
        *value |= 1;
        return true;
    }
    /* Opt-in TG read-back (Z50_TG_MODEL; idea taken from the third-party kit v4):
     * reads of 0x20060000-0x2006ffff return the last value the firmware wrote
     * (0 if never written). Lets synchronous diagnostic loggers (S33-diag)
     * finish in QEMU. No timing, no interrupts; default behaviour unchanged. */
    if (!write && addr >= 0x20060000 && addr < 0x20070000 && z50_tg_model_enabled()) {
        *value = s->tg_retained[(addr - 0x20060000) / 4];
        return true;
    }
    uint32_t pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
    uint32_t lr = current_cpu ? ARM_CPU(current_cpu)->env.regs[14] : 0;
    if (!write) {
        /* Poll detector: the same register read from the same PC many times in
         * a row is a busy-wait the model does not satisfy. Reported once per
         * (addr, pc) run at 1000 repeats; reads still pass through unchanged. */
        static uint32_t poll_addr, poll_pc;
        static unsigned poll_repeats;
        if ((uint32_t)addr == poll_addr && pc == poll_pc) {
            if (++poll_repeats == 1000) {
                fprintf(stderr, "Z50_CAPTURE_POLL addr=0x%08x pc=0x%08x lr=0x%08x repeats>=1000\\n",
                        (unsigned)addr, pc, lr);
            }
        } else {
            poll_addr = (uint32_t)addr; poll_pc = pc; poll_repeats = 0;
        }
        return false;
    }
    fprintf(stderr, "Z50_CAPTURE_TRACE W 0x%08x value=0x%08" PRIx64 " pc=0x%08x lr=0x%08x\\n",
            (unsigned)addr, *value, pc, lr);
    return false;  /* pass through: the write also reaches the default handler */
}

'''
            edits['    if (z50_copy_access(s, addr, size, true, &value)) { return; }\n']='''    if (z50_card_gpio_access(s, addr, size, true, &value)) { return; }
    if (z50_h264_trace_access(addr, size, true, &value)) { return; }
    if (z50_capture_trace_access(s, addr, size, true, &value)) { return; }
    if (z50_copy_access(s, addr, size, true, &value)) { return; }\n'''
            # EX MCU family 1 (system). EG codec table RAM 0xc18da4d0 (code
            # 0x1024331c): wire id -> index id<0x10 ? id : id<0x20 ? id-3 : id-0xf.
            # EG->MCU id 1 (0x102433da): body[0]=1 [1]=1 +4 EG version(10)
            # +0x10 model(8), length 0x18. MCU->EG id 2 (0x10243418): length
            # 0xe/0x18, +4 MCU version(10), +0x10 model(8) when [1]!=0 -> type 10.
            # Opt-in protocol hypothesis Z50_EXMCU_SYSTEM; MCU version string is
            # the one in ex1630_021000.bi. Further replies are added only as the
            # EG request that needs them is decoded.
            edits['''    uint8_t response = valid && tx[0] == 9 && tx[8] == 2 && length == 6 ? 3 :''']='''    static int system_peer = -1;
    if (system_peer < 0) {
        system_peer = getenv("Z50_EXMCU_SYSTEM") != NULL;
        if (system_peer) {
            fprintf(stderr, "Z50_EXMCU_SYSTEM_MODEL family=1 source=eg_codec_0x1024331c mcu_version=02.10.00 hypothesis=1\\n");
        }
    }
    if (system_peer && valid && tx[0] == 1 && s->exmcu_rx_count < ARRAY_SIZE(s->exmcu_rx)) {
        uint8_t body[240] = {0};
        unsigned body_length = 0;
        bool version_reply = tx[8] == 1 && length == 0x18;
        if (version_reply) {
            body[0] = 2; body[1] = 1;
            memcpy(body + 4, "02.10.00", 8);
            memcpy(body + 0x10, "Z 50", 4);
            body_length = 0x18;
        } else if (tx[8] == 8 && length == 5) {
            /* Capture-state selector (builder 0x1024431c maps a guest mode byte
             * 0..0xa into request body[4]). Reply id 9; decoder 0x1024437e maps
             * reply body[4] back through the same table and posts completion
             * event 0xe. Z50_EXMCU_SYSTEM_R8=echo returns the raw request byte
             * (the decoder then recovers the guest selector); a number is used
             * verbatim. Default 0. Discovery hypothesis. */
            static int r8_echo, r8_value, r8_logged;
            if (!r8_logged) {
                const char *v = getenv("Z50_EXMCU_SYSTEM_R8");
                r8_echo = v && !strcmp(v, "echo");
                r8_value = v && !r8_echo ? (int)g_ascii_strtoll(v, NULL, 0) : 0;
                r8_logged = 1;
                fprintf(stderr, "Z50_EXMCU_SYSTEM_R8_REPLY mode=%s value=0x%02x hypothesis=1 decoder=0x1024437e\\n",
                        r8_echo ? "echo" : "fixed", r8_value);
            }
            body[0] = 9; body[4] = (uint8_t)(r8_echo ? tx[12] : r8_value);
            body_length = 5;
        } else if (tx[8] == 0xc && length == 1) {
            /* Boolean query (builder 0x10244423, no payload). Reply id 0xd;
             * decoder 0x10244492 expects length 5 and stores body[4] as a flag,
             * posting completion event 0x12. Default 1 is unverified. */
            static int r12_value = -1, r12_logged;
            if (r12_value < 0) {
                const char *v = getenv("Z50_EXMCU_SYSTEM_R12");
                r12_value = v ? (int)g_ascii_strtoll(v, NULL, 0) : 1;
            }
            if (!r12_logged) {
                r12_logged = 1;
                fprintf(stderr, "Z50_EXMCU_SYSTEM_R12_REPLY value=0x%02x hypothesis=1 decoder=0x10244492\\n", r12_value);
            }
            body[0] = 0xd; body[4] = (uint8_t)(r12_value ? 1 : 0);
            body_length = 5;
        } else if (tx[8] == 0xa && length == 8) {
            /* Flag-group request (builder 0x102443d2 copies four gate bytes).
             * Reply id 0xb; decoder 0x1024440e reads nothing and posts event
             * 0x10. Empty-flags reply is an unverified default hypothesis. */
            static int ra_logged;
            if (!ra_logged) {
                ra_logged = 1;
                fprintf(stderr, "Z50_EXMCU_SYSTEM_RA_REPLY id=0xb empty=1 hypothesis=1 decoder=0x1024440e\\n");
            }
            body[0] = 0xb;
            body_length = 1;
        }
        /* After the version: status id 3, 0x6a bytes, all fields zero (codec
         * 0x10243464 -> 0x03040002 -> APPCTL 0x02000000 -> power SM event 3 ->
         * 0x05020101 -> CARD event 0x12). Field meanings are not modeled;
         * Z50_EXMCU_SYSTEM_STATUS=0 leaves it out. Z50_EXMCU_SYSTEM_PUSH:
         * ';'-separated hex family-1 bodies queued next. Discovery input, logged. */
        const char *status = getenv("Z50_EXMCU_SYSTEM_STATUS");
        bool send_status = version_reply && !(status && !strcmp(status, "0"));
        const char *push = body_length ? getenv("Z50_EXMCU_SYSTEM_PUSH") : NULL;
        for (int packet = -1; body_length; packet++) {
            if (packet == 0 && send_status) {
                memset(body, 0, sizeof(body));
                body[0] = 3;
                body_length = 0x6a;
                fprintf(stderr, "Z50_EXMCU_SYSTEM_STATUS id=3 length=0x6a fields=zero hypothesis=1\\n");
            } else if (packet >= 0) {
                if (!push || !*push) { break; }
                memset(body, 0, sizeof(body));
                body_length = 0;
                while (*push && *push != ';' && body_length < sizeof(body)) {
                    unsigned byte;
                    if (sscanf(push, "%2x", &byte) != 1) { break; }
                    body[body_length++] = byte;
                    push += 2;
                }
                while (*push && *push != ';') { push++; }
                if (*push == ';') { push++; }
                if (!body_length) { continue; }
            }
            if (s->exmcu_rx_count >= ARRAY_SIZE(s->exmcu_rx)) {
                fprintf(stderr, "Z50_EXMCU_TEST_REJECT reason=reply_queue_full\\n");
                break;
            }
            unsigned index = (s->exmcu_rx_head + s->exmcu_rx_count) % ARRAY_SIZE(s->exmcu_rx);
            uint8_t *rx = s->exmcu_rx[index];
            memset(rx, 0, 256);
            rx[0] = 1; rx[1] = tx[1];
            stw_le_p(rx + 2, body_length);
            memcpy(rx + 8, body, body_length);
            rx[252] = rx[253] = 1;
            uint8_t check = 0;
            for (unsigned i = 0; i < 255; i++) { check += rx[i]; }
            rx[255] = 0xff - check;
            s->exmcu_rx_count++;
            s->exmcu_gpio_pending |= 8;
            fprintf(stderr, "Z50_EXMCU_SYSTEM_REPLY request=%u reply=%u length=%u queued=%u pushed=%d hypothesis=1\\n",
                    tx[8], body[0], body_length, s->exmcu_rx_count, packet >= (send_status ? 1 : 0));
        }
        if (!version_reply && tx[8] != 8 && tx[8] != 0xa && tx[8] != 0xc) {
            fprintf(stderr, "Z50_EXMCU_SYSTEM_UNMODELED request=%u length=%u\\n", tx[8], length);
        }
        if (version_reply) { z50_exmcu_boot_arm(s); }
    }
    /* S159 lens bridge, opt-in Z50_EXMCU_LENS_ACK=1. Channel 0x0d carries lens
     * commands through the MCU (EG channel record 0x11367e4c, receiver
     * 0x10059ee4, codec 0x10245049): request type 1..5 (encoders 0x10245151..,
     * body[0] type, body[4] sequence, body[5..9]/[0xc] command bytes) -> reply
     * type 0x80|n; decoders 0x102452a7.. copy body[0], body[4..9] to
     * 0xc18da914 + 7*(n-1) and complete 0x10068940(n-1). Without a reply SVCLENS
     * times out (0x100d6568 -> status 2), LENSCMDS 0xc18dd8f8 retries state 0x1b
     * and readiness bit 2 (ctx 0xc18bea74+0x28) never clears. Camera RAM
     * (read-only FEE2, S159): last 0x81 = 81 01 00.., 0x82 = 82 05 00..
     * (sequence echo, status body[5] = 0, rest zero); 0x83..0x85 never received
     * since power-on. Only the observed command-1/2 boot exchanges are modeled:
     * no lens data, arbitrary command ACKs or 0x91/0x92 notifications. */
    static int lens_ack = -1;
    if (lens_ack < 0) {
        const char *enabled = getenv("Z50_EXMCU_LENS_ACK");
        lens_ack = enabled && !strcmp(enabled, "1");
        if (lens_ack) {
            fprintf(stderr, "Z50_EXMCU_LENS_MODEL channel=13 reply=ack source=camera_ram_0xc18da914 hypothesis=1\\n");
        }
    }
    /* Only observed boot commands 1/2, not arbitrary lens operations.
     * Sequence is variable; command 2 byte 12 is 0 in QEMU and 1 in the camera capture.
     * Acknowledgment means transport completion, not lens motion or focus. */
    bool lens_boot_request = length == 16 && (tx[8] == 1 || tx[8] == 2) &&
        tx[9] == 0 && tx[10] == 0 && tx[11] == 0 &&
        tx[13] == 0 && tx[14] == 0 && tx[15] == 0 && tx[16] == 0 &&
        tx[17] == 1 && tx[18] == 0 && tx[19] == 0 &&
        (tx[20] == 0 || (tx[8] == 2 && tx[20] == 1)) &&
        tx[21] == 0 && tx[22] == 0 && tx[23] == 0;
    /* S176: 10245266 encodes cmd5 with a 12-byte body, unlike 1..4.
     * 10245376 decodes a 16-byte status, 10066216 treats 00/00 at
     * body[12:14] as no additional control event. This
     * virtual lens reports no additional control events. Cmd4 is a transport handshake. */
    bool lens_poll = s->lens_enabled && tx[0] == 13 && length == 12 &&
        ldl_le_p(tx + 8) == 5 && ldl_le_p(tx + 12) == 0 && ldl_le_p(tx + 16) == 0;
    bool lens_phase4 = s->lens_enabled && tx[0] == 13 && length == 16 &&
        ldl_le_p(tx + 8) == 4 && !(ldl_le_p(tx + 12) & 0xffffff00) &&
        ldl_le_p(tx + 16) == 0x100 && ldl_le_p(tx + 20) == 1;
    if (lens_ack && valid && tx[0] == 0x0d && !lens_boot_request &&
        !s->lens_enabled) {
        fprintf(stderr, "Z50_EXMCU_LENS_UNMODELED request=%u length=%u\\n", tx[8], length);
    }
    if (lens_ack && valid && tx[0] == 0x0d && lens_boot_request) {
        if (s->exmcu_rx_count >= ARRAY_SIZE(s->exmcu_rx)) {
            fprintf(stderr, "Z50_EXMCU_TEST_REJECT reason=reply_queue_full channel=13\\n");
        } else {
            unsigned index = (s->exmcu_rx_head + s->exmcu_rx_count) % ARRAY_SIZE(s->exmcu_rx);
            uint8_t *rx = s->exmcu_rx[index];
            memset(rx, 0, 256);
            rx[0] = 0x0d; rx[1] = tx[1];
            stw_le_p(rx + 2, 0x10);
            rx[8] = 0x80 | tx[8];
            rx[12] = tx[12];
            rx[252] = rx[253] = 1;
            uint8_t check = 0;
            for (unsigned i = 0; i < 255; i++) { check += rx[i]; }
            rx[255] = 0xff - check;
            s->exmcu_rx_count++;
            s->exmcu_gpio_pending |= 8;
            fprintf(stderr, "Z50_EXMCU_LENS_ACK request=%u sequence=%u reply=0x%02x queued=%u\\n",
                    tx[8], tx[12], rx[8], s->exmcu_rx_count);
        }
    }
    /* S171 StartLV EXMCU transport completion, opt-in Z50_EXMCU_LV_START_ACK=1.
     * ROM-verified decoders:
     *   - ch 0x0a cmd 1 (0x102458b8 -> 0x102458fe -> 0x10246f18): 0xb1 write
     *     (tx[16]==0 rx_len) expects reply cmd 2, length 8, body[4]=0 (OK);
     *   - ch 0x0a cmd 0x54 (0x10245aae -> 0x10245ac0 -> 0x10246f5a): length 1
     *     expects reply cmd 0x55, length 5, body[4]=0 (OK);
     *   - ch 0x0d cmd 4 (0x10245049 -> 0x10245342): same 16-byte format as
     *     boot cmd 1/2, expects reply 0x84 with echoed sequence tx[12].
     * Acknowledges EXMCU transport only; no physical shutter/aperture motion. */
    static int lv_start_ack = -1;
    if (lv_start_ack < 0) {
        const char *enabled = getenv("Z50_EXMCU_LV_START_ACK");
        lv_start_ack = enabled && !strcmp(enabled, "1");
        if (lv_start_ack) {
            fprintf(stderr, "Z50_EXMCU_LV_START_MODEL channels=10,13 source=eg_codecs_0x10245845_0x10245342 hypothesis=1\\n");
        }
    }
    /* S172 second opt-in Z50_EXMCU_LV_VR_POLL=1 (requires LV_START_ACK): also
     * completes ch10 0xb0 (write, idx 0x0b/0x32), 0xa0/0xa5/0xa6 reads (chk=1:
     * byte at rxmap 0xb9 = additive sum + 1, parser 0x1008d0fa) and transport
     * cmd 11 (op 0xe0, idx 0x24, chk=2: byte at rxmap 0xba must echo the op,
     * 0x1008d17c). 0xa0 payload = Z50_EXMCU_LV_A0 (hex, regs 0x13..0x22,
     * 0x2a..0x2e as in rxmap 0x11391e32), default all-zero. Transport only:
     * no VR/aperture/shutter motion is modeled. */
    static int lv_vr_poll = -1;
    if (lv_vr_poll < 0) {
        const char *enabled = getenv("Z50_EXMCU_LV_VR_POLL");
        lv_vr_poll = enabled && !strcmp(enabled, "1");
        if (lv_vr_poll) {
            fprintf(stderr, "Z50_EXMCU_LV_VR_POLL_MODEL ops=b0,a0,a5,a6,e0 source=eg_table_0x11391fd0 hypothesis=1\\n");
        }
    }
    if (lv_start_ack && lv_vr_poll && valid && tx[0] == 10 && tx[8] != 1 && tx[8] != 0x54) {
        fprintf(stderr, "Z50_EXMCU_LV_CH10_OTHER command=%u length=%u b16=0x%02x b24=0x%02x b25=0x%02x\\n",
                tx[8], length, tx[16], tx[24], tx[25]);
    }
    if (lv_start_ack && valid) {
        /* Without LV_VR_POLL only the StartLV setup sub-commands (0xb1 write,
         * 0xa2 read) are completed. */
        bool vr_op = lv_vr_poll && (tx[24] == 0xb0 || tx[24] == 0xa0 ||
                                    tx[24] == 0xa5 || tx[24] == 0xa6);
        bool ch10_c1 = tx[0] == 10 && length == 151 && tx[8] == 1 && tx[16] <= 128 &&
            (tx[24] == 0xb1 || tx[24] == 0xa2 || vr_op);
        bool ch10_e0 = lv_vr_poll && tx[0] == 10 && tx[8] == 11;
        bool ch10_54 = tx[0] == 10 && length == 1 && tx[8] == 0x54;
        bool ch13_lv = tx[0] == 0x0d && length == 16 &&
            ((tx[8] == 1 && tx[20] == 2) ||
             ((tx[8] == 3 || tx[8] == 4 || tx[8] == 5) && tx[20] == 0)) &&
            tx[9] == 0 && tx[10] == 0 && tx[11] == 0 &&
            tx[13] == 0 && tx[14] == 0 && tx[15] == 0 && tx[16] == 0 &&
            tx[17] == 1 && tx[18] == 0 && tx[19] == 0 &&
            tx[21] == 0 && tx[22] == 0 && tx[23] == 0;
        if (s->lens_enabled && tx[0] == 13 && !lens_boot_request &&
            !ch13_lv && !lens_phase4 && !lens_poll) {
            fprintf(stderr, "Z50_EXMCU_LENS_UNMODELED request=%u length=%u\\n", tx[8], length);
        }
        if (ch10_c1 || ch10_54 || ch13_lv || ch10_e0 || lens_phase4 || lens_poll) {
            if (s->exmcu_rx_count >= ARRAY_SIZE(s->exmcu_rx)) {
                fprintf(stderr, "Z50_EXMCU_TEST_REJECT reason=reply_queue_full channel=%u\\n", tx[0]);
            } else {
                unsigned index = (s->exmcu_rx_head + s->exmcu_rx_count) % ARRAY_SIZE(s->exmcu_rx);
                uint8_t *rx = s->exmcu_rx[index];
                memset(rx, 0, 256);
                rx[0] = tx[0]; rx[1] = tx[1];
                if (ch10_e0) {
                    stw_le_p(rx + 2, 9);
                    rx[8] = 12;
                    rx[16] = 0xe0; /* chk=2 echo of table op */
                } else if (ch10_c1) {
                    unsigned rx_len = tx[16];
                    stw_le_p(rx + 2, 8 + rx_len);
                    rx[8] = 2;
                    const char *a0 = tx[24] == 0xa0 ? getenv("Z50_EXMCU_LV_A0") : NULL;
                    for (unsigned i = 0; a0 && i + 1 < rx_len && a0[2 * i] && a0[2 * i + 1]; i++) {
                        unsigned byte;
                        if (sscanf(a0 + 2 * i, "%2x", &byte) != 1) { break; }
                        rx[16 + i] = byte;
                    }
                    if (rx_len >= 1) {
                        uint8_t payload_sum = 1; /* additive checksum+1 over payload */
                        for (unsigned i = 0; i + 1 < rx_len; i++) { payload_sum += rx[16 + i]; }
                        rx[16 + rx_len - 1] = payload_sum;
                    }
                } else if (ch10_54) {
                    stw_le_p(rx + 2, 5);
                    rx[8] = 0x55;
                } else {
                    stw_le_p(rx + 2, 0x10);
                    rx[8] = 0x80 | tx[8];
                    rx[12] = tx[12];
                }
                rx[252] = rx[253] = 1;
                uint8_t check = 0;
                for (unsigned i = 0; i < 255; i++) { check += rx[i]; }
                rx[255] = 0xff - check;
                s->exmcu_rx_count++;
                s->exmcu_gpio_pending |= 8;
                fprintf(stderr, "Z50_EXMCU_LV_ACK channel=%u request=0x%02x sub=0x%02x rx_len=%u reply=0x%02x seq=%u queued=%u hypothesis=1\\n",
                        tx[0], tx[8], ch10_c1 ? tx[24] : 0, ch10_c1 ? tx[16] : 0, rx[8], tx[12], s->exmcu_rx_count);
            }
        }
    }
    uint8_t response = valid && tx[0] == 9 && tx[8] == 2 && length == 6 ? 3 :'''
            # S157 EX MCU power-on frames (Z50_EXMCU_BOOT_FRAMES, opt-in). On a
            # camera the MCU sends frames nobody requested: the settings backup on
            # channel 0x10 (EG receiver 0x1008e93a, decoder 0x10242608 -> event
            # 0x03020001 -> groups 0x32/0x33 + setting 0x3400 = 1, which the
            # startup window 0x101fe95c polls) and key frames on channel 2
            # (decoder 0x10245fd6). Without them QEMU waits forever in the startup
            # window. The bodies are caller data (z50_input.camera_status_env,
            # camera dumps); this model only queues them after the version reply.
            edits['    QEMUTimer *exmcu_capture_sync_timer;\n'] = '''    QEMUTimer *exmcu_capture_sync_timer;
    QEMUTimer *exmcu_boot_timer;
    QEMUTimer *exmcu_rtc_timer;
    int64_t exmcu_rtc_next_ns;
    uint8_t exmcu_rtc[10];
    bool exmcu_boot_armed;
    unsigned exmcu_boot_next;
'''
            edits['''        s->exmcu_capture_sync_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL,
                                                 z50_exmcu_capture_sync_complete, s);
''']='''        s->exmcu_capture_sync_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL,
                                                 z50_exmcu_capture_sync_complete, s);
        s->exmcu_boot_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_exmcu_boot_frame, s);
        s->exmcu_rtc_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_exmcu_rtc_tick, s);
'''
            edits['static void z50_exmcu_packet(Z50LabState *s)\n{\n']='''/* Z50_EXMCU_BOOT_FRAMES = "delay_ms:channel:route:hexbody;..." - the delay of
 * each frame is relative to the previous one, the first to the MCU version
 * reply. Frame layout as the EG reads it: [0] channel, [1] route, [2..3] body
 * length, body at +8, [252..253] = 1, [255] additive checksum to 0xff. */
static const char *z50_exmcu_boot_entry(unsigned index, unsigned *delay)
{
    const char *spec = getenv("Z50_EXMCU_BOOT_FRAMES");
    for (unsigned i = 0; spec && *spec; i++) {
        if (i == index) {
            return sscanf(spec, "%u:", delay) == 1 ? spec : NULL;
        }
        spec = strchr(spec, ';');
        spec = spec ? spec + 1 : NULL;
    }
    return NULL;
}

static void z50_exmcu_boot_arm(Z50LabState *s)
{
    unsigned delay;
    if (s->exmcu_boot_armed || !z50_exmcu_boot_entry(0, &delay)) { return; }
    s->exmcu_boot_armed = true;
    timer_mod(s->exmcu_boot_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + delay * 1000000LL);
}

/* S179: one press/release pair is two 121-byte family-2 reports. Poll
 * the local, append-only host input file on LCD ticks. Never consume a
 * partial pair or overwrite an unconsumed MCU response. */
static void z50_exmcu_key_tick(Z50LabState *s)
{
    if (!s->exmcu_key_file || !s->exmcu_boot_armed || s->exmcu_bridge_fd >= 0 ||
        s->exmcu_rx_count >= ARRAY_SIZE(s->exmcu_rx)) { return; }
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    if (now < s->exmcu_next_key_ns) { return; }
    s->exmcu_next_key_ns = now + 100000000;
    FILE *file = fopen(s->exmcu_key_file, "rb");
    if (!file) { return; }
    uint8_t pair[242];
    bool complete = !fseek(file, (long)(s->exmcu_key_index / 2) * 242, SEEK_SET) &&
                    fread(pair, 1, sizeof(pair), file) == sizeof(pair);
    fclose(file);
    if (!complete || pair[0] != 1 || pair[121] != 1) { return; }
    if (!(s->exmcu_key_index & 1) && s->exmcu_hold_ms) {
        s->exmcu_next_key_ns = now + (int64_t)s->exmcu_hold_ms * 1000000;
    }
    uint8_t *body = pair + (s->exmcu_key_index & 1) * 121;
    unsigned index = (s->exmcu_rx_head + s->exmcu_rx_count) % ARRAY_SIZE(s->exmcu_rx);
    uint8_t *rx = s->exmcu_rx[index];
    memset(rx, 0, 256);
    rx[0] = 2; rx[1] = 2;
    stw_le_p(rx + 2, 121);
    memcpy(rx + 8, body, 121);
    rx[252] = rx[253] = 1;
    uint8_t check = 0;
    for (unsigned i = 0; i < 255; i++) { check += rx[i]; }
    rx[255] = 0xff - check;
    s->exmcu_rx_count++;
    s->exmcu_gpio_pending |= 8;
    fprintf(stderr, "Z50_EXMCU_KEY index=%u queued=%u\\n", s->exmcu_key_index++, s->exmcu_rx_count);
    z50_exmcu_irq(s);
}

static void z50_exmcu_report(Z50LabState *s, unsigned channel, unsigned route,
                             const uint8_t *body, unsigned length)
{
    unsigned index = (s->exmcu_rx_head + s->exmcu_rx_count) % ARRAY_SIZE(s->exmcu_rx);
    uint8_t *rx = s->exmcu_rx[index];
    memset(rx, 0, 256);
    rx[0] = channel; rx[1] = route;
    stw_le_p(rx + 2, length);
    memcpy(rx + 8, body, length);
    rx[252] = rx[253] = 1;
    uint8_t check = 0;
    for (unsigned i = 0; i < 255; i++) { check += rx[i]; }
    rx[255] = 0xff - check;
    s->exmcu_rx_count++;
    s->exmcu_gpio_pending |= 8;
    z50_exmcu_irq(s);
}

/* WI 101f3918 interpolates only the first 999 ms after an EXMCU update.
 * The calendar in this profile spans 2000..2099, month and day start at 0. */
static unsigned z50_rtc_days(const uint8_t *v)
{
    static const uint8_t days[] = {31,28,31,30,31,30,31,31,30,31,30,31};
    return v[5] < 12 ? days[v[5]] + (v[5] == 1 && !(v[4] % 4)) : 0;
}

static void z50_exmcu_rtc_tick(void *opaque)
{
    Z50LabState *s = opaque;
    uint8_t *v = s->exmcu_rtc;
    if (!s->exmcu_rtc_next_ns || s->exmcu_bridge_fd >= 0) { return; }
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    do {
        s->exmcu_rtc_next_ns += 1000000000LL;
        if (++v[9] < 60) { continue; }
        v[9] = 0;
        if (++v[8] < 60) { continue; }
        v[8] = 0;
        if (++v[7] < 24) { continue; }
        v[7] = 0;
        if (++v[6] < z50_rtc_days(v)) { continue; }
        v[6] = 0;
        if (++v[5] < 12) { continue; }
        v[5] = 0;
        v[4] = (v[4] + 1) % 100;
    } while (s->exmcu_rtc_next_ns <= now);
    /* Skip a stale report under backpressure. Do not replace a queued reply. */
    if (s->exmcu_rx_count < ARRAY_SIZE(s->exmcu_rx)) {
        z50_exmcu_report(s, 7, 2, v, 10);
    }
    timer_mod(s->exmcu_rtc_timer, s->exmcu_rtc_next_ns);
}

static void z50_exmcu_boot_frame(void *opaque)
{
    Z50LabState *s = opaque;
    unsigned delay, channel, route;
    int used = 0;
    const char *entry = z50_exmcu_boot_entry(s->exmcu_boot_next, &delay);
    if (!entry || sscanf(entry, "%u:%u:%u:%n", &delay, &channel, &route, &used) != 3 || !used) {
        fprintf(stderr, "Z50_EXMCU_BOOT_FRAME_REJECT index=%u reason=format\\n", s->exmcu_boot_next);
        return;
    }
    if (s->exmcu_rx_count >= ARRAY_SIZE(s->exmcu_rx)) {
        timer_mod(s->exmcu_boot_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000LL);
        return;   /* the EG has not drained the reply queue yet */
    }
    uint8_t body[240];
    unsigned length = 0, byte;
    for (const char *p = entry + used; *p && *p != ';' && length < sizeof(body); p += 2) {
        if (sscanf(p, "%2x", &byte) != 1) { break; }
        body[length++] = byte;
    }
    if (channel == 7 && route == 2 && length == 10 && body[0] == 1 &&
        body[4] < 100 && body[6] < z50_rtc_days(body) &&
        body[7] < 24 && body[8] < 60 && body[9] < 60 &&
        g_strcmp0(getenv("Z50_EXMCU_RTC"), "1") == 0 && s->exmcu_bridge_fd < 0) {
        memcpy(s->exmcu_rtc, body, 10);
        s->exmcu_rtc_next_ns = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000000LL;
        timer_mod(s->exmcu_rtc_timer, s->exmcu_rtc_next_ns);
        fprintf(stderr, "Z50_EXMCU_RTC channel=7 period_ms=1000 hypothesis=1\\n");
    }
    z50_exmcu_report(s, channel, route, body, length);
    fprintf(stderr, "Z50_EXMCU_BOOT_FRAME index=%u channel=%u route=%u length=%u queued=%u supplied=1\\n",
            s->exmcu_boot_next, channel, route, length, s->exmcu_rx_count);
    if (z50_exmcu_boot_entry(++s->exmcu_boot_next, &delay)) {
        timer_mod(s->exmcu_boot_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + delay * 1000000LL);
    }
}

static void z50_exmcu_packet(Z50LabState *s)
{
'''
            # S164 EX MCU co-simulation bridge (Z50_EXMCU_BRIDGE=port, opt-in).
            # QEMU connects to 127.0.0.1:port where tools/s164-exmcu/bridge.py
            # runs the real MCU firmware ex1630 (Unicorn). Lockstep in QEMU
            # virtual time: every Z50_EXMCU_BRIDGE_STEP ms (default 1) QEMU sends
            # 'T'+u64 virtual ms and blocks until the MCU side answers 'A'; in
            # between the MCU may send 'F'+256 B frames, queued for the EG as
            # unsolicited MCU frames. Every SoC frame is forwarded as 'F'+256 B
            # and none of the hypothesis replies (SYSTEM/LENS/BOOT_FRAMES) run.
            edits['    unsigned exmcu_boot_next;\n'] = '''    unsigned exmcu_boot_next;
    const char *exmcu_key_file;
    unsigned exmcu_hold_ms;
    unsigned exmcu_key_index;
    int64_t exmcu_next_key_ns;
    int exmcu_bridge_fd;
    unsigned exmcu_bridge_step_ms;
    uint64_t exmcu_bridge_frames_in, exmcu_bridge_frames_out;
    QEMUTimer *exmcu_bridge_timer;
'''
            edits['        s->exmcu_boot_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_exmcu_boot_frame, s);\n'] = '''        s->exmcu_boot_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_exmcu_boot_frame, s);
        z50_exmcu_bridge_init(s);
        s->exmcu_key_file = getenv("Z50_EXMCU_KEY_FILE");
        const char *hold = getenv("Z50_EXMCU_HOLD_MS");
        if (hold) {
            uint64_t ms;
            if (qemu_strtou64(hold, NULL, 10, &ms) || ms < 100 || ms > 2000) {
                error_report("Z50_EXMCU_HOLD_MS must be 100..2000");
                exit(2);
            }
            s->exmcu_hold_ms = ms;
        }
'''
            edits['/* Z50_EXMCU_BOOT_FRAMES = "delay_ms:channel:route:hexbody;..." - the delay of\n'] = '''#ifdef QEMU_SOCKETS_H /* S164 bridge guard: host tests stub qemu/sockets.h */
static bool z50_exmcu_bridge_io(Z50LabState *s, uint8_t *buf, size_t len, bool out)
{
    size_t done = 0;
    while (done < len) {
        ssize_t n = out ? send(s->exmcu_bridge_fd, (const char *)buf + done, len - done, 0)
                        : recv(s->exmcu_bridge_fd, (char *)buf + done, len - done, 0);
        if (n <= 0) {
            fprintf(stderr, "Z50_EXMCU_BRIDGE_CLOSED dir=%s done=%zu len=%zu\\n", out ? "out" : "in", done, len);
            closesocket(s->exmcu_bridge_fd);
            s->exmcu_bridge_fd = -1;
            return false;
        }
        done += n;
    }
    return true;
}

static void z50_exmcu_bridge_send(Z50LabState *s, const uint8_t *tx)
{
    uint8_t rec[257];
    rec[0] = 'F';
    memcpy(rec + 1, tx, 256);
    if (z50_exmcu_bridge_io(s, rec, sizeof(rec), true)) {
        s->exmcu_bridge_frames_out++;
    }
}

static void z50_exmcu_bridge_tick(void *opaque)
{
    Z50LabState *s = opaque;
    if (s->exmcu_bridge_fd < 0) { return; }
    uint8_t rec[257];
    uint64_t vms = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) / 1000000;
    rec[0] = 'T';
    stq_le_p(rec + 1, vms);
    if (!z50_exmcu_bridge_io(s, rec, 9, true)) { return; }
    bool queued = false;
    for (;;) {
        if (!z50_exmcu_bridge_io(s, rec, 1, false)) { return; }
        if (rec[0] == 'A') { break; }
        if (rec[0] != 'F' || !z50_exmcu_bridge_io(s, rec + 1, 256, false)) {
            fprintf(stderr, "Z50_EXMCU_BRIDGE_PROTOCOL record=0x%02x\\n", rec[0]);
            return;
        }
        if (s->exmcu_rx_count >= ARRAY_SIZE(s->exmcu_rx)) {
            fprintf(stderr, "Z50_EXMCU_BRIDGE_DROP channel=%u reason=reply_queue_full vms=%" PRIu64 "\\n", rec[1], vms);
            continue;
        }
        unsigned index = (s->exmcu_rx_head + s->exmcu_rx_count) % ARRAY_SIZE(s->exmcu_rx);
        memcpy(s->exmcu_rx[index], rec + 1, 256);
        s->exmcu_rx_count++;
        s->exmcu_bridge_frames_in++;
        queued = true;
        fprintf(stderr, "Z50_EXMCU_BRIDGE_RX channel=%u route=%u length=%u body0=0x%02x queued=%u vms=%" PRIu64 "\\n",
                rec[1], rec[2], lduw_le_p(rec + 3), rec[9], s->exmcu_rx_count, vms);
    }
    if (queued) {
        s->exmcu_gpio_pending |= 8;
        z50_exmcu_irq(s);
    }
    timer_mod(s->exmcu_bridge_timer,
              qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + s->exmcu_bridge_step_ms * 1000000LL);
}

static void z50_exmcu_bridge_init(Z50LabState *s)
{
    s->exmcu_bridge_fd = -1;
    const char *port = getenv("Z50_EXMCU_BRIDGE");
    if (!port || !*port) { return; }
    const char *step = getenv("Z50_EXMCU_BRIDGE_STEP");
    s->exmcu_bridge_step_ms = step ? MAX(1, (unsigned)g_ascii_strtoull(step, NULL, 0)) : 1;
    char *addr = g_strdup_printf("127.0.0.1:%s", port);
    Error *err = NULL;
    InetSocketAddress inet = { .host = (char *)"127.0.0.1", .port = (char *)port };
    s->exmcu_bridge_fd = inet_connect_saddr(&inet, &err);
    if (s->exmcu_bridge_fd < 0) {
        error_report_err(err);
        fprintf(stderr, "Z50_EXMCU_BRIDGE_FAILED addr=%s\\n", addr);
        g_free(addr);
        exit(1);
    }
    fprintf(stderr, "Z50_EXMCU_BRIDGE_CONNECTED addr=%s step_ms=%u model=ex1630_unicorn\\n", addr, s->exmcu_bridge_step_ms);
    g_free(addr);
    s->exmcu_bridge_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_exmcu_bridge_tick, s);
    timer_mod(s->exmcu_bridge_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000LL);
}
#else
static void z50_exmcu_bridge_send(Z50LabState *s, const uint8_t *tx) { (void)s; (void)tx; }
static void z50_exmcu_bridge_init(Z50LabState *s) { s->exmcu_bridge_fd = -1; }
#endif

/* Z50_EXMCU_BOOT_FRAMES = "delay_ms:channel:route:hexbody;..." - the delay of
'''
            edits['    static int system_peer = -1;\n'] = '''    if (s->exmcu_bridge_fd >= 0) {
        z50_exmcu_bridge_send(s, tx);
        z50_exmcu_irq(s);
        return;
    }
    static int system_peer = -1;
'''
            edits['#include "system/runstate.h"\n'] = '''#include "system/runstate.h"
#include "qemu/sockets.h"
'''
            # Opt-in NOR model for the persistent 128 KiB below the payload
            # (Z50_NOR_FLASH=1), limited to the protocol of the stock driver
            # copied ROM 0x11e0f040 -> RAM 0xc29e0000: autoselect (aa/55/90,
            # reads words 0,1,0xe,0xf), CFI query (0x98 at word 0x55; reads
            # 0x27 size, 0x2a buffer, 0x2f/0x30 region-1 block), write-buffer
            # program (aa/55, 0x25 at sector, count-1, words, 0x29), sector
            # erase (aa/55/80/aa/55/30) and reset (0xf0). Programming only
            # clears bits; completion is instant, so DQ7 polling reads final
            # data. IDs/CFI describe a 64 MiB x16 part with 128 KiB sectors
            # (the absent region is then exactly one sector); all are logged
            # hypotheses. Any other cycle stops as before.
            edits['    MemoryRegion main_rom;\n']='''    MemoryRegion main_rom;
    uint32_t tg_retained[0x10000 / 4]; /* opt-in read-back, per machine */
    bool nor_enabled;
    unsigned nor_cycle, nor_mode, nor_count, nor_received;
    uint32_t nor_sector, nor_programs, nor_erases;
    uint16_t nor_buffer[256];
    uint32_t nor_buffer_addr[256];
    uint8_t *nor;           /* 64 MiB chip image; payload window unused */
'''
            edits['static uint64_t z50_unknown_read(void *opaque, hwaddr addr, unsigned size)\n']='''enum { Z50_NOR_ARRAY, Z50_NOR_AUTOSELECT, Z50_NOR_CFI, Z50_NOR_ERASE_SETUP,
       Z50_NOR_BUFFER_COUNT, Z50_NOR_BUFFER_DATA, Z50_NOR_BUFFER_CONFIRM };

static uint16_t z50_nor_query(unsigned mode, unsigned word)
{
    if (mode == Z50_NOR_AUTOSELECT) {
        /* Hypothesis: AMD-compatible 512 Mbit (S29GL512-class) identifiers. */
        switch (word) { case 0: return 0x0001; case 1: return 0x227e;
                        case 0xe: return 0x2223; case 0xf: return 0x2201; default: return 0; }
    }
    static const uint8_t cfi[] = {
        [0x10] = 'Q', [0x11] = 'R', [0x12] = 'Y', [0x13] = 0x02, [0x15] = 0x40,
        [0x27] = 0x1a,                 /* 2^26 = 64 MiB */
        [0x28] = 0x02, [0x2a] = 0x05,  /* x8/x16, 32-byte write buffer */
        [0x2c] = 0x01, [0x2d] = 0xff, [0x2e] = 0x01, [0x2f] = 0x00, [0x30] = 0x02, /* 512 x 128 KiB */
    };
    return word < sizeof(cfi) ? cfi[word] : 0;
}

static bool z50_nor_access(Z50LabState *s, hwaddr addr, unsigned size, bool write, uint64_t *value)
{
    if (!s->nor_enabled || addr < 0x10000000 || addr + size > 0x14000000 ||
        (addr + size > 0x10020000 && addr < 0x12020000)) { return false; }
    unsigned off = addr - 0x10000000, word = off >> 1;
    if (!write) {
        uint64_t v = 0;
        if (s->nor_mode == Z50_NOR_AUTOSELECT || s->nor_mode == Z50_NOR_CFI) {
            v = z50_nor_query(s->nor_mode, word);
        } else {
            for (unsigned i = 0; i < size; i++) { v |= (uint64_t)s->nor[off + i] << (8 * i); }
        }
        *value = v;
        return true;
    }
    uint32_t data = *value & 0xffff;
    if (size != 2) { goto unmodeled; }
    switch (s->nor_mode) {
    case Z50_NOR_BUFFER_COUNT:
        if (data > 15) { goto unmodeled; }  /* 32-byte buffer hypothesis */
        s->nor_count = data + 1; s->nor_received = 0; s->nor_mode = Z50_NOR_BUFFER_DATA;
        return true;
    case Z50_NOR_BUFFER_DATA:
        if ((off & ~0x1ffffU) != s->nor_sector) { goto unmodeled; }
        s->nor_buffer_addr[s->nor_received] = off; s->nor_buffer[s->nor_received] = data;
        if (++s->nor_received == s->nor_count) { s->nor_mode = Z50_NOR_BUFFER_CONFIRM; }
        return true;
    case Z50_NOR_BUFFER_CONFIRM:
        if (data != 0x29 || (off & ~0x1ffffU) != s->nor_sector) { goto unmodeled; }
        for (unsigned i = 0; i < s->nor_count; i++) {
            unsigned o = s->nor_buffer_addr[i];
            stw_le_p(s->nor + o, lduw_le_p(s->nor + o) & s->nor_buffer[i]);
        }
        s->nor_programs++;
        fprintf(stderr, "Z50_NOR_PROGRAM addr=0x%08x words=%u first=0x%04x n=%u buffer_hypothesis=1\\n",
                0x10000000 + s->nor_buffer_addr[0], s->nor_count, s->nor_buffer[0], s->nor_programs);
        s->nor_mode = Z50_NOR_ARRAY; s->nor_cycle = 0;
        return true;
    default:
        break;
    }
    if (data == 0xf0) { s->nor_mode = Z50_NOR_ARRAY; s->nor_cycle = 0; return true; }
    if (data == 0x98 && word == 0x55 && s->nor_cycle == 0) { s->nor_mode = Z50_NOR_CFI; return true; }
    if (s->nor_cycle == 0 && word == 0x555 && data == 0xaa) { s->nor_cycle = 1; return true; }
    if (s->nor_cycle == 1 && word == 0x2aa && data == 0x55) { s->nor_cycle = 2; return true; }
    if (s->nor_cycle == 2) {
        s->nor_cycle = 0;
        if (word == 0x555 && data == 0x90) { s->nor_mode = Z50_NOR_AUTOSELECT; return true; }
        if (word == 0x555 && data == 0x80 && s->nor_mode == Z50_NOR_ARRAY) { s->nor_mode = Z50_NOR_ERASE_SETUP; return true; }
        if (data == 0x25 && s->nor_mode == Z50_NOR_ARRAY) {
            s->nor_sector = off & ~0x1ffffU; s->nor_mode = Z50_NOR_BUFFER_COUNT; return true;
        }
        if (data == 0x30 && s->nor_mode == Z50_NOR_ERASE_SETUP) {
            unsigned sector = off & ~0x1ffffU;
            memset(s->nor + sector, 0xff, 0x20000);
            s->nor_mode = Z50_NOR_ARRAY; s->nor_erases++;
            fprintf(stderr, "Z50_NOR_ERASE sector=0x%08x size=0x20000 sector_size_hypothesis=1 n=%u\\n",
                    0x10000000 + sector, s->nor_erases);
            return true;
        }
    }
unmodeled:
    s->nor_cycle = 0; s->nor_mode = Z50_NOR_ARRAY;
    z50_unknown_access(s, addr, size, write, *value);
    return true;
}

static uint64_t z50_unknown_read(void *opaque, hwaddr addr, unsigned size)
'''
            edits['    if (z50_exmcu_access(s, addr, size, false, &fill_value)) { return fill_value; }\n']='''    if (z50_exmcu_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_nor_access(s, addr, size, false, &fill_value)) { return fill_value; }
'''
            edits['    if (z50_exmcu_access(s, addr, size, true, &value)) { return; }\n']='''    if (z50_exmcu_access(s, addr, size, true, &value)) { return; }
    if (z50_nor_access(s, addr, size, true, &value)) { return; }
'''
            edits['        memset(buf, 0xff, prefix);\n']='''        if (s->nor_enabled && prefix) { memcpy(buf, s->nor + (src - 0x10000000), prefix); }
            else { memset(buf, 0xff, prefix); }
'''
            # S160: the native NVRAM loader uses the same DMA for calibration
            # partitions above the EG ROM mapping, e.g. 13e80000 -> caf7ed80.
            # Only expose the backing store when the NOR model is enabled.
            edits['                             z50_copy_ram_range(r[1], len);'] = '''                             z50_copy_ram_range(r[1], len) ||
                             (s->nor_enabled && !s->nor_mode && r[1] >= 0x12220000 &&
                              (uint64_t)r[1] + len <= 0x14000000);'''
            edits['        if (prefix < len) { cpu_physical_memory_read(src + prefix, buf + prefix, len - prefix); }'] = '''        if (s->copy_fill_model && r[3] == 0x30f04) {
            uint8_t pat[4] = {0};
            cpu_physical_memory_read(src, pat, sizeof(pat));
            if (pat[0] == pat[1] && pat[1] == pat[2] && pat[2] == pat[3]) {
                memset(buf, pat[0], len);
            } else {
                for (uint32_t k = 0; k < len; k++) { buf[k] = pat[k & 3u]; }
            }
        } else if (s->nor_enabled && src >= 0x12220000 &&
            (uint64_t)src + len <= 0x14000000) {
            memcpy(buf, s->nor + (src - 0x10000000), len);
        } else if (prefix < len) {
            cpu_physical_memory_read(src + prefix, buf + prefix, len - prefix);
        }'''
            edits['            if (r[3] != 0x30f00 || r[4] != 0x30f00 || r[5] != 0 ||\n'
                  '                !source_ok || !z50_copy_ram_range(r[2], len)) {'] = '''            bool fixed_fill = s->copy_fill_model && r[3] == 0x30f04 && r[4] == 0x30f00 && r[5] == 0 &&
                              ((r[1] >= 0x04000000 && r[1] <= 0x0400fffc) || z50_copy_ram_range(r[1], 4));
            if ((!fixed_fill && (r[3] != 0x30f00 || r[4] != 0x30f00 || r[5] != 0 || !source_ok)) ||
                !z50_copy_ram_range(r[2], len)) {'''
            edits['        s->copy_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_copy_complete, s);\n']='''        s->copy_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_copy_complete, s);
        s->nor_enabled = getenv("Z50_NOR_FLASH") != NULL;
        if (s->nor_enabled) { s->nor = g_malloc(0x4000000); memset(s->nor, 0xff, 0x4000000); }
        if (s->nor_enabled) {
            fprintf(stderr, "Z50_NOR_HYPOTHESIS range=0x10000000-0x1001ffff,0x12020000-0x13ffffff initial=erased_ff amd_x16 ids=0001/227e/2223/2201 size=64MiB sector=0x20000 buffer=32B instant_completion=1\\n");
            /* S159 Z50_NOR_IMAGE = "hexaddr:path;..." preloads NVRAM partitions
             * (storage table 0xc1888eec: NOR base, region size) into the chip
             * image, only inside the modeled ranges. The files are caller data
             * (tools/build_nor_partitions.py: records rebuilt from camera RAM
             * copies of loaded items), logged with their size; the firmware's own
             * loader 0x1009b5d8 decides whether it accepts them. */
            const char *images = getenv("Z50_NOR_IMAGE");
            while (images && *images) {
                char item[1024];
                size_t n = strcspn(images, ";");
                snprintf(item, sizeof(item), "%.*s", (int)MIN(n, sizeof(item) - 1), images);
                images += n + (images[n] == ';');
                char *colon = strchr(item, ':');
                if (!colon) { fprintf(stderr, "Z50_NOR_IMAGE_REJECT reason=format\\n"); continue; }
                *colon = 0;
                uint64_t base = g_ascii_strtoull(item, NULL, 16);
                gchar *contents = NULL;
                gsize length = 0;
                if (!g_file_get_contents(colon + 1, &contents, &length, NULL)) {
                    fprintf(stderr, "Z50_NOR_IMAGE_REJECT reason=read path=%s\\n", colon + 1);
                    continue;
                }
                if (base < 0x12020000 || base + length > 0x14000000) {
                    fprintf(stderr, "Z50_NOR_IMAGE_REJECT reason=range base=0x%08" PRIx64 " length=0x%zx\\n",
                            base, (size_t)length);
                } else {
                    memcpy(s->nor + (base - 0x10000000), contents, length);
                    fprintf(stderr, "Z50_NOR_IMAGE base=0x%08" PRIx64 " length=0x%zx supplied=1\\n",
                            base, (size_t)length);
                }
                g_free(contents);
            }
        }
'''
            # S161 LCD unit enable (mv10 docs/24). Stock 0x10266928(ctx, mask) writes 1 to
            # 0x2014N000 + ctx[4] (mask bit 0 -> N=0, bit 1 -> 2, bit 2 -> 3, bit 3 -> 1) when the
            # display service starts its units; 0x1024104c only writes 0 at init. With mask 0 the
            # first start (pc 0x10266936, 0x20144000 = 1, S159 boot-health run) was an unmodeled
            # write that paused the VM. Bit 0 is kept as a retained enable; no scanout timing,
            # completion or IRQ is implied by it. 0x1026729c reads the +0x1000 enable back, so the
            # entries are readable (retained), not write-only.
            edits['''        { 0x20140000, 0, true }, { 0x20144000, 0, true },
        { 0x20142000, 0, true }, { 0x20146000, 0, true },
        { 0x20143000, 0, true }, { 0x20147000, 0, true }, /* 1024104c */
        { 0x20141000, 0, true }, { 0x20145000, 0, true },
''']='''        /* S161: bit 0 = unit enable, 1024104c clears, 10266928 sets,
         * 1026729c reads +0x1000 back (unit running?), so not write-only. */
        { 0x20140000, 1 }, { 0x20144000, 1 },
        { 0x20142000, 1 }, { 0x20146000, 1 },
        { 0x20143000, 1 }, { 0x20147000, 1 }, /* 1024104c, 10266928 */
        { 0x20141000, 1 }, { 0x20145000, 1 },
'''
            for old,new in edits.items():
                assert text.count(old)==1,old[:60]
                text=text.replace(old,new)
            # Observe at the transaction boundary AFTER device dispatch. Never
            # move z50_capture_trace_access: it supplies legacy register replies.
            # The observer receives values by value and cannot change the reply,
            # handler priority, guest memory, IRQs, or debug_rejected.
            marker = '/* MMIO callbacks hold the BQL, so the per-transaction diagnostic flag is serial. */'
            observer = r'''/* Passive transaction observer: no device semantics. */
static void z50_capture_observe(Z50LabState *s, hwaddr addr, unsigned size,
                                bool write, uint64_t value)
{
    static int enabled = -1;
    static uint64_t sequence;
    static uint64_t limit = 1000000;
    if (enabled < 0) {
        const char *option = getenv("Z50_CAPTURE_OBSERVE");
        enabled = option && !strcmp(option, "1");
        if (option && !strcmp(option, "h264")) { enabled = 2; }
        if (enabled) {
            const char *cap = getenv("Z50_CAPTURE_OBSERVE_LIMIT");
            if (cap) {
                char *end;
                uint64_t n = g_ascii_strtoull(cap, &end, 10);
                if (!*cap || *end || n < 1 || n > 10000000) {
                    error_report("Z50_CAPTURE_OBSERVE_LIMIT must be 1..10000000");
                    exit(1);
                }
                limit = n;
            }
            fprintf(stderr, "Z50_CAPTURE_OBSERVER passive=1 final_values=1 limit=%" PRIu64 "\n", limit);
        }
    }
    if (!enabled || (enabled == 2 && (addr < 0x24070000 || addr >= 0x24071000))) { return; }
    bool capture = (addr >= 0x20000000 && addr < 0x20080000) ||
                   (addr >= 0x24000000 && addr < 0x24080000) ||
                   (addr >= 0x20100000 && addr < 0x20110000) ||
                   (addr >= 0x20380000 && addr < 0x203d0000);
    bool sensor = (addr >= 0x2c0a0600 && addr < 0x2c0a0700) ||
                  (addr >= 0x2c0a0800 && addr < 0x2c0a0900) ||
                  (addr >= 0x2c080000 && addr < 0x2c081000);
    if (!capture && !sensor) { return; }
    if (sequence >= limit) {
        if (sequence == limit) {
            fprintf(stderr, "Z50_CAPTURE_OBSERVER_TRUNCATED limit=%" PRIu64 "\n", limit);
            sequence++;
        }
        return;
    }
    fprintf(stderr, "Z50_CAPTURE_OBSERVE %c 0x%08x size=%u value=0x%08" PRIx64
            " pc=0x%08x lr=0x%08x cpu=%d seq=%" PRIu64 " ns=%" PRId64 " rejected=%d\n",
            write ? 'W' : 'R', (unsigned)addr, size, value,
            current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0,
            current_cpu ? ARM_CPU(current_cpu)->env.regs[14] : 0,
            current_cpu ? current_cpu->cpu_index : -1, ++sequence,
            qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), s->debug_rejected);
}

'''
            assert text.count(marker) == 1
            text = text.replace(marker, observer + marker)
            for call, observation in (
                ('    *value = z50_unknown_read(s, addr, size);',
                 '    z50_capture_observe(s, addr, size, false, *value);'),
                ('    z50_unknown_write(s, addr, value, size);',
                 '    z50_tg_retain_write(s, addr, size, value);\n'
                 '    z50_capture_observe(s, addr, size, true, value);'),
            ):
                assert text.count(call) == 1
                text = text.replace(call, call + '\n' + observation)
            # Opt-in SDES receive-channel model ported from WonderLantern z6-qemu
            # (Z6 C3.80, same EXPEED 6). Z50 LV writes the same registers: mode
            # request 0x20065504 bits14..15 (0x8000 = mode 2, writer 0x100d99e2,
            # homolog of Z6 100cdc54), input config 0x20065400 RMW (0x100d99a6),
            # sequence enable 0x2006550c = 0xf3 (0x100d9d52). z6: IRQ87 callback
            # acknowledges mode 2 with status 0x40000 and mode 0 with 0x400; the
            # sequence end (status bit 1, IRQ92) follows the first written RAW
            # batch. Command completion only: no frames are synthesized here.
            # Default (Z50_SDES_MODEL unset) keeps the old unmodeled behaviour.
            for old, new in (
                ('    MemoryRegion main_rom;\n',
                 '    MemoryRegion main_rom;\n'
                 '    bool sdes_model; /* Z50_SDES_MODEL=1, opt-in */\n'
                 '    uint32_t sdes_mode_regs[2], sdes_mode_pending, sdes_input_config[2];\n'
                 '    uint32_t sdes_sequence_status, sdes_sequence_enable;\n'
                 '    QEMUTimer *sdes_mode_timer, *sdes_sequence_timer;\n'
                 '    unsigned sdes_mode_retries, sdes_seq_retries;\n'
                 '    bool sdes_armed; /* S112: passive until first real mode request */\n'),
                ('/* SDES configuration; frame status is not inferred from these writes. */\n'
                 'static bool z50_capture_sync_access(Z50LabState *s, hwaddr addr, unsigned size,\n'
                 '                                   bool write, uint64_t *value)\n{\n',
                 r'''/* z6-qemu port: SDES mode command completion on IRQ87 (capture group 1). */
/* S112 A3 readiness gate: assert SDES IRQs only after the firmware registered
 * the handler via tk_def_int (T-Kernel int table: pointer word at 0xc1800024,
 * entry (intno-0x20)*0x10, byte +4 in {1,2} = registered [S FUN_101aeea6]).
 * Until then defer by 1 ms retries; never raise an unregistered line
 * (Z50_SDES_MODEL from boot previously wedged the boot, lv-step44-sdes). */
static bool z50_sdes_int_ready(Z50LabState *s, int intno)
{
    /* Ghidra DAT_c1800024 is a POINTER to the kernel int-table base
     * (0x101aeea8: ldr r4, [pc, #0xc8]; ldr r4, [r4]; add r2, r4, (intno-0x20)*0x10;
     * ldrb r2, [r2, #4] in {1,2}; def_int(86/87/88) is registered by 0x10117444). */
    uint32_t table_base = 0;
    cpu_physical_memory_read(0xc1800024, &table_base, 4);
    bool in_rom = table_base >= 0x10020000u && table_base < 0x12000000u;
    bool in_ram = table_base >= 0xc0000000u && table_base < 0xff000000u;
    if (!in_rom && !in_ram) {
        return false;
    }
    uint8_t kind = 0;
    cpu_physical_memory_read(table_base + (unsigned)(intno - 0x20) * 0x10 + 4, &kind, 1);
    return kind == 1 || kind == 2;
}

static void z50_sdes_mode_complete(void *opaque)
{
    Z50LabState *s = opaque;
    s->sdes_mode_retries = 0;
    /* S113: the Z50 C2.60 op-0 driver path POLLS the request register itself.
     * The completion sampler 0x100d9ab4 reads 0x20065504 while the driver's
     * ~3 ms timeout counter (counter ch7 0x1005b8xx, IRQ 179) runs; a request
     * still reading 0x8000 is reported as driver error 5 -> op abort 0x1b
     * [S113 step45 trace: W 0x20065504=0x8000, counter fires, R still 0x8000].
     * Consume the request (read-back 0) unconditionally and fast; raise IRQ87
     * only when the kernel int table has it registered (S112 gate). */
    uint32_t cause = s->sdes_mode_pending;
    s->sdes_mode_pending = 0;
    s->sdes_mode_regs[1] = 0;   /* accepted: no pending request bits remain */
    if (z50_sdes_int_ready(s, 87)) {
        s->capture_irq_status[1] |= cause;
        z50_capture_irq(s, 1);
        fprintf(stderr, "Z50_SDES_MODE_COMPLETE irq87_status=%x new_frames=0\n", cause);
    } else {
        fprintf(stderr, "Z50_SDES_MODE_COMPLETE_CONSUMED int87_unregistered cause=%x poll_semantics_hypothesis=1\n", cause);
    }
}

static void z50_sdes_sequence_irq(Z50LabState *s)
{
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 92 - 32),
                 (s->sdes_sequence_status & s->sdes_sequence_enable) != 0);
}

/* Sequence end after the first submitted RAW batch was written (z6 timing
 * hypothesis, not the physical sensor's line counters). */
static void z50_sdes_sequence_complete(void *opaque)
{
    Z50LabState *s = opaque;
    if (!s->capture_ingress_done || !s->capture_control[2]) { return; }
    if (!z50_sdes_int_ready(s, 92)) {
        if (++s->sdes_seq_retries < 500) {
            timer_mod(s->sdes_sequence_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
            return;
        }
        fprintf(stderr, "Z50_SDES_SEQUENCE_GAVE_UP int92_unregistered_after_500ms hypothesis=1\n");
        s->sdes_seq_retries = 0;
        return;
    }
    s->sdes_seq_retries = 0;
    s->sdes_sequence_status |= 2;
    z50_sdes_sequence_irq(s);
    fprintf(stderr, "Z50_SDES_SEQUENCE_END status=2 raw_batch_written=1 physical_timing_verified=0\n");
}

static bool z50_sdes_access(Z50LabState *s, hwaddr addr, unsigned size, bool write, uint64_t *value)
{
    if (!s->sdes_model || size != 4) { return false; }
    /* S112 A3: until the first real mode request (bank-1 write, mode 0/2,
     * test armed) the model is fully passive - reads/writes fall through to
     * the default unmodeled path. Intercepting SDES register reads from boot
     * wedged the guest at pc 0x1005a2xx before any request (lv-step44-sdes). */
    if (!s->sdes_armed) {
        unsigned boot_mode = write && addr == 0x20065504 ? ((*value >> 14) & 3) : 0xff;
        if (!((s->capture_periodic_test || s->v6.frame_model) && (boot_mode == 0 || boot_mode == 2))) {
            return false;
        }
        s->sdes_armed = true;
        fprintf(stderr, "Z50_SDES_ARMED at mode request\n");
    }
    if (addr == 0x20065000 || addr == 0x20065400) {
        uint32_t *reg = &s->sdes_input_config[addr == 0x20065400];
        if (write) { *reg = *value; } else { *value = *reg; }
        return true;
    }
    if (addr == 0x20065508 || addr == 0x2006550c) {
        uint32_t *reg = addr == 0x20065508 ? &s->sdes_sequence_status : &s->sdes_sequence_enable;
        if (!write) { *value = *reg; return true; }
        if (addr == 0x20065508) { *reg &= ~(uint32_t)*value; } else { *reg = *value; }
        z50_sdes_sequence_irq(s);
        return true;
    }
    if (addr == 0x20065104 || addr == 0x20065504) {
        unsigned bank = addr == 0x20065504;
        if (!write) { *value = s->sdes_mode_regs[bank]; return true; }
        s->sdes_mode_regs[bank] = *value;
        unsigned mode = (*value >> 14) & 3;
        if (bank && s->capture_periodic_test && (mode == 0 || mode == 2)) {
            s->sdes_mode_pending |= mode == 2 ? 0x40000 : 0x400;
            s->sdes_mode_retries = 0;
            /* S113: consume within ~100 us - the driver timeout counter
             * (counter ch7, ~3 ms) must not fire with the request pending. */
            timer_mod(s->sdes_mode_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000);
        }
        fprintf(stderr, "Z50_SDES_MODE_REQUEST bank=%u mode=%u value=%x\n", bank, mode, (uint32_t)*value);
        return true;
    }
    return false;
}

/* SDES configuration; frame status is not inferred from these writes. */
static bool z50_capture_sync_access(Z50LabState *s, hwaddr addr, unsigned size,
                                   bool write, uint64_t *value)
{
    if (z50_sdes_access(s, addr, size, write, value)) {
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
'''),
                ('        z50_capture_rgb_statistics(s);\n        s->capture_ingress_done = true;\n    }\n',
                 '        z50_capture_rgb_statistics(s);\n'
                 '        bool sequence_first_raw = !s->capture_ingress_done;\n'
                 '        s->capture_ingress_done = true;\n'
                 '        if (s->sdes_model && sequence_first_raw) {\n'
                 '            timer_mod(s->sdes_sequence_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 2000000);\n'
                 '        }\n    }\n'),
                ('        timer_del(s->capture_test_timer);\n        timer_del(s->capture_periodic_test_timer);\n',
                 '        timer_del(s->capture_test_timer);\n        timer_del(s->capture_periodic_test_timer);\n'
                 '        if (s->sdes_model) { timer_del(s->sdes_sequence_timer); }\n'),
                ('        s->capture_periodic_test_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_capture_periodic_test, s);\n',
                 '        s->capture_periodic_test_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_capture_periodic_test, s);\n'
                 '        s->sdes_model = g_strcmp0(getenv("Z50_SDES_MODEL"), "1") == 0;\n'
                 '        s->sdes_mode_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_sdes_mode_complete, s);\n'
                 '        s->sdes_sequence_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_sdes_sequence_complete, s);\n'
                 '        if (s->sdes_model) {\n'
                 '            fprintf(stderr, "Z50_SDES_MODEL source=z6-qemu mode_ack=irq87 sequence_end=irq92 frames=0 hypothesis=1\\n");\n'
                 '        }\n'),
            ):
                assert text.count(old) == 1, old[:70]
                text = text.replace(old, new)
            text=text.replace('Wrong Z50 C1.20 main fingerprint','Wrong Z50 C2.60 main fingerprint')
            text=text.replace('    s->boot_profile = boot_profile;',
                '    fprintf(stderr, "Z50_PORT shared_devices_from_z30=1 z50_platform_validated=0 video_encoding=0\\n");\n    s->boot_profile = boot_profile;')
            # Opt-in TZ-v6 functional hardware models (T1-T7) in nikon-z50-v6-models.h:
            # sensor channel 8 (0x2c0a0800), TG/RAW frame generator, ISP vertical
            # polyphase resizer (0x20069d00..0x20069efc), H.264 codec (0x24070000),
            # 2D GUI fill (0x20070010), and CP15 c7 cache/DMA coherency tracker.
            for old_v6, new_v6 in (
                ('#include "nikon-z50-isp-pixels.h"\n',
                 '#include "nikon-z50-isp-pixels.h"\n#include "nikon-z50-v6-models.h"\n'),
                ('    MemoryRegion main_rom;\n',
                 '    MemoryRegion main_rom;\n    Z50V6Models v6;\n'),
                # S116 port (Fly-beep-256/z62_qemu, GPL-2+): Virtual Bus-Wait.
                # The CPU subtype installs TCGCPUOps.before_mmio (QEMU source
                # patch below); enabled only via Z50_BUS_WAIT=1, so default
                # runs keep the plain cortex-a15 and byte-identical traces.
                ('#include "nikon-z50-isp-pixels.h"\n#include "nikon-z50-v6-models.h"\n',
                 '#include "nikon-z50-isp-pixels.h"\n#include "nikon-z50-v6-models.h"\n#include "nikon-z50-mipu-lut.h"\n'
                 '#ifndef Z50_NO_BUS_WAIT\n'
                 '/* Virtual Bus-Wait port (GPL-2+, Fly-beep-256/z62_qemu): needs\n'
                 ' * QEMU-internal CPU types. Standalone host harnesses compile this\n'
                 ' * file against API stubs and define Z50_NO_BUS_WAIT. */\n'
                 '#include "nikon-z50-bus-wait.h"\n'
                 '#endif\n'),
                ('static void z50_exmcu_irq(Z50LabState *s)\n',
                 'static Z50LabState *z50_bus_wait_state;\n'
                 '/* Bits of the EXMCU GPIO block that armed models actually drive.\n'
                 ' * The bus-wait hook freezes a polling core only when the needed\n'
                 ' * bits have no model behind them (nothing is ever fabricated). */\n'
                 'static uint32_t z50_exmcu_known_mask(hwaddr pa)\n'
                 '{\n'
                 '    Z50LabState *s = z50_bus_wait_state;\n'
                 '    uint32_t known = 0;\n'
                 '    if (!s) { return 0; }\n'
                 '    if (pa == 0x04282014) {\n'
                 '        if (getenv("Z50_EXMCU_SERIAL_IDLE_TEST")) { known |= 0x40; }\n'
                 '        if (s->exmcu_capture_sync_test) { known |= 0x80; }\n'
                 '        /* The SYSTEM peer drives the GPIO world at runtime. */\n'
                 '        if (getenv("Z50_EXMCU_SYSTEM")) { known |= 0xc0; }\n'
                 '    }\n'
                 '    return known;\n'
                 '}\n\n'
                 'static void z50_exmcu_irq(Z50LabState *s)\n'),
                ('    MemoryRegion *sysmem = get_system_memory();\n'
                 '    for (unsigned n = 0; n < machine->smp.cpus; n++) {\n',
                 '    z50_bus_wait_state = s;\n'
                 '#ifndef Z50_NO_BUS_WAIT\n'
                 '    {\n'
                 '        const char *bw = getenv("Z50_BUS_WAIT");\n'
                 '        const char *ms = getenv("Z50_BUS_WAIT_MS");\n'
                 '        if (bw && strcmp(bw, "1") == 0) {\n'
                 '            machine->cpu_type = TYPE_Z50_BUS_WAIT_CPU;\n'
                 '            z50_bus_wait_enabled = true;\n'
                 '            z50_bus_wait_deadline_ms =\n'
                 '                ms ? g_ascii_strtoll(ms, NULL, 10) : 5000;\n'
                 '            fprintf(stderr, "Z50_BUS_WAIT enabled=1 deadline_ms=%" PRId64\n'
                 '                    " regs=04282014,04282018 source=z62_qemu_port hypothesis=1\\n",\n'
                 '                    z50_bus_wait_deadline_ms);\n'
                 '        }\n'
                 '    }\n'
                 '#endif\n'
                 '    MemoryRegion *sysmem = get_system_memory();\n'
                 '    for (unsigned n = 0; n < machine->smp.cpus; n++) {\n'),
                # S110 Р В Р’В Р вЂ™Р’В Р В РІР‚в„ўР вЂ™Р’В Р В Р’В Р Р†Р вЂљРІвЂћСћР В РІР‚в„ўР вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В Р вЂ Р В РІР‚С™Р Р†РІР‚С›РЎС›Р В Р’В Р Р†Р вЂљРІвЂћСћР В РІР‚в„ўР вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В РІР‚в„ўР вЂ™Р’В Р В Р’В Р В РІР‚В Р В Р’В Р Р†Р вЂљРЎв„ўР В Р вЂ Р Р†Р вЂљРЎвЂєР РЋРЎвЂєР В Р’В Р вЂ™Р’В Р В Р вЂ Р В РІР‚С™Р Р†РІР‚С›РЎС›Р В Р’В Р Р†Р вЂљРІвЂћСћР В РІР‚в„ўР вЂ™Р’В­Р В Р’В Р вЂ™Р’В Р В РІР‚в„ўР вЂ™Р’В Р В Р’В Р Р†Р вЂљРІвЂћСћР В РІР‚в„ўР вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В Р вЂ Р В РІР‚С™Р Р†РІР‚С›РЎС›Р В Р’В Р Р†Р вЂљРІвЂћСћР В РІР‚в„ўР вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В РІР‚в„ўР вЂ™Р’В Р В Р’В Р вЂ™Р’В Р В Р’В Р Р†Р вЂљРІвЂћвЂ“Р В Р’В Р вЂ™Р’В Р В Р’В Р В РІР‚в„–Р В Р’В Р В РІР‚В Р В Р вЂ Р В РІР‚С™Р РЋРІР‚С”Р В Р Р‹Р РЋРІР‚С”-1 (T10): dispatch the 0x2016/0x2017f8 input-block model
                # FIRST in both MMIO chains so its byte banks take priority when
                # Z50_2016_MODEL=1; disabled it returns false at once (no change).
                ('static uint64_t z50_unknown_read(void *opaque, hwaddr addr, unsigned size)\n'
                 '{\n'
                 '    Z50LabState *s = opaque;\n'
                 '    int index = z50_early_index(addr);\n'
                 '    uint64_t fill_value = 0;\n',
                 'static void z50_2016_irq_update(Z50LabState *s)\n'
                 '{\n'
                 '    /* S111 F1/F2: reflect the T10 0x2016-block model line level onto\n'
                 '     * the A15MPCORE GIC (INTID registered by the firmware itself via\n'
                 '     tk_def_int in FUN_102690b8; both 132/133 stay kernel-enabled).\n'
                 '     * No-op unless Z50_2016_MODEL=1 and Z50_2016_IRQ=<intid> are set. */\n'
                 '    int level = z50_v6_input2016_irq_level(&s->v6);\n'
                 '    if (level >= 0 && s->priv) {\n'
                 '        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv),\n'
                 '                                      s->v6.in2016_irq_id - 32), level);\n'
                 '    }\n'
                 '}\n'
                 'static uint64_t z50_unknown_read(void *opaque, hwaddr addr, unsigned size)\n'
                 '{\n'
                 '    Z50LabState *s = opaque;\n'
                 '    int index = z50_early_index(addr);\n'
                 '    uint64_t fill_value = 0;\n'
                 '    if (z50_iip_direct_access(s, addr, size, false, &fill_value)) { return fill_value; }\n'
                 '    if (z50_v6_input2016_access(&s->v6, addr, size, false, &fill_value)) '
                 '{ z50_2016_irq_update(s); return fill_value; }\n'),
                ('static void z50_unknown_write(void *opaque, hwaddr addr, uint64_t value, unsigned size)\n'
                 '{\n'
                 '    Z50LabState *s = opaque;\n',
                 'static void z50_unknown_write(void *opaque, hwaddr addr, uint64_t value, unsigned size)\n'
                 '{\n'
                 '    Z50LabState *s = opaque;\n'
                 '    if (z50_iip_direct_access(s, addr, size, true, &value)) { return; }\n'
                 '    if (s->iip_video && size == 4 && !(addr & 3) && addr >= 0x20100400 && addr < 0x20100800) {\n'
                 '        z50_iip_video_window(s, addr, value);\n'
                 '    } else if (s->iip_video && size == 4 && addr >= 0x20100800 && addr < 0x20100ea0 && (addr & 31) == 16) {\n'
                 '        s->iip_video->lists[(addr - 0x20100800) >> 5] = value;\n'
                 '    }\n'
                 '    z50_mipu_lut_observe_write(&s->mipu_lut, (uint32_t)addr, (uint32_t)value, size);\n'
                 '    if (z50_v6_input2016_access(&s->v6, addr, size, true, &value)) '
                 '{ z50_2016_irq_update(s); return; }\n'),
                ('static void z50_image_raw_irq(Z50LabState *s);\n',
                 'static void z50_image_raw_irq(Z50LabState *s);\nstatic bool z50_copy_ram_range(uint32_t addr, uint64_t len);\n'),
                ('            uint64_t end = (uint64_t)base + (uint64_t)rows * stride;\n',
                 '            uint64_t end = (uint64_t)base + (uint64_t)rows * stride; (void)end;\n'),
                ('        s->tg_retained[(addr - 0x20060000) / 4] = (uint32_t)value;\n',
                 '        s->tg_retained[(addr - 0x20060000) / 4] = (uint32_t)value;\n'),
                ('    /* Early SDES/RAW handlers used to bypass the separate read-back array.\n',
                 '    if (size == 4 && !(addr & 3) && !s->faulted && !s->debug_rejected) {\n'
                 '        z50_v6_tg_write(&s->v6, addr, (uint32_t)value);\n'
                 '        z50_v6_raw_reg_write(&s->v6, addr, (uint32_t)value);\n'
                 '    }\n'
                 '    /* Early SDES/RAW handlers used to bypass the separate read-back array.\n'),
                ('    if (!ok || size != 4 || (addr & 3)) { return false; }\n',
                 '    if (!ok || size != 4 || (addr & 3)) { return false; }\n'
                 '    /* Configuration readback is independent of frame generation.\n'
                 '     * Only the identified TG register bank is handled here. */\n'
                 '    if (!write && addr >= 0x20061200 && addr < 0x20061280) {\n'
                 '        *value = s->v6.tg_regs[(addr - 0x20061200) / 4];\n'
                 '        return true;\n'
                 '    }\n'
                 '    if (!write && (addr == 0x20068508 || addr == 0x2006850c)) {\n'
                 '        *value = addr == 0x20068508 ? s->v6.raw_win_xy : s->v6.raw_win_wh;\n'
                 '        return true;\n'
                 '    }\n'),
                ('static bool z50_h264_trace_access(hwaddr addr, unsigned size, bool write, uint64_t *value)\n{\n',
                 '#include "nikon-z50-iip-video.h"\n'
                 '#include "nikon-z50-m3-ipcu.h"\n'
                 '#include "nikon-z50-h264.h"\n\n'
                 '#include "nikon-z50-jpeg.h"\n\n'
                 r'''/* WI C2.60 10110750/8c acknowledge MIPU status at +24, IRQ100/99.
 * 100ac348 tests 0x1000 and signals the waiter at 100b1046.
 * Compare abaeyens/qemu-expeed 663416a expeed6_mipu.c:374-453.
 * Experimental timing only. No pixel transfers or guest RAM updates. */
static void z50_imp_update(Z50LabState *s, unsigned unit)
{
    uint32_t *r = s->v6.imp[unit].regs;
    bool pending = (r[0x24/4] & r[0x20/4]) != 0;
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 99 + unit - 32), pending);
}

static bool z50_imp_stream_access(Z50LabState *s, hwaddr addr, unsigned size,
                                  bool write, uint64_t *value)
{
    if (!s->imp_stream || !s->v6.imp_model || size != 4 || (addr & 3) ||
        addr < Z50_IMP_BASE || addr >= Z50_IMP_BASE + Z50_IMP_UNITS * Z50_IMP_STRIDE) {
        return false;
    }
    unsigned unit = z50_v6_imp_index(addr);
    unsigned off = addr - Z50_IMP_BASE - unit * Z50_IMP_STRIDE;
    uint32_t *r = s->v6.imp[unit].regs;
    if (off != 0x24 && off != 0x20 && off != 8 && off != 12 && off != 0x84 && off != 0) {
        return false;
    }
    if (!write) {
        *value = r[off / 4];
        return true;
    }
    if (off == 0x24) {
        r[9] &= ~(uint32_t)*value;
    } else {
        r[off / 4] = *value;
        /* WI mode 16 arms both IMPs at +84 but issues START and
         * STOP on unit 0 only. Model a linked clock/IRQ pair for
         * this sequence, never merge independently started units. */
        if (s->imp_uhd && !unit && off == 8 && (*value & 1) &&
            !s->imp_active[1] && (r[0x84/4] & 1) &&
            (s->v6.imp[1].regs[0x84/4] & 1)) {
            s->imp_pair = s->imp_active[1] = true;
        }
        if (s->imp_pair && ((!off && *value == 3) || (off == 12 && (*value & 1)) ||
                            (off == 0x84 && !*value) || (unit && off == 8 && (*value & 1)))) {
            s->imp_pair = false;
            if (!unit) {
                uint32_t *peer = s->v6.imp[1].regs;
                s->imp_active[1] = false;
                peer[0x84/4] = 0;
                if (!off) { peer[9] = 0; }
                else { peer[9] |= off == 12 ? 1u : 0x014a0002u; }
                z50_imp_update(s, 1);
            }
        }
        if (!off && *value == 3) {
            s->imp_active[unit] = false;
            r[9] = 0;
        } else if (off == 8 && (*value & 1)) {
            s->imp_active[unit] = true;
        } else if (s->imp_active[unit] && off == 12 && (*value & 1)) {
            s->imp_active[unit] = false;
            r[9] |= 1;
        } else if (s->imp_active[unit] && off == 0x84 && !*value) {
            s->imp_active[unit] = false;
            r[9] |= 0x014a0002;
        }
        if (s->imp_log++ < 80) {
            fprintf(stderr, "Z50_IMP_CTRL unit=%u off=%x value=%x mask=%x active=%d seq=%u\n",
                    unit, off, (unsigned)*value, r[8], s->imp_active[unit], s->ppc_frame_seq);
        }
    }
    z50_imp_update(s, unit);
    return true;
}

/* S191 DAFI control only. WI 101101d8 acknowledges +2c and checks
 * +200 and +8. 100dec90 distinguishes normal completion from abort.
 * Compare A. Baeyens qemu-expeed 663416a expeed6_dafi.c:15-56
 * (GPL-2.0-or-later). The 2 ms delay is approximate. No pixel DMA. */
static void z50_dafi_irq(Z50LabState *s)
{
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 123 - 32),
                 s->dafi_regs[0x2c/4] != 0);
}

/* WI's DAFI callback 100ab678 advances one worker token on bit 24.
 * Keep the continuous job busy until a real stop request. Bit 1 ends
 * the whole job at 100decc6 and must not be sent for each frame. */
static void z50_dafi_tick(Z50LabState *s)
{
    uint32_t *r = s->dafi_regs;
    if (s->dafi_model && (r[2] & 1) && r[0x200/4] &&
        (r[8] & 0x1000000) && (s->frame_scene || s->frame_video)) {
        r[0x2c/4] |= 0x1000000;
        z50_dafi_irq(s);
        if (!(s->ppc_frame_seq % 30)) {
            fprintf(stderr, "Z50_DAFI_FRAME seq=%u bits=1000000 irq=123 pixel_dma=0 hypothesis=1\n",
                    s->ppc_frame_seq);
        }
    }
}

static void z50_dafi_done(void *opaque)
{
    Z50LabState *s = opaque;
    uint32_t *r = s->dafi_regs;
    if (!(r[2] & 1)) { return; }
    uint32_t bits = (r[5] & 1) ? 4 : (r[0x200/4] ? 2 : 0x10000);
    r[2] = r[3] = r[5] = 0;
    r[0x2c/4] |= bits;
    if (s->dafi_log++ < 48) {
        fprintf(stderr, "Z50_DAFI_DONE seq=%u mode=%x bits=%x irq=123 pixel_dma=0 hypothesis=1\n",
                s->ppc_frame_seq, r[0x200/4], bits);
    }
    z50_dafi_irq(s);
}

static bool z50_dafi_access(Z50LabState *s, hwaddr addr, unsigned size,
                            bool write, uint64_t *value)
{
    if (!s->dafi_model || size != 4 || (addr & 3) ||
        addr < 0x20202000 || addr >= 0x20203000) { return false; }
    unsigned off = addr - 0x20202000;
    uint32_t *r = s->dafi_regs;
    if (!write) {
        *value = r[off/4];
    } else if (off == 0x2c) {
        r[off/4] &= ~(uint32_t)*value;
        z50_dafi_irq(s);
    } else {
        r[off/4] = *value;
        if (off == 8 && (*value & 1) && !r[0x200/4]) {
            timer_mod(s->dafi_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 2000000);
        } else if ((off == 12 || off == 0x14) && (*value & 1)) {
            if (r[2] & 1) {
                timer_del(s->dafi_timer);
                z50_dafi_done(s);
            }
            r[off/4] = 0;
        }
        if ((off == 8 || off == 12 || off == 0x14) && s->dafi_log++ < 48) {
            fprintf(stderr, "Z50_DAFI_CTRL seq=%u off=%x value=%x mode=%x mask=%x\n",
                    s->ppc_frame_seq, off, (unsigned)*value, r[0x200/4], r[8]);
        }
    }
    return true;
}

/* S190 SFLT control/IRQ only. WI 10114168 W1C, 100e3222 ->
 * 100ab6f8 posts event 04000000 to the 100b0b42 worker in 25/16.
 * Compare A. Baeyens qemu-expeed 663416a expeed6_sflt.c:15-97
 * (GPL-2.0-or-later). Use the common PPC clock for continuous mode.
 * No filtered pyramid DMA or measured silicon timing is implied. */
static void z50_sflt_signal(Z50LabState *s, uint32_t bits)
{
    uint32_t *status = &s->sflt_regs[0x2c/4];
    *status |= bits;
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 124 - 32), *status != 0);
}

static void z50_sflt_done(void *opaque)
{
    z50_sflt_signal(opaque, 1);
}

static void z50_sflt_tick(Z50LabState *s)
{
    if (s->sflt_running && (s->frame_scene || s->frame_video)) {
        z50_sflt_signal(s, 0x408);
        if (!(s->ppc_frame_seq % 30)) {
            fprintf(stderr, "Z50_SFLT_FRAME seq=%u bits=408 irq=124 pixel_dma=0 hypothesis=1\n",
                    s->ppc_frame_seq);
        }
    }
}

static bool z50_sflt_access(Z50LabState *s, hwaddr addr, unsigned size,
                            bool write, uint64_t *value)
{
    if (!s->sflt_model || size != 4 || (addr & 3) ||
        addr < 0x20203000 || addr >= 0x20204000) { return false; }
    unsigned off = addr - 0x20203000;
    uint32_t *reg = s->sflt_regs + off/4;
    if (!write) {
        *value = *reg;
    } else if (off == 0x2c) {
        *reg &= ~(uint32_t)*value;
        z50_sflt_signal(s, 0);
    } else {
        *reg = *value;
        if (off == 8 && (*reg & 1)) {
            s->sflt_running = false;
        } else if (off == 4 && ((*reg & 1) || s->sflt_running)) {
            s->sflt_running = (*reg & 1) && (s->sflt_regs[0x54/4] & 1);
            if (!s->sflt_running) {
                timer_mod(s->sflt_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 2000000);
            }
        }
        if ((off <= 8 || off == 0x54 || off == 0x20) && s->sflt_log++ < 64) {
            fprintf(stderr, "Z50_SFLT_CTRL seq=%u off=%x value=%x run=%u\n",
                    s->ppc_frame_seq, off, *reg, s->sflt_running);
        }
    }
    return true;
}

static void z50_imp_stream_tick(Z50LabState *s)
{
    if (!s->imp_stream || !s->v6.imp_model || (!s->frame_scene && !s->frame_video)) { return; }
    for (unsigned unit = 0; unit < Z50_IMP_UNITS; ++unit) {
        if (!s->imp_active[unit]) { continue; }
        uint32_t *r = s->v6.imp[unit].regs;
        r[9] |= 0x1000;
        z50_imp_update(s, unit);
        if (!(s->ppc_frame_seq % 30)) {
            fprintf(stderr, "Z50_IMP_FRAME unit=%u seq=%u mask=%x run=%x size=%x pixel_dma=0\n",
                    unit, s->ppc_frame_seq, r[8], r[0x84/4], r[0x48/4]);
        }
    }
}

'''
                 'static bool z50_h264_trace_access(Z50LabState *s, hwaddr addr, unsigned size, bool write, uint64_t *value)\n{\n'
                 '    bool h264_irq = false;\n'
                 '    if (z50_jpeg_access(s, addr, size, write, value)) { return true; }\n'
                 '    if (s->m3 && z50_m3_access(s, addr, size, write, value)) { return true; }\n'
                 '    if (write) {\n'
                 '        z50_mipu_lut_observe_write(&s->mipu_lut, (uint32_t)addr, (uint32_t)*value, size);\n'
                 '    }\n'
                 '    if (z50_h264_mmio_access(s, addr, size, write, value)) {\n'
                 '        return true;\n'
                 '    }\n'
                 '    if (z50_dafi_access(s, addr, size, write, value)) { return true; }\n'
                 '    if (z50_sflt_access(s, addr, size, write, value)) { return true; }\n'
                 '    if (z50_imp_stream_access(s, addr, size, write, value)) { return true; }\n'
                 '    if (z50_v6_imp_access(&s->v6, addr, size, write, value)) {\n'
                 '        return true;\n'
                 '    }\n'
                 '    if (z50_v6_h264_access(&s->v6, addr, size, write, value, &h264_irq)) {\n'
                 '        if (h264_irq && s->priv) {\n'
                 '            qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 110 - 32), 1);\n'
                 '        }\n'
                 '        return true;\n'
                 '    }\n'),
                ('    if (z50_h264_trace_access(addr, size, false, &fill_value)) { return fill_value; }\n',
                 '    if (z50_h264_trace_access(s, addr, size, false, &fill_value)) { return fill_value; }\n'),
                ('    if (z50_h264_trace_access(addr, size, true, &value)) { return; }\n',
                 '    if (z50_h264_trace_access(s, addr, size, true, &value)) { return; }\n'),
                ('        for (unsigned i = 0; i < p->count; i++) {\n'
                 '            fprintf(stderr, "%04x%s", p->fifo[i], i + 1 == p->count ? "\\n" : ",");\n'
                 '        }\n'
                 '    }\n',
                 '        for (unsigned i = 0; i < p->count; i++) {\n'
                 '            fprintf(stderr, "%04x%s", p->fifo[i], i + 1 == p->count ? "\\n" : ",");\n'
                 '        }\n'
                 '    }\n'),
                ('        p->rx_fifo[index] = p->owner->exmcu_test_device && p->channel <= 1 ?\n'
                 '            z50_exmcu_shift(p->owner, p->channel, p->fifo[i]) :\n'
                 '            (UINT64_C(1) << (((p->owner->serial_config[p->channel][0x10 / 4] >> 8) & 31) + 1)) - 1;\n',
                 '        p->rx_fifo[index] = p->owner->exmcu_test_device && p->channel <= 1 ?\n'
                 '            z50_exmcu_shift(p->owner, p->channel, p->fifo[i]) :\n'
                 '            (UINT64_C(1) << (((p->owner->serial_config[p->channel][0x10 / 4] >> 8) & 31) + 1)) - 1;\n'
                 '        if (p->channel == 8) {\n'
                 '            p->rx_fifo[index] = z50_v9_sensor_shift(&p->owner->v6, p->fifo[i] & 255, p->rx_fifo[index]);\n'
                 '        }\n'),
                ('static bool z50_panel_access(Z50LabState *s, hwaddr addr, unsigned size,\n'
                 '                           bool write, uint64_t *value)\n{\n',
                 'static bool z50_panel_access(Z50LabState *s, hwaddr addr, unsigned size,\n'
                 '                           bool write, uint64_t *value)\n{\n'
                 '    /* Channel 8 uses the same TX/RX/status FIFO as the other SPI channels.\n'
                 '     * Parse once at completion; do not shadow +0x14 status with packet data. */\n'),
                ('    if (!s->graphics_profile || size != 4 || (addr & 3) ||\n'
                 '        addr < 0x20068000 || addr >= 0x2006a000) { return false; }\n',
                 '    if (!s->graphics_profile || size != 4 || (addr & 3) ||\n'
                 '        addr < 0x20068000 || addr >= 0x2006a000) { return false; }\n'
                 '    if (z50_v6_isp_resizer_access(&s->v6, addr, size, write, value)) {\n'
                 '        if (write) { s->capture_processing[(addr - 0x20068000) / 4] = *value; }\n'
                 '        z50_mmio_trace(addr, size, write, *value);\n'
                 '        return true;\n'
                 '    }\n'),
                ('''                z50_unknown_access(s, addr, size, true, *value);
                return true;
            }
            for (uint32_t row = 0; row < rows; row++) {
                cpu_physical_memory_write(base + row * stride, zeros, width);''',
                 r'''                /* WI IMPTRAN0: 1008f372 acknowledges bit 4, 101d9dee
                 * signals an error to the waiter at 101da2b4. Complete
                 * invalid address requests as errors, never as writes.
                 * Compare qemu-expeed 663416a expeed6_idmac.c:36-58. */
                if (s->idmac_error_irq && s->graphics_profile && width && rows &&
                    !z50_display_ram_range(base, (uint64_t)(rows - 1) * stride + width)) {
                    s->fill_regs[2] |= 0x10;
                    s->fill_regs[4] = 2;
                    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 103 - 32),
                                 (s->fill_regs[2] & s->fill_regs[1]) != 0);
                    if (s->idmac_errors++ < 32) {
                        fprintf(stderr, "Z50_IDMAC_ERROR dst=%x width=%u stride=%u rows=%u mask=%x status=%x dma=0\n",
                                base, width, stride, rows, s->fill_regs[1], s->fill_regs[2]);
                    }
                    return true;
                }
                z50_unknown_access(s, addr, size, true, *value);
                return true;
            }
            for (uint32_t row = 0; row < rows; row++) {
                cpu_physical_memory_write(base + row * stride, zeros, width);'''),
                ('static bool z50_fill_access(Z50LabState *s, hwaddr addr, unsigned size,\n'
                 '                           bool write, uint64_t *value)\n{\n',
                 'static bool z50_fill_access(Z50LabState *s, hwaddr addr, unsigned size,\n'
                 '                           bool write, uint64_t *value)\n{\n'
                 '    /* Keep the real bounded DMA fill and IRQ103 below. The v8 shim\n'
                 '     * acknowledged completion without writing BSS/GUI memory. */\n'),
                ('        for (unsigned a = 0x50/4; a <= 0x6c/4; a++) {\n'
                 '            if (r[a] != 0x4d4dc000 + ch * 0x12000) { return; }\n'
                 '        }\n',
                 '        for (unsigned a = 0x50/4; a <= 0x6c/4; a++) {\n'
                 '            if (r[a] != 0x4d4dc000 + ch * 0x12000 && !z50_copy_ram_range(r[a], 0x36000 * 6)) { return; }\n'
                 '        }\n'),
                ('        !(s->capture_isp_gate[0] & 0x400) && (s->capture_isp_gate[1] & 0x400) &&\n'
                 '        (s->capture_isp_gate[2] & 0x400) && s->capture_processing[0x1500 / 4] == 0 &&\n'
                 '        s->capture_processing[0x1504 / 4] == 0x0adc0000 &&\n'
                 '        s->capture_processing[0x1508 / 4] == 0x03a40000 &&\n'
                 '        s->capture_processing[0x1808 / 4] == 5568) {\n',
                 '        !(s->capture_isp_gate[0] & 0x400) && (s->capture_isp_gate[1] & 0x400) &&\n'
                 '        (s->capture_isp_gate[2] & 0x400) && s->capture_processing[0x1500 / 4] == 0 &&\n'
                 '        (s->capture_processing[0x1808 / 4] == 5568 || s->capture_processing[0x1808 / 4] == 5600 || s->capture_processing[0x1808 / 4] == 6000)) {\n'),
                ('            if (dst < 0x53900000 || (uint64_t)dst + s->capture_native0_length > 0x9e5b3000) { return; }\n',
                 '            if (!z50_copy_ram_range(dst, s->capture_native0_length)) { return; }\n'),
                ('        s->sdes_model = g_strcmp0(getenv("Z50_SDES_MODEL"), "1") == 0;\n',
                 '        s->sdes_model = g_strcmp0(getenv("Z50_SDES_MODEL"), "1") == 0;\n'
                 '        z50_v6_models_init(&s->v6);\n'),
            ):
                # S162: newer z30-qemu validates RAW geometry against the submitted
                # descriptor and uses the shared RAM range; those edits are superseded.
                if (text.count(old_v6) == 0 and
                        'Accept the geometry the firmware actually submitted' in text and
                        ('0x0adc0000' in old_v6 or '0x9e5b3000' in old_v6)):
                    continue
                assert text.count(old_v6) == 1, old_v6[:70]
                text = text.replace(old_v6, new_v6)
            # v9 device transport is canonical source, not a patch to generated
            # C. With the frame/resizer flags off these hooks are inert.
            for before, after in (
                ('        s->setup_written[i] = true;\n',
                 '        s->setup_written[i] = true;\n'
                 '        z50_v9_sensor_cs_write(&s->v6, addr, size, *value);\n'),
                ('            p->active = *value & 1;\n',
                 '            if (ch == 8 && p->active && !(*value & 1)) {\n'
                 '                z50_v9_sensor_serial_end(&s->v6);\n'
                 '            }\n'
                 '            p->active = *value & 1;\n'),
                ('        p->active = *value;\n',
                 '        if (ch == 8 && p->active && !*value) { z50_v9_sensor_serial_end(&s->v6); }\n'
                 '        p->active = *value;\n'),
                ('    Z50V6Models v6;\n',
                 '    Z50V6Models v6;\n'
                 '    Z50MipuLutState mipu_lut;\n'
                 '    struct Z50H264State *h264;\n'
                 '    struct Z50JpegState *jpeg;\n'
                 '    bool disp_lut_model;\n'
                 '    bool jdsdisp_model;\n'
                 '    unsigned jds_vsyncs, jds_ticks;\n'
                 '    bool copy_fill_model;\n'
                 '    QEMUTimer *frame_timer;\n'
                 '    uint64_t frame_period_override;\n'
                 '    unsigned frame_slot, frame_problem;\n'
                 '    gchar *frame_scene;\n'
                 '    gchar *frame_video;\n'
                 '    unsigned frame_video_w, frame_video_h, frame_video_stride, frame_video_frames;\n'
                 '    bool lcd_live_bridge;\n'
                 '    bool frame_scene_dumped;\n'
                 '    bool frame_was_running;\n'),
                ('static void z50_capture_ingress_test(Z50LabState *s)\n',
                 '#include "nikon-z50-frame-device.h"\n\n'
                 'static void z50_capture_ingress_test(Z50LabState *s)\n'),
                ('(!s->capture_native0_data && s->capture_periodic_test_count >= limit)',
                 '(!s->capture_native0_data && !s->frame_scene && !s->frame_video && s->capture_periodic_test_count >= limit)'),
                ('                    s->capture_periodic_paired_test ? 180 : 90);',
                 '                    (s->capture_native0_data || s->frame_scene || s->frame_video) ? 0 : '
                 '(s->capture_periodic_paired_test ? 180 : 90));'),
                ('    z50_tg_retain_write(s, addr, size, value);\n',
                 '    z50_tg_retain_write(s, addr, size, value);\n'
                 '    if (!s->faulted && !s->debug_rejected && size == 4 && !(addr & 3) &&\n'
                 '        ((addr >= 0x20060000 && addr <= 0x20060024) ||\n'
                 '         (addr >= 0x20061200 && addr <= 0x2006128c) ||\n'
                 '         (addr >= 0x20068000 && addr <= 0x20068014) ||\n'
                 '         (addr >= 0x20068500 && addr < 0x20068200 + 0x1e00) ||\n'
                 '         (addr >= 0x2c000000 && addr < 0x2c001000))) {\n'
                 '        z50_frame_update(s);\n'
                 '    }\n'),
                ('        z50_v6_models_init(&s->v6);\n',
                 '        z50_v6_models_init(&s->v6);\n'
                 '        z50_mipu_lut_init(&s->mipu_lut);\n'
                 '        s->disp_lut_model = g_strcmp0(getenv("Z50_DISP_LUT_MODEL"), "1") == 0;\n'
                 '        s->copy_fill_model = g_strcmp0(getenv("Z50_COPY_FILL_MODEL"), "1") == 0;\n'
                 '        z50_h264_init(s);\n'
                 '        z50_jpeg_init(s);\n'
                 '        z50_frame_init(s);\n'),
                ('if (bank && s->capture_periodic_test && (mode == 0 || mode == 2))',
                 'if (bank && (s->capture_periodic_test || s->v6.frame_model) && (mode == 0 || mode == 2))'),
                ('    if (z50_v6_isp_resizer_access(&s->v6, addr, size, write, value)) {\n',
                 '    /* IRQ status is owned by the interrupt controller, including\n'
                 '     * W1C and line deassertion. Do not shadow it with the DSP model. */\n'
                 '    if (addr != 0x20068210 && addr != 0x20068270 &&\n'
                 '        z50_v6_isp_resizer_access(&s->v6, addr, size, write, value)) {\n'),
            ):
                assert text.count(before) == 1, before[:80]
                text = text.replace(before, after)
        elif name.endswith('isp.h'):
            # Port format-2 448-byte dummy drain from upstream/z6-qemu/qemu/nikon-functional-isp.h
            # (lines 11-18 and 63-75) and allow Z50 photo/FHD/4K RAW & NV12 geometries.
            for old_isp, new_isp in (
                ('static bool z50_image_process_ready(Z50LabState *s)\n',
                 '/* Native reset/drain uses a separate, bounded in-place format-2 transfer.\n'
                 ' * Ported from upstream/z6-qemu/qemu/nikon-functional-isp.h. */\n'
                 'static bool z50_image_dummy_ready(Z50LabState *s)\n'
                 '{\n'
                 '    uint32_t *r = s->image_processor_config[0];\n'
                 '    return s->image_process_test && (r[8 / 4] & 1) &&\n'
                 '        r[0x48 / 4] == 0x0014000e && r[0x300 / 4] == 2 &&\n'
                 '        r[0x3e8 / 4] == 2 && r[0x30c / 4] == 32 && r[0x3f0 / 4] == 32 &&\n'
                 '        r[0x310 / 4] == r[0x3ec / 4] && z50_copy_ram_range(r[0x310 / 4], 448);\n'
                 '}\n\n'
                 'static bool z50_image_process_ready(Z50LabState *s)\n'),
                ('    if (z50_image_process_ready(s)) {\n',
                 '    if (z50_image_process_ready(s) || z50_image_dummy_ready(s)) {\n'),
                ('    if (!z50_image_process_ready(s)) { return; }\n'
                 '    int64_t host_start = g_get_monotonic_time();\n'
                 '    uint32_t *raw_regs = s->image_processor_config[0];\n'
                 '    const size_t raw_bytes = 5568 * 932;\n'
                 '    /* This first implementation accepts only the geometry actually traced.\n'
                 '     * Validate every transaction before writing any destination. */\n'
                 '    if (raw_regs[0x30c / 4] != 5568 || raw_regs[0x48 / 4] != 0x05640396) { goto unsupported; }\n'
                 '    for (unsigned frame = 0; frame < 4; frame++) {\n'
                 '        uint32_t src = raw_regs[0x310 / 4 + frame];\n'
                 '        if (src < 0x53900000 || (uint64_t)src + raw_bytes > 0x9e5b3000) { goto unsupported; }\n',
                 '    if (z50_image_dummy_ready(s)) {\n'
                 '        uint32_t *r = s->image_processor_config[0];\n'
                 '        uint8_t data[448], readback[448];\n'
                 '        cpu_physical_memory_read(r[0x310 / 4], data, sizeof(data));\n'
                 '        cpu_physical_memory_write(r[0x3ec / 4], data, sizeof(data));\n'
                 '        cpu_physical_memory_read(r[0x3ec / 4], readback, sizeof(readback));\n'
                 '        g_assert(!memcmp(data, readback, sizeof(data)));\n'
                 '        r[8 / 4] &= ~1u;\n'
                 '        r[0x24 / 4] |= 2;\n'
                 '        z50_image_raw_irq(s);\n'
                 '        fprintf(stderr, "Z50_IMAGE_DUMMY_DRAIN bytes=448 source=%x irq99_status=2 new_frames=0 packing_verified=0 hypothesis=1\\n", r[0x310 / 4]);\n'
                 '        return;\n'
                 '    }\n'
                 '    if (!z50_image_process_ready(s)) { return; }\n'
                 '    int64_t host_start = g_get_monotonic_time();\n'
                 '    uint32_t *raw_regs = s->image_processor_config[0];\n'
                 '    unsigned raw_stride = raw_regs[0x30c / 4] ? raw_regs[0x30c / 4] : 5568;\n'
                 '    unsigned iw = raw_regs[0x48 / 4] >> 16, ih = raw_regs[0x48 / 4] & 0xffff;\n'
                 '    const size_t raw_bytes = (size_t)raw_stride * (ih >= 932 ? ih : 932);\n'
                 '    /* This first implementation accepts only the geometry actually traced.\n'
                 '     * Validate every transaction before writing any destination. */\n'
                 '    if (raw_stride != 5568 || iw != 1380 || ih != 918) { goto unsupported; }\n'
                 '    for (unsigned frame = 0; frame < 4; frame++) {\n'
                 '        uint32_t src = raw_regs[0x310 / 4 + frame];\n'
                 '        if (!z50_copy_ram_range(src, raw_bytes)) { goto unsupported; }\n'),
                ('                w > 1920 || h > 1280 || stride < w || stride > 2048 ||\n',
                 '                w > 1920 || h > 1280 || stride < w || stride > 2048 ||\n'),
            ):
                # S162: newer z30-qemu reads the RAW window/stride from the descriptor;
                # keep only our dummy-drain block in front of its generic path.
                gate = '    if (!z50_image_process_ready(s)) { return; }\n'
                if (text.count(old_isp) == 0 and old_isp.startswith(gate) and
                        'Source window from the submitted descriptor' in text):
                    assert text.count(gate) == 1
                    text = text.replace(gate, new_isp.split(gate)[0] + gate)
                    continue
                assert text.count(old_isp) == 1, old_isp[:70]
                text = text.replace(old_isp, new_isp)
        if name.endswith('display.c'):
            # QEMU surface dimensions are int; decoded LCD sizes are bounded halfwords.
            text = text.replace('surface_width(surface) != w', 'surface_width(surface) != (int)w')
            text = text.replace('surface_height(surface) != h', 'surface_height(surface) != (int)h')
            text = z50_bootloader_mode(text)
            text = z50_orientation_variant(text)
            text = z50_orientation_device(text)
            text = z50_vclock_pause(text)
            text = z50_ppc_frame_model(text)
            text = z50_s176_lens(z50_s174_devices(text))
            text = z50_s179_mvd(text)
            import z50_audio_dma
            text = z50_audio_dma.apply(text)
        target=overlay/name.replace('z30','z50')
        target.write_text(text,encoding='utf-8',newline='\n')
        if SOURCE.exists():
            shutil.copyfile(target,SOURCE/'hw/arm'/target.name)
    if (overlay/'nikon-z50-v6-models.h').exists():
        manifest['sources']['nikon-z50-v6-models.h'] = hashlib.sha256((overlay/'nikon-z50-v6-models.h').read_bytes()).hexdigest()
        if SOURCE.exists():
            shutil.copyfile(overlay/'nikon-z50-v6-models.h', SOURCE/'hw/arm/nikon-z50-v6-models.h')
    # S116 Virtual Bus-Wait (ported from Fly-beep-256/z62_qemu, GPL-2+).
    bus_wait = overlay/'nikon-z50-bus-wait.h'
    manifest['sources'][bus_wait.name] = hashlib.sha256(bus_wait.read_bytes()).hexdigest()
    if SOURCE.exists():
        shutil.copyfile(bus_wait, SOURCE/'hw/arm'/bus_wait.name)
    for name in ('nikon-z50-usb-idle.h', 'nikon-z50-isp-stats.h', 'nikon-z50-lens.h', 'nikon-z50-lens-dma.h', 'nikon-z50-jpeg.h', 'nikon-z50-iip-video.h', 'nikon-z50-m3-ipcu.h', 'nikon-z50-readout.h'):
        header = overlay/name
        shutil.copyfile(ROOT/'models'/name, header)
        manifest['sources'][name] = hashlib.sha256(header.read_bytes()).hexdigest()
        if SOURCE.exists():
            shutil.copyfile(header, SOURCE/'hw/arm'/name)
    jds_header = overlay/'nikon-z50-jdsdisp.h'
    manifest['sources'][jds_header.name] = hashlib.sha256(jds_header.read_bytes()).hexdigest()
    if SOURCE.exists():
        shutil.copyfile(jds_header, SOURCE/'hw/arm'/jds_header.name)
    frame_header = overlay/'nikon-z50-frame-device.h'
    manifest['sources'][frame_header.name] = hashlib.sha256(frame_header.read_bytes()).hexdigest()
    if SOURCE.exists():
        shutil.copyfile(frame_header, SOURCE/'hw/arm'/frame_header.name)
    h264_header = overlay/'nikon-z50-h264.h'
    manifest['sources'][h264_header.name] = hashlib.sha256(h264_header.read_bytes()).hexdigest()
    if SOURCE.exists():
        shutil.copyfile(h264_header, SOURCE/'hw/arm'/h264_header.name)
    mipu_lut_header = overlay/'nikon-z50-mipu-lut.h'
    manifest['sources'][mipu_lut_header.name] = hashlib.sha256(mipu_lut_header.read_bytes()).hexdigest()
    if SOURCE.exists():
        shutil.copyfile(mipu_lut_header, SOURCE/'hw/arm'/mipu_lut_header.name)
    orientation_header = overlay/'nikon-z50-orientation.h'
    manifest['sources'][orientation_header.name] = hashlib.sha256(orientation_header.read_bytes()).hexdigest()
    if SOURCE.exists():
        shutil.copyfile(orientation_header, SOURCE/'hw/arm'/orientation_header.name)
    shutil.copyfile(UPSTREAM/'COPYING',ROOT/'COPYING')
    if SOURCE.exists():
        for relative,addition in {
            'hw/arm/meson.build':"\narm_ss.add(when: 'CONFIG_NIKON_Z50_DISPLAY', if_true: files('nikon-z50-display.c'))\n",
            'hw/arm/Kconfig':'\nconfig NIKON_Z50_DISPLAY\n    bool\n    depends on TCG && ARM\n    select GENERIC_LOADER\n    select A15MPCORE\n    select SDHCI\n',
            'configs/devices/arm-softmmu/default.mak':'\nCONFIG_NIKON_Z50_DISPLAY=y\n',
        }.items():
            path=SOURCE/relative;text=path.read_text()
            if addition.strip() not in text:path.write_text(text+addition,newline='\n')
        path=SOURCE/'hw/intc/arm_gic.c';text=path.read_text()
        old='if (!qtest_enabled() && s->num_cpu > 1) {'
        new='if (!qtest_enabled() && current_cpu && s->num_cpu > 1) {'
        assert old in text or new in text
        path.write_text(text.replace(old,new,1),newline='\n')
        # S116 Virtual Bus-Wait TCG hook (ported from Fly-beep-256/z62_qemu,
        # GPL-2+): an optional CPU-class before_mmio callback invoked from the
        # load/store MMIO dispatch paths before any device side effect. Stock
        # CPU classes leave it NULL, so default behaviour is unchanged.
        path=SOURCE/'include/accel/tcg/cpu-ops.h';text=path.read_text()
        old='''    /** @do_interrupt: Callback for interrupt handling.  */
    void (*do_interrupt)(CPUState *cpu);'''
        new='''    /**
     * @before_mmio: Optional CPU-specific check before a TCG MMIO dispatch.
     *
     * Called with the BQL held, before device callbacks. @ra belongs to this
     * access, or is zero without TCG unwind state. @size is the aligned
     * dispatch piece. A target may restore state and exit the CPU loop
     * before any device side effect. Direct AddressSpace/debugger/DMA
     * accesses bypass this hook. Stock CPU classes leave it NULL.
     * (Ported from Fly-beep-256/z62_qemu.)
     */
    void (*before_mmio)(CPUState *cpu, MMUAccessType type, vaddr addr,
                        MemoryRegion *mr, hwaddr offset, unsigned size,
                        uint64_t value, uintptr_t ra);

    /** @do_interrupt: Callback for interrupt handling.  */
    void (*do_interrupt)(CPUState *cpu);'''
        if new not in text:
            assert text.count(old)==1
            path.write_text(text.replace(old,new,1),newline='\n')
        path=SOURCE/'accel/tcg/cputlb.c';text=path.read_text()
        if 'cpu_before_mmio' not in text:
            helper='''/* Z50 port (Fly-beep-256/z62_qemu): inspection point before a device
 * dispatch. Optional per-CPU-class hook; NULL for stock CPU classes. */
static void cpu_before_mmio(CPUState *cpu, CPUTLBEntryFull *full,
                            MMUAccessType type, vaddr addr, MemoryRegion *mr,
                            hwaddr offset, unsigned size, uint64_t value,
                            uintptr_t ra)
{
    if (!cpu->cc->tcg_ops->before_mmio) {
        return;
    }
    cpu->cc->tcg_ops->before_mmio(cpu, type, addr, mr, offset, size, value, ra);
}

/* Z50 port: target-private helpers bridged for the hw-side bus-wait hook. */
uint32_t z50_bus_wait_curr_cflags(CPUState *cpu)
{
    return curr_cflags(cpu);
}

void QEMU_NORETURN z50_bus_wait_cpu_loop_exit(CPUState *cpu)
{
    cpu_loop_exit(cpu);
}

'''
            old='/**\n * do_ld_mmio_beN:'
            assert text.count(old)==1
            text=text.replace(old,helper+old,1)
            call=('''        this_mop |= MO_BE;

''','''        this_mop |= MO_BE;

        cpu_before_mmio(cpu, full, type, addr, mr, mr_offset,
                        this_size, 0, ra);

''')
            assert text.count(call[0])==1
            text=text.replace(call[0],call[1],1)
            call=('''        this_mop |= MO_LE;

''','''        this_mop |= MO_LE;

        cpu_before_mmio(cpu, full, MMU_DATA_STORE, addr, mr, mr_offset,
                        this_size, val_le, ra);

''')
            assert text.count(call[0])==1
            text=text.replace(call[0],call[1],1)
            path.write_text(text,newline='\n')
        if 'cpu_before_mmio' in text and 'z50_bus_wait_curr_cflags' not in text:
            # Separate guard: the helper/calls may already exist from an
            # earlier run; the bridges were added later.
            old='''    cpu->cc->tcg_ops->before_mmio(cpu, type, addr, mr, offset, size, value, ra);
}
'''
            new=old+'''
/* Z50 port: target-private helpers bridged for the hw-side bus-wait hook. */
uint32_t z50_bus_wait_curr_cflags(CPUState *cpu);
void z50_bus_wait_cpu_loop_exit(CPUState *cpu) __attribute__((noreturn));

uint32_t z50_bus_wait_curr_cflags(CPUState *cpu)
{
    return curr_cflags(cpu);
}

void z50_bus_wait_cpu_loop_exit(CPUState *cpu)
{
    cpu_loop_exit(cpu);
}
'''
            assert text.count(old)==1
            text=text.replace(old,new,1)
            path.write_text(text,newline='\n')
        elif 'QEMU_NORETURN z50_bus_wait_cpu_loop_exit' in text:
            # Normalize the first bridge revision (macro not visible here).
            old='''/* Z50 port: target-private helpers bridged for the hw-side bus-wait hook. */
uint32_t z50_bus_wait_curr_cflags(CPUState *cpu)
{
    return curr_cflags(cpu);
}

void QEMU_NORETURN z50_bus_wait_cpu_loop_exit(CPUState *cpu)
{
    cpu_loop_exit(cpu);
}
'''
            new='''/* Z50 port: target-private helpers bridged for the hw-side bus-wait hook. */
uint32_t z50_bus_wait_curr_cflags(CPUState *cpu);
void z50_bus_wait_cpu_loop_exit(CPUState *cpu) __attribute__((noreturn));

uint32_t z50_bus_wait_curr_cflags(CPUState *cpu)
{
    return curr_cflags(cpu);
}

void z50_bus_wait_cpu_loop_exit(CPUState *cpu)
{
    cpu_loop_exit(cpu);
}
'''
            assert text.count(old)==1
            path.write_text(text.replace(old,new,1),newline='\n')
        # SD write completion. QEMU's SDHCI raised TRSCMP together with CMDCMP for
        # CMD24: Nikon's driver acknowledges that early bit at command completion,
        # then waits for the real one and times out (4 retries of LBA 0x4824, write
        # test 0x1025fab2 -> 0x80005013, media status 2, recorder mask 0x8). A card
        # signals completion after programming (DAT0 busy), modeled as a delay.
        path=SOURCE/'include/hw/sd/sdhci.h';text=path.read_text()
        old='    QEMUTimer *transfer_timer;\n'
        new=old+'    QEMUTimer *z50_busy_timer;     /* Z50 port: write programming busy */\n'
        if new not in text:
            assert text.count(old)==1
            path.write_text(text.replace(old,new),newline='\n')
        path=SOURCE/'hw/sd/sdhci.c';text=path.read_text()
        for old,new in {
            'static void sdhci_end_transfer(SDHCIState *s)\n{\n':
            '''static void sdhci_finish_transfer(SDHCIState *s);

    static void sdhci_busy_done(void *opaque)
    {
        sdhci_finish_transfer(opaque);
    }

    /* Z50 port: writes complete after a card programming time (DAT0 busy). */
    static void sdhci_end_transfer(SDHCIState *s)
    {
        static int64_t busy_ns = -1;
        if (busy_ns < 0) {
            const char *us = getenv("Z50_SD_WRITE_BUSY_US");
            busy_ns = MAX(0, us ? g_ascii_strtoll(us, NULL, 10) : 3000) * 1000;
            fprintf(stderr, "Z50_SD_WRITE_BUSY delay_ns=%" PRId64 " model=card_programming_dat0_busy\\n", busy_ns);
        }
        if (busy_ns && !(s->trnmod & SDHC_TRNS_READ)) {
            timer_mod(s->z50_busy_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + busy_ns);
            return;
        }
        sdhci_finish_transfer(s);
    }

    static void sdhci_finish_transfer(SDHCIState *s)
    {
    ''',
            '                                     sdhci_data_transfer, s);\n':
            '''                                     sdhci_data_transfer, s);
        s->z50_busy_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, sdhci_busy_done, s);
    ''',
            '    timer_free(s->transfer_timer);\n':
            '    timer_free(s->transfer_timer);\n    timer_free(s->z50_busy_timer);\n',
        }.items():
            # These source trees can already carry our patch. Match the added
            # operation, not whitespace in a triple-quoted replacement; v8
            # duplicated the entire busy callback on an already patched tree.
            if old.startswith('static void sdhci_end_transfer'):
                new = textwrap.dedent('    ' + new)
                if 'static void sdhci_busy_done(void *opaque)' in text:
                    assert text.count('static void sdhci_busy_done(void *opaque)') == 1
                    continue
            elif 'sdhci_data_transfer, s);' in old:
                if 's->z50_busy_timer = timer_new_ns' in text:
                    continue
            elif 'timer_free(s->transfer_timer)' in old:
                if 'timer_free(s->z50_busy_timer)' in text:
                    continue
            if new not in text:
                assert text.count(old)==1,old[:50]
                text=text.replace(old,new)
        path.write_text(text,newline='\n')
        # ACMD22 SEND_NUM_WR_BLOCKS returns the count MSB first (SD Physical Layer
        # spec); QEMU copied host-order bytes, so Nikon's post-write check read
        # 0x01000000 for one block and retried the write test.
        path=SOURCE/'hw/sd/sd.c';text=path.read_text()
        old='''    return sd_cmd_to_sendingdata(sd, req, 0,
                                 &sd->blk_written, sizeof(sd->blk_written));'''
        new='''    uint32_t count = cpu_to_be32(sd->blk_written);   /* Z50 port: MSB first */
    return sd_cmd_to_sendingdata(sd, req, 0, &count, sizeof(count));'''
        if new not in text:
            assert text.count(old)==1
            path.write_text(text.replace(old,new),newline='\n')
    (ROOT/'port-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print('Prepared experimental Z50 QEMU overlay')

if __name__=='__main__':main()
