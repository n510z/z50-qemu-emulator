/* Z50 port: device behavior and address comments inherited from Z30;
 * validate each against Z50 traces before treating it as Z50 evidence. */
/* Ported from WonderLantern Z7 C3.80: hardware semantics are
 * compatibility hypotheses until observed with Z50 C1.20. See NOTICE.md. */
/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Minimal research machine. This is NOT a Nikon EXPEED peripheral model. */
#include "qemu/osdep.h"
#include "qemu/cutils.h"
#include "qemu/error-report.h"
#include "qapi/error.h"
#include "hw/boards.h"
#include "hw/arm/machines-qom.h"
#include "hw/loader.h"
#include "hw/cpu/a15mpcore.h"
#include "hw/qdev-properties.h"
#include "hw/irq.h"
#include "hw/sd/sdhci.h"
#include "hw/sd/sd.h"
#include "hw/qdev-properties-system.h"
#include "system/blockdev.h"
#include "chardev/char-fe.h"
#include "qemu/timer.h"
#include "qemu/host-utils.h"
#include "target/arm/cpu.h"
#include "system/runstate.h"
#include "qemu/sockets.h"
#include "z50-display-map.h"
#include "nikon-z50-gpu.h"
#include "nikon-z50-isp-pixels.h"
#include "nikon-z50-v6-models.h"
#include "nikon-z50-usb-idle.h"
#include "nikon-z50-isp-stats.h"
#include "nikon-z50-lens.h"
#include "nikon-z50-orientation.h"
#include "nikon-z50-mipu-lut.h"
#ifndef Z50_NO_BUS_WAIT
/* Virtual Bus-Wait port (GPL-2+, Fly-beep-256/z62_qemu): needs
 * QEMU-internal CPU types. Standalone host harnesses compile this
 * file against API stubs and define Z50_NO_BUS_WAIT. */
#include "nikon-z50-bus-wait.h"
#endif

typedef struct Z50SerialSink {
    struct Z50LabState *owner;
    unsigned channel;
    QEMUTimer *timer;
    bool active;
    uint16_t fifo[64];
    uint32_t rx_fifo[64];
    unsigned count, rx_count, rx_head;
    uint32_t pending;
} Z50SerialSink;

typedef struct Z50LabState {
    MemoryRegion main_rom;
    Z50V6Models v6;
    Z50MipuLutState mipu_lut;
    struct Z50H264State *h264;
    struct Z50JpegState *jpeg;
    bool disp_lut_model;
    bool jdsdisp_model;
    unsigned jds_vsyncs, jds_ticks;
    bool copy_fill_model;
    QEMUTimer *frame_timer;
    uint64_t frame_period_override;
    unsigned frame_slot, frame_problem;
    gchar *frame_scene;
    gchar *frame_video;
    unsigned frame_video_w, frame_video_h, frame_video_stride, frame_video_frames;
    bool lcd_live_bridge;
    bool frame_scene_dumped;
    bool frame_was_running;
    bool sdes_model; /* Z50_SDES_MODEL=1, opt-in */
    uint32_t sdes_mode_regs[2], sdes_mode_pending, sdes_input_config[2];
    uint32_t sdes_sequence_status, sdes_sequence_enable;
    QEMUTimer *sdes_mode_timer, *sdes_sequence_timer;
    unsigned sdes_mode_retries, sdes_seq_retries;
    bool sdes_transitions, usb_idle, spi3_idle, spi3_fifo, trace_faults;
    unsigned trace_fault_count;
    Z50UsbIdle usb;
    bool isp_stats_replay;
    Z50IspStats isp_stats;
    Z50Lens lens;
    QEMUTimer *lens_timer;
    bool lens_enabled, lens_high;
    unsigned lens_edges;
    bool sdes_armed; /* S112: passive until first real mode request */
    bool sdes_mode_submitted; /* distinguish initial stream from explicit stop */
    uint32_t sdes_mode_written; /* S173: last firmware write to 0x20065504 */
    bool ppc_frame_model, ppc_frame_bank7, ppc_frame_sdes, ppc_frame_running, ppc_frame_channels, ppc_frame_edge;
    QEMUTimer *ppc_frame_timer;
    bool ppc_pair_tg, ppc_drain_model, ppc_drain_active, ppc_drain_stopped;
    bool imp_stream, imp_active[2], imp_pair, imp_uhd; unsigned imp_log;
    bool dafi_model; unsigned dafi_log; uint32_t dafi_regs[1024]; QEMUTimer *dafi_timer;
    bool sflt_model, sflt_running; unsigned sflt_log;
    uint32_t sflt_regs[1024]; QEMUTimer *sflt_timer;
    bool idmac_error_irq; unsigned idmac_errors;
    bool iip_lv_clock, iip_fe_sync, iip_fresh_rows, iip_row_input;
    struct Z50IipVideo *iip_video;
    struct Z50M3Ipcu *m3;
    uint16_t iip_dirty[2][8];
    unsigned iip_latency[2], iip_warmup[2];
    unsigned iip_row_log;
    QEMUTimer *iip_direct_timer;
    uint32_t iip_direct_busy;
    uint32_t iip_frame_count;
    unsigned iip_ticks[2], iip_log, iip_output_divisor;
    unsigned iip_rec_hold, iip_rec_tick, iip_rec_bursts;
    bool iip_recover; unsigned iip_late_channels, iip_late_seq;
    unsigned ppc_frame_phase, ppc_frame_seq, ppc_frame_sdes_count, ppc_stream_period_ns;
    unsigned ppc_preroll_ns, ppc_preview_ns, ppc_lv_frames, lv_cpu_shift, ppc_uhd_row;
    bool ppc_lv_pace, ppc_record_pace;
    bool ppc_encoder_seen, ppc_preroll_active;
    uint32_t tg_retained[0x10000 / 4]; /* opt-in read-back, per machine */
    bool nor_enabled;
    unsigned nor_cycle, nor_mode, nor_count, nor_received;
    uint32_t nor_sector, nor_programs, nor_erases;
    uint16_t nor_buffer[256];
    uint32_t nor_buffer_addr[256];
    uint8_t *nor;           /* 64 MiB chip image; payload window unused */
    MemoryRegion inferred_ram;
    MemoryRegion lab_ram;
    MemoryRegion unknown;
    MemoryRegion boot_sram;
    MemoryRegion shadow_ram;
    MemoryRegion processing_ram;
    MemoryRegion auxiliary_ram;
    MemoryRegion image_workspace_ram;
    MemoryRegion image_large_pool;
    MemoryRegion image_curve_ram;
    MemoryRegion image_preview_pool;
    MemoryRegion application_heap;
    MemoryRegion controller_sram;
    MemoryRegion gui_pool;
    MemoryRegion output_pools;
    MemoryRegion capture_pools[6];
    MemoryRegion capture_pool_aliases[6], gui_pool_alias, image_preview_alias;
    bool boot_profile;
    bool platform_profile;
    uint32_t platform_regs[0x7000 / 4];
    bool platform_written[0x7000 / 4];
    uint32_t platform_saved[512];
    QEMUTimer *platform_timer;
    uint32_t event_regs[6];
    unsigned driver_fifo_depth;
    uint32_t serial_disabled[11];
    bool serial_initialized[11];
    uint32_t serial_config[11][0x68 / 4];
    uint32_t driver_control[3];
    bool recovery_profile;
    bool bootloader;            /* Z50_BOOTLOADER */
    bool graphics_profile;
    Z50GPU *gpu;
    uint32_t display_regs[0xc000 / 4];
    uint32_t display_lut[2][0x6200 / 4];
    QEMUTimer *lcd_timer;
    bool lcd_scanout_test;
    unsigned lcd_frames;
    uint32_t lcd_logged_descriptor[10];
    Z50SerialSink serial_sink[11];
    bool exmcu_test_device;
    bool exmcu_no_lens;
    bool exmcu_no_lens_reported;
    bool exmcu_capture_sync_test, exmcu_capture_sync_level;
    bool exmcu_image_control_test;
    QEMUTimer *exmcu_capture_sync_timer;
    QEMUTimer *exmcu_boot_timer;
    QEMUTimer *exmcu_rtc_timer;
    int64_t exmcu_rtc_next_ns;
    uint8_t exmcu_rtc[10];
    bool exmcu_boot_armed;
    unsigned exmcu_boot_next;
    const char *exmcu_key_file;
    unsigned exmcu_hold_ms;
    unsigned exmcu_key_index;
    int64_t exmcu_next_key_ns;
    int exmcu_bridge_fd;
    unsigned exmcu_bridge_step_ms;
    uint64_t exmcu_bridge_frames_in, exmcu_bridge_frames_out;
    QEMUTimer *exmcu_bridge_timer;
    uint8_t exmcu_tx[256], exmcu_rx[8][256];
    unsigned exmcu_tx_count, exmcu_rx_head, exmcu_rx_count, exmcu_rx_offset;
    uint32_t exmcu_gpio_pending, exmcu_gpio_mask, exmcu_gpio_polarity, exmcu_gpio_mode;
    bool exmcu_tx_ready, exmcu_tx_ack;
    uint32_t graphics_regs[0x1600 / 4];
    uint32_t graphics_cmd_regs[2][512];
    uint8_t graphics_tables[2][0x10000];
    unsigned graphics_table_lengths[2];
    unsigned graphics_upload_sequence;
    bool graphics_upload_pending[2];
    QEMUTimer *graphics_timer;
    uint32_t channel_control[3];
    uint32_t channel_preset_latch, channel_preset[12];
    uint32_t channel_config[12][2][0x44 / 4];
    QEMUTimer *channel_timer;
    uint32_t channel_enable, channel_irq_mask, channel_pending[12];
    uint32_t channel_counter[12], channel_repetitions[12];
    int64_t channel_epoch[12], channel_deadline[12];
    bool channel_clocked[12];
    uint32_t copy_regs[4][9];
    QEMUTimer *copy_timer;
    bool copy_pending[4];
    int64_t copy_deadline[4];
    uint32_t i2c_regs[4][11];
    uint8_t i2c_tx[4][16];
    unsigned i2c_tx_count[4];
    uint8_t orientation_rx[16];
    unsigned orientation_rx_count, orientation_rx_head;
    Z50Orientation orientation;
    bool i2c_pending[4];
    int64_t i2c_deadline[4];
    QEMUTimer *i2c_timer;
    uint32_t peripheral_dma_regs[2][8][4];
    QEMUTimer *audio_rx_timer;
    uint8_t audio_rx_queue[8];
    unsigned audio_rx_count;
    uint32_t audio_rx_completed;
    int64_t audio_frame_ns;
    bool audio_uhd25, audio_uhd30, audio_uhd40;
    uint32_t sequence_regs[11][15];
    uint32_t sequence_active[11][15];
    uint32_t sequence_start_mask, sequence_stop_mask, sequence_running;
    uint32_t sequence_stop_pending;
    QEMUTimer *sequence_stop_timer;
    uint32_t capture_timing[6][10];
    uint32_t capture_control[5];
    uint32_t capture_irq_enable[3], capture_irq_status[3];
    QEMUTimer *capture_test_timer;
    bool capture_test_pulse, capture_test_running;
    QEMUTimer *capture_periodic_test_timer;
    bool capture_periodic_test;
    bool capture_periodic_paired_test;
    unsigned capture_periodic_test_count;
    char *capture_ingress_data;
    size_t capture_ingress_length;
    char *capture_native0_data;
    size_t capture_native0_length;
    unsigned capture_native0_frames, capture_statistics_frames;
    bool capture_ingress_done;
    bool capture_drain_pending;
    uint32_t capture_isp_gate[3];
    uint32_t capture_isp_irq_enable[8], capture_isp_irq_status[8];
    uint32_t capture_isp_stop_pending;
    QEMUTimer *capture_isp_stop_timer;
    bool capture_isp_boundary_test;
    unsigned capture_isp_boundary_stage;
    bool capture_vd_test;
    unsigned capture_vd_count;
    uint32_t capture_sync[0x500 / 4];
    uint32_t capture_processing[0x2000 / 4];
    uint16_t capture_curve[129];
    uint32_t capture_image_channel[10][0x84 / 4];
    uint32_t capture_analysis_config[0x380 / 4];
    uint16_t capture_measure_config[2][10];
    uint32_t capture_filter_config[0x584 / 4];
    uint32_t capture_filter2_config[0x100 / 4];
    uint32_t image_worker_config[0x1a4 / 4];
    /* Z50_MVD_COMPLETE_TEST: explicit control experiment, not an MVD model. */
    bool mvd_complete_test, mvd_model;
    uint32_t mvd_pending;
    uint32_t mvd_status;
    unsigned mvd_completions;
    QEMUTimer *mvd_timer;
    uint32_t image_route_config[0xa8 / 4];
    uint32_t image_sequence_config[0x94 / 4];
    uint32_t image_command_config[2][0xa8 / 4];
    uint32_t image_transfer_config[16][13];
    uint32_t image_transfer_selected;
    uint32_t image_unit_config[0x6a0 / 4];
    uint16_t image_unit_lut[0x6000 / 4];
    uint32_t image_output_config[8][2];
    uint32_t image_command_lists[2][64];
    uint32_t image_processor_config[2][0x10000 / 4];
    bool image_process_test;
    unsigned image_process_batches, image_process_last_input;
    Z50ISPImages *image_pixels;
    int64_t image_process_host_us;
    unsigned capture_period_ns;
    QEMUTimer *image_process_timer;
    QEMUTimer *image_drain_timer;
    unsigned image_drain_requests;
    uint32_t recovery_config[512];
    QEMUTimer *clock_timer;
    uint32_t clock_transaction;
    uint32_t engine_regs[9];
    QEMUTimer *engine_timer;
    uint32_t early_control[9];
    int64_t counter_epoch;
    uint32_t setup_regs[0x8000 / 4];
    bool setup_written[0x8000 / 4];
    uint32_t ddr_regs[0x40000 / 4];
    bool ddr_written[0x40000 / 4];
    uint32_t fill_regs[0x34 / 4];
    uint8_t uart_regs[16];
    CharFrontend uart;
    A15MPPrivState *priv;
    bool faulted;
    bool debug_rejected;
} Z50LabState;

static void z50_image_process_schedule(Z50LabState *s);
static bool z50_image_process_ready(Z50LabState *s);
static void z50_image_raw_irq(Z50LabState *s);
static bool z50_copy_ram_range(uint32_t addr, uint64_t len);
static void z50_mvd_complete(void *opaque);

static Z50LabState *z50_card_owner;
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
    fprintf(stderr, "Z50_CARD_INSERT_EDGE gpio_index=7 irq=72 pending=0x%x mask=0x%x polarity=0x%x mode=0x%x model=1\n",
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
    fprintf(stderr, "Z50_CARD_GPIO %c off=0x%02x value=0x%08" PRIx64 " pc=0x%08x lr=0x%08x\n", write ? 'W' : 'R',
            (unsigned)(addr - 0x0426f000), *value,
            current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0,
            current_cpu ? ARM_CPU(current_cpu)->env.regs[14] : 0);
    z50_card_gpio_irq();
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
            fprintf(stderr, "Z50_TG_MODEL readback=0x20060000-0x2006ffff source=accepted_mmio_writes hypothesis=1\n");
        }
    }
    return enabled;
}

static void z50_tg_retain_write(Z50LabState *s, hwaddr addr, unsigned size, uint64_t value)
{
    if (size == 4 && !(addr & 3) && !s->faulted && !s->debug_rejected) {
        z50_v6_tg_write(&s->v6, addr, (uint32_t)value);
        z50_v6_raw_reg_write(&s->v6, addr, (uint32_t)value);
    }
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
            fprintf(stderr, "Z50_CAPTURE_TRACE_MODEL legacy_late_dispatch=1 tg_readback_separate=1 raises_irq=0 hypothesis=1\n");
        }
    }
    int ok = (addr >= 0x20000000 && addr < 0x20080000)
          || (addr >= 0x24000000 && addr < 0x24080000 && !(addr >= 0x24074000 && addr < 0x24074800))
          || (addr >= 0x20100000 && addr < 0x20110000)
          || (addr >= 0x20380000 && addr < 0x203d0000);
    if (!ok || size != 4 || (addr & 3)) { return false; }
    /* Configuration readback is independent of frame generation.
     * Only the identified TG register bank is handled here. */
    if (!write && addr >= 0x20061200 && addr < 0x20061280) {
        *value = s->v6.tg_regs[(addr - 0x20061200) / 4];
        return true;
    }
    if (!write && (addr == 0x20068508 || addr == 0x2006850c)) {
        *value = addr == 0x20068508 ? s->v6.raw_win_xy : s->v6.raw_win_wh;
        return true;
    }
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
                fprintf(stderr, "Z50_CAPTURE_POLL addr=0x%08x pc=0x%08x lr=0x%08x repeats>=1000\n",
                        (unsigned)addr, pc, lr);
            }
        } else {
            poll_addr = (uint32_t)addr; poll_pc = pc; poll_repeats = 0;
        }
        return false;
    }
    fprintf(stderr, "Z50_CAPTURE_TRACE W 0x%08x value=0x%08" PRIx64 " pc=0x%08x lr=0x%08x\n",
            (unsigned)addr, *value, pc, lr);
    return false;  /* pass through: the write also reaches the default handler */
}


#include "nikon-z50-iip-video.h"
#include "nikon-z50-m3-ipcu.h"
#include "nikon-z50-h264.h"

#include "nikon-z50-jpeg.h"

/* WI C2.60 10110750/8c acknowledge MIPU status at +24, IRQ100/99.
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

static bool z50_h264_trace_access(Z50LabState *s, hwaddr addr, unsigned size, bool write, uint64_t *value)
{
    bool h264_irq = false;
    if (z50_jpeg_access(s, addr, size, write, value)) { return true; }
    if (s->m3 && z50_m3_access(s, addr, size, write, value)) { return true; }
    if (write) {
        z50_mipu_lut_observe_write(&s->mipu_lut, (uint32_t)addr, (uint32_t)*value, size);
    }
    if (z50_h264_mmio_access(s, addr, size, write, value)) {
        return true;
    }
    if (z50_dafi_access(s, addr, size, write, value)) { return true; }
    if (z50_sflt_access(s, addr, size, write, value)) { return true; }
    if (z50_imp_stream_access(s, addr, size, write, value)) { return true; }
    if (z50_v6_imp_access(&s->v6, addr, size, write, value)) {
        return true;
    }
    if (z50_v6_h264_access(&s->v6, addr, size, write, value, &h264_irq)) {
        if (h264_irq && s->priv) {
            qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 110 - 32), 1);
        }
        return true;
    }
    static int enabled = -1;
    static uint32_t regs[0x10000 / 4];
    if (enabled < 0) {
        enabled = getenv("Z50_H264_TRACE") != NULL;
        if (enabled) {
            fprintf(stderr, "Z50_H264_TRACE_MODEL base=0x24070000 size=0x10000 retains_writes=1 encodes=0 discovery_only=1\n");
        }
    }
    if (!enabled || addr < 0x24070000 || addr >= 0x24080000 || size != 4 || (addr & 3)) { return false; }
    /* 24074000..24074800 is the modeled platform save window (z50_platform_access). */
    if (addr >= 0x24074000 && addr < 0x24074800) { return false; }
    unsigned index = (addr - 0x24070000) / 4;
    if (write) { regs[index] = *value; } else { *value = regs[index]; }
    uint32_t pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
    fprintf(stderr, "Z50_H264_TRACE %c off=0x%04x value=0x%08" PRIx64 " pc=0x%08x\n",
            write ? 'W' : 'R', (unsigned)(addr - 0x24070000), *value, pc);
    return true;
}

static void z50_unknown_access(Z50LabState *s, hwaddr addr, unsigned size, bool write,
                              uint64_t value)
{
    if (!current_cpu) {
        /* GDB may scan before the ROM while unwinding. Reject the diagnostic
         * transaction; never invent bytes or terminate a stopped guest. */
        s->debug_rejected = true;
        fprintf(stderr, "Z50_DEBUG_UNMAPPED %s addr=0x%08" HWADDR_PRIx " size=%u\n",
                write ? "write" : "read", addr, size);
        return;
    }
    if (s->trace_faults && s->trace_fault_count < 2048) {
        fprintf(stderr, "Z50_TRACE_UNMODELED %c %08x size=%u value=%08x pc=%08x seq=%u\n",
                write ? 'W' : 'R', (unsigned)addr, size, (unsigned)value,
                ARM_CPU(current_cpu)->env.regs[15], ++s->trace_fault_count);
    }
    if (!s->faulted) {
        uint32_t pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
        s->faulted = true;
        /* This can also be an instruction fetch. Reading the icount-backed
         * virtual clock in that context aborts before the useful address/PC
         * diagnostic ("Bad icount read"). Do not query time here. */
        error_report("Z50_LAB_UNMODELED %s addr=0x%08" HWADDR_PRIx
                     " size=%u value=0x%08" PRIx64 " pc=0x%08x; stopped without inventing a device response",
                     write ? "write" : "read", addr, size, value, pc);
        if (s->boot_profile) {
            CPUState *cs;
            GICState *gic = &s->priv->gic;
            fprintf(stderr, "Z50_GIC_STATE dist_ctl=0x%x cpu_ctl=0x%x pmr=0x%x running=0x%x pending=%u timer_enabled=0x%x\n",
                    gic->ctlr, gic->cpu_ctlr[0], gic->priority_mask[0], gic->running_priority[0],
                    gic->current_pending[0], gic->irq_state[29].enabled);
            fprintf(stderr, "Z50_GIC_TIMER pending=0x%x level=0x%x active=0x%x group=0x%x priority=0x%x\n",
                    gic->irq_state[29].pending, gic->irq_state[29].level, gic->irq_state[29].active,
                    gic->irq_state[29].group, gic->priority1[29][0]);
            CPU_FOREACH(cs) {
                ARMCPU *cpu = ARM_CPU(cs);
                fprintf(stderr, "Z50_CPU_STATE cpu=%d pc=0x%08x cpsr=0x%08x sp=0x%08x lr=0x%08x\n",
                        cs->cpu_index, cpu->env.regs[15], cpsr_read(&cpu->env),
                        cpu->env.regs[13], cpu->env.regs[14]);
                for (unsigned r = 0; r < 13; r++) {
                    fprintf(stderr, "Z50_CPU_REG cpu=%d r%u=0x%08x\n", cs->cpu_index, r, cpu->env.regs[r]);
                }
                for (unsigned t = 0; t < NUM_GTIMERS; t++) {
                    fprintf(stderr, "Z50_TIMER_STATE cpu=%d timer=%u ctl=0x%" PRIx64 " cval=0x%" PRIx64 "\n",
                            cs->cpu_index, t, cpu->env.cp15.c14_timer[t].ctl, cpu->env.cp15.c14_timer[t].cval);
                }
            }
        }
        vm_stop(RUN_STATE_PAUSED);
        cpu_exit(current_cpu);
    }
}

/* Narrow hypotheses inferred from startup, deliberately not a whole MMIO RAM.
 * 04264000: startup write, then native 11f9da9e/dab8 read/modify/write bit3
 * (relocated a2a40646/660); retain the value. +20 remains startup-write-only.
 * 04281020/+28/+2c: configuration read/modify/write; reset zero is provisional.
 * Anything outside this exact whitelist still stops. */
static int z50_early_index(hwaddr addr)
{
    switch (addr) {
    case 0x04264000: return 0;
    case 0x04264020: return 1;
    case 0x04281020: return 2;
    case 0x04281028: return 3;
    case 0x0428102c: return 4;
    /* 1002012c clears/loads this counter-control block before CNTFRQ setup. */
    case 0x04266000: return 5;
    case 0x04266008: return 6;
    case 0x0426600c: return 7;
    case 0x04266010: return 8;
    default: return -1;
    }
}

static void z50_mmio_trace(hwaddr addr, unsigned size, bool write, uint64_t value)
{
    static int quiet = -1;
    static int capture_trace = -1;
    static int serial_dma_trace = -1;
    if (quiet < 0) { quiet = getenv("Z50_MMIO_QUIET") != NULL; }
    if (capture_trace < 0) { capture_trace = getenv("Z50_CAPTURE_TRACE") != NULL; }
    if (serial_dma_trace < 0) { serial_dma_trace = getenv("Z50_SERIAL_DMA_TRACE") != NULL; }
    if (quiet && !(capture_trace && ((addr >= 0x20060000 && addr < 0x20070000) ||
         (addr >= 0x20100000 && addr < 0x20400000))) &&
        !(serial_dma_trace && ((addr >= 0x2c020010 && addr <= 0x2c02008c) ||
         (addr >= 0x2c030010 && addr <= 0x2c03008c) ||
         (addr >= 0x2c080100 && addr < 0x2c080268)))) { return; }
    uint32_t pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
    fprintf(stderr, "Z50_MMIO %c 0x%08" HWADDR_PRIx " size=%u value=0x%08" PRIx64
            " pc=0x%08x\n", write ? 'W' : 'R', addr, size, value, pc);
}

/* Two symmetric initialization blocks, seen at 10024c6c and 10025354.
 * Writes are retained; reads of an unwritten register still stop.
 * Completion/W1C transitions are hypotheses from trigger -> poll -> ack code.
 * This is a transaction model, not an electrical DDR/PHY simulation. */
static bool z50_ddr_write(Z50LabState *s, hwaddr addr, uint32_t value)
{
    /* Offsets observed on the original boot path; value semantics remain
     * provisional for configuration words. Other writes are not accepted. */
    static const unsigned allowed[] = {
        0x0, 0x100, 0x10c, 0x1004, 0x1008, 0x100c, 0x1010, 0x1014,
        0x1020, 0x1024, 0x1028, 0x102c, 0x1030, 0x1038, 0x2000, 0x2100,
        0x2300, 0x2408, 0x2414, 0x3000, 0x3100, 0x3118, 0x3300, 0x3318,
        0x3404, 0x3408, 0x340c, 0x3500, 0x3504, 0x3508, 0x350c, 0x3510,
        0x3514, 0x3600, 0x3604, 0x360c, 0x3610, 0x3614, 0x3618, 0x361c,
        0x3620, 0x3624, 0x3628, 0x362c, 0x3630, 0x3634, 0x3700, 0x3708,
        0x370c, 0x3800, 0x3804, 0x3808, 0x3900, 0x3904, 0x3a00, 0x3a04,
        0x3b00, 0x3b04, 0x4000, 0x4100, 0x4300, 0x4400, 0x4404, 0x4408,
        0x8000, 0x8010, 0x8030, 0x8040, 0x8800, 0x8810, 0x8830, 0x8c00,
        0x8c10, 0x8c30, 0x9000, 0x9010, 0x9030, 0x9040, 0x9800, 0x9810,
        0x9830, 0x9c00, 0x9c10, 0x9c30, 0xa000, 0xa010, 0xa030, 0xa040,
        0xa800, 0xa810, 0xa830, 0xac00, 0xac10, 0xac30, 0xb000, 0xb010,
        0xb030, 0xb040, 0xb800, 0xb810, 0xb830, 0xbc00, 0xbc10, 0xbc30,
        0xc000, 0xc010, 0xc030, 0xc040, 0xc800, 0xc810, 0xc830, 0xcc00,
        0xcc10, 0xcc30, 0xe000, 0xe100, 0xe400, 0xe600, 0xe604, 0xe608,
        0xe700, 0xe704, 0xe708, 0xe70c, 0xe710, 0x10010, 0x10014, 0x10018,
        0x1001c, 0x10020, 0x10024, 0x10030, 0x10034, 0x10040, 0x10044, 0x10048,
        0x10050, 0x10054, 0x10058, 0x1005c, 0x10060, 0x10074, 0x10078, 0x1007c,
        0x10080, 0x10094, 0x10098, 0x1009c, 0x100a0, 0x100b8, 0x100e4, 0x100e8,
        0x100ec, 0x100f0, 0x10128, 0x1012c, 0x10130, 0x10134, 0x10148, 0x1014c,
        0x10150, 0x10154, 0x10820, 0x10824, 0x10828, 0x1082c, 0x10840, 0x10850,
        0x10910,
    };
    unsigned index, off;
    bool phy;
    bool found = false;
    hwaddr bank;
    if (addr < 0x20020000 || addr >= 0x20060000 || (addr & 3)) {
        return false;
    }
    index = (addr - 0x20020000) / 4;
    bank = addr & ~0x1ffffULL;
    off = addr - bank;
    for (unsigned n = 0; n < ARRAY_SIZE(allowed); n++) {
        if (allowed[n] == off) { found = true; break; }
    }
    if (!found) { return false; }
    phy = (off & ~0x30U) == 0x8000 || (off & ~0x30U) == 0x8800 ||
          (off & ~0x30U) == 0x8c00 || (off & ~0x30U) == 0x9000 ||
          (off & ~0x30U) == 0x9800 || (off & ~0x30U) == 0x9c00 ||
          (off & ~0x30U) == 0xa000 || (off & ~0x30U) == 0xa800 ||
          (off & ~0x30U) == 0xac00 || (off & ~0x30U) == 0xb000 ||
          (off & ~0x30U) == 0xb800 || (off & ~0x30U) == 0xbc00 ||
          (off & ~0x30U) == 0xc000 || (off & ~0x30U) == 0xc800 ||
          (off & ~0x30U) == 0xcc00;
    /* Status registers are acknowledged by writing the observed completion bit. */
    if (off == 0x2300 || off == 0x3300 || off == 0x3318 || off == 0x4300 || off == 0xe300 ||
        (phy && (off & 0x30) == 0x30)) {
        s->ddr_regs[index] &= ~value;
    } else {
        s->ddr_regs[index] = value;
    }
    s->ddr_written[index] = true;
    if ((off == 0x2100 || off == 0x3100 || off == 0x3118 || off == 0x4100 || off == 0xe100) && (value & 1)) {
        s->ddr_regs[index + 0x200 / 4] |= 1;
        s->ddr_written[index + 0x200 / 4] = true;
        if (off == 0x3118) {
            /* 10025c10 and symmetric bank: nonzero PHY result is an error.
             * Assumption: virtual RAM has no training failure. */
            unsigned result_index = (bank + 0x1016c - 0x20020000) / 4;
            s->ddr_regs[result_index] = 0;
            s->ddr_written[result_index] = true;
        }
    }
    if (phy && (off & 0x30) == 0x10 && (value & 1)) {
        s->ddr_regs[index + 0x20 / 4] |= 1;
        s->ddr_written[index + 0x20 / 4] = true;
    }
    z50_mmio_trace(addr, 4, true, value);
    return true;
}

/* Original 1002c1a4 programs a 16 KiB block fill for the BSS. */
static bool z50_fill_access(Z50LabState *s, hwaddr addr, unsigned size,
                           bool write, uint64_t *value)
{
    /* Keep the real bounded DMA fill and IRQ103 below. The v8 shim
     * acknowledged completion without writing BSS/GUI memory. */
    unsigned off = addr - 0x20070000;
    if (addr < 0x20070000 || off >= sizeof(s->fill_regs) || (off & 3) || size != 4) {
        return false;
    }
    if (!write) {
        *value = s->fill_regs[off / 4];
    } else if (off == 8) {
        s->fill_regs[2] &= ~*value;
    } else {
        s->fill_regs[off / 4] = *value;
        if (off == 0x10 && (*value & 1)) {
            uint32_t base = s->fill_regs[0x30 / 4];
            uint32_t width = s->fill_regs[0x20 / 4] & 0xffff;
            uint32_t stride = s->fill_regs[0x24 / 4] & 0xffff;
            uint32_t rows = s->fill_regs[0x28 / 4];
            static const uint8_t zeros[0x4000];
            uint64_t end = (uint64_t)base + (uint64_t)rows * stride; (void)end;
            bool bss = width == sizeof(zeros) && stride == width && z50_display_ram_range(base,(uint64_t)rows*stride);
            /* 1008d9c6 now clears the original 720x480x4 GUI buffers. */
            bool gui = s->graphics_profile && width && width <= sizeof(zeros) && stride >= width && z50_display_ram_range(base,(uint64_t)rows*stride);
            if ((!bss && !gui) || rows == 0 ||
                s->fill_regs[0x18 / 4] != 0 || !(s->fill_regs[0x14 / 4] & 1) ||
                (gui && (s->fill_regs[0x1c / 4] || s->fill_regs[0x2c / 4]))) {
                /* WI IMPTRAN0: 1008f372 acknowledges bit 4, 101d9dee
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
                cpu_physical_memory_write(base + row * stride, zeros, width);
            }
            s->fill_regs[2] |= 1;
            if (s->graphics_profile) { s->fill_regs[0x10 / 4] = 2; }
            fprintf(stderr, "Z50_DMA_ZERO base=0x%08x bytes=0x%x rows=%u\n", base, rows * stride, rows);
        } else if (off == 0x10 && !*value && s->graphics_profile) {
            s->fill_regs[0x10 / 4] = 2; /* 1008db10 polls stopped state */
        }
    }
    if (s->graphics_profile) {
        /* 1008d8ae registers channel zero ISR 1008d866 on IRQ 103. */
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 103 - 32),
                     (s->fill_regs[2] & s->fill_regs[1]) != 0);
    }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* 10020180 initializes this 16-byte channel; 100201ec polls status bit 1
 * at +3 and transmits through +4. No receive or UART IRQ is modeled yet. */
static bool z50_uart_access(Z50LabState *s, hwaddr addr, unsigned size,
                          bool write, uint64_t *value)
{
    unsigned off = addr - 0x2c090000;
    if (addr < 0x2c090000 || off >= 16 || off + size > 16 || size > 2) {
        return false;
    }
    if (write) {
        for (unsigned i = 0; i < size; i++) {
            s->uart_regs[off + i] = *value >> (i * 8);
        }
        if (off == 4 && (s->uart_regs[1] & 1)) {
            uint8_t ch = *value;
            if (qemu_chr_fe_backend_connected(&s->uart)) {
                qemu_chr_fe_write_all(&s->uart, &ch, 1);
            } else {
                putchar(ch);
                fflush(stdout);
            }
        }
    } else {
        *value = 0;
        for (unsigned i = 0; i < size; i++) {
            uint8_t v = s->uart_regs[off + i];
            if (off + i == 3 && (s->uart_regs[1] & 1)) {
                v |= 2; /* Host sink consumes each transmitted character immediately. */
            }
            *value |= (uint64_t)v << (i * 8);
        }
    }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

static void z50_clock_irq(Z50LabState *s)
{
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 250 - 32),
        (s->setup_regs[0x7004 / 4] & s->setup_regs[0x7008 / 4] & 1) != 0);
}

static void z50_clock_complete(void *opaque)
{
    Z50LabState *s = opaque;
    uint32_t bit = 1U << ((s->clock_transaction >> 12) & 7);
    if (s->clock_transaction & 0x100) { s->setup_regs[0x700c / 4] |= bit; }
    else { s->setup_regs[0x700c / 4] &= ~bit; }
    s->setup_regs[0x7004 / 4] |= 1;
    z50_clock_irq(s);
    fprintf(stderr, "Z50_CLOCK_COMPLETE status=0x%x irq250=%u\n",
        s->setup_regs[0x700c / 4], s->setup_regs[0x7008 / 4] & 1);
}

static bool z50_setup_access(Z50LabState *s, hwaddr addr, unsigned size,
                           bool write, uint64_t *value)
{
    unsigned off = addr - 0x04280000;
    unsigned i = off / 4;
    bool z50_extra_config = (off == 0x3c || off == 0x40) &&
        !getenv("Z50_NO_EXTRA_SETUP");
    bool config = z50_extra_config || off == 0x30 || off == 0x34 || off == 0x38 || off == 0x44 ||
        (s->recovery_profile && off >= 0x64 && off <= 0x70) || /* 101f2538 indexed configuration */
        (off >= 0x78 && off <= 0x88) || (off >= 0x1000 && off <= 0x1014) ||
        off == 0x1024 || (off >= 0x1138 && off <= 0x114c) ||
        (s->recovery_profile && (off == 0x1018 || off == 0x101c)) || /* 10616a70 table */
        (off >= 0x2000 && off <= 0x242c && (off & 0xff) < 0x30);
    bool clock_command = off == 0x7000 || off == 0x7004 || off == 0x7010 ||
        (s->recovery_profile && (off == 0x7008 || (off == 0x700c && !write)));
    /* 101d7dbe sets/clears individual bits under a software lock. Initial
     * contents are synthetic zero in the platform profile; no clock effect. */
    bool runtime_gate = (s->platform_profile && (off == 0x1058 || off == 0x105c)) ||
        (s->driver_fifo_depth && off == 0x1034); /* 101d7d92 locked bit set/clear */
    if (addr < 0x04280000 || off >= 0x8000 || (off & 3) || size != 4 ||
        (!config && !clock_command && !runtime_gate)) {
        return false;
    }
    if (write) {
        /* C2.60 1008e4d0 configures resource 6d then asserts it at
         * 101af16c. A powered idle lens signals readiness on EXTINT9. */
        if (s->lens_enabled && off == 0x221c && (*value & 1) &&
            !(s->setup_regs[i] & 1) && (s->setup_regs[0x231c / 4] & 1) &&
            !s->lens.waiting && !s->lens.length && !s->lens.offset) {
            s->lens_high = true;
            s->lens.waiting = true;
            timer_mod(s->lens_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
            fprintf(stderr, "Z50_LENS_WAKE request=6d edge=96 hypothesis=1\n");
        }
        if (off == 0x7004) { s->setup_regs[i] &= ~*value; }
        else { s->setup_regs[i] = *value; }
        s->setup_written[i] = true;
        z50_v9_sensor_cs_write(&s->v6, addr, size, *value);
        if (off == 0x7010 && *value == 0xa1) {
            if (s->recovery_profile) {
                s->clock_transaction = s->setup_regs[0x7000 / 4];
                timer_mod(s->clock_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000);
            } else { s->setup_regs[0x7004 / 4] |= 1; }
            s->setup_written[0x7004 / 4] = true;
        }
        if (s->recovery_profile && (off == 0x7004 || off == 0x7008)) { z50_clock_irq(s); }
    } else {
        if (!s->setup_written[i] && !z50_extra_config && off != 0x34 && off != 0x38 && off != 0x44 && !runtime_gate &&
            !(s->recovery_profile && (off == 0x7008 || off == 0x700c))) { return false; }
        *value = s->setup_regs[i];
        if (off == 0x2014) {
            static int card = -1;
            if (card < 0) {
                card = drive_get(IF_SD, 0, 0) != NULL;
                fprintf(stderr, "Z50_CARD_DETECT gpio_resource=0x5b reg=04282014 bit=14 active_low=1 card=%d source=z62_qemu_analogue\n", card);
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
                    fprintf(stderr, "Z50_TFT_TILT gpio_resource=0x5f reg=04282018 bit=2 active_low_selfie=1 normal=1 hypothesis=1\n");
                }
            }
            if (tft_normal) {
                *value |= 0x0004ULL;
            }
        }
    }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* 101044e6 saves these exact addresses through the table at a18fbcbc.
 * Hardware reset contents are unavailable: this profile explicitly supplies
 * synthetic state (zero or a diagnostic pattern), with +38 bit 0 initially ready.
 * Do not enable this hypothesis in the phase4 baseline machines. */
static const uint32_t z50_platform_saved_addresses[] = {
    0x20010038, 0x2001003c, 0x20010100, 0x20010104, 0x20010108,
    0x2001010c, 0x20010110, 0x20010114, 0x20010118, 0x2001011c,
    0x20015004, 0x20015020, 0x20015024, 0x20015028, 0x2001502c,
    0x20015030, 0x20015034, 0x20015038, 0x2001503c,
};

static void z50_platform_complete(void *opaque)
{
    Z50LabState *s = opaque;
    s->platform_regs[0x38 / 4] |= 1;
    fprintf(stderr, "Z50_PLATFORM_COMPLETE ready=1\n");
}

static bool z50_platform_access(Z50LabState *s, hwaddr addr, unsigned size,
                               bool write, uint64_t *value)
{
    unsigned off, index;
    bool config = false, saved = false;
    if (!s->platform_profile || size != 4 || (addr & 3)) { return false; }
    /* Save/read and restore/write windows are paired by 101044e6/101042dc.
     * Shared backing is a model hypothesis, not a confirmed physical alias. */
    if ((!write && addr >= 0x20014800 && addr < 0x20015000) ||
        (write && addr >= 0x24074000 && addr < 0x24074800)) {
        if (write) {
            if (s->platform_regs[0x60 / 4] != 1) { return false; }
            s->platform_saved[(addr - 0x24074000) / 4] = *value;
        } else {
            /* Debugger inspection is side-effect free and need not open the gate. */
            if (current_cpu && s->platform_regs[0x44 / 4] != 1) { return false; }
            *value = s->platform_saved[(addr - 0x20014800) / 4];
        }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    if (addr < 0x20010000 || addr >= 0x20017000) { return false; }
    off = addr - 0x20010000;
    index = off / 4;
    for (unsigned n = 0; n < ARRAY_SIZE(z50_platform_saved_addresses); n++) {
        if (addr == z50_platform_saved_addresses[n]) { saved = true; break; }
    }
    /* Exact table-driven stores in 101042dc: four 23+8-word groups,
     * four 8-word groups, four scalar words, four 9-word groups and five tails. */
    config = (off >= 0x3000 && off < 0x3400 &&
              ((off & 0xff) < 0x5c || ((off & 0xff) >= 0xbc && (off & 0xff) < 0xdc))) ||
             (off >= 0x6a00 && off < 0x6a80) ||
             (off >= 0x5010 && off <= 0x501c) ||
             (off >= 0x2000 && off < 0x2064 && (off & 0x3f) < 0x24) ||
             (off >= 0x2100 && off < 0x2164 && (off & 0x3f) < 0x24) ||
             off == 0x2648 || off == 0x2490 || off == 0x24a0 ||
             off == 0x2790 || off == 0x2798;
    if (!saved && !config && off != 0x34 && off != 0x44 && off != 0x60) {
        return false;
    }
    if (write) {
        if (saved && current_cpu && s->platform_regs[0x60 / 4] != 1) { return false; }
        if ((off == 0x34 || off == 0x44 || off == 0x60) && *value > 1) { return false; }
        s->platform_regs[index] = *value;
        s->platform_written[index] = true;
        if (off == 0x34 && *value == 1) {
            /* Observed command -> poll bit 0. One microsecond is an explicit
             * virtual latency hypothesis, not a measured hardware duration. */
            s->platform_regs[0x38 / 4] &= ~1U;
            timer_mod(s->platform_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000);
            fprintf(stderr, "Z50_PLATFORM_COMMAND ready=0 latency_ns=1000\n");
        }
    } else {
        if (!saved && !s->platform_written[index]) { return false; }
        *value = s->platform_regs[index];
    }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* 1031fd78: IRQ dispatcher reads +8 and acknowledges the same bits.
 * 1031fe54/feb4/fefa/ffdc configure five channels via +0/+4/+c/+14.
 * This models only configuration and an empty pending register. External
 * signal levels (+10), event production and delivery to IRQ 237 remain unknown. */
static bool z50_event_access(Z50LabState *s, hwaddr addr, unsigned size,
                            bool write, uint64_t *value)
{
    unsigned off = addr - 0x2b000000;
    if (!s->platform_profile || size != 4) { return false; }
    if (s->recovery_profile && addr == 0x2b000010 && !write) {
        /* 1031ffae samples five input pairs. Explicit disconnected-low
         * recovery input hypothesis, consistent with no external events. */
        static bool reported;
        const char *input = getenv("Z50_STORAGE_INPUTS");
        *value = input ? g_ascii_strtoull(input, NULL, 0) : 0;
        if (input && !reported) {
            fprintf(stderr, "Z50_STORAGE_INPUT_HYPOTHESIS value=0x%08" PRIx64 " reg=0x2b000010 discovery_only=1\n", *value);
            reported = true;
        }
        z50_mmio_trace(addr, size, false, *value);
        return true;
    }
    if (write && addr == 0x28000000 && *value == 0xf) {
        z50_mmio_trace(addr, size, write, *value);
        return true; /* Exact initialization store at 1031fe3e, effect unknown. */
    }
    if (addr < 0x2b000000 || (off != 0 && off != 4 && off != 8 && off != 12 && off != 20)) {
        return false;
    }
    if (write) {
        if (off == 8) { s->event_regs[off / 4] &= ~*value; }
        else { s->event_regs[off / 4] = *value; }
    } else { *value = s->event_regs[off / 4]; }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* Narrow init transactions from 1017f9e6, 10068cb0, 10109a56, 100cbae0.
 * Two control words and one disabled-channel word have synthetic zero reset.
 * Write-only commands are NOT exposed as readable RAM or completed transfers. */
static bool z50_driver_init_access(Z50LabState *s, hwaddr addr, unsigned size,
                                 bool write, uint64_t *value)
{
    int index = -1;
    if (!s->driver_fifo_depth || size != 4) { return false; }
    if (addr == 0x0428002c && !write) {
        /* 101f2514 extracts low five bits, stored by 10091d94. Hardware
         * meaning/reset value is unavailable; explicit synthetic input zero. */
        *value = 0;
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    switch (addr) {
    case 0x2c020000: index = 0; break;
    case 0x2c030000: index = 1; break;
    case 0x2c080000: index = 2; break;
    default: break;
    }
    if (index >= 0) {
        uint32_t mask = index == 2 ? 3 : 0x90000000;
        if (write) {
            if (*value & ~mask) { return false; }
            s->driver_control[index] = *value;
            if (index == 1 && s->audio_rx_timer && !(*value & 0x80000000u)) {
                timer_del(s->audio_rx_timer);
                s->audio_rx_count = 0;
            }
        } else { *value = s->driver_control[index]; }
    } else if (!write) {
        return false;
    } else if ((addr == 0x0426f004 && *value == 0) ||
               ((addr == 0x0426f000 || addr == 0x0426f010) && *value == 0xff)) {
        /* Only the three initialization stores; GPIO signals remain unknown. */
    } else if ((addr == 0x2c018028 || addr == 0x2c019028 ||
                addr == 0x2c01a028 || addr == 0x2c01b028) && *value == 0x2ff) {
        /* Initialization acknowledges all pending causes in these channels.
         * No pending sources or channel IRQs are produced by this profile. */
    } else if (addr >= 0x04281238 && addr <= 0x0428124c && !(addr & 3)) {
        /* Clock enable commands from the pointer table at a1806e94. */
    } else { return false; }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* Optional EX MCU protocol test peer. It validates the fixed packet size,
 * route, trailer and additive checksum. It does not run the EX MCU firmware,
 * drive a shutter, supply calibration, or produce sensor samples.
 * Bounded channel-9 command 2/4 replies are implemented by default.
 * A separate opt-in supplies channel-13 idle and absence reports; it does
 * not implement lens-channel transactions or establish LensInfo readiness. */
static Z50LabState *z50_bus_wait_state;
/* Bits of the EXMCU GPIO block that armed models actually drive.
 * The bus-wait hook freezes a polling core only when the needed
 * bits have no model behind them (nothing is ever fabricated). */
static uint32_t z50_exmcu_known_mask(hwaddr pa)
{
    Z50LabState *s = z50_bus_wait_state;
    uint32_t known = 0;
    if (!s) { return 0; }
    if (pa == 0x04282014) {
        if (getenv("Z50_EXMCU_SERIAL_IDLE_TEST")) { known |= 0x40; }
        if (s->exmcu_capture_sync_test) { known |= 0x80; }
        /* The SYSTEM peer drives the GPIO world at runtime. */
        if (getenv("Z50_EXMCU_SYSTEM")) { known |= 0xc0; }
    }
    return known;
}

static void z50_exmcu_irq(Z50LabState *s)
{
    if (s->lens_enabled) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 74 - 32),
                     (s->exmcu_gpio_pending & ~s->exmcu_gpio_mask & 0x200) != 0);
    }
    if (s->exmcu_capture_sync_test) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 65 - 32),
                    (s->exmcu_gpio_pending & ~s->exmcu_gpio_mask & 1) != 0);
    }
    for (unsigned bit = 2; bit <= 3; bit++) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 65 + bit - 32),
                    (s->exmcu_gpio_pending & ~s->exmcu_gpio_mask & (1U << bit)) != 0);
    }
}

/* CAPCOM has a separate request/completion wire pair, not a packet ACK.
 * Native 1017cd70/98 assert GPIO0x65 (04282018 bit8); GPIO0x54 is input bit7
 * at04282014, interrupt index0/IRQ65. Its 1017cdc0 callback delivers
 * 03030024/25 -> 1010416e -> 10104094 -> CAPSEQ03030004/05.
 * The explicit test peer supplies a completion edge 100us after a request.
 * This is a functional timing hypothesis, not shutter/mechanical emulation. */
static void z50_exmcu_capture_sync_complete(void *opaque)
{
    Z50LabState *s = opaque;
    s->exmcu_capture_sync_level = true;
    s->exmcu_gpio_pending |= 1;
    z50_exmcu_irq(s);
    fprintf(stderr, "Z50_EXMCU_CAPTURE_SYNC_TEST irq=65 cause=1 latency_ns=100000 diagnostic_only=1\n");
}

#ifdef QEMU_SOCKETS_H /* S164 bridge guard: host tests stub qemu/sockets.h */
static bool z50_exmcu_bridge_io(Z50LabState *s, uint8_t *buf, size_t len, bool out)
{
    size_t done = 0;
    while (done < len) {
        ssize_t n = out ? send(s->exmcu_bridge_fd, (const char *)buf + done, len - done, 0)
                        : recv(s->exmcu_bridge_fd, (char *)buf + done, len - done, 0);
        if (n <= 0) {
            fprintf(stderr, "Z50_EXMCU_BRIDGE_CLOSED dir=%s done=%zu len=%zu\n", out ? "out" : "in", done, len);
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
            fprintf(stderr, "Z50_EXMCU_BRIDGE_PROTOCOL record=0x%02x\n", rec[0]);
            return;
        }
        if (s->exmcu_rx_count >= ARRAY_SIZE(s->exmcu_rx)) {
            fprintf(stderr, "Z50_EXMCU_BRIDGE_DROP channel=%u reason=reply_queue_full vms=%" PRIu64 "\n", rec[1], vms);
            continue;
        }
        unsigned index = (s->exmcu_rx_head + s->exmcu_rx_count) % ARRAY_SIZE(s->exmcu_rx);
        memcpy(s->exmcu_rx[index], rec + 1, 256);
        s->exmcu_rx_count++;
        s->exmcu_bridge_frames_in++;
        queued = true;
        fprintf(stderr, "Z50_EXMCU_BRIDGE_RX channel=%u route=%u length=%u body0=0x%02x queued=%u vms=%" PRIu64 "\n",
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
        fprintf(stderr, "Z50_EXMCU_BRIDGE_FAILED addr=%s\n", addr);
        g_free(addr);
        exit(1);
    }
    fprintf(stderr, "Z50_EXMCU_BRIDGE_CONNECTED addr=%s step_ms=%u model=ex1630_unicorn\n", addr, s->exmcu_bridge_step_ms);
    g_free(addr);
    s->exmcu_bridge_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_exmcu_bridge_tick, s);
    timer_mod(s->exmcu_bridge_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000LL);
}
#else
static void z50_exmcu_bridge_send(Z50LabState *s, const uint8_t *tx) { (void)s; (void)tx; }
static void z50_exmcu_bridge_init(Z50LabState *s) { s->exmcu_bridge_fd = -1; }
#endif

/* Z50_EXMCU_BOOT_FRAMES = "delay_ms:channel:route:hexbody;..." - the delay of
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
    fprintf(stderr, "Z50_EXMCU_KEY index=%u queued=%u\n", s->exmcu_key_index++, s->exmcu_rx_count);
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
        fprintf(stderr, "Z50_EXMCU_BOOT_FRAME_REJECT index=%u reason=format\n", s->exmcu_boot_next);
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
        fprintf(stderr, "Z50_EXMCU_RTC channel=7 period_ms=1000 hypothesis=1\n");
    }
    z50_exmcu_report(s, channel, route, body, length);
    fprintf(stderr, "Z50_EXMCU_BOOT_FRAME index=%u channel=%u route=%u length=%u queued=%u supplied=1\n",
            s->exmcu_boot_next, channel, route, length, s->exmcu_rx_count);
    if (z50_exmcu_boot_entry(++s->exmcu_boot_next, &delay)) {
        timer_mod(s->exmcu_boot_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + delay * 1000000LL);
    }
}

static void z50_exmcu_packet(Z50LabState *s)
{
    const uint8_t *tx = s->exmcu_tx;
    uint8_t sum = 0;
    for (unsigned i = 0; i < 256; i++) { sum += tx[i]; }
    unsigned length = lduw_le_p(tx + 2);
    bool valid = sum == 0xff && length <= 240 && tx[1] >= 1 && tx[1] <= 3 &&
                 tx[252] == 1 && tx[253] == 1;
    s->exmcu_tx_ack = valid;
    s->exmcu_tx_ready = true;
    s->exmcu_gpio_pending |= 4;
    fprintf(stderr, "Z50_EXMCU_TEST_TX channel=%u length=%u command=%u checksum=%02x valid=%u data=",
            tx[0], length, tx[8], sum, valid);
    for (unsigned i = 0; i < MIN(length, 32); i++) { fprintf(stderr, "%02x", tx[8+i]); }
    fprintf(stderr, "\n");
    if (s->exmcu_bridge_fd >= 0) {
        z50_exmcu_bridge_send(s, tx);
        z50_exmcu_irq(s);
        return;
    }
    static int system_peer = -1;
    if (system_peer < 0) {
        system_peer = getenv("Z50_EXMCU_SYSTEM") != NULL;
        if (system_peer) {
            fprintf(stderr, "Z50_EXMCU_SYSTEM_MODEL family=1 source=eg_codec_0x1024331c mcu_version=02.10.00 hypothesis=1\n");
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
                fprintf(stderr, "Z50_EXMCU_SYSTEM_R8_REPLY mode=%s value=0x%02x hypothesis=1 decoder=0x1024437e\n",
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
                fprintf(stderr, "Z50_EXMCU_SYSTEM_R12_REPLY value=0x%02x hypothesis=1 decoder=0x10244492\n", r12_value);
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
                fprintf(stderr, "Z50_EXMCU_SYSTEM_RA_REPLY id=0xb empty=1 hypothesis=1 decoder=0x1024440e\n");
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
                fprintf(stderr, "Z50_EXMCU_SYSTEM_STATUS id=3 length=0x6a fields=zero hypothesis=1\n");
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
                fprintf(stderr, "Z50_EXMCU_TEST_REJECT reason=reply_queue_full\n");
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
            fprintf(stderr, "Z50_EXMCU_SYSTEM_REPLY request=%u reply=%u length=%u queued=%u pushed=%d hypothesis=1\n",
                    tx[8], body[0], body_length, s->exmcu_rx_count, packet >= (send_status ? 1 : 0));
        }
        if (!version_reply && tx[8] != 8 && tx[8] != 0xa && tx[8] != 0xc) {
            fprintf(stderr, "Z50_EXMCU_SYSTEM_UNMODELED request=%u length=%u\n", tx[8], length);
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
            fprintf(stderr, "Z50_EXMCU_LENS_MODEL channel=13 reply=ack source=camera_ram_0xc18da914 hypothesis=1\n");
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
        fprintf(stderr, "Z50_EXMCU_LENS_UNMODELED request=%u length=%u\n", tx[8], length);
    }
    if (lens_ack && valid && tx[0] == 0x0d && lens_boot_request) {
        if (s->exmcu_rx_count >= ARRAY_SIZE(s->exmcu_rx)) {
            fprintf(stderr, "Z50_EXMCU_TEST_REJECT reason=reply_queue_full channel=13\n");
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
            fprintf(stderr, "Z50_EXMCU_LENS_ACK request=%u sequence=%u reply=0x%02x queued=%u\n",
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
            fprintf(stderr, "Z50_EXMCU_LV_START_MODEL channels=10,13 source=eg_codecs_0x10245845_0x10245342 hypothesis=1\n");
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
            fprintf(stderr, "Z50_EXMCU_LV_VR_POLL_MODEL ops=b0,a0,a5,a6,e0 source=eg_table_0x11391fd0 hypothesis=1\n");
        }
    }
    if (lv_start_ack && lv_vr_poll && valid && tx[0] == 10 && tx[8] != 1 && tx[8] != 0x54) {
        fprintf(stderr, "Z50_EXMCU_LV_CH10_OTHER command=%u length=%u b16=0x%02x b24=0x%02x b25=0x%02x\n",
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
            fprintf(stderr, "Z50_EXMCU_LENS_UNMODELED request=%u length=%u\n", tx[8], length);
        }
        if (ch10_c1 || ch10_54 || ch13_lv || ch10_e0 || lens_phase4 || lens_poll) {
            if (s->exmcu_rx_count >= ARRAY_SIZE(s->exmcu_rx)) {
                fprintf(stderr, "Z50_EXMCU_TEST_REJECT reason=reply_queue_full channel=%u\n", tx[0]);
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
                fprintf(stderr, "Z50_EXMCU_LV_ACK channel=%u request=0x%02x sub=0x%02x rx_len=%u reply=0x%02x seq=%u queued=%u hypothesis=1\n",
                        tx[0], tx[8], ch10_c1 ? tx[24] : 0, ch10_c1 ? tx[16] : 0, rx[8], tx[12], s->exmcu_rx_count);
            }
        }
    }
    uint8_t response = valid && tx[0] == 9 && tx[8] == 2 && length == 6 ? 3 :
                       valid && tx[0] == 9 && tx[8] == 4 && length == 5 ? 5 : 0;
    /* C1.20 1027b808 serializes a 151-byte image-control request. Native
     * 100ff21a -> 10108c3e checks the A1 query's 17 returned bytes and an
     * additive checksum+1. Opt-in empty register-bank hypothesis; no measured
     * sensor identity, calibration or physical serial-bus timing is supplied.
     * It supplies neither sensor samples nor RAW/ISP completion interrupts. */
    bool image_reply = valid && s->exmcu_image_control_test && tx[0] == 10 &&
                       tx[8] == 1 && length == 151 && tx[24] == 0xa1;
    if (image_reply) {
        response = tx[8] + 1;
    }
    /* C1.20 channel 13: route 1157098c -> protocol 1027af98.
     * Serializers 1027b0a0/1027b0e2 produce 16-byte requests.
     * This hypothesis is limited to observed no-lens control operations.
     * C1.20's native bootstrap also sends command 1 with argument 2 before
     * the idle argument 0. Command 2 remains restricted to argument 0.
     * The remaining fixed argument bytes are checked below. Byte +4
     * is the operation sequence;
     * +5 is a result (zero = no error). Never ACK arbitrary lens movement.
     * Decoder 1027b302 copies byte +12 into the 0x91 status report;
     * 10059c14 publishes it as event 03050011. This control-channel report
     * does not establish LensInfo readiness or emulate lens channel 16.
     * This is an emulated controller, not measured EX MCU behavior.
     */
    bool lens_reply = valid && s->exmcu_no_lens && tx[0] == 13 &&
                      length == 16 && (ldl_le_p(tx + 8) == 1 || ldl_le_p(tx + 8) == 2) &&
                      tx[13] == 0 && tx[14] == 0 && tx[15] == 0 &&
                      ldl_le_p(tx + 16) == 0x100 &&
                      (ldl_le_p(tx + 20) == 0 ||
                       (ldl_le_p(tx + 8) == 1 && ldl_le_p(tx + 20) == 2));
    if (lens_reply) { response = 0x80 | tx[8]; }
    unsigned replies = response ? 1 : 0;
    if (lens_reply && !s->exmcu_no_lens_reported) { replies++; }
    if (s->exmcu_rx_count + replies > ARRAY_SIZE(s->exmcu_rx)) {
        s->exmcu_tx_ack = false;
        fprintf(stderr, "Z50_EXMCU_TEST_REJECT reason=reply_queue_full\n");
        replies = 0;
    }
    for (unsigned reply = 0; reply < replies; reply++) {
        unsigned index = (s->exmcu_rx_head + s->exmcu_rx_count) % ARRAY_SIZE(s->exmcu_rx);
        uint8_t *rx = s->exmcu_rx[index];
        memset(rx, 0, 256);
        /* Preserve the request's channel and nonzero wire route. */
        rx[0] = tx[0]; rx[1] = tx[1]; rx[2] = lens_reply ? 16 : image_reply ? 26 : 4;
        rx[8] = response;
        if (image_reply) {
            /* Response header +4 is success, data starts at +8. The A1
             * checksum covers its 17 zero-valued register bytes. */
            rx[8 + 8 + 17] = 1;
        }
        if (lens_reply) {
            rx[12] = tx[12];
            if (!s->exmcu_no_lens_reported) {
                rx[8] = 0x91;
                s->exmcu_no_lens_reported = true;
            }
        }
        rx[252] = rx[253] = 1;
        sum = 0;
        for (unsigned i = 0; i < 255; i++) { sum += rx[i]; }
        rx[255] = 0xff - sum;
        s->exmcu_rx_count++;
        s->exmcu_gpio_pending |= 8;
        fprintf(stderr, "Z50_EXMCU_TEST_REPLY command=%u queued=%u diagnostic_only=1 channel=%u sequence=%u\n",
                rx[8], s->exmcu_rx_count, rx[0], rx[12]);
    }
    z50_exmcu_irq(s);
}

static uint16_t z50_exmcu_shift(Z50LabState *s, unsigned channel, uint16_t tx)
{
    if (channel == 0) {
        if (s->exmcu_tx_count == 0) {
            s->exmcu_tx_ready = s->exmcu_tx_ack = false;
        }
        stw_le_p(s->exmcu_tx + s->exmcu_tx_count, tx);
        s->exmcu_tx_count += 2;
        if (s->exmcu_tx_count == 256) {
            z50_exmcu_packet(s);
            s->exmcu_tx_count = 0;
        }
        return 0xffff;
    }
    if (!s->exmcu_rx_count) { return 0xffff; }
    uint16_t value = lduw_le_p(s->exmcu_rx[s->exmcu_rx_head] + s->exmcu_rx_offset);
    s->exmcu_rx_offset += 2;
    if (s->exmcu_rx_offset == 256) {
        s->exmcu_rx_offset = 0;
        s->exmcu_rx_head = (s->exmcu_rx_head + 1) % ARRAY_SIZE(s->exmcu_rx);
        s->exmcu_rx_count--;
    }
    return value;
}

static bool z50_exmcu_access(Z50LabState *s, hwaddr addr, unsigned size,
                            bool write, uint64_t *value)
{
    if (!s->exmcu_test_device || size != 4) { return false; }
    if (write && addr == 0x04282018 && s->exmcu_capture_sync_test) {
        uint32_t *port = &s->setup_regs[0x2018 / 4];
        uint32_t old = *port, mask = *value >> 16;
        *port = (old & ~mask) | (*value & mask);
        if (mask & 0x100) {
            if ((*port & 0x100) && !(old & 0x100)) {
                s->exmcu_capture_sync_level = false;
                timer_mod(s->exmcu_capture_sync_timer,
                          qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000);
            }
        }
    } else if (!write && (addr == 0x04282014 || addr == 0x04282018)) {
        *value = s->setup_regs[(addr - 0x04280000) / 4];
        if (addr == 0x04282014) {
            *value = (*value & ~0x600ULL) | (s->exmcu_tx_ready ? 0x200 : 0) |
                     (s->exmcu_rx_count ? 0x400 : 0);
            if (s->exmcu_capture_sync_test) {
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
                    fprintf(stderr, "Z50_EXMCU_SERIAL_IDLE_TEST reg=04282014 bit=6 value=1 hypothesis=1 native_rx=0x102f9a8d\n");
                }
            }
            if (serial_idle) { *value |= 0x40; }
        } else {
            if (s->lens_enabled) {
                *value = (*value & ~1ULL) | s->lens_high;
            }
            *value = (*value & ~0x8000ULL) | (s->exmcu_tx_ack ? 0x8000 : 0);
            static int tft_normal = -1;
            if (tft_normal < 0) {
                const char *env = getenv("Z50_TFT_TILT_NORMAL");
                tft_normal = env && !strcmp(env, "1");
                if (tft_normal) {
                    fprintf(stderr, "Z50_TFT_TILT gpio_resource=0x5f reg=04282018 bit=2 active_low_selfie=1 normal=1 hypothesis=1\n");
                }
            }
            if (tft_normal) { *value |= 0x0004ULL; }
        }
    } else if (addr == 0x0426f000) {
        if (write) { s->exmcu_gpio_mask = *value; }
        else { *value = s->exmcu_gpio_mask; }
    } else if (addr == 0x0426f008 && !write) { *value = s->exmcu_gpio_pending; }
    else if (addr == 0x0426f010) {
        if (write) { s->exmcu_gpio_pending &= ~*value; }
        else { *value = s->exmcu_gpio_pending; }
    } else if (addr == 0x0426f014) {
        if (write) { s->exmcu_gpio_polarity = *value; }
        else { *value = s->exmcu_gpio_polarity; }
    } else if (addr == 0x0426f018) {
        if (write) { s->exmcu_gpio_mode = *value; }
        else { *value = s->exmcu_gpio_mode; }
    } else { return false; }
    z50_exmcu_irq(s);
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* Disconnected SPI sinks: channel 9 LCD and channels 6/8 configuration traffic.
 * 1006851a: +14 bit4 TX full; 100685f0: bit2 TX idle; 100684ca: bit5 RX empty.
 * a1802268/a1802328/a1802388: IRQ pairs 205/204, 209/208 and 211/210. SPI clocks also fill RX when the caller
 * discards it. The disconnected sink samples MISO high, not a panel ID/ACK. */
static void z50_panel_irq(Z50SerialSink *p)
{
    Z50LabState *s = p->owner;
    unsigned tx_irq = 193 + p->channel * 2;
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), tx_irq - 32),
                 (p->pending & s->serial_config[p->channel][0x20 / 4] & 3) != 0);
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), tx_irq - 1 - 32),
                 (p->pending & s->serial_config[p->channel][0x20 / 4] & 4) != 0);
}

/* C2.60 1008e258 selects resource 5d (port 6 bit 0), EXTINT9.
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

static void z50_panel_complete(void *opaque)
{
    Z50SerialSink *p = opaque;
    if (!p->active) { return; }
    if (p->channel == 2 && p->owner->lens_enabled) {
        z50_lens_history(p->owner);
        return;
    }
    if (p->channel == 3 && p->owner->lens_enabled && !p->count &&
        (p->owner->serial_config[3][3] & 0x400)) {
        z50_lens_dma(p->owner);
        return;
    }
    if (p->count) {
        if (p->channel == 9) { fprintf(stderr, "Z50_PANEL_TX words=%u data=", p->count); }
        else { fprintf(stderr, "Z50_SPI%u_TX words=%u data=", p->channel, p->count); }
        for (unsigned i = 0; i < p->count; i++) {
            fprintf(stderr, "%04x%s", p->fifo[i], i + 1 == p->count ? "\n" : ",");
        }
    }
    for (unsigned i = 0; i < p->count; i++) {
        unsigned index = (p->rx_head + p->rx_count + i) % ARRAY_SIZE(p->rx_fifo);
        p->rx_fifo[index] = p->owner->exmcu_test_device && p->channel <= 1 ?
            z50_exmcu_shift(p->owner, p->channel, p->fifo[i]) :
            (UINT64_C(1) << (((p->owner->serial_config[p->channel][0x10 / 4] >> 8) & 31) + 1)) - 1;
        if (p->channel == 3 && p->owner->lens_enabled) {
            p->rx_fifo[index] = z50_lens_word(p->owner, p->fifo[i]);
        }
        if (p->channel == 8) {
            p->rx_fifo[index] = z50_v9_sensor_shift(&p->owner->v6, p->fifo[i] & 255, p->rx_fifo[index]);
        }
    }
    p->rx_count += p->count;
    p->count = 0;
    p->pending |= 3; /* TX space and idle causes, 100688ac */
    if (p->rx_count) { p->pending |= 4; }
    z50_panel_irq(p);
}

/* Stock C2.60: 100697ca clears pending causes, 1006925c checks RX
 * before draining. Empty RX and idle TX match the shared serial FIFO reset
 * state. No transfer, data-register read or interrupt is synthesized. */
static bool z50_spi3_idle(unsigned off, bool write, uint64_t *value)
{
    if (off == 0x28 && write && !(*value & ~0x1ffULL)) { return true; }
    if (off == 0x14 && !write) { *value = 0x20 | 4; return true; }
    return false;
}

static bool z50_panel_access(Z50LabState *s, hwaddr addr, unsigned size,
                           bool write, uint64_t *value)
{
    /* Channel 8 uses the same TX/RX/status FIFO as the other SPI channels.
     * Parse once at completion; do not shadow +0x14 status with packet data. */
    if (!s->graphics_profile || addr < 0x2c0a0000 || addr >= 0x2c0a0b00 ||
        size != 4 || (addr & 3)) { return false; }
    unsigned ch = (addr - 0x2c0a0000) / 0x100, off = addr & 0xff;
    if (ch == 3 && s->spi3_idle && s->serial_initialized[ch] &&
        z50_spi3_idle(off, write, value)) {
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    if ((ch > 1 && ch != 6 && ch != 8 && ch != 9 && !(ch == 3 && s->spi3_fifo) && !(ch == 2 && s->lens_enabled)) ||
        !s->serial_initialized[ch]) { return false; }
    Z50SerialSink *p = &s->serial_sink[ch];
    switch (off) {
    case 0:
        if (!write || *value > 0xffff || !p->active ||
            p->count + p->rx_count >= s->driver_fifo_depth) { goto rejected; }
        p->fifo[p->count++] = *value;
        p->pending &= ~1U;
        timer_mod(p->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000);
        break;
    case 4:
        if (write || !p->rx_count) { goto rejected; }
        *value = p->rx_fifo[p->rx_head];
        p->rx_head = (p->rx_head + 1) % ARRAY_SIZE(p->rx_fifo);
        p->rx_count--;
        if (!p->rx_count) { p->pending &= ~4U; }
        break;
    case 0x14:
        if (write) { goto rejected; }
        *value = (!p->rx_count ? 0x20 : 0) |
                 (p->count + p->rx_count >= s->driver_fifo_depth ? 0x10 : 0) |
                 (!p->count ? 4 : 0);
        break;
    case 0x3c:
        if (write) {
            if (*value & ~0xfULL) { goto rejected; }
            s->serial_config[p->channel][off / 4] = *value;
            if (ch == 8 && p->active && !(*value & 1)) {
                z50_v9_sensor_serial_end(&s->v6);
            }
            p->active = *value & 1;
            if (ch == 3 && s->lens_enabled && p->active && !(s->serial_config[3][3] & 0x400) &&
                !s->lens.waiting && s->lens.length && !s->lens.offset) {
                /* C2.60 retries abandoned two-phase commands with a new PIO header. */
                fprintf(stderr, "Z50_LENS_RESTART seq=%u cmd=%02x\n", s->lens.header[1], s->lens.header[3]);
                s->lens.length = s->lens.reply_length = 0;
            }
            if (ch == 3 && s->lens_enabled && p->active && (s->serial_config[3][3] & 0x400)) {
                timer_mod(p->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000);
            }
            if (!p->active) {
                timer_del(p->timer);
                p->count = p->rx_count = p->rx_head = p->pending = 0;
                if (s->exmcu_test_device && ch == 0) {
                    s->exmcu_tx_count = 0;
                    s->exmcu_tx_ready = true;
                }
                if (s->exmcu_test_device && ch == 1) { s->exmcu_rx_offset = 0; }
            }
        } else { *value = s->serial_config[p->channel][off / 4]; }
        break;
    case 0x24:
        if (write) { goto rejected; }
        *value = p->pending;
        break;
    case 0x28:
        if (!write || (*value & ~0x1ffULL)) { goto rejected; }
        p->pending &= ~*value;
        break;
    case 0x20:
        if (write) {
            if (*value & ~0xffULL) { goto rejected; }
            s->serial_config[p->channel][off / 4] = *value;
        } else { *value = s->serial_config[p->channel][off / 4]; }
        break;
    case 0x64:
        if (!write || *value > 1) { goto rejected; }
        if (ch == 8 && p->active && !*value) { z50_v9_sensor_serial_end(&s->v6); }
        p->active = *value;
        s->serial_config[p->channel][off / 4] = *value;
        if (*value) {
            timer_mod(p->timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000);
        } else {
            timer_del(p->timer);
            p->pending = 0;
        }
        break;
    default: return false;
    }
    z50_panel_irq(p);
    z50_mmio_trace(addr, size, write, *value);
    return true;
rejected:
    z50_unknown_access(s, addr, size, write, *value);
    return true;
}

static bool z50_serial_config_access(Z50LabState *s, hwaddr addr, unsigned size,
                                    bool write, uint64_t *value)
{
    if (!s->recovery_profile || size != 4 || addr < 0x2c0a0000 ||
        addr >= 0x2c0a0b00 || (addr & 3)) { return false; }
    unsigned ch = (addr - 0x2c0a0000) / 0x100, off = addr & 0xff;
    uint32_t mask;
    if (!s->serial_initialized[ch]) { return false; }
    switch (off) {
    case 0x08: case 0x18: case 0x1c: case 0x38: mask = 0xff; break;
    case 0x0c: mask = 0xc3f; break; /* 100687de additionally selects DMA */
    case 0x10: mask = 0x1fbf; break;
    case 0x34: mask = UINT32_MAX; break;
    case 0x3c: mask = 0xf; break;
    case 0x4c: mask = 0xffff; break;
    case 0x20: mask = 0xff; break; /* 10068788 and original IRQ handler */
    case 0x64: mask = 0; break; /* 10068824 stops; active master start remains unknown */
    default: return false;
    }
    if (write) {
        if (*value & ~(uint64_t)mask) { return false; }
        s->serial_config[ch][off / 4] = *value;
    } else { *value = s->serial_config[ch][off / 4]; }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* Original 1010e7ce chooses 0x31 for its elapsed-time mode. CAPTG presets
 * fffff45b for the ~3000-unit delay at 10178c64. One microsecond per tick is
 * an explicit timing hypothesis; other clock selectors remain unclocked. */
static void z50_channel_irq(Z50LabState *s, unsigned ch)
{
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 172 + ch - 32),
                 !(s->channel_irq_mask & (1U << ch)) &&
                 (s->channel_pending[ch] & s->channel_config[ch][0][0]));
}

static void z50_channel_schedule(Z50LabState *s)
{
    int64_t next = INT64_MAX;
    for (unsigned ch = 0; ch < 12; ch++) {
        if (s->channel_clocked[ch]) { next = MIN(next, s->channel_deadline[ch]); }
    }
    if (next == INT64_MAX) { timer_del(s->channel_timer); }
    else { timer_mod(s->channel_timer, next); }
}

static uint64_t z50_channel_tick(Z50LabState *s, unsigned ch)
{
    static int64_t clock0_hz = -1;
    if (clock0_hz < 0) {
        const char *hz = getenv("Z50_TIMER_CLOCK0_HZ");
        clock0_hz = hz ? g_ascii_strtoll(hz, NULL, 10) : 0;
        if (clock0_hz < 0 || clock0_hz > 1000000000) { clock0_hz = 0; }
        if (clock0_hz) {
            fprintf(stderr, "Z50_TIMER_HYPOTHESIS config0_hz=%" PRId64 " source=frame_timer_period_1668333\n", clock0_hz);
        }
    }
    switch (s->channel_config[ch][1][1]) {
    case 0x31: return 1000000;                       /* picoseconds per tick */
    case 0x00: return clock0_hz ? 1000000000000LL / clock0_hz : 0;
    default: return 0;
    }
}

static uint32_t z50_channel_count(Z50LabState *s, unsigned ch, int64_t now)
{
    return s->channel_counter[ch] + (s->channel_clocked[ch] ?
            (uint32_t)(((uint64_t)(now - s->channel_epoch[ch]) * 1000) / z50_channel_tick(s, ch)) : 0);
}

static void z50_channel_expire(void *opaque)
{
    Z50LabState *s = opaque;
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    for (unsigned ch = 0; ch < 12; ch++) {
        if (!s->channel_clocked[ch] || s->channel_deadline[ch] > now) { continue; }
        s->channel_counter[ch] = 0;
        s->channel_epoch[ch] = s->channel_deadline[ch];
        s->channel_deadline[ch] += ((uint64_t)s->channel_config[ch][1][2] + 1) * z50_channel_tick(s, ch) / 1000;
        s->channel_pending[ch] |= 1;
        /* 1010e8f6 selects a finite run, 1010eb62/1005b578 program
         * +38 enable and +3c repetition limit. In particular the native
         * 101de518(0, callback) delay is one terminal, NOT a 1MHz ticker.
         * The driver's +58 pointer reads repetitions and its IRQ mask
         * includes bit3 for the finite-run end. Clock rate is still inferred. */
        if (ch <= 4 && s->channel_config[ch][1][0x38 / 4]) {
            s->channel_repetitions[ch]++;
            uint32_t limit = s->channel_config[ch][1][0x3c / 4];
            if (limit && s->channel_repetitions[ch] >= limit) {
                s->channel_clocked[ch] = false;
                s->channel_enable &= ~(1U << ch);
                s->channel_pending[ch] |= 8;
                fprintf(stderr, "Z50_COUNTER_FINITE_END channel=%u repetitions=%u\n",
                        ch, s->channel_repetitions[ch]);
            }
        }
        z50_channel_irq(s, ch);
        static int quiet_counter = -1;
        if (quiet_counter < 0) { quiet_counter = getenv("Z50_MMIO_QUIET") != NULL; }
        if (!quiet_counter || (s->channel_pending[ch] & 8)) {
            fprintf(stderr, "Z50_COUNTER_TERMINAL channel=%u pending=0x%x irq=%u\n",
                    ch, s->channel_pending[ch], 172 + ch);
        }
    }
    z50_channel_schedule(s);
}

/* Original pointer table a1805f40: 12 channels, 23 pointers each. */
static bool z50_channel_access(Z50LabState *s, hwaddr addr, unsigned size,
                              bool write, uint64_t *value)
{
    if (!s->recovery_profile || size != 4 || (addr & 3)) { return false; }
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    if (addr == 0x2c011000 || addr == 0x2c01100c) {
        uint32_t *reg = addr == 0x2c011000 ? &s->channel_enable : &s->channel_irq_mask;
        if (write) {
            if (*value & ~0xfffULL) { return false; }
            if (addr == 0x2c011000) {
                unsigned changed = *reg ^ *value;
                /* Reject the entire transaction before changing any channel. */
                for (unsigned ch = 0; ch < 12; ch++) {
                    if ((changed & *value & (1U << ch)) &&
                        z50_channel_tick(s, ch) &&
                        z50_channel_count(s, ch, now) > s->channel_config[ch][1][2]) {
                        return false;
                    }
                }
                for (unsigned ch = 0; ch < 12; ch++) {
                    if (!(changed & (1U << ch))) { continue; }
                    s->channel_counter[ch] = z50_channel_count(s, ch, now);
                    s->channel_clocked[ch] = false;
                    if ((*value & (1U << ch)) && z50_channel_tick(s, ch)) {
                        uint32_t terminal = s->channel_config[ch][1][2];
                        s->channel_epoch[ch] = now;
                        s->channel_deadline[ch] = now + ((uint64_t)terminal - s->channel_counter[ch] + 1) * z50_channel_tick(s, ch) / 1000;
                        s->channel_clocked[ch] = true;
                        fprintf(stderr, "Z50_COUNTER_START channel=%u initial=0x%x terminal=0x%x config=0x%x tick_ps=%" PRIu64 " hypothesis=1\n",
                                ch, s->channel_counter[ch], terminal, s->channel_config[ch][1][1], z50_channel_tick(s, ch));
                    }
                }
                z50_channel_schedule(s);
            }
            *reg = *value;
            for (unsigned ch = 0; ch < 12; ch++) { z50_channel_irq(s, ch); }
        } else { *value = *reg; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* 1005b3f4..3fe submits a shared 32-bit initial value followed by the
     * selected channel bit. Mode 0x31 subsequently counts from this preset. */
    if (addr == 0x2c011004 || addr == 0x2c011008) {
        if (!write) { return false; }
        if (addr == 0x2c011004) {
            s->channel_preset_latch = *value;
        } else {
            if (!*value || (*value & ~0xfffULL) || (*value & (*value - 1))) { return false; }
            unsigned selected = ctz32(*value);
            if (s->channel_enable & (1U << selected)) { return false; }
            s->channel_preset[selected] = s->channel_preset_latch;
            s->channel_counter[selected] = s->channel_preset_latch;
            fprintf(stderr, "Z50_CHANNEL_PRESET channel=%u value=0x%x\n",
                    selected, s->channel_preset_latch);
        }
        z50_mmio_trace(addr, size, true, *value);
        return true;
    }
    unsigned bank, ch, off;
    if (addr >= 0x2c010100 && addr < 0x2c010d00) { bank = 0; }
    else if (addr >= 0x2c011100 && addr < 0x2c011d00) { bank = 1; }
    else { return false; }
    ch = ((addr & 0xfff) >> 8) - 1;
    off = addr & 0xff;
    if (!bank && off == 0x10) {
        if (write) { s->channel_pending[ch] &= ~*value; z50_channel_irq(s, ch); }
        else { *value = s->channel_pending[ch]; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    if (bank && off == 0x0c && !write) {
        *value = z50_channel_count(s, ch, now);
        z50_mmio_trace(addr, size, false, *value);
        return true;
    }
    if (bank && off == 0x40 && ch <= 4 && !write) {
        *value = s->channel_repetitions[ch];
        z50_mmio_trace(addr, size, false, *value);
        return true;
    }
    uint32_t mask;
    if (!bank) {
        switch (off) {
        case 0: mask = 0x3f; break;
        case 4: case 8: mask = 0x3f; break;
        default: return false;
        }
    } else {
        switch (off) {
        case 0: mask = 1; break; /* reset pulse */
        case 4: mask = 0xff; break; /* byte config */
        case 8: mask = UINT32_MAX; break; /* reload word */
        case 0x10: if (ch != 5 && ch != 6) { return false; } mask = 1; break;
        case 0x1c: if (ch > 6) { return false; } mask = 1; break;
        case 0x24: case 0x38:
            if (ch > 4) { return false; } mask = 1; break;
        case 0x28: if (ch > 4) { return false; } mask = 1; break; /* 1005b480 */
        case 0x2c: case 0x3c:
            if (ch > 4) { return false; } mask = UINT32_MAX; break; /* 1005b476/592 */
        case 0x20: if (ch > 6) { return false; } mask = 0xf; break; /* 1005b548 */
        default: return false;
        }
    }
    if (write) {
        if (*value & ~(uint64_t)mask) { return false; }
        s->channel_config[ch][bank][off / 4] = *value;
        if (bank && off == 0 && *value) {
            s->channel_clocked[ch] = false;
            s->channel_counter[ch] = s->channel_pending[ch] = 0;
            s->channel_repetitions[ch] = 0;
            z50_channel_schedule(s);
        }
        z50_channel_irq(s, ch);
    } else { *value = s->channel_config[ch][bank][off / 4]; }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

static void z50_capture_irq(Z50LabState *s, unsigned group)
{
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 86 + group - 32),
                (s->capture_irq_status[group] & s->capture_irq_enable[group]) != 0);
}

/* Native 1010bb4e..1010bb76 registers IRQs 94..98. The eight status
 * words are 20068210+20*n; each ISR writes back the observed causes. */
static void z50_isp_irq(Z50LabState *s)
{
    static const unsigned groups[8] = {0, 0, 1, 2, 2, 3, 3, 4};
    uint32_t pending[5] = {0};
    for (unsigned bank = 0; bank < 8; bank++) {
        pending[groups[bank]] |= s->capture_isp_irq_enable[bank] & s->capture_isp_irq_status[bank];
    }
    for (unsigned group = 0; group < 5; group++) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 94 + group - 32), pending[group] != 0);
    }
}

/* End-of-sequence must survive either ordering of TG stop and DMA drain.
 * Only an actual engine1 stop arms it; clear the latch on delivery. */
static void z50_capture_maybe_drained(Z50LabState *s)
{
    /* C2.60 bank0 bit7 -> 100c7d2a. Remember a TG stop across
     * the deferred engine-stop IRQ, but never across a new active frame.
     * This reports end of sequence only, not a successful pixel DMA. */
    bool idle = !s->capture_control[2] || (s->capture_control[0] & 3);
    bool ppc_idle = s->ppc_drain_model && s->ppc_drain_active &&
                    (idle || s->ppc_drain_stopped);
    if (s->capture_drain_pending && !(s->capture_isp_gate[1] & 0xeff) &&
        ((s->capture_native0_frames && idle) || ppc_idle)) {
        s->capture_drain_pending = false;
        s->ppc_drain_active = s->ppc_drain_stopped = false;
        s->capture_isp_irq_status[0] |= 0x80;
        z50_isp_irq(s);
        fprintf(stderr, "Z50_CAPTURE_DRAINED raw_batches=%u common_cause=0x80 new_frame=0\n",
                s->capture_native0_frames);
    }
}

static void z50_isp_stopped(void *opaque)
{
    Z50LabState *s = opaque;
    uint32_t engines = s->capture_isp_stop_pending;
    s->capture_isp_stop_pending = 0;
    /* Asynchronous pipeline drain notifications, distinct from the low-level
     * stop causes below. Native PREPRO registers these in 100bd070 and clears
     * its outstanding bitmap a261d6f0 in 100bd04c/bccf2/bcdd4/bceec.
     * A +0c request has already stopped our synchronous DMA worker. Report
     * the idle/drained channels on the deferred timer, without a frame IRQ.
     * The 4/8 pair has one shared cause and must both be stopped first.
     * Timing is a functional hypothesis; these bit mappings are from ROM. */
    if (engines & 1) { s->capture_isp_irq_status[0] |= 0x200; }
    if ((engines & 0xc) && !(s->capture_isp_gate[1] & 0xc)) {
        s->capture_isp_irq_status[0] |= 0x8000;
    }
    if (engines & 0x10) { s->capture_isp_irq_status[0] |= 0x80000000; }
    if (engines & 0x20) { s->capture_isp_irq_status[0] |= 0x08000000; }
    if (engines & 0x40) { s->capture_isp_irq_status[0] |= 0x20000; }
    if (engines & 0x80) { s->capture_isp_irq_status[0] |= 0x80000; }
    if (engines & 0x400) { s->capture_isp_irq_status[1] |= 8; }
    if (engines & 0x200) { s->capture_isp_irq_status[1] |= 0x80; }
    if (engines & 0x800) { s->capture_isp_irq_status[1] |= 0x800; }
    /* Engine2's drain callback is in bank7: 100bcfe8 -> PREPRO flag0x20
     * -> 100bc900 -> 04190006 -> master flag0x20 -> 100730ae.
     * Low-level bits4/5 alone never deliver this native stop handshake. */
    if (engines & 2) { s->capture_isp_irq_status[7] |= 8; }
    /* Full capture shutdown also has a common end-of-sequence event.
     * 100bc532 enables bank0 bit7; 100bcc98 -> PREPRO0x10 -> 100bfc0e
     * -> 04190004 clears the master's non-0x80 channels (100742ec).
     * Bank7 bit3 above clears its remaining 0x80 channel (100777d4).
     * No new pixels/frame are generated: synchronous input writes have
     * finished and both the TG and all submitted channels are stopped. */
    if (engines & 1) { s->capture_drain_pending = true; }
    z50_capture_maybe_drained(s);
    /* Exact stop-cause decoder 1010b836; the common ISR disables each
     * stopped engine and calls the callback registered by 1010be54.
     * These acknowledge an idle stop request, never a captured frame. */
    if (engines & 0x20) { s->capture_isp_irq_status[0] |= 0x10000000; }
    if (engines & 0x10) { s->capture_isp_irq_status[1] |= 1; }
    if (engines & 0x400) { s->capture_isp_irq_status[1] |= 0x10; }
    if (engines & 0x200) { s->capture_isp_irq_status[1] |= 0x100; }
    if (engines & 0x800) { s->capture_isp_irq_status[1] |= 0x1000; }
    if (engines & 2) { s->capture_isp_irq_status[7] |= 0x30; }
    z50_isp_irq(s);
    fprintf(stderr, "Z50_ISP_STOP engines=0x%x frame_completed=0\n", engines);
}

/* Explicit diagnostic signal, not a sensor frame or an automatic success
 * response. Tests exercise the hardware IRQ -> original ISR -> event path.
 * The signal's physical meaning and timing have not been established. */
static void z50_capture_test_pulse(void *opaque)
{
    Z50LabState *s = opaque;
    s->capture_irq_status[1] |= 0x10;
    z50_capture_irq(s, 1);
    fprintf(stderr, "Z50_TG_TEST_PULSE irq=87 status=0x10 raw_frames=0 diagnostic_only=1\n");
}

/* Isolated timing experiment. IRQ 87 bit 7 reaches 1017889e -> 100f52fe
 * (02010001) -> 101de3de (041f0141). This establishes the event route,
 * not the physical sensor clock rate or a completed pixel transfer. */
/* Functional stationary-scene statistics input. The native configuration
 * uses three u16 planes (60x40, row128) in six slots separated by0x36000.
 * Regional CFA averages model scene measurements only; Nikon's statistic
 * calibration, AF and accumulation units are not bit-accurate here. */
static void z50_capture_rgb_statistics(Z50LabState *s)
{
    /* The sampling below assumes the traced Z7-layout 5568-byte rows. */
    if (!s->image_process_test || !s->capture_native0_data ||
        s->capture_native0_length != 5568 * 932) { return; }
    for (unsigned ch = 0; ch < 3; ch++) {
        uint32_t *r = s->capture_image_channel[ch + 2];
        if (r[0x14/4] != 3 || r[0x18/4] != 1 || r[0x40/4] != 1 ||
            r[0x48/4] != 5 || r[0x80/4] != 0x36000) { return; }
        for (unsigned a = 0x50/4; a <= 0x6c/4; a++) {
            if (r[a] != 0x4d4dc000 + ch * 0x12000 && !z50_copy_ram_range(r[a], 0x36000 * 6)) { return; }
        }
    }
    uint8_t planes[3][128 * 40] = {{0}};
    const uint8_t *raw = (uint8_t *)s->capture_native0_data;
    for (unsigned y = 0; y < 40; y++) {
        for (unsigned x = 0; x < 60; x++) {
            uint64_t sum[3] = {0}; unsigned n = 0;
            for (unsigned sy = y * 466 / 40; sy < (y + 1) * 466 / 40; sy++) {
                for (unsigned sx = x * 1390 / 60; sx < (x + 1) * 1390 / 60; sx++) {
                    const uint8_t *p = raw + sy * 2 * 5568 + sx * 4;
                    sum[0] += lduw_le_p(p) & 4095;
                    sum[1] += ((lduw_le_p(p + 2) & 4095) + (lduw_le_p(p + 5568) & 4095) + 1) / 2;
                    sum[2] += lduw_le_p(p + 5570) & 4095;
                    n++;
                }
            }
            for (unsigned ch = 0; ch < 3; ch++) {
                stw_le_p(planes[ch] + y * 128 + x * 2, (sum[ch] + n / 2) / n);
            }
        }
    }
    /* All history slots see the same stationary photo. Each write is bounded
     * by the original pool20 descriptor11524990, not an application-state edit. */
    for (unsigned slot = 0; slot < 6; slot++) {
        for (unsigned ch = 0; ch < 3; ch++) {
            uint32_t base = s->capture_image_channel[ch + 2][0x50 / 4];
            cpu_physical_memory_write(base + slot * 0x36000, planes[ch], sizeof(planes[ch]));
        }
    }
    if (!s->capture_statistics_frames++) {
        fprintf(stderr, "Z50_CMOS_RGB_STATISTICS width=60 height=40 stride=128 planes=3 ring_slots=6 source=photo_RGGB12 bit_accurate=0\n");
    }
}

#include "nikon-z50-frame-device.h"

static void z50_capture_ingress_test(Z50LabState *s)
{
    if (s->capture_native0_data &&
        (!s->capture_ingress_done || s->capture_isp_boundary_stage % 3 == 1) &&
        !(s->capture_isp_gate[0] & 0x400) && (s->capture_isp_gate[1] & 0x400) &&
        (s->capture_isp_gate[2] & 0x400) && s->capture_processing[0x1500 / 4] == 0 &&
        !(s->capture_processing[0x1504 / 4] & 0xffff) &&
        !(s->capture_processing[0x1508 / 4] & 0xffff) &&
        /* Accept the geometry the firmware actually submitted (C1.20
         * mode5: 1884x1330, row 3776) instead of fixed Z7 values. The
         * input file must cover exactly row stride x submitted height. */
        (s->capture_processing[0x1504 / 4] >> 16) * 2 <= s->capture_processing[0x1808 / 4] &&
        (uint64_t)s->capture_processing[0x1808 / 4] *
            (s->capture_processing[0x1508 / 4] >> 16) == s->capture_native0_length) {
        /* Native 1010a19e geometry and 1010a0b6 engine 400. The separate
         * 2780x932 LE-u16 CFA layout is an explicit input-format hypothesis.
         * Fill every submitted ring slot with the same user-selected photo. */
        unsigned bank = s->capture_processing[0x183c / 4] & 1;
        for (unsigned slot = 0; slot < 4; slot++) {
            uint32_t dst = s->capture_processing[(0x1850 + bank * 0x10 + slot * 4) / 4];
            if (!z50_display_ram_range(dst, s->capture_native0_length)) { return; }
        }
        g_autofree char *hash = !s->capture_native0_frames ?
            g_compute_checksum_for_data(G_CHECKSUM_SHA256,
                (uint8_t *)s->capture_native0_data, s->capture_native0_length) : NULL;
        for (unsigned slot = 0; slot < 4; slot++) {
            uint32_t dst = s->capture_processing[(0x1850 + bank * 0x10 + slot * 4) / 4];
            cpu_physical_memory_write(dst, s->capture_native0_data, s->capture_native0_length);
            if (!s->capture_native0_frames) {
                fprintf(stderr, "Z50_RAW_NATIVE0_TEST slot=%u destination=0x%08x bytes=%zu sha256=%s consumed=0 packing_verified=0\n",
                        slot, dst, s->capture_native0_length, hash);
            }
        }
        fprintf(stderr, "Z50_RAW_NATIVE0_STREAM seq=%u bank=%u slots=4 bytes_per_slot=%zu packing_verified=0\n",
                ++s->capture_native0_frames, bank, s->capture_native0_length);
        z50_image_process_schedule(s);
        z50_capture_rgb_statistics(s);
        bool sequence_first_raw = !s->capture_ingress_done;
        s->capture_ingress_done = true;
        if (s->sdes_model && sequence_first_raw) {
            timer_mod(s->sdes_sequence_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 2000000);
        }
    }
    if (!s->capture_ingress_data || s->capture_ingress_done ||
        (s->capture_isp_gate[0] & 0x200) ||
        !(s->capture_isp_gate[1] & 0x200) ||
        !(s->capture_isp_gate[2] & 0x200) ||
        s->capture_processing[0x1514 / 4] != 6) { return; }
    /* The fixed 1380x918/2080 gate came from the Z6 reference and never
     * matches C1.20, which submits 1398x932 with stride 2112 (lv206..211,
     * 10120148..1012016e and 101202cc). Accept the submitted descriptor
     * only when the packed12 input exactly fills stride x height. */
    uint32_t width_field = s->capture_processing[0x1518 / 4];
    uint32_t height_field = s->capture_processing[0x151c / 4];
    uint32_t width = width_field >> 16, height = height_field >> 16;
    uint32_t stride = s->capture_processing[0x1a08 / 4];
    if ((width_field & 0xffff) || (height_field & 0xffff) || !width || !height ||
        (width & 1) || stride < width * 3 / 2 ||
        (uint64_t)stride * height != s->capture_ingress_length) { return; }
    uint32_t destination = s->capture_processing[0x1a50 / 4];
    /* Follow the original submitted slot in the Z50 RAM map. The upstream
     * Z7 pool bounds do not describe this board's scatter extents.
     * 1010a0b6/1010a0e2 select ISP engine 0x200 for this processing path;
     * 1010bc16 submits, 1010b634 enables. Channel +3c is a descriptor
     * option (1010a3f2), not sufficient evidence of an engine start bit.
     * Gate interpretation and pixel packing remain diagnostic hypotheses. */
    if (!z50_display_ram_range(destination, s->capture_ingress_length)) { return; }
    g_autofree uint8_t *check = g_malloc(s->capture_ingress_length);
    cpu_physical_memory_write(destination, s->capture_ingress_data, s->capture_ingress_length);
    cpu_physical_memory_read(destination, check, s->capture_ingress_length);
    if (memcmp(check, s->capture_ingress_data, s->capture_ingress_length)) {
        error_report("Z50_RAW_INGRESS_TEST readback mismatch");
        exit(2);
    }
    s->capture_ingress_done = true;
    g_autofree char *hash = g_compute_checksum_for_data(G_CHECKSUM_SHA256, check, s->capture_ingress_length);
    fprintf(stderr, "Z50_RAW_INGRESS_TEST destination=0x%08x width=%u height=%u stride=%u bytes=%zu sha256=%s transferred=1 consumed=0 completion_irq=0 packing_verified=0\n",
            destination, width, height, stride, s->capture_ingress_length, hash);
}

static void z50_capture_periodic_test(void *opaque)
{
    Z50LabState *s = opaque;
    unsigned limit = s->capture_periodic_paired_test ? 180 : 90;
    if (!s->capture_test_running || (!s->capture_native0_data && !s->frame_scene && !s->frame_video && s->capture_periodic_test_count >= limit)) { return; }
    unsigned frame_phase = s->capture_isp_boundary_stage % 3;
    unsigned native0_before = s->capture_native0_frames;
    z50_capture_ingress_test(s);
    bool native0_written = s->capture_native0_frames != native0_before;
    if (s->capture_isp_boundary_test && s->capture_ingress_done) {
        /* Isolated event-route experiment, NOT a modeled ISP completion.
         * 100bcc40 maps these to input worker flags 1 and 4. Statistics,
         * actual boundary meaning and processing latency remain unknown. */
        unsigned stage = s->capture_isp_boundary_stage++ % 3;
        uint32_t boundary = stage == 0 ? 1 : stage == 1 ? 0x40 : 0x18;
        s->capture_isp_irq_status[0] |= boundary;
        uint32_t bank3 = 0, bank4 = 0;
        if (native0_written) {
            /* Mode 0 / engine 400 enables bank3 bits30/31. Native
             * 100bcdd4 maps bit31 to PREPRO 2000 -> 100bc07e(100),
             * which advances the original FRNTELB1 ring. Signal only
             * after DMA above actually wrote the submitted addresses. */
            bank3 |= 0x80000000;
        } else if (!s->capture_native0_frames && s->capture_isp_boundary_stage == 2) {
            /* Mode 1 / engine 200 uses 100bcd76, bank4 bit8. */
            bank4 |= 0x100;
        }
        if (stage == 2) {
            /* Native 100bc4ce waits on 0x05b00000 in this configuration.
             * The driver callbacks map these additional channel causes to
             * that mask. Route experiment only; no processed data claimed. */
            bank3 |= 0x21;
            if (s->capture_native0_frames && (s->capture_isp_gate[2] & 0x400)) {
                bank3 |= 0x40000000;
            } else {
                bank4 |= 0x80;
            }
        }
        s->capture_isp_irq_status[3] |= bank3;
        s->capture_isp_irq_status[4] |= bank4;
        z50_isp_irq(s);
        fprintf(stderr, "Z50_ISP_BOUNDARY_TEST stage=%u bank0=0x%x bank3=0x%x bank4=0x%x processed_frames=0 diagnostic_only=1\n",
                stage, boundary, bank3, bank4);
    }
    /* Complementary edge experiment: 02010002 wakes the native parameter
     * apply worker (100f49e0 -> 1017b6c6) and exits sensor state 8.
     * The paired-edge physical timing is still a diagnostic assumption. */
    unsigned cause = s->capture_periodic_paired_test && (s->capture_periodic_test_count & 1) ? 0x10 : 0x80;
    if (s->capture_native0_data && s->capture_ingress_done && s->capture_isp_boundary_test &&
        s->capture_periodic_paired_test) {
        /* Until valid DMA descriptors have transferred RAW, the boundary
         * stage stays zero. Keep both TG edges during that configuration
         * interval so the native parameter worker can prepare the stream. */
        /* One parameter/frame edge pair for each RAW transaction. Previously
         * TG had a two-tick cycle while PREPRO/RAW had a three-tick cycle:
         * it produced 30 parameter events/s for 20 frames/s and overflowed
         * the native 60-entry CAPSVC queue (lv264). Keep edge ordering and
         * all native event consumers; no guest queue/state is patched. */
        cause = frame_phase == 0 ? 0x80 : frame_phase == 1 ? 0x10 : 0;
    }
    if (cause) {
        s->capture_irq_status[1] |= cause;
        z50_capture_irq(s, 1);
    }
    /* Opt-in timing hypothesis (Z50_TG_VD_TEST). C1.20 mode2 zeroes engine1's
     * parameter block 20068500.. (no DMA destination) and enables only bank0
     * bits5/6/28. ISR 10121a16 -> table c1806688+58 -> callback 100b1055 maps
     * bit6 to frame counter c18c74b0+8 and PREPRO flag4. Treat bit6 as a
     * sensor frame-sync edge on each TG 0x80 edge, only while no RAW
     * descriptor stream is active. No pixels, DMA or processed frame. */
    if (s->capture_vd_test && cause == 0x80 && !s->capture_ingress_done &&
        (s->capture_isp_gate[2] & 1) &&
        (s->capture_isp_irq_enable[0] & 0x40) && !(s->capture_isp_irq_enable[0] & 0x19)) {
        s->capture_isp_irq_status[0] |= 0x40;
        z50_isp_irq(s);
        if (!s->capture_vd_count++ || !(s->capture_vd_count % 30)) {
            fprintf(stderr, "Z50_TG_VD_TEST seq=%u bank0=0x40 frame_dma=0 diagnostic_only=1\n",
                    s->capture_vd_count);
        }
    }
    fprintf(stderr, "Z50_TG_PERIODIC_TEST seq=%u irq=87 status=0x%x diagnostic_only=1\n",
            ++s->capture_periodic_test_count, cause);
    timer_mod(s->capture_periodic_test_timer,
              qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) +
              ((s->ppc_pair_tg && s->capture_periodic_paired_test &&
                s->ppc_stream_period_ns && s->sdes_mode_submitted &&
                (s->sdes_mode_written & 0xc000)) ?
               (s->ppc_preroll_active ? s->ppc_preroll_ns :
                (s->ppc_preview_ns && !s->ppc_encoder_seen ? s->ppc_preview_ns : s->ppc_stream_period_ns)) / 2 :
               s->capture_period_ns));
}

/* S173 opt-in per-frame FE/PPC interrupt source (Z50_PPC_FRAME_MODEL=1).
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
    if (!s->capture_test_pulse && !s->capture_periodic_test) { return; }
    bool running = s->capture_control[2] && !(s->capture_control[0] & 3);
    if (running && !s->capture_test_running) {
        /* A fresh TG stream must not inherit the previous stream's valid
         * DMA latch or a half-finished boundary cycle. Otherwise restart
         * can emit PREPRO completion before its first RAW descriptors exist.
         * Keep lifetime counters, but require fresh DMA before boundaries. */
        s->capture_ingress_done = false;
        s->capture_isp_boundary_stage = 0;
        if (s->capture_test_pulse) {
            timer_mod(s->capture_test_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
        }
        if (s->capture_periodic_test) {
            timer_mod(s->capture_periodic_test_timer,
                      qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + z50_tg_start_delay_ns(s));
        }
    } else if (!running) {
        timer_del(s->capture_test_timer);
        timer_del(s->capture_periodic_test_timer);
        if (s->sdes_model) { timer_del(s->sdes_sequence_timer); }
    }
    s->capture_test_running = running;
}

/* The original three ISRs 1010c39a/370/35c acknowledge by writing exactly
 * the observed cause bits. 1010c9b4 enables registered callbacks at +34;
 * 1010c67e/69e update the two callback domains sharing +40. */
static bool z50_capture_irq_access(Z50LabState *s, hwaddr addr, unsigned size,
                                  bool write, uint64_t *value)
{
    if (!s->recovery_profile || addr < 0x20060034 || addr > 0x20060050) { return false; }
    unsigned off = addr - 0x20060034, group = off / 12, reg = off % 12;
    if (reg > 4) { return false; }
    uint32_t mask = group == 1 ? 0x3fffff : UINT32_MAX;
    if (size != 4 || (off & 3) || (write && (*value & ~(uint64_t)mask))) {
        z50_unknown_access(s, addr, size, write, *value);
        return true;
    }
    if (write) {
        if (reg == 4) { s->capture_irq_status[group] &= ~(uint32_t)*value; }
        else { s->capture_irq_enable[group] = *value; }
        z50_capture_irq(s, group);
    } else {
        *value = reg == 4 ? s->capture_irq_status[group] : s->capture_irq_enable[group];
    }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* 1010c5ae/5de select the set or clear alias for each mask; 1010c60e
 * reads the resulting state through the set address. A zero mask must not
 * undo another channel's request. Reset state zero remains a hypothesis. */
static bool z50_capture_control_access(Z50LabState *s, hwaddr addr, unsigned size,
                                      bool write, uint64_t *value)
{
    static const uint32_t masks[] = { 0x3f, 0x7fff, 1, 1, 0x7ff };
    if (!s->recovery_profile || addr < 0x20060000 || addr > 0x20060024) {
        return false;
    }
    unsigned off = addr - 0x20060000, bank = off / 8;
    if (size != 4 || (off & 3) || (write && (*value & ~(uint64_t)masks[bank]))) {
        z50_unknown_access(s, addr, size, write, *value);
        return true;
    }
    if (write) {
        if (off & 4) { s->capture_control[bank] &= ~(uint32_t)*value; }
        else { s->capture_control[bank] |= *value; }
        z50_capture_test_update(s);
        z50_capture_maybe_drained(s);
    } else {
        /* Clear-alias readback is not exercised by the original driver. */
        if (off & 4) {
            z50_unknown_access(s, addr, size, false, 0);
            return true;
        }
        *value = s->capture_control[bank];
    }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* z6-qemu port: SDES mode command completion on IRQ87 (capture group 1). */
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
    s->sdes_mode_regs[1] &= s->sdes_transitions ? ~0xc000u : 0;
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
        /* S175: 10109cac sets 0x2006550c before the first 65504 write.
         * Mirror the enable mask only. Preserve passive boot reads, normal
         * register dispatch and the IRQ registration gate until armed. */
        if (s->sdes_transitions && write && addr == 0x2006550c) {
            s->sdes_sequence_enable = (uint32_t)*value;
            fprintf(stderr, "Z50_SDES_PREARM enable=%x irq=0 hypothesis=1\n",
                    s->sdes_sequence_enable);
        }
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
        /* On C2.60 100d9bd6 updates bit 0 by RMW, including after a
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
        if (bank) { s->sdes_mode_written = *value; s->sdes_mode_submitted = true; }
        unsigned mode = (*value >> 14) & 3;
        if (bank && (s->capture_periodic_test || s->v6.frame_model) && (mode == 0 || mode == 2)) {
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
    if (!s->graphics_profile || size != 4 || (addr & 3) ||
        addr < 0x20061000 || addr >= 0x20061500) { return false; }
    unsigned off = addr - 0x20061000;
    bool rw = off == 0 || off == 0xe8 || off == 0xf4;
    /* Original SDES configuration setters 100cd422/558/55e/5ae/62c/
     * 634/656/65e/666/790/7da/7e2/80c/818/8a0. Status starts at +300
     * and is deliberately absent: config writes do not synthesize input. */
    bool config = rw || off == 4 || off == 0x10 ||
        (off >= 0x14 && off <= 0x48) || (off >= 0x5c && off <= 0x94) ||
        (off >= 0xa0 && off <= 0xac) || off == 0xb4 ||
        (off >= 0xb8 && off <= 0xd4) || off == 0xe0 || off == 0xe4 || off == 0xec ||
        off == 0xf8 || off == 0xfc || (off >= 0x100 && off <= 0x120) ||
        off == 0x12c || off == 0x130 || off == 0x134 || off == 0x138 || off == 0x13c ||
        (off >= 0x200 && off <= 0x28c) ||
        /* 106168ac + 100cd96e: five sets of five byte configuration fields. */
        (off >= 0x400 && off <= 0x4b0 && (off & 0x1f) <= 0x10 &&
         (off < 0x480 || off >= 0x4a0));
    if (!config || (!write && !rw)) { return false; }
    uint32_t mask = off == 0 ? 0xf0ffff : off == 0xe8 || off == 0xf4 ? 3 : off >= 0x400 ? 0xff : UINT32_MAX;
    if (write) {
        if (*value & ~(uint64_t)mask) { return false; }
        s->capture_sync[off / 4] = *value;
    } else { *value = s->capture_sync[off / 4]; }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* Pointer table a18069fc: ten image channels, stride 0x100. Original
 * 1010c256/27e/2ac set controls; 1010c2ee submits address sets. No DMA
 * completion or received-data status is synthesized by configuration. */
static bool z50_capture_image_channel_access(Z50LabState *s, hwaddr addr, unsigned size,
                                           bool write, uint64_t *value)
{
    /* 1010bfbc/bfec, 1010c028/c0c8/c16a/c1a8 and table 1061687c:
     * geometry, crop and analysis configuration only. +3e0 status is absent. */
    if (s->graphics_profile && write && size == 4 && !(addr & 3) &&
        addr >= 0x2006a200 && addr <= 0x2006a370) {
        unsigned off = addr - 0x2006a000;
        s->capture_analysis_config[off / 4] = *value;
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    if (!s->graphics_profile || size != 4 || (addr & 3) ||
        addr < 0x2006a400 || addr >= 0x2006ae00) { return false; }
    unsigned ch = (addr - 0x2006a400) / 0x100, off = addr & 0xff;
    bool planes = ch == 2 || ch == 3 || ch == 4 || ch == 9;
    bool control = off == 0x14 || off == 0x18 || off == 0x24 ||
        off == 0x3c || off == 0x40 || off == 0x44 || off == 0x48 || off == 0x4c || off == 0x80;
    bool address = off == 0x50 || off == 0x60 ||
        (planes && ((off >= 0x54 && off <= 0x5c) || (off >= 0x64 && off <= 0x6c)));
    if (!(control || address || off == 0x74) || (!write && off != 0x3c)) { return false; }
    if (write) {
        s->capture_image_channel[ch][off / 4] = *value;
        if (address) {
            fprintf(stderr, "Z50_CAPTURE_ADDRESS channel=%u offset=0x%x value=0x%08" PRIx64 " dma_completed=0\n",
                    ch, off, *value);
        }
    } else { *value = s->capture_image_channel[ch][off / 4]; }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

static void z50_mvd_complete(void *opaque)
{
    Z50LabState *s = opaque;
    if (s->mvd_model) {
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
    s->mvd_status |= 1;
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 116 - 32), 1);
    fprintf(stderr, "Z50_MVD_COMPLETE_TEST seq=%u irq=116 status=0x1 data_produced=0 fabricated=1 diagnostic_only=1\n",
            ++s->mvd_completions);
}

static bool z50_capture_processing_access(Z50LabState *s, hwaddr addr, unsigned size,
                                        bool write, uint64_t *value)
{
    /* Explicit discovery-only config recorder. This does not execute the
     * 2038/203c processor or generate completion. Readback is restricted
     * to the RMW config field proven by native10106340. */
    if (s->graphics_profile && s->capture_isp_boundary_test && getenv("Z50_IMAGE_CONFIG_RECORD") &&
        size == 4 && !(addr & 3) &&
        ((addr >= 0x20380008 && addr < 0x20390000) ||
         (addr >= 0x203c0008 && addr < 0x203d0000))) {
        unsigned bank = addr >= 0x203c0000, off = addr & 0xffff;
        if (s->image_process_test && !bank && off == 0x24) {
            if (write) { s->image_processor_config[0][off / 4] &= ~*value; z50_image_raw_irq(s); }
            else { *value = s->image_processor_config[0][off / 4]; }
            z50_mmio_trace(addr, size, write, *value);
            return true;
        }
        if (write) {
            s->image_processor_config[bank][off / 4] = *value;
            if (s->image_process_test && !bank) {
                if (off == 0xf0 && *value == 0xfc400) {
                    s->image_drain_requests = 0;
                }
                if (s->image_processor_config[0][0xf0 / 4] == 0xfc400 &&
                    *value == 1 && (off == 0x54 || off == 0x60 || off == 0x6c || off == 0x78)) {
                    s->image_drain_requests |= 1u << ((off - 0x54) / 12);
                    if (s->image_drain_requests == 15) {
                        timer_del(s->image_process_timer);
                        timer_mod(s->image_drain_timer,
                                  qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
                    }
                }
            }
            if (!bank && off == 8 && (*value & 1)) { z50_image_process_schedule(s); }
            z50_mmio_trace(addr, size, true, *value);
            fprintf(stderr, "Z50_IMAGE_CONFIG_UNDECODED address=0x%08" HWADDR_PRIx " value=0x%08" PRIx64 " executed=0\n", addr, *value);
            return true;
        }
        if (off == 0x3c4) {
            *value = s->image_processor_config[bank][off / 4];
            z50_mmio_trace(addr, size, false, *value);
            return true;
        }
    }
    /* 1017da00: two lists, four rows of sixteen words. */
    if (s->graphics_profile && s->capture_isp_boundary_test && write && size == 4 &&
        !(addr & 3) && addr >= 0x20102200 && addr < 0x20102400) {
        s->image_command_lists[(addr - 0x20102200) / 0x100][(addr & 0xff) / 4] = *value;
        z50_mmio_trace(addr, size, true, *value);
        return true;
    }
    /* 1017e48a and table10615d68: eight two-word output configs. */
    if (s->graphics_profile && s->capture_isp_boundary_test && write && size == 4 &&
        !(addr & 3) && addr >= 0x20104000 && addr < 0x20104080 && (addr & 0xf) <= 4) {
        s->image_output_config[(addr - 0x20104000) / 0x10][(addr & 0xf) / 4] = *value;
        z50_mmio_trace(addr, size, true, *value);
        return true;
    }
    /* 1017e566, ROM106166d8: six coefficient banks, uint16 entries
     * uploaded in word accesses. Preserve native LUTs verbatim. */
    if (s->graphics_profile && s->capture_isp_boundary_test && write && size == 4 &&
        !(addr & 3) && addr >= 0x24000000 && addr < 0x24006000 && *value <= 0xffff) {
        s->image_unit_lut[(addr - 0x24000000) / 4] = *value;
        return true;
    }
    /* Table10616308, native1017e748: reset descriptor cursor (+14),
     * then submit parameter address (+10). Retain before decoding units.
     * No completion is synthesized from a parameter address write. */
    if (s->graphics_profile && s->capture_isp_boundary_test && size == 4 && !(addr & 3)) {
        static const uint32_t bases[] = { 0x20100800, 0x20100820, 0x20100840,
            0x20100880, 0x201008a0, 0x201008c0, 0x201008e0, 0x20100c80,
            0x20100900, 0x20100ac0, 0x20100cc0, 0x20100ce0, 0x20100940,
            0x20100960, 0x20100980, 0x201009a0, 0x201009c0, 0x201009e0,
            0x20100ba0, 0x20100bc0, 0x20100d40, 0x20100d60, 0x20100d80,
            0x20100da0, 0x20100dc0, 0x20100de0, 0x20100e00, 0x20100e20,
            0x20100a40, 0x20100a80, 0x20100aa0, 0x20100a60, 0x20100d00,
            0x20100d20, 0x20100e40, 0x20100a00, 0x20100a20, 0x20100b60,
            0x20100b80, 0x20100920, 0x20100e60, 0x20100e80 };
        for (unsigned i = 0; i < ARRAY_SIZE(bases); i++) {
            /* 1017e436 tests low two bits for busy(3), via table10616308.
             * The functional pipeline executes atomically in its timer callback;
             * a queued transaction is busy, otherwise no unit remains in flight.
             * Do not expose idle success in the config-only experiment. */
            if (!write && addr == bases[i] && s->image_process_test) {
                *value = timer_pending(s->image_process_timer) && z50_image_process_ready(s) ? 3 : 0;
                z50_mmio_trace(addr, size, false, *value);
                return true;
            }
            bool extra = (bases[i] >= 0x20100940 && bases[i] <= 0x201009e0) ||
                         bases[i] == 0x20100ba0 || bases[i] == 0x20100bc0;
            if (write && (addr == bases[i] + 0x10 || addr == bases[i] + 0x14 ||
                (extra && (addr == bases[i] + 8 || addr == bases[i] + 0xc)))) {
                s->image_unit_config[(addr - 0x20100800) / 4] = *value;
                z50_mmio_trace(addr, size, true, *value);
                return true;
            }
        }
    }
    /* 1017e296 packs 13 words per channel; ROM10615d28 lists the
     * sixteen 0x40-spaced banks. The +2c write selects the uploaded
     * channel. Pixel transfer execution is a separate contract. */
    if (s->graphics_profile && s->capture_isp_boundary_test && write && size == 4 && !(addr & 3)) {
        if (addr >= 0x20100400 && addr < 0x20100800 && (addr & 0x3f) <= 0x30) {
            s->image_transfer_config[(addr - 0x20100400) / 0x40][(addr & 0x3f) / 4] = *value;
            z50_mmio_trace(addr, size, true, *value);
            return true;
        }
        if (addr == 0x2010002c && *value < 16) {
            s->image_transfer_selected = *value;
            z50_mmio_trace(addr, size, true, *value);
            return true;
        }
    }
    /* 1017da58/db00/db2a: paired sequence controls at 20102600/40.
     * Retain only the explicit native config/command offsets. Execution
     * and completion of these sequences are not yet modeled. */
    if (s->graphics_profile && s->capture_isp_boundary_test && write && size == 4 &&
        !(addr & 3) && addr >= 0x20102600 && addr <= 0x20102690) {
        unsigned off = addr - 0x20102600, pair_off = off & 0x3f;
        if ((off < 0x80 && (pair_off == 0 || pair_off == 4 || pair_off == 8 ||
             pair_off == 0xc || pair_off == 0x10 || pair_off == 0x18 || pair_off == 0x20)) ||
            off == 0x80 || off == 0x84 || off == 0x90) {
            s->image_sequence_config[off / 4] = *value;
            if (off == 8 || off == 0x48) { z50_image_process_schedule(s); }
            z50_mmio_trace(addr, size, true, *value);
            return true;
        }
    }
    /* 1017d92e..d9fe: two command-list configuration banks. */
    if (s->graphics_profile && s->capture_isp_boundary_test && size == 4 &&
        !(addr & 3) && addr >= 0x20102000 && addr <= 0x201021a4) {
        unsigned bank = (addr - 0x20102000) / 0x100, off = addr & 0xff;
        if (bank < 2 && (off == 0 || off == 4 || off == 8 || off == 0x10 ||
            off == 0x14 || off == 0x18 || off == 0xa4)) {
            if (write) {
                s->image_command_config[bank][off / 4] = *value;
                if (!off) { z50_image_process_schedule(s); }
            }
            else { *value = s->image_command_config[bank][off / 4]; }
            z50_mmio_trace(addr, size, write, *value);
            return true;
        }
    }
    /* Native table10616568: ten 3-word routing descriptors and ten
     * 2x10-bit geometry words. Setters1017dc76/dcb2, gettersdc92/dce8.
     * These retain configuration only, not processed output. */
    if (s->graphics_profile && s->capture_isp_boundary_test && size == 4 && !(addr & 3) &&
        ((addr >= 0x20102880 && addr <= 0x201028f4) ||
         (addr >= 0x20102900 && addr <= 0x20102924))) {
        unsigned off = addr - 0x20102880;
        if (write) { s->image_route_config[off / 4] = *value; }
        else { *value = s->image_route_config[off / 4]; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* C1.20 1019eeaa copies a diagnostic snapshot: a four-byte header,
     * eight packed triplets, then four packed wider records. It does not
     * use these values to acknowledge processing. No snapshot acquisition
     * is implemented here; this opt-in empty bank describes that absence,
     * not measured image statistics or an idle/completion indication. */
    if (s->graphics_profile && s->capture_isp_boundary_test && !write &&
        size == 4 && !(addr & 3) &&
        g_strcmp0(getenv("Z50_ISP_SNAPSHOT_TEST"), "1") == 0 &&
        (addr == 0x20100200 || (addr >= 0x20100220 && addr <= 0x2010025c) ||
         (addr >= 0x20100280 && addr <= 0x201002ac))) {
        *value = 0;
        fprintf(stderr, "Z50_ISP_SNAPSHOT_TEST address=0x%08" HWADDR_PRIx
                " captured=0 diagnostic_only=1\n", addr);
        z50_mmio_trace(addr, size, false, *value);
        return true;
    }
    /* 1017da4e / resource allocator 1010f56a: per-channel busy words.
     * No 20102000 command engine has started in this model. Report the
     * reset-idle state only; unsupported submissions still fail closed. */
    if (s->graphics_profile && s->capture_isp_boundary_test && !write && size == 4 &&
        ((addr >= 0x20102040 && addr <= 0x2010207c && !(addr & 3)) ||
         addr == 0x20100148)) {
        *value = 0;
        return true;
    }
    if (s->iip_fe_sync && size == 4 && addr == 0x20100044) {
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
    /* C2.60: 10113898 acknowledges +2c, 101138fc registers IRQ116.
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
    /* Original 1010861a..10108854: explicit 20201000 worker registers.
     * Retain submitted descriptors before implementing the operation. Start
     * deliberately does not imply completion or generate a success IRQ. */
    if (s->graphics_profile && s->capture_isp_boundary_test && size == 4 && !(addr & 3) &&
        addr >= 0x20201000 && addr <= 0x202011a0) {
        unsigned off = addr - 0x20201000;
        /* Control experiment only (Z50_MVD_COMPLETE_TEST=1). Native ISR
         * 1011e770 (IRQ 0x74 via 1011e7c4) reads and write-1-clears +2c,
         * reads result +1a0 on bit0 and reports event 41051c01. No motion
         * vector data is produced; the completion is fabricated on purpose
         * to test whether the unmodeled engine blocks later stages. */
        if (s->mvd_complete_test && (off == 0x2c || off == 0x1a0)) {
            if (off == 0x2c) {
                if (write) { s->mvd_status &= ~(uint32_t)*value; }
                else { *value = s->mvd_status; }
                qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 116 - 32), s->mvd_status != 0);
            } else if (!write) { *value = 0; }
            z50_mmio_trace(addr, size, write, *value);
            return true;
        }
        if (s->mvd_complete_test && write && off == 4 && *value == 1) {
            timer_mod(s->mvd_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
        }
        bool config = off == 0 || off == 4 || off == 0x14 || off == 0x20 ||
            off == 0x44 || off == 0x48 || off == 0x4c || off == 0x50 || off == 0x54 ||
            off == 0x5c || off == 0x60 || (off >= 0xa0 && off <= 0xcc) ||
            (off >= 0x100 && off <= 0x150) || (off >= 0x160 && off <= 0x194);
        if (write && config) {
            s->image_worker_config[off / 4] = *value;
            fprintf(stderr, "Z50_IMAGE_WORKER_CONFIG offset=0x%x value=0x%08" PRIx64 " completed=0\n", off, *value);
            z50_mmio_trace(addr, size, true, *value);
            return true;
        }
    }
    /* Boundary-route diagnostic only: no statistics engine has completed.
     * 1010b066 exposes four signed-24 / unsigned-29 / unsigned-17 triplets.
     * Empty history has zero samples; these are NOT measurements of RAW.
     * Keep this reset hypothesis out of the ordinary machine profile. */
    if (s->graphics_profile && s->capture_isp_boundary_test && !write && size == 4 && !(addr & 3) &&
        ((addr >= 0x2006a100 && addr <= 0x2006a12c) ||
         (addr >= 0x2006bf00 && addr <= 0x2006bf2c) ||
         /* 1010c01c, table 1061688c: four measurement result words. */
         (addr >= 0x2006a3e0 && addr <= 0x2006a3ec))) {
        *value = 0;
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* 1010b2c6..1010b556 explicit configuration packers. 1010b4d2
     * reads back the configured +3c0 mode before issuing a command. */
    if (s->graphics_profile && size == 4 && !(addr & 3) &&
        addr >= 0x2006b310 && addr <= 0x2006b3fc &&
        (write || addr == 0x2006b3c0)) {
        unsigned off = addr - 0x2006b310;
        if (write) { s->capture_filter2_config[off / 4] = *value; }
        else { *value = s->capture_filter2_config[off / 4]; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* 10109f4e reads buffer selectors/current addresses. Reset/idle-zero
     * hypothesis only: this engine has not accepted or completed a frame. */
    if (s->graphics_profile && !write && size == 4 && !(addr & 3) &&
        ((addr >= 0x2006bb70 && addr <= 0x2006bb7c) ||
         addr == 0x2006bc78 || addr == 0x2006bc7c ||
         addr == 0x2006bd78 || addr == 0x2006bd7c)) {
        *value = 0;
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* 10109fdA input geometry; table 10616804 has 24 byte fields;
     * 10109efa uploads 65 uint16 curve entries; 10109e38 and 10109f*
     * configure processing and address sets. Status at +188/+370 is absent. */
    if (s->graphics_profile && write && size == 4 && !(addr & 3) &&
        addr >= 0x2006b800 && addr <= 0x2006bd80) {
        unsigned off = addr - 0x2006b800;
        bool config = off <= 0x184 || (off >= 0x200 && off <= 0x28c) ||
            (off >= 0x28c && off <= 0x2b8) || off == 0x318 || off == 0x324 ||
            off == 0x33c || off == 0x344 || off == 0x348 || off == 0x34c ||
            off == 0x350 || off == 0x360 || off == 0x380 ||
            off == 0x450 || off == 0x460 || off == 0x480 ||
            off == 0x550 || off == 0x560 || off == 0x580;
        if (config) {
            s->capture_filter_config[off / 4] = *value;
            z50_mmio_trace(addr, size, write, *value);
            return true;
        }
    }
    /* 1010b012 packs eight uint16 and two uint8 configuration fields;
     * result reads at +100 remain unmodeled until measurements exist. */
    if (s->graphics_profile && write && size == 4 && !(addr & 3) &&
        ((addr >= 0x2006a000 && addr <= 0x2006a024) ||
         (addr >= 0x2006be00 && addr <= 0x2006be24))) {
        unsigned bank = addr >= 0x2006be00, off = addr - (bank ? 0x2006be00 : 0x2006a000);
        if (bank < 2 && off <= 0x24 && *value <= (off < 0x20 ? 0xffff : 0xff)) {
            s->capture_measure_config[bank][off / 4] = *value;
            z50_mmio_trace(addr, size, write, *value);
            return true;
        }
    }
    /* 1010c244 uploads exactly 129 uint16 coefficients as word writes. */
    if (s->graphics_profile && write && size == 4 && !(addr & 3) &&
        addr >= 0x2006b000 && addr <= 0x2006b200 && *value <= 0xffff) {
        s->capture_curve[(addr - 0x2006b000) / 4] = *value;
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    if (!s->graphics_profile || size != 4 || (addr & 3) ||
        addr < 0x20068000 || addr >= 0x2006a000) { return false; }
    /* IRQ status is owned by the interrupt controller, including
     * W1C and line deassertion. Do not shadow it with the DSP model. */
    if (addr != 0x20068210 && addr != 0x20068270 &&
        z50_v6_isp_resizer_access(&s->v6, addr, size, write, value)) {
        if (write) { s->capture_processing[(addr - 0x20068000) / 4] = *value; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    unsigned off = addr - 0x20068000;
    if (off >= 0x200 && off <= 0x2f0 && ((off & 0x1f) == 0 || (off & 0x1f) == 0x10)) {
        unsigned bank = (off - 0x200) / 0x20;
        bool status = off & 0x10;
        uint32_t *reg = status ? &s->capture_isp_irq_status[bank] : &s->capture_isp_irq_enable[bank];
        if (write) {
            if (status) { *reg &= ~(uint32_t)*value; }
            else { *reg = *value; }
            z50_isp_irq(s);
        } else { *value = *reg; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* Original 1010b628 pulses +0/+4 around engine initialization;
     * 1010bc16 submits +8 and 1010b634 enables/disables +10/+14.
     * Retain set/clear state instead of just the last command mask. */
    if (off <= 0x14) {
        unsigned bank = off / 8;
        if (write) {
            if (bank && (*value & ~0xfffULL)) { return false; }
            if (off & 4) { s->capture_isp_gate[bank] &= ~(uint32_t)*value; }
            else { s->capture_isp_gate[bank] |= *value; }
            if (s->ppc_drain_model && (off == 0 || off == 8) && (*value & 1)) {
                s->ppc_drain_active = s->ppc_drain_stopped = false;
                if (!s->capture_native0_frames) { s->capture_drain_pending = false; }
            }
            if (off == 0 || off == 8) {
                s->capture_isp_stop_pending &= ~(uint32_t)*value;
                if (!s->capture_isp_stop_pending) { timer_del(s->capture_isp_stop_timer); }
            }
            if (off == 0xc && (*value & 0xeff)) {
                s->capture_isp_stop_pending |= *value & 0xeff;
                timer_mod(s->capture_isp_stop_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
            }
        } else { *value = s->capture_isp_gate[bank]; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* Four processing address channels, original 1010a2e4..1010a412.
     * Odd channels provide only address sets and line configuration. */
    if (off >= 0x1800 && off < 0x1c00) {
        unsigned ch = (off - 0x1800) / 0x100, reg = off & 0xff;
        bool control = (!(ch & 1) && (reg == 0x14 || reg == 0x18 || reg == 0x3c ||
                        reg == 0x40 || reg == 0x44 || reg == 0x48 || reg == 0x4c)) ||
                       (ch == 2 && reg == 0x24) || reg == 8 || ((ch == 2 || ch == 3) && reg == 0x80);
        bool address = reg >= 0x50 && reg <= 0x6c;
        if ((control || address) && (write || (ch == 2 && reg == 0x3c))) {
            if (write) {
                s->capture_processing[off / 4] = *value;
                if (address) {
                    fprintf(stderr, "Z50_PROCESSING_ADDRESS channel=%u offset=0x%x value=0x%08" PRIx64 " dma_completed=0\n",
                            ch, reg, *value);
                }
            } else { *value = s->capture_processing[off / 4]; }
            z50_mmio_trace(addr, size, write, *value);
            return true;
        }
    }
    /* 1010a884/1010a898 read-modify-write control bits 0 and 4. */
    if (off == 0x1f00 || off == 0x152c) {
        uint64_t mask = off == 0x1f00 ? 0x11 : 3;
        if (write) {
            if (*value & ~mask) { return false; }
            s->capture_processing[off / 4] = *value;
        } else { *value = s->capture_processing[off / 4]; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    if (!write) { return false; }
    /* 1010a916..ae2e pack these configuration structures. The six groups
     * 10616864 fill +71c..7c0; +900 readback is intentionally not modeled.
     * 1010ae50/ae9e/aec8/af2c write LUTs with exact loop bounds below. */
    bool config = off == 0x500 || (off >= 0x508 && off <= 0x81c) ||
        (off >= 0xa00 && off <= 0xafc) || (off >= 0xc00 && off <= 0xe3c) ||
        (off >= 0xf00 && off <= 0x100c) || (off >= 0x1100 && off <= 0x117c) ||
        /* 1010a5c6 geometry/control packing, 1010a508 paired coefficient
         * sets, and 1010a694 processing fields. These writes only retain
         * configuration; they do not execute an ISP or transfer pixels. */
        (off >= 0x1d00 && off <= 0x1efc) ||
        /* 1010a19e/a1e4 geometry, a274 thresholds and a286 LUT. */
        (off >= 0x1500 && off <= 0x1530) || (off >= 0x1600 && off <= 0x17fc);
    if (!config || (off == 0x500 && *value > 0x3fff)) { return false; }
    s->capture_processing[off / 4] = *value;
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* 10616994 supplies eleven register groups for 100ce030..154. These are
 * sequence configuration words; the commit command is deliberately separate. */
/* Native 1017c81c requests stop mask101 through100cdf58, then waits
 * for IRQ87 bit18 (101788d4 -> event10). The alternate1017c876 stop
 * also waits for bit10 (101788e0 -> event20). These identify the
 * channel8 and channel0 stop routes. Other channel causes are unknown.
 * Only the opt-in TG experiment executes these sequence commands.
 * Delay is a functional timing assumption, not a measured sensor time. */
static void z50_sequence_stopped(void *opaque)
{
    Z50LabState *s = opaque;
    uint32_t stopped = s->sequence_stop_pending;
    s->sequence_stop_pending = 0;
    s->sequence_running &= ~stopped;
    uint32_t cause = ((stopped & 0x100) ? 0x40000 : 0) |
                     ((stopped & 1) ? 0x400 : 0);
    s->capture_irq_status[1] |= cause;
    z50_capture_irq(s, 1);
    fprintf(stderr, "Z50_SEQUENCE_STOP channels=0x%x irq87_cause=0x%x new_frame=0 timing_verified=0\n",
            stopped, cause);
}

static bool z50_sequence_access(Z50LabState *s, hwaddr addr, unsigned size,
                                bool write, uint64_t *value)
{
    if (s->recovery_profile && size == 4 &&
        (addr == 0x200632d0 || addr == 0x200632d4 ||
         addr == 0x200632e0 || addr == 0x200632e4)) {
        bool stop = addr >= 0x200632e0;
        bool strobe = addr & 4;
        uint32_t *mask = stop ? &s->sequence_stop_mask : &s->sequence_start_mask;
        if (!write) {
            if (strobe) { return false; }
            *value = *mask;
        } else if (!strobe) {
            if (*value & ~UINT64_C(0x7ff)) { return false; }
            *mask = *value;
        } else {
            if (*value != 1) { return false; }
            if (s->capture_periodic_test) {
                if (stop) {
                    /* A submitted stop also acknowledges an already idle
                     * sequence. C1.20 requests channel8 in mask101 even when
                     * only channels0/1 have started, and waits for its bit18
                     * stop cause. No input/frame completion is implied. */
                    s->sequence_stop_pending |= *mask;
                    if (s->sequence_stop_pending) {
                        timer_mod(s->sequence_stop_timer,
                                  qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
                    }
                } else {
                    s->sequence_running |= *mask;
                    s->sequence_stop_pending &= ~*mask;
                }
            }
            /* Commands consume their mask; a later RMW is a new request. */
            *mask = 0;
        }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* 106168c0/10616920 pointer groups used by 1010c6c4..7ce. Six
     * channels with timing fields; no timing edges inferred. */
    if (s->recovery_profile && write && size == 4 &&
        addr >= 0x200600c8 && addr <= 0x200602cc) {
        unsigned relative = addr - 0x200600c8, ch = relative / 0x60;
        unsigned off = relative % 0x60;
        if (ch < 6 && !(off & 3) && (off <= 20 || off == 32 || off == 36)) {
            if (off == 32 && *value > 0xff) { return false; }
            s->capture_timing[ch][off / 4] = *value;
            z50_mmio_trace(addr, size, write, *value);
            return true;
        }
    }
    static const unsigned base[] = {0, 0x40, 0x80, 0xd0, 0x110, 0x150,
                                    0x190, 0x1d0, 0x210, 0x250, 0x290};
    if (!s->recovery_profile || size != 4 || !write || (addr & 3) || addr < 0x20063000) { return false; }
    unsigned off = addr - 0x20063000;
    for (unsigned ch = 0; ch < ARRAY_SIZE(base); ch++) {
        unsigned reg = off - base[ch], end = ch == 2 ? 0x38 : 0x24;
        if (reg > end) { continue; }
        if (reg == end - 4) {
            if (*value != 1) { return false; }
            /* 100ce0a6 writes config then this one-shot update strobe.
             * Preserve a submitted config snapshot; no sequence completion
             * or external output/IRQ is inferred from submission alone. */
            memcpy(s->sequence_active[ch], s->sequence_regs[ch], sizeof(s->sequence_regs[ch]));
            fprintf(stderr, "Z50_SEQUENCE_SUBMIT channel=%u config=0x%x\n",
                    ch, s->sequence_regs[ch][(end - 8) / 4]);
        }
        s->sequence_regs[ch][reg / 4] = *value;
        z50_mmio_trace(addr, size, true, *value);
        return true;
    }
    return false;
}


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

static bool z50_peripheral_dma_access(Z50LabState *s, hwaddr addr, unsigned size,
                                     bool write, uint64_t *value)
{
    if (!s->recovery_profile || size != 4 || (addr & 3)) { return false; }
    unsigned bank;
    if (addr >= 0x2c020010 && addr <= 0x2c02008c) { bank = 0; }
    else if (addr >= 0x2c030010 && addr <= 0x2c03008c) { bank = 1; }
    else { return false; }
    unsigned ch = ((addr & 0xfff) - 0x10) / 0x10, i = (addr & 0xf) / 4;
    /* Original a180574c table and 10068d36 config bit fields. Bit31 arms a
     * channel; transfers wait for serial requests and are not completed here. */
    uint32_t mask = i == 0 ? 0xbfffffff : i == 1 ? 0x3fff0000 : UINT32_MAX;
    if (write) {
        if (*value & ~(uint64_t)mask) { return false; }
        uint32_t prior = s->peripheral_dma_regs[bank][ch][i];
        s->peripheral_dma_regs[bank][ch][i] = *value;
        if (bank == 1) { z50_audio_rx_write(s, ch, i, prior); }
        if (s->lens_enabled && !bank && ch <= 3 && i == 1) {
            z50_lens_dma_irq(s, ch);
        }
    } else { *value = s->peripheral_dma_regs[bank][ch][i]; }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

/* Diagnostic idle-wire hypothesis, separate from DMA completion. C1.20
 * 100bfde4 polls +11c before cancelling two armed receive descriptors.
 * No serial input request is supplied by this profile: DMA control/counts
 * and destination RAM stay unchanged. Real FIFO activity is unimplemented.
 * Keep this opt-in until +11c's hardware encoding has stronger evidence. */
static bool z50_serial_idle_access(Z50LabState *s, hwaddr addr, unsigned size,
                                   bool write, uint64_t *value)
{
    if (!s->recovery_profile || write || size != 4 ||
        (addr != 0x2c08011c && addr != 0x2c08021c) ||
        !getenv("Z50_SERIAL_IDLE_TEST")) { return false; }
    *value = 0;
    z50_mmio_trace(addr, size, false, *value);
    return true;
}

/* Explicit silent-input hypothesis. C1.20 100bffe0 reads the bank's two
 * sample words; 100c4dc4 uses signed high-byte magnitude buckets and
 * 10127b52 maintains two-second peaks. Physical register semantics remain
 * unverified. This supplies neither FIFO bytes nor DMA/IRQ completion. */
static bool z50_serial_sample_access(Z50LabState *s, hwaddr addr, unsigned size,
                                     bool write, uint64_t *value)
{
    if (!s->recovery_profile || write || size != 4 ||
        !getenv("Z50_SERIAL_SILENT_SAMPLE_TEST") ||
        (addr != 0x2c080154 && addr != 0x2c080158 &&
         addr != 0x2c080254 && addr != 0x2c080258)) { return false; }
    *value = 0;
    z50_mmio_trace(addr, size, false, *value);
    return true;
}

static void z50_i2c_irq(Z50LabState *s, unsigned ch)
{
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 214 + ch - 32),
                (s->i2c_regs[ch][4] & ~s->i2c_regs[ch][8] & 0x2ff) != 0);
}

static void z50_i2c_complete(void *opaque)
{
    Z50LabState *s = opaque;
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), next = INT64_MAX;
    for (unsigned ch = 0; ch < 4; ch++) {
        if (!s->i2c_pending[ch]) { continue; }
        if (s->i2c_deadline[ch] > now) { next = MIN(next, s->i2c_deadline[ch]); continue; }
        s->i2c_pending[ch] = false;
        s->i2c_regs[ch][1] &= ~0x100U;
        if (ch == 2 && s->i2c_regs[ch][2] == 0x1d &&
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
            fprintf(stderr, "Z50_ORIENTATION_%s dir=%c reg=0x%x n=%u pose=x_plus_1g hypothesis=1\n",
                    ok ? "TRANSFER" : "UNSUPPORTED", (r[0] & 1) ? 'R' : 'W',
                    s->orientation.pointer, n);
            z50_i2c_irq(s, ch);
            continue;
        }
        /* Empty bus: no slave acknowledges an address, so report NACK.
         * No receive bytes or successful peripheral reply are fabricated. */
        s->i2c_regs[ch][4] |= 4;
        z50_i2c_irq(s, ch);
        fprintf(stderr, "Z50_I2C_NACK ch=%u address=0x%x tx_count=%u irq=%u\n",
                ch, s->i2c_regs[ch][2], s->i2c_tx_count[ch], 214 + ch);
        /* xiicps_master.c documents NACK on each slave-monitor retry.
         * Original error ISR clears the FIFO and disables the controller IRQ. */
        if ((s->i2c_regs[ch][0] & 0x22) == 0x22) {
            s->i2c_pending[ch] = true;
            s->i2c_deadline[ch] = now + 100000;
            next = MIN(next, s->i2c_deadline[ch]);
        }
    }
    if (next != INT64_MAX) { timer_mod(s->i2c_timer, next); }
}

/* Register-compatible I2C hypothesis from original 10109afc..d4c and the
 * primary xiicps_hw.h definitions (phase7/evidence). Nikon channel 3 additionally
 * uses control bit7. Timing 100 us is synthetic; all four buses are empty. */
static bool z50_i2c_access(Z50LabState *s, hwaddr addr, unsigned size,
                          bool write, uint64_t *value)
{
    if (!s->recovery_profile || size != 4 || (addr & 3) ||
        addr < 0x2c018000 || addr >= 0x2c01c000) { return false; }
    unsigned ch = (addr - 0x2c018000) / 0x1000, off = addr & 0xfff;
    if (off > 0x28) { return false; }
    uint32_t *r = s->i2c_regs[ch];
    unsigned i = off / 4;
    uint32_t mask = i == 0 ? 0xffff : i == 2 ? 0x3ff :
                    i == 3 || i == 7 ? 0xff : i == 5 ? 0x3f :
                    i == 6 ? 0xf : 0x2ff;
    if (write) {
        if (i == 1 || i == 8 || (*value & ~(uint64_t)mask)) { return false; }
        if (i == 0) {
            if (*value & 0x40) {
                s->i2c_tx_count[ch] = 0; r[5] = 0; r[1] &= ~0x160U;
                if (ch == 2) { s->orientation_rx_count = s->orientation_rx_head = 0; }
                s->i2c_pending[ch] = false;
            }
            r[0] = *value & ~0x40U;
        } else if (i == 2) {
            /* Slave mode merely programs own address. */
            r[2] = *value;
            if (r[0] & 2) {
                r[1] |= 0x100;
                s->i2c_pending[ch] = true;
                s->i2c_deadline[ch] = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000;
                int64_t next = s->i2c_deadline[ch];
                for (unsigned n = 0; n < 4; n++) {
                    if (s->i2c_pending[n]) { next = MIN(next, s->i2c_deadline[n]); }
                }
                timer_mod(s->i2c_timer, next);
            }
        } else if (i == 3) {
            if (s->i2c_tx_count[ch] == 16) { r[4] |= 0x40; }
            else { s->i2c_tx[ch][s->i2c_tx_count[ch]++] = *value; r[1] |= 0x40; }
        } else if (i == 4) { r[4] &= ~*value; }
        else if (i == 9) { r[8] &= ~*value; }
        else if (i == 10) { r[8] |= *value; }
        else { r[i] = *value; }
        z50_i2c_irq(s, ch);
    } else {
        if (i == 3) {
            if (ch != 2 || !s->orientation_rx_count) { return false; }
            *value = s->orientation_rx[s->orientation_rx_head++];
            if (!--s->orientation_rx_count) { r[1] &= ~0x20U; }
            z50_mmio_trace(addr, size, false, *value);
            return true;
        }
        *value = i == 5 && !(r[0] & 1) ? s->i2c_tx_count[ch] : i >= 9 ? 0 : r[i];
    }
    if (ch == 2 && write && getenv("Z50_ORIENTATION_TRACE")) {
        fprintf(stderr, "Z50_I2C2_WRITE off=%x value=%" PRIx64 " ctrl=%x isr=%x imr=%x tx=%u\n",
                off, *value, r[0], r[4], r[8], s->i2c_tx_count[ch]);
    }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

static void z50_copy_irq(Z50LabState *s, unsigned ch)
{
    /* Original ISR 10068ec4 reads status low nibble then clears those bits
     * by writing zero. 101c30ca expects completion code 8. */
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 45 + ch - 32),
                 (s->copy_regs[ch][8] & 0xf) && (s->copy_regs[ch][6] & 2));
}

static void z50_copy_complete(void *opaque)
{
    Z50LabState *s = opaque;
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL), next = INT64_MAX;
    for (unsigned ch = 0; ch < 4; ch++) {
        if (!s->copy_pending[ch]) { continue; }
        if (s->copy_deadline[ch] > now) { next = MIN(next, s->copy_deadline[ch]); continue; }
        uint32_t *r = s->copy_regs[ch];
        uint32_t len = r[0] + 1, src = r[1], dst = r[2];
        uint8_t *buf = g_malloc(len);
        /* Missing first 128 KiB is explicitly erased input, just like the
         * absent persistent flash; present payload bytes are copied exactly. */
        unsigned prefix = src >= 0x10000000 && src < 0x10020000 ? MIN(len, 0x10020000 - src) : 0;
        if (s->nor_enabled && prefix) { memcpy(buf, s->nor + (src - 0x10000000), prefix); }
            else { memset(buf, 0xff, prefix); }
        if (s->copy_fill_model && r[3] == 0x30f04) {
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
        }
        cpu_physical_memory_write(dst, buf, len);
        g_free(buf);
        s->copy_pending[ch] = false;
        r[0] = 0;
        r[8] = (r[8] & ~0xfU) | 8;
        z50_copy_irq(s, ch);
        fprintf(stderr, "Z50_COPY_COMPLETE ch=%u src=0x%08x dst=0x%08x len=0x%x erased_prefix=0x%x irq=%u\n",
                ch, src, dst, len, prefix, 45 + ch);
    }
    if (next != INT64_MAX) { timer_mod(s->copy_timer, next); }
}

/* 10068f6c configures four transfer channels via a180668c table. Only the
 * contiguous incrementing ROM-to-shadow-RAM mode observed at boot is known. */
static bool z50_copy_ram_range(uint32_t addr, uint64_t len)
{
    return len <= 0x2000000 && z50_display_ram_range(addr,len);
}

static bool z50_copy_access(Z50LabState *s, hwaddr addr, unsigned size,
                           bool write, uint64_t *value)
{
    if (!s->recovery_profile || size != 4 || (addr & 3) ||
        addr < 0x04251010 || addr > 0x042510c0) { return false; }
    unsigned ch = (addr - 0x04251010) / 0x30, off = (addr - 0x04251010) % 0x30;
    if (off > 0x20 || off == 0x1c) { return false; }
    unsigned i = off / 4;
    uint32_t mask = i <= 2 ? UINT32_MAX :
                    i <= 4 ? 0x00030f05 : i == 5 ? 0xfffffff1 :
                    i == 6 ? 0x11f09113 : 0xf;
    if (write) {
        if (*value & ~(uint64_t)mask) { return false; }
        if (s->copy_pending[ch] && i != 8) { return false; }
        if (i == 6 && (*value & 3) == 3 && !(s->copy_regs[ch][6] & 1)) {
            uint32_t *r = s->copy_regs[ch];
            uint64_t len = (uint64_t)r[0] + 1;
            bool source_ok = (r[1] >= 0x10000000 && (uint64_t)r[1] + len <= 0x11e1343a) ||
                             z50_copy_ram_range(r[1], len) ||
                             (s->nor_enabled && !s->nor_mode && r[1] >= 0x12220000 &&
                              (uint64_t)r[1] + len <= 0x14000000);
            bool fixed_fill = s->copy_fill_model && r[3] == 0x30f04 && r[4] == 0x30f00 && r[5] == 0 &&
                              ((r[1] >= 0x04000000 && r[1] <= 0x0400fffc) || z50_copy_ram_range(r[1], 4));
            if ((!fixed_fill && (r[3] != 0x30f00 || r[4] != 0x30f00 || r[5] != 0 || !source_ok)) ||
                !z50_copy_ram_range(r[2], len)) {
                fprintf(stderr, "Z50_COPY_REJECT ch=%u src=%08x dst=%08x len=%" PRIx64 " mode=%x/%x stride=%x command=%" PRIx64 "\n",
                        ch, r[1], r[2], len, r[3], r[4], r[5], *value);
                return false;
            }
            s->copy_pending[ch] = true;
            s->copy_deadline[ch] = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000 + len * 10;
            int64_t next = s->copy_deadline[ch];
            for (unsigned n = 0; n < 4; n++) {
                if (s->copy_pending[n]) { next = MIN(next, s->copy_deadline[n]); }
            }
            timer_mod(s->copy_timer, next);
            fprintf(stderr, "Z50_COPY_START ch=%u src=0x%08x dst=0x%08x len=0x%" PRIx64 "\n",
                    ch, r[1], r[2], len);
        }
        if (i == 8) { s->copy_regs[ch][i] &= *value; }
        else {
        s->copy_regs[ch][i] = *value;
        }
        z50_copy_irq(s, ch);
    } else { *value = s->copy_regs[ch][i]; }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

static void z50_engine_irq(Z50LabState *s)
{
    uint32_t pending = (s->engine_regs[6] & s->engine_regs[3]) |
                       (s->engine_regs[7] & s->engine_regs[4]) |
                       (s->engine_regs[8] & s->engine_regs[5]);
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 102 - 32), pending != 0);
}

static void z50_engine_stopped(void *opaque)
{
    Z50LabState *s = opaque;
    /* 1017dd2a stop -> ISR 1017d6b0 status +18 bit0 -> callback
     * 1010efb8 -> event bit2 releases the original 1010ebf0 waiter. */
    s->engine_regs[6] |= 1;
    z50_engine_irq(s);
    fprintf(stderr, "Z50_ENGINE_STOP_COMPLETE irq102 pending0=0x%x\n", s->engine_regs[6]);
}

static bool z50_engine_access(Z50LabState *s, hwaddr addr, unsigned size,
                             bool write, uint64_t *value)
{
    if (!s->recovery_profile || size != 4 || addr < 0x20100000 ||
        addr > 0x20100020 || (addr & 3)) { return false; }
    unsigned i = (addr - 0x20100000) / 4;
    if (i == 2) { return false; }
    if (write) {
        if ((i == 0 && *value != 0) || (i == 1 && (*value & ~UINT64_C(3)))) { return false; }
        if (i >= 6) { s->engine_regs[i] &= ~*value; }
        else {
            if (i == 1 && (s->engine_regs[1] & 1) && !(*value & 1)) {
                timer_mod(s->engine_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000);
            }
            s->engine_regs[i] = *value;
        }
        z50_engine_irq(s);
    } else { *value = s->engine_regs[i]; }
    z50_mmio_trace(addr, size, write, *value);
    return true;
}

#include "nikon-z50-isp.h"

/* Display experiment: original 104feae2 uploads two command streams, then
 * 104fec90 waits for IRQ 129 -> 104fee62 -> event bit 1. The source buffers
 * use word counts (1047bd42); hardware length is in 64-bit units.
 * Captured streams also drive the experimental software GUI rasterizer. */
static void z50_graphics_capture_memory(const char *prefix, unsigned reg,
                                       uint32_t addr, uint64_t length)
{
    uint64_t limit;
    if (z50_display_ram_range(addr,length)) { limit = (uint64_t)addr+length; }
    else if (addr >= 0xb045f200 && addr < 0xb3ccb400) { limit = 0xb3ccb400; }
    else if (addr >= 0xd2d00000 && addr < 0xdb53b000) { limit = 0xdb53b000; }
    else if (addr >= 0x10020000 && addr < 0x12020000) { limit = 0x12020000; }
    else { return; }
    length = MIN(MIN(length, limit - addr), 0x800000);
    if (!length) { return; }
    g_autofree uint8_t *data = g_malloc(length);
    cpu_physical_memory_read(addr, data, length);
    g_autofree char *path = g_strdup_printf("%s-r%03x-%08x.bin", prefix, reg, addr);
    g_file_set_contents(path, (char *)data, length, NULL);
}

/* Capture referenced path/texture bytes at each draw, before guest allocators
 * can recycle them. This observer decodes headers only; it does not rasterize. */
static void z50_graphics_capture_draws(Z50LabState *s, unsigned ch, const char *dir)
{
    uint32_t *regs = s->graphics_cmd_regs[ch];
    unsigned at = 0, draw = 0, length = s->graphics_table_lengths[ch];
    uint8_t *data = s->graphics_tables[ch];
    while (at + 4 <= length) {
        uint32_t header = ldl_le_p(data + at);
        at += 4;
        if (!header) { continue; }
        unsigned op = header & 7, count = ((header >> 3) & 255) + 1;
        if (at + count * 4 > length || (op != 2 && op != 4 && op != 6)) { return; }
        uint32_t mask = 0;
        for (unsigned b = 0; b < 4; b++) {
            if (header & (1U << (12 + b))) { mask |= 255U << (8 * b); }
        }
        for (unsigned i = 0; i < count && op != 2; i++) {
            unsigned reg = (header >> 16) + (op == 6 ? i : 0);
            if (reg >= 512) { return; }
            regs[reg] = (regs[reg] & ~mask) | (ldl_le_p(data + at + i * 4) & mask);
            if ((ch == 0 && reg == 6 && regs[reg] == 1) ||
                (ch == 1 && reg == 0x1a6 && (regs[reg] & 255) == 1)) {
                g_autofree char *prefix = g_strdup_printf("%s/%06u-d%03u", dir,
                                                          s->graphics_upload_sequence, draw++);
                g_autofree char *path = g_strdup_printf("%s-regs.bin", prefix);
                uint8_t raw[512 * 4];
                for (unsigned r = 0; r < 512; r++) { stl_le_p(raw + r * 4, regs[r]); }
                g_file_set_contents(path, (char *)raw, sizeof(raw), NULL);
                if (!ch) {
                    if (regs[3] & 0x10000000) {
                        z50_graphics_capture_memory(prefix, 2, regs[2], MAX(4096U, regs[3] & 0xffff));
                        z50_graphics_capture_memory(prefix, 4, regs[4], MAX(4096U, (regs[5] & 0xffff) * 4));
                    }
                } else {
                    uint32_t dim = regs[0x152];
                    uint64_t bytes = (uint64_t)(dim & 0xffff) * (dim >> 16) * 4;
                    z50_graphics_capture_memory(prefix, 0x155, regs[0x155], MAX(bytes, 4096));
                }
            }
        }
        at += count * 4;
    }
}

static void z50_graphics_complete(void *opaque)
{
    Z50LabState *s = opaque;
    bool completed = false;
    for (unsigned ch = 0; ch < 2; ch++) {
        if (!s->graphics_upload_pending[ch]) { continue; }
        unsigned off = 0x10d0 + ch * 0x10;
        uint32_t src = s->graphics_regs[(off + 4) / 4];
        unsigned size = s->graphics_regs[(off + 12) / 4] * 8;
        cpu_physical_memory_read(src, s->graphics_tables[ch], size);
        s->graphics_table_lengths[ch] = size;
        const char *dump_dir = getenv("Z50_GRAPHICS_DUMP_DIR");
        if (dump_dir && s->graphics_upload_sequence < 4096) {
            g_autofree char *path = g_strdup_printf("%s/%06u-ch%u.bin", dump_dir,
                                                  s->graphics_upload_sequence, ch);
            GError *error = NULL;
            if (!g_file_set_contents(path, (const char *)s->graphics_tables[ch], size, &error)) {
                error_report("Graphics capture failed: %s", error->message);
                g_error_free(error);
            }
            z50_graphics_capture_draws(s, ch, dump_dir);
        }
        z50_gpu_execute(s->gpu, ch, s->graphics_tables[ch], size);
        s->graphics_upload_sequence++;
        s->graphics_upload_pending[ch] = false;
        s->graphics_regs[off / 4] = 0;
        fprintf(stderr, "Z50_GRAPHICS_UPLOAD ch=%u src=0x%08x bytes=%u\n", ch, src, size);
        completed = true;
    }
    if (completed) {
        s->graphics_regs[0x1020 / 4] = 1;
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 129 - 32), 1);
    }
}

/* Native10241012 routes the interface mode (not instance number) to IRQ111..113.
 * 1024350e enables causes; 10240fb0 reads and acknowledges +1214 as W1C. */
static void z50_display_irq_update(Z50LabState *s)
{
    bool level[3] = { false, false, false };
    for (unsigned inst = 0; inst < 3; inst++) {
        uint32_t *r = s->display_regs + inst*0x4000/4;
        unsigned mode = r[0x1100/4] & 3;
        if (mode && (r[0x1210/4] & r[0x1214/4])) { level[mode-1] = true; }
    }
    for (unsigned i = 0; i < 3; i++) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 111+i-32), level[i]);
    }
}

/* Apply 32-entry 12-bit JDSDISP3A LCH gamma table (LTBLASET 0x201444C0) from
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
        g_string_append_printf(ppm, "P6\n%u %u\n255\n", w, h);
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
            fprintf(stderr, "Z50_JDSDISP_UNSUPPORTED fmt=%08x size=%08x gr0=%08x gr1=%08x hypothesis=1\n",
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
    if (!s->gpu->lcd_scanout || surface_width(surface) != (int)w || surface_height(surface) != (int)h) {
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
                "source=%ux%u dest=%ux%u gr0=%u gr1=%u csc=%u bridge=0 hypothesis=1\n",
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
    if (!s->gpu->lcd_scanout || surface_width(surface) != (int)w || surface_height(surface) != (int)h) {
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
                "live=%u live_y=0x%08x live_uv=0x%08x live_size=%ux%u position=%u,%u bit_accurate=0\n",
                s->lcd_frames, ca, aa, w, h, live, ya, ua, lw, lh, x0, y0);
    }
    return true;
}

/* Read only the native LCD source/overlay descriptors. No photo, UI element,
 * or exposure value is inserted here. The conversion matrix and presentation
 * cadence are functional assumptions; programmable display LUTs are not yet
 * executed. The GUI-surface probe remains available when this is disabled. */
static void z50_lcd_present(void *opaque)
{
    Z50LabState *s = opaque;
    uint32_t *r = s->display_regs + 0x4000/4;
    z50_exmcu_key_tick(s);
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
    if (!s->lcd_scanout_test) { return; }
    timer_mod(s->lcd_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000000);
    if (z50_lcd_present_camera(s, r)) { return; }
    unsigned w = r[0x204/4] & 0xffff, h = r[0x204/4] >> 16;
    unsigned bank = (r[0x260/4] >> 8) & 3;
    uint32_t ya = r[0x210/4 + bank], ua = r[0x220/4 + bank];
    unsigned ys = r[0x240/4], us = r[0x250/4];
    /* Native10241706 selects format4 for processed live view. Its preview
     * slots cannot hold full-height chroma at the submitted UV offset;
     * model this two-plane420 layout as NV12 (packing still experimental). */
    /* C1.20 submits the ISP's channel4 directly as format0x300104,
     * 720x480 with a 768-byte pitch. Its addresses/UV offset match the
     * completed ISP descriptors; bit8 is retained, not a new pixel plane.
     * NV12 remains the functional layout hypothesis used by that ISP. */
    bool nv12 = r[0x200/4] == 0x300004 || r[0x200/4] == 0x300104;
    bool lcd720 = w == 720 && h == 480;
    bool z50_preview = r[0x200/4] == 0x300100 && lcd720;
    unsigned uvh = nv12 ? h/2 : h;
    if (!(r[0x1200/4] & 1) || !(r[0x110/4] & 1) || (r[0x200/4] != 0x300000 && !nv12 && !z50_preview) ||
        !((w == 1024 && h == 682) || lcd720) ||
        ys < w || us < w || ys > 8192 || us > 8192 || (ys & 1) || (us & 1) ||
        !z50_gpu_range(ya, (uint64_t)ys*h, false) ||
        !z50_gpu_range(ua, (uint64_t)us*uvh, false)) { return; }
    g_autofree uint8_t *yp = g_malloc((size_t)ys*h), *up = g_malloc((size_t)us*uvh);
    cpu_physical_memory_read(ya, yp, (size_t)ys*h);
    cpu_physical_memory_read(ua, up, (size_t)us*uvh);
    bool overlay = (r[0x2110/4] & 1) &&
        (r[0x2200/4] == 0x30006 || (lcd720 && r[0x2200/4] == 0x30016)) &&
        r[0x2204/4] == r[0x204/4] && r[0x2400/4] == r[0x204/4] &&
        r[0x2500/4] == w*2 && r[0x2540/4] == w &&
        r[0x2580/4] == 0 && ((r[0x25c0/4] & 1) || lcd720);
    uint32_t ca = r[0x2440/4], aa = r[0x24c0/4];
    g_autofree uint8_t *cp = NULL, *ap = NULL;
    if (overlay && z50_gpu_range(ca, (uint64_t)w*h*2, false) &&
        z50_gpu_range(aa, (uint64_t)w*h, false)) {
        cp = g_malloc((size_t)w*h*2); ap = g_malloc((size_t)w*h);
        cpu_physical_memory_read(ca, cp, (size_t)w*h*2);
        cpu_physical_memory_read(aa, ap, (size_t)w*h);
    } else { overlay = false; }
    /* Explicit processed-preview stimulus. This bypasses the sensor/ISP,
     * follows the original LCD descriptors and never writes GUI buffers.
     * It does not signal RAW capture or proprietary ISP completion. */
    if (z50_preview && g_strcmp0(getenv("Z50_PREVIEW_PATTERN"), "1") == 0 &&
        !((uint64_t)ya < (uint64_t)ua+us*uvh && (uint64_t)ua < (uint64_t)ya+ys*h) &&
        !((uint64_t)ya < (uint64_t)ca+w*h*2 && (uint64_t)ca < (uint64_t)ya+ys*h) &&
        !((uint64_t)ya < (uint64_t)aa+w*h && (uint64_t)aa < (uint64_t)ya+ys*h) &&
        !((uint64_t)ua < (uint64_t)ca+w*h*2 && (uint64_t)ca < (uint64_t)ua+us*uvh) &&
        !((uint64_t)ua < (uint64_t)aa+w*h && (uint64_t)aa < (uint64_t)ua+us*uvh)) {
        static const uint8_t bars[8][3] = {
            {235,128,128},{210,16,146},{170,166,16},{145,54,34},
            {106,202,222},{81,90,240},{41,240,110},{16,128,128}
        };
        unsigned move = (s->lcd_frames*8) % (w+80);
        for (unsigned y=0; y<h; y++) {
            for (unsigned x=0; x<w; x+=2) {
                const uint8_t *color=bars[MIN(7U,x*8/w)];
                bool marker=y>h/3 && y<h*2/3 && x+80>move && x<move;
                yp[y*ys+x]=yp[y*ys+x+1]=marker ? 235 : color[0];
                up[y*us+x]=marker ? 128 : color[1]; up[y*us+x+1]=marker ? 128 : color[2];
            }
        }
        cpu_physical_memory_write(ya,yp,(size_t)ys*h);
        cpu_physical_memory_write(ua,up,(size_t)us*uvh);
        if (!s->lcd_frames) {
            fprintf(stderr,"Z50_PREVIEW_STIMULUS processed_input=NV16 sensor_frames=0 isp_completion=0 source=animated_color_bars\n");
        }
    }
    DisplaySurface *surface = qemu_console_surface(s->gpu->console);
    /* A native menu -> processed-view transition may change the raster.
     * The previous surface is still the menu size after the first scanout;
     * resize before writing rows at the newly submitted geometry. */
    if (!s->gpu->lcd_scanout || surface_width(surface) != (int)w ||
        surface_height(surface) != (int)h) {
        s->gpu->lcd_scanout = true;
        qemu_console_resize(s->gpu->console, w, h);
        surface = qemu_console_surface(s->gpu->console);
    }
    uint8_t *out = surface_data(surface);
    for (unsigned y = 0; y < h; y++) {
        for (unsigned x = 0; x < w; x++) {
            size_t i = (size_t)y*w+x;
            uint8_t pixel[4], top[4];
            size_t uvindex = (size_t)(nv12 ? y/2 : y)*us+(x & ~1U);
            z50_yuv_rgb(yp[y*ys+x], up[uvindex], up[uvindex+1], pixel);
            if (overlay) {
                z50_gpu_pixel_read(cp, ap, 0x107, false, i, top);
                for (unsigned c = 0; c < 3; c++) {
                    pixel[c] = (top[c]*top[3] + pixel[c]*(255-top[3]) + 127)/255;
                }
            }
            stl_p(out + y*surface_stride(surface) + x*4,
                  (pixel[0]<<16) | (pixel[1]<<8) | pixel[2]);
        }
    }
    dpy_gfx_update(s->gpu->console, 0, 0, w, h);
    const char *frame_dir=getenv("Z50_FRAME_DIR");
    if (frame_dir) {
        g_autofree char *path=g_strdup_printf("%s/gui-latest.ppm",frame_dir);
        GString *ppm=g_string_new(NULL);
        g_string_append_printf(ppm,"P6\n%u %u\n255\n",w,h);
        for (unsigned y=0;y<h;y++) {
            for (unsigned x=0;x<w;x++) {
                uint32_t pixel=ldl_p(out+y*surface_stride(surface)+x*4);
                char rgb[3]={(pixel>>16)&255,(pixel>>8)&255,pixel&255};
                g_string_append_len(ppm,rgb,3);
            }
        }
        g_file_set_contents(path,ppm->str,ppm->len,NULL); g_string_free(ppm,true);
    }
    /* Functional frame boundary, only after reading validated native buffers.
     * 102442e4 maps status bit16 to event2, consumed by1023cd6e/display worker.
     * Exact physical VSync phase/rate remains unverified. */
    r[0x1214/4] |= 1U << 16;
    z50_display_irq_update(s);
    /* Log a new descriptor on its first consumed frame, even between periodic
     * samples. Otherwise a short run can show a new image while its audit
     * still names the initial buffer. This does not change scanout or IRQs. */
    uint32_t descriptor[] = { ya, ua, w, h, ys, us, r[0x200/4], ca, aa, overlay };
    bool changed = memcmp(descriptor, s->lcd_logged_descriptor, sizeof(descriptor)) != 0;
    if (!(s->lcd_frames++ % 30) || changed) {
        memcpy(s->lcd_logged_descriptor, descriptor, sizeof(descriptor));
        fprintf(stderr, "Z50_LCD_SCANOUT frame=%u y=0x%08x uv=0x%08x overlay=%u color=0x%08x alpha=0x%08x size=%ux%u input=%s y_stride=%u uv_stride=%u overlay_format=YYUV422A bit_accurate=0\n",
                s->lcd_frames, ya, ua, overlay, ca, aa, w, h, nv12 ? "NV12" : "NV16", ys, us);
    }
}

static bool z50_display_access(Z50LabState *s, hwaddr addr, unsigned size,
                              bool write, uint64_t *value)
{
    if (s->graphics_profile && addr >= 0x24040000 && addr < 0x24060000 &&
        size == 4 && !(addr & 3)) {
        unsigned inst = (addr - 0x24040000) / 0x10000;
        unsigned lo = addr & 0xffff;
        uint32_t mask;
        /* 10242c40/10242df2: two banks of 3 x 32 twelve-bit entries. */
        if ((lo < 0xc0) || (lo >= 0x100 && lo < 0x1c0) ||
            (lo >= 0x2000 && lo < 0x20c0) || (lo >= 0x2100 && lo < 0x21c0)) {
            mask = 0x0fff0fff;
        /* 10242f88: two banks of 3 x 33 eight-bit entries. */
        } else if (lo >= 0x5000 && lo < 0x5400 &&
                   (lo & 0x1ff) < 0x144 && (lo & 0x7f) <= 0x40) {
            mask = 0x00ff00ff;
        /* 10243198/326c: two additional pairs of 33-entry curves. */
        } else if (lo >= 0x6000 && lo < 0x6200 && (lo & 0x7f) <= 0x40) {
            mask = (lo & 0x7f) == 0x40 ? 0xffff : 0x00ff00ff;
        } else { return false; }
        if (write && (*value & ~(uint64_t)mask)) {
            z50_unknown_access(s, addr, size, write, *value);
            return true;
        }
        if (write) { s->display_lut[inst][lo / 4] = *value; }
        else { *value = s->display_lut[inst][lo / 4]; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    if (!s->graphics_profile || addr < 0x20140000 || addr >= 0x2014c000 ||
        size != 4 || (addr & 3)) { return false; }
    unsigned index = (addr - 0x20140000) / 4;
    unsigned off = (addr - 0x20140000) % 0x4000;
    if (off == 0x1210 || off == 0x1214) {
        if (write) {
            if (off == 0x1214) { s->display_regs[index] &= ~(uint32_t)*value; }
            else { s->display_regs[index] = *value; }
            z50_display_irq_update(s);
        } else { *value = s->display_regs[index]; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    /* 102427ce/2924: ten regions per overlay, two overlay components. */
    unsigned plane_off = off >= 0x3000 ? off - 0x1000 : off;
    uint64_t region_mask = 0;
    if ((plane_off >= 0x2400 && plane_off < 0x2428) ||
        (plane_off >= 0x2580 && plane_off < 0x25a8)) {
        region_mask = 0x3fffffff;
    } else if ((plane_off >= 0x2480 && plane_off < 0x24a4) ||
               (plane_off >= 0x24c0 && plane_off < 0x24e8)) {
        region_mask = UINT32_MAX;
    } else if ((plane_off >= 0x2500 && plane_off < 0x2528) ||
               (plane_off >= 0x2540 && plane_off < 0x2568)) {
        region_mask = 0xffff;
    } else if (plane_off == 0x25c0 || plane_off == 0x25c4 || plane_off == 0x2600) {
        region_mask = 0x3ff;
    } else if (plane_off >= 0x25e0 && plane_off < 0x25f4) {
        region_mask = 0x3f3f3f3f;
    } else if (plane_off == 0x2604) { region_mask = 3; }
    if (region_mask) {
        if (write && (*value & ~region_mask)) { goto rejected; }
        goto retained;
    }
    /* 1024151e and ROM 106159f4: three rows of packed coefficients. */
    bool matrix = (off >= 0x4a0 && off < 0x4b8) ||
                  (off >= 0x4d0 && off < 0x4e8) ||
                  (off >= 0x1490 && off < 0x14a8) ||
                  (off >= 0x14f0 && off < 0x1508) ||
                  (off >= 0x2840 && off < 0x284c) ||
                  (off >= 0x3840 && off < 0x384c);
    if (matrix) {
        if (write && off >= 0x2840 && (*value & ~0xffffffULL)) { goto rejected; }
        goto retained;
    }
    switch (off) {
    case 0x1100: /* 102410d4 mode; formerly a recovery-only latch. */
        if (write && *value > 3) { goto rejected; }
        break;
    case 0x4f0: /* 10243348: lookup-table controls */
        if (write && (*value & ~0xffULL)) { goto rejected; }
        break;
    case 0x1480: /* 1024209c: output component order */
        if (write && (*value & ~0x3333ULL)) { goto rejected; }
        break;
    /* 1024246a: additional output conversion geometry. */
    case 0x14b0: case 0x14b8: case 0x14c0: case 0x14c8:
        break;
    case 0x14b4:
        if (write && (*value & ~0xffffULL)) { goto rejected; }
        break;
    case 0x14bc: case 0x14c4:
        if (write && (*value & ~0x3fffffffULL)) { goto rejected; }
        break;
    /* 10242186: output crop/scaling rectangle. */
    case 0x1600: case 0x1604: case 0x1608:
        if (write && (*value & ~0x3fffffffULL)) { goto rejected; }
        break;
    case 0x160c:
        if (write && (*value & ~0x3f003fULL)) { goto rejected; }
        break;
    case 0x1610:
        if (write && (*value & ~0xffff3fffULL)) { goto rejected; }
        break;
    case 0x1614:
        if (write && (*value & ~0x70007ULL)) { goto rejected; }
        break;
    case 0x1618:
        if (write && (*value & ~0x03ffffffULL)) { goto rejected; }
        break;
    case 0x4c0: case 0x1510:
        if (write && (*value & ~0x606ULL)) { goto rejected; }
        break;
    /* 10242a2c: two overlay components, source format and geometry. */
    case 0x2200: case 0x3200:
        if (write && (*value & ~0x137f0017ULL)) { goto rejected; }
        break;
    case 0x2204: case 0x3204: case 0x2208: case 0x3208:
        if (write && (*value & ~0x3fffffffULL)) { goto rejected; }
        break;
    case 0x2210: case 0x3210:
        if (write && (*value & ~0x03030303ULL)) { goto rejected; }
        break;
    case 0x2218: case 0x3218:
        if (write && *value > 1) { goto rejected; }
        break;
    case 0x2810: case 0x3810: /* 10242b9e: format conversion */
        if (write && (*value & ~0xffULL)) { goto rejected; }
        break;
    case 0x2814: case 0x3814:
        if (write && (*value & ~0x1f001f1fULL)) { goto rejected; }
        break;
    case 0x2818: case 0x3818:
        if (write && (*value & ~0x1f1fULL)) { goto rejected; }
        break;
    /* 10241698 / 10243594: four addresses per source plane. */
    case 0x210: case 0x214: case 0x218: case 0x21c:
    case 0x220: case 0x224: case 0x228: case 0x22c:
    case 0x2440: case 0x2444: case 0x2448: case 0x244c:
    case 0x3440: case 0x3444: case 0x3448: case 0x344c:
        break;
    case 0x260: case 0x2214: case 0x3214: /* 102416cc */
        if (write && (*value & ~0x30300ULL)) { goto rejected; }
        break;
    /* 10241706: source dimensions, pixel format and crop. */
    case 0x200:
        if (write && (*value & ~0x37f0311fULL)) { goto rejected; }
        break;
    case 0x204: case 0x600:
        if (write && (*value & ~0x3fffffffULL)) { goto rejected; }
        break;
    case 0x240: case 0x250:
        if (write && (*value & ~0xffffULL)) { goto rejected; }
        break;
    case 0x604:
        if (write && (*value & ~0x101ULL)) { goto rejected; }
        break;
    case 0x40c:
    case 0x400: /* 10241970 */
        if (write && (*value & ~0xffULL)) { goto rejected; }
        break;
    case 0x404:
        if (write && (*value & ~0x1f001f1fULL)) { goto rejected; }
        break;
    case 0x408:
        if (write && (*value & ~0x1f1fULL)) { goto rejected; }
        break;
    /* 10241890: conversion/clipping parameters. */
    case 0x410: case 0x430: /* 10241a0e: optional correction enable */
        if (write && (*value & ~0x301ULL)) { goto rejected; }
        break;
    case 0x414:
        if (write && (*value & ~0xff01ffULL)) { goto rejected; }
        break;
    case 0x418:
        if (write && (*value & ~0xff00ffULL)) { goto rejected; }
        break;
    case 0x41c: case 0x420:
        break;
    case 0x424:
        if (write && (*value & ~0xffffULL)) { goto rejected; }
        break;
    /* 1024255e: six component selectors, enables and byte remapping. */
    case 0x14d0:
        if (write && (*value & ~0x333333ULL)) { goto rejected; }
        break;
    case 0x14d4:
        if (write && (*value & ~0x7711ULL)) { goto rejected; }
        break;
    case 0x14d8:
        if (write && (*value & ~0x30131ULL)) { goto rejected; }
        break;
    case 0x14e0: case 0x14e4:
    case 0x1420: /* 1024270a: two halfwords */
        break;
    case 0x1424:
        if (write && (*value & ~0xffffULL)) { goto rejected; }
        break;
    case 0x1340: /* 10242752 */
        if (write && (*value & ~0xfffULL)) { goto rejected; }
        break;
    case 0x100: case 0x1200: case 0x2100: case 0x3100:
        if (write && (*value & ~0x13ULL)) { goto rejected; }
        break;
    /* 10241dc4: output conversion and timing configuration, packed from
     * byte/halfword fields. These are retained, not interpreted as pixels. */
    case 0x1400:
        if (write && (*value & ~0x030100ffULL)) { goto rejected; }
        break;
    case 0x1204: case 0x130c: case 0x1314: case 0x1318: case 0x131c:
    case 0x1328: case 0x132c:
        if (write && (*value & ~0xffffULL)) { goto rejected; }
        break;
    case 0x1208:
        if (write && (*value & ~0x301ULL)) { goto rejected; }
        break;
    case 0x1300:
        if (write && (*value & ~0x11111ULL)) { goto rejected; }
        break;
    case 0x1304: case 0x1320: case 0x1324: case 0x1330:
    case 0x120c: /* 10243532/40 */
    case 0x110: case 0x2110: case 0x3110: case 0x1220: /* 10241402/52 */
    case 0x500: case 0x2880: case 0x3880: /* 102414a4/c8 */
        if (write && (*value & ~0xffULL)) { goto rejected; }
        break;
    case 0x1308:
        if (write && (*value & ~0xbfff3fffULL)) { goto rejected; }
        break;
    case 0x1310:
        if (write && (*value & ~0x103ffULL)) { goto rejected; }
        break;
    case 0x1338: case 0x1224:
        if (write && *value > 1) { goto rejected; }
        break;
    default:
        return false;
    }
retained:
    if (write) { s->display_regs[index] = *value; }
    else { *value = s->display_regs[index]; }
    if (write && off == 0x1100) { z50_display_irq_update(s); }
    z50_mmio_trace(addr, size, write, *value);
    return true;
rejected:
    z50_unknown_access(s, addr, size, write, *value);
    return true;
}

static bool z50_graphics_access(Z50LabState *s, hwaddr addr, unsigned size,
                               bool write, uint64_t *value)
{
    if (!s->graphics_profile || size != 4 || (addr & 3) ||
        addr < 0x20180000 || addr >= 0x20181600) { return false; }
    unsigned off = addr - 0x20180000;
    switch (off) {
    case 0x58:
        /* 104fecd0 tests bit 26 after an upload interrupt. */
        if (write) { goto rejected; }
        *value = (s->graphics_upload_pending[0] || s->graphics_upload_pending[1]) ? (1U << 26) : 0;
        z50_mmio_trace(addr, size, false, *value);
        return true;
    case 0x10d4: case 0x10e4:
    case 0x10dc: case 0x10ec:
        if (!write || s->graphics_upload_pending[(off - 0x10d0) / 0x10]) { goto rejected; }
        break;
    case 0x10d0: case 0x10e0: {
        unsigned ch = (off - 0x10d0) / 0x10;
        if (!write || *value != 1 || s->graphics_upload_pending[ch]) { goto rejected; }
        uint32_t src = s->graphics_regs[(off + 4) / 4];
        uint64_t length = (uint64_t)s->graphics_regs[(off + 12) / 4] * 8;
        if (!length || length > sizeof(s->graphics_tables[ch]) ||
            !z50_display_ram_range(src,length)) { goto rejected; }
        s->graphics_upload_pending[ch] = true;
        timer_mod(s->graphics_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000);
        break;
    }
    case 0x1020:
        if (!write || *value != 0) { goto rejected; }
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 129 - 32), 0);
        break;
    default:
        return false;
    }
    s->graphics_regs[off / 4] = *value;
    z50_mmio_trace(addr, size, write, *value);
    return true;
rejected:
    /* This model owns these registers. Invalid transfers must not fall
     * through to the historical recovery profile's configuration latches. */
    z50_unknown_access(s, addr, size, write, *value);
    return true;
}

/* Recovery-only configuration latches. No completed transfer is inferred from
 * these writes. Each entry must have an original-code address/bit reference. */
static bool z50_recovery_config_access(Z50LabState *s, hwaddr addr, unsigned size,
                                      bool write, uint64_t *value)
{
    static const struct { hwaddr addr; uint32_t mask; bool write_only; unsigned width; } regs[] = {
        { 0x04281030, 0x3f07ff07 }, /* 101d7bbe..c24 + a1806e84: gate/divider fields; reset zero hypothesis */
        /* 100cbca2/100cbd1e and 100cbda0: two serial format/clock
         * configuration banks, selected by 100cc752. These retain fields;
         * FIFO readiness, transfers and interrupts are separate contracts. */
        /* C1.20 100bf930/948 and 100bf966/984 set/clear bits13/12.
         * Disable polls the same bit after its explicit clear write. A
         * read-back latch supplies no packet data or transfer completion. */
        /* 100c0018/100c0070 additionally configure direction/DMA bits
         * 11/15 and 10/14 here, and 27/29/19 and 26/28/18 at +110.
         * Leave FIFO status bits 8/9 and +110 bits24/25 unimplemented. */
        { 0x2c080108, 0xff8ffc03 }, { 0x2c080208, 0xff8ffc03 },
        { 0x2c08010c, 0x0f8f0000 }, { 0x2c08020c, 0x0f8f0000 },
        /* C1.20 100bf9a8/100bfa02: two-bit format selection,
         * per-direction config bits and u16 transfer-count fields.
         * These are configuration latches, not FIFO/completion status. */
        { 0x2c080110, 0xfc0c0000 }, { 0x2c080210, 0xfc0c0000 },
        { 0x2c080140, 0x101 }, { 0x2c080240, 0x101 },
        { 0x2c080144, 0xffff }, { 0x2c080244, 0xffff },
        { 0x2c080148, 0xffff }, { 0x2c080248, 0xffff },
        /* C1.20 100bf616/100bf62c toggles bit31 in either bank;
         * 100c00e2 selects the +100 bank. Retain configuration only:
         * this enable write does not complete a transfer or raise IRQ. */
        { 0x2c080114, 0xdf1f0000 }, { 0x2c080214, 0xdf1f0000 },
        { 0x2c080118, 0x33030101 }, { 0x2c080218, 0x33030101 },
        { 0x04280024, 1, true }, /* 101f24fc output enable used by graphics init 1044fab0 */
        { 0x2b100000, 0x101, true }, { 0x2b100004, 1, true }, /* 103201e0/f6 disable controls */
        { 0x2b100008, UINT32_MAX, true }, { 0x2b10000c, 0x110000, true }, /* 10320204 config */
        { 0x2c04000c, 0xff, true }, /* 10180040 configuration byte stored as word */
        { 0x2c040000, 1, true }, { 0x2c040004, 1, true }, { 0x2c040008, 1, true }, /* 1017ff2c..72 reset/config gates */
        { 0x2c040014, UINT32_MAX, true }, /* 1017ff3a program address, processor execution unmodeled */
        { 0x2c040010, 0x01030001 }, /* 10180048 control/command bits; no auto-completion */
        { 0x20060028, 1, true }, { 0x2006002c, 1, true },
        { 0x20060030, 1, true }, /* 1010c62a/632 submission */
        { 0x20060314, UINT32_MAX, true }, { 0x20060328, 0xff, true },
        { 0x2006032c, 0xff, true }, /* 1010c7d0..7e4 */
        /* 1010b628..64e: paired command writes (callers also pass inverted
         * masks), trigger/cancel, and an ordinary interrupt gate at +18.
         * Submission alone produces no image, status or interrupt. */
        { 0x20068000, UINT32_MAX, true }, { 0x20068004, UINT32_MAX, true },
        { 0x20068008, 0xfff, true }, { 0x2006800c, 0xfff, true },
        { 0x20068010, 0xfff, true }, { 0x20068014, 0xfff, true },
        { 0x20068018, 0xfff },
        { 0x20068020, UINT32_MAX, true }, { 0x20068024, UINT32_MAX, true },
        { 0x20068028, 1, true }, /* 1010bc4a: optional pair plus gate */
        { 0x20068060, UINT32_MAX, true }, /* 1010bc56 submission */
        { 0x20068070, UINT32_MAX, true }, /* 1010bc5c: selectors at bits 1,3,5 */
        { 0x20068074, UINT32_MAX, true }, { 0x20068078, UINT32_MAX, true },
        { 0x20068080, UINT32_MAX, true }, /* 1010bc6c timing configuration */
        { 0x20068088, 0xff, true }, { 0x2006808c, 0xffffffff, true }, /* 1010bc1c */
        { 0x20068100, UINT32_MAX, true }, { 0x20068104, UINT32_MAX, true }, /* 1010bc3a/42 */
        /* 1010bc96/1010bd7a: eight independent interrupt mask words. */
        { 0x20068200, UINT32_MAX }, { 0x20068220, UINT32_MAX },
        { 0x20068240, UINT32_MAX }, { 0x20068260, UINT32_MAX },
        { 0x20068280, UINT32_MAX }, { 0x200682a0, UINT32_MAX },
        { 0x200682c0, UINT32_MAX }, { 0x200682e0, UINT32_MAX },
        { 0x24060008, UINT32_MAX, true }, { 0x2406000c, 0xff, true }, /* 100ce4ba config */
        { 0x24060000, 1 }, { 0x24060014, UINT32_MAX, true }, /* 100ce3ba reset/boot address */
        { 0x20016020, UINT32_MAX }, { 0x20016024, UINT32_MAX },
        { 0x20016028, UINT32_MAX }, { 0x2001602c, UINT32_MAX },
        { 0x20016030, UINT32_MAX }, { 0x20016034, UINT32_MAX },
        { 0x20016038, UINT32_MAX }, { 0x2001603c, UINT32_MAX }, /* 101bb76e snapshot */
        /* Z50 ARM reset 1002be1c..44: extra four-word setup and two gates. */
        { 0x20016d50, UINT32_MAX, true }, { 0x20016d54, UINT32_MAX, true },
        { 0x20016d58, UINT32_MAX, true }, { 0x20016d5c, UINT32_MAX, true },
        { 0x20016040, 1, true }, { 0x20016044, 1, true },
        { 0x20016000, 1, true },
        { 0x20016d40, 1, true },
        /* Z50 101a085a/60, 101a08xx: controller control RMW, reset-zero hypothesis. */
        { 0x2c012000, UINT32_MAX },
        { 0x2c012008, UINT32_MAX },
        /* Z50 102aa2f0..324: vendor DMA control, reset-zero storage. */
        /* 102aa3ac/b4: bridge +124 read/modify/write, including bit9.
         * Configuration latch only; no fabricated card/transfer success. */
        { 0x2a100124, UINT32_MAX }, { 0x2a200124, UINT32_MAX },
        /* 10413272/7a: clock-selection RMW. 10413654/5c: bridge bit6
         * clear. Both are reset-zero configuration hypotheses, not status. */
        { 0x2a100204, UINT32_MAX }, { 0x2a200204, UINT32_MAX },
        { 0x2a100100, UINT32_MAX }, { 0x2a200100, UINT32_MAX },
        { 0x2a100200, 1 }, { 0x2a100210, UINT32_MAX }, { 0x2a100230, UINT32_MAX },
        { 0x2a200200, 1 }, { 0x2a200210, UINT32_MAX }, { 0x2a200230, UINT32_MAX },
        { 0x04280074, 0xff, true }, /* 101f2544 two 4-bit fields */
        { 0x200600b0, 1 }, /* 1010c992/9a4 enable state, reset zero hypothesis */
        { 0x20060070, 3, true }, { 0x20060074, 3, true },
        { 0x20060078, 3, true }, { 0x2006007c, 3, true },
        { 0x20060080, 3, true }, { 0x20060084, 3, true },
        { 0x20060088, 3, true }, { 0x2006008c, 3, true },
        { 0x20060090, 3, true }, { 0x20060094, 3, true },
        { 0x20060098, 3, true }, { 0x2006009c, 3, true }, /* 1010c7ea/846 per-channel state */
        { 0x200600a4, 0x1f }, /* 1010c8ae..954 bit controls */
        { 0x200600a0, UINT32_MAX, true }, /* 1010c8a6 submission */
        { 0x200600a8, UINT32_MAX, true }, { 0x200600ac, UINT32_MAX, true }, /* 1010c960/968 command writes */
        { 0x200600b4, 0xff, true }, { 0x200600b8, 0xff, true },
        { 0x200600bc, 0xff, true }, { 0x200600c0, 0xff, true },
        { 0x200600c4, 0xff, true }, /* 1010c970 byte configuration */
        { 0x200632d0, 0x7ff }, { 0x200632e0, 0x7ff }, /* 100cdf44/58 channel mask */
        { 0x200632d4, 1, true }, { 0x200632e4, 1, true }, /* mask submission */
        { 0x200632d8, 0x7ff7ff, true }, { 0x200632dc, 1, true }, /* 100ce158 banked mask submission */
        { 0x200632e8, UINT32_MAX, true }, /* 100ce16a configuration */
        { 0x200632ec, 0xfff, true }, { 0x200632f0, 0xfff, true }, /* 100ce172/182 byte pairs */
        { 0x200632f4, UINT32_MAX, true }, { 0x200632f8, UINT32_MAX, true }, /* 100ce192/19a */
        { 0x200632fc, 1, true }, { 0x20063300, 1, true }, /* 100ce1a2/1b2 */
        { 0x20063304, 0xf, true }, { 0x20063308, 1, true }, /* 100ce1c2 index 0..9 + submission */
        /* Z50 100c1718/1720/173a/1742: explicit configuration writes for
         * the two banks. No received-data status or completion is inferred.
         * 10113e42 -> 10126140 -> 100c173a writes f3 during shooting entry. */
        { 0x2006510c, UINT32_MAX, true },
        { 0x20065028, UINT32_MAX, true }, { 0x20065114, UINT32_MAX, true },
        { 0x20065120, UINT32_MAX, true }, { 0x20065124, UINT32_MAX, true },
        { 0x2006550c, UINT32_MAX, true },
        { 0x20065428, UINT32_MAX, true }, { 0x20065514, UINT32_MAX, true },
        { 0x20065520, UINT32_MAX, true }, { 0x20065524, UINT32_MAX, true },
        /* 100c1432 packs the 15-byte per-bank configuration into four words.
         * These setters do not expose frame status. */
        { 0x20065014, 0xffffff, true }, { 0x20065018, UINT32_MAX, true },
        { 0x2006501c, UINT32_MAX, true }, { 0x20065020, UINT32_MAX, true },
        { 0x20065414, 0xffffff, true }, { 0x20065418, UINT32_MAX, true },
        { 0x2006541c, UINT32_MAX, true }, { 0x20065420, UINT32_MAX, true },
        /* 100c148e..1626 reads/modifies +104, then packs eight parameter
         * words. Initial zero is a configuration hypothesis, not readiness.
         * In particular +108 received/status words remain unsupported. */
        { 0x20065104, UINT32_MAX }, { 0x20065504, UINT32_MAX },
        { 0x20065128, UINT32_MAX, true }, { 0x20065528, UINT32_MAX, true },
        { 0x2006512c, 0xffff, true }, { 0x2006552c, 0xffff, true },
        { 0x20065130, 0x1f, true }, { 0x20065530, 0x1f, true },
        { 0x20065134, UINT32_MAX, true }, { 0x20065534, UINT32_MAX, true },
        { 0x20065138, 0xff, true }, { 0x20065538, 0xff, true },
        { 0x2006513c, 0xffff, true }, { 0x2006553c, 0xffff, true },
        { 0x20065140, 0xffff, true }, { 0x20065540, 0xffff, true },
        { 0x20065150, 1, true }, { 0x20065550, 1, true },
        /* 100c1370/1396 read/modify bank enable bits. Model only retained
         * configuration; enabling a bank is not a completed transaction. */
        { 0x20065000, 0x00110011 }, { 0x20065400, 0x00110011 },
        /* 100c13e2/13f8/1412 pack bytes into format configuration. */
        { 0x20065004, 0xfff, true }, { 0x20065404, 0xfff, true },
        { 0x20065008, 0xff07, true }, { 0x20065408, 0xff07, true },
        { 0x2006500c, 0xff1ff, true }, { 0x2006540c, 0xff1ff, true },
        { 0x20202018, 1 }, /* 10104e7e/494: enable and disable */
        { 0x20070040, 1 }, /* 1008d998: second fill channel initially disabled */
        { 0x20102000, 0xf }, { 0x20102100, 0xf }, /* 1017d902/91a */
        { 0x20102820, 0x0f330f33 }, { 0x20102824, 0x0f330f33 },
        { 0x20102828, 0x0f330f33 }, { 0x2010282c, 0x0f330f33 },
        { 0x20102830, 0x0f330f33 }, { 0x20102834, 0x0f330f33 },
        { 0x20102838, 0xf33 }, /* 1017dbae setter / 1017dc1e getter: 13 routing entries */
        { 0x20102800, 1, true }, /* 1017dc18/dd14 submission; output not yet modeled */
        /* 104fea6e initial graphics configuration. Three IRQ handlers clear
         * +1020/+c18/+1c with zero (104fee62/6e/7a). No IRQ generated yet. */
        { 0x20181020, 0, true }, { 0x20180c18, 0, true }, { 0x2018001c, 0, true },
        { 0x20181248, 1, true }, { 0x20180034, 0, true },
        { 0x20180c1c, 0x8000, true }, { 0x2018151c, 1, true }, { 0x2018155c, 1, true },
        { 0x20181214, 0x0100ffff, true }, { 0x20181298, 0, true }, /* 104feae2 graphics config */
        { 0x201810d4, UINT32_MAX, true }, { 0x201810dc, 0x7fffffff, true },
        { 0x201810d0, 1, true }, { 0x201810e4, UINT32_MAX, true },
        { 0x201810ec, 0x7fffffff, true }, { 0x201810e0, 1, true }, /* 104feb0e..64 table bases/lengths */
        { 0x0426f000, UINT32_MAX }, { 0x0426f010, UINT32_MAX }, /* 1017fbd6/1017fc0a: per-pin IRQ masks */
        { 0x0426f014, UINT32_MAX }, { 0x0426f018, UINT32_MAX }, /* 1017fb50 edge configuration */
        { 0x20100030, 0x00ffff01 }, { 0x20100034, 0x00ffff01 }, /* 1017dff2 */
        { 0x201000f4, 0x000fff00, true }, /* 1017e04a */
        { 0x201000f8, 0xfffffff0, true }, { 0x201000fc, 0xfffffff0, true },
        { 0x20100100, 0xfffffff0, true }, { 0x20100104, 0xfffffff0, true },
        { 0x20100108, 0x000fff00, true }, { 0x2010010c, 0xff0fff00, true },
        { 0x20100120, 0xfffffff0, true }, { 0x20100124, 0xfffffff0, true },
        { 0x20100128, 0xfffffff0, true }, { 0x2010012c, 0xfffffff0, true }, /* 1017e05e..13e */
        { 0x2038000c, 1, true }, { 0x203c000c, 1, true },
        { 0x20380000, 3, true }, { 0x203c0000, 3, true },
        { 0x20380004, 3, true }, { 0x203c0004, 3, true }, /* 101054e6 */
        { 0x203800e8, UINT32_MAX, true }, { 0x203c00e8, UINT32_MAX, true },
        { 0x203800f0, UINT32_MAX, true }, { 0x203c00f0, UINT32_MAX, true }, /* 10105820/26 */
        { 0x203800d0, 1, true }, /* 101056e4/10105778 mode selector */
        { 0x201002c0, 1, true }, /* 1017e64a prepares 24010000 scratch */
        { 0x20201044, 3, true }, { 0x20201048, 7, true }, /* 10108834 */
        { 0x20204000, 1 }, { 0x20204004, 1 }, /* 10108d80/8e */
        { 0x20205308, 3 }, /* 1008dcae clears low two enable bits */
        { 0x20203010, 0, true }, /* 10108e70 initial disable */
        { 0x20141100, 3 }, { 0x20145100, 3 }, /* 102410d4 config, 10241004 getter */
        /* S161: bit 0 = unit enable, 1024104c clears, 10266928 sets,
         * 1026729c reads +0x1000 back (unit running?), so not write-only. */
        { 0x20140000, 1 }, { 0x20144000, 1 },
        { 0x20142000, 1 }, { 0x20146000, 1 },
        { 0x20143000, 1 }, { 0x20147000, 1 }, /* 1024104c, 10266928 */
        { 0x20141000, 1 }, { 0x20145000, 1 },
        { 0x2014d100, 1 }, /* 102434cc: configuration hold, write then clear after delay */
        { 0x2014d200, UINT32_MAX, true }, /* 102434de/f0 configuration under hold */
        { 0x2014c0a0, 1, true }, /* 102436f0/fc enable/disable, no external output modeled */
        { 0x2014e000, 0, true }, /* 10241074..88 */
        { 0x2016c000, 6, false, 1 }, { 0x2016c018, 0xf2, true, 1 }, /* 1025ad06 */
        { 0x2016c0a4, 8, true, 1 }, { 0x2016c0cc, 0xff, true, 1 },
        { 0x2016c0ac, 0xff, true, 1 }, { 0x2016c0b0, 0xff, true, 1 },
        { 0x2016c0b4, 0xff, true, 1 }, { 0x2016c0b8, 0xff, true, 1 },
        { 0x2016c0bc, 0xff, true, 1 }, { 0x2016c0c0, 0xff, true, 1 },
        { 0x2016c0c4, 0xff, true, 1 }, { 0x2016c0c8, 0xff, true, 1 },
        { 0x2016c0a8, 0, false, 1 }, /* 10259452: zero error during bounded poll */
        { 0x2017f81c, 8, true, 1 }, { 0x2017f84c, 0xff, true, 1 },
        { 0x2017f82c, 0xff, true, 1 }, { 0x2017f830, 0xff, true, 1 },
        { 0x2017f834, 0xff, true, 1 }, { 0x2017f838, 0xff, true, 1 },
        { 0x2017f83c, 0xff, true, 1 }, { 0x2017f840, 0xff, true, 1 },
        { 0x2017f844, 0xff, true, 1 }, { 0x2017f848, 0xff, true, 1 },
        { 0x2017f824, 0, false, 1 }, /* 102593dc: zero error during bounded poll */
        { 0x20160600, 0xff, true, 1 }, { 0x20160604, 0xff, true, 1 },
        { 0x20160608, 0x13, true, 1 }, { 0x2016060c, 0xb, true, 1 },
        { 0x20160610, 0x3d, true, 1 }, { 0x20160614, 0, true, 1 },
        { 0x20160618, 0x7f, true, 1 }, { 0x2016061c, 0xff, true, 1 },
        { 0x20160620, 0, true, 1 }, { 0x201607fc, 3, true, 1 }, /* 1025ad40..76 */
    };
    QEMU_BUILD_BUG_ON(ARRAY_SIZE(regs) > ARRAY_SIZE(s->recovery_config));
    if (!s->recovery_profile) { return false; }
    for (unsigned i = 0; i < ARRAY_SIZE(regs); i++) {
        if (addr != regs[i].addr) { continue; }
        if (size != (regs[i].width ? regs[i].width : 4)) { return false; }
        if (!write && regs[i].write_only) { return false; }
        if (write) {
            if (*value & ~(uint64_t)regs[i].mask) { return false; }
            s->recovery_config[i] = *value;
        } else { *value = s->recovery_config[i]; }
        z50_mmio_trace(addr, size, write, *value);
        return true;
    }
    return false;
}

enum { Z50_NOR_ARRAY, Z50_NOR_AUTOSELECT, Z50_NOR_CFI, Z50_NOR_ERASE_SETUP,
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
        fprintf(stderr, "Z50_NOR_PROGRAM addr=0x%08x words=%u first=0x%04x n=%u buffer_hypothesis=1\n",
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
            fprintf(stderr, "Z50_NOR_ERASE sector=0x%08x size=0x20000 sector_size_hypothesis=1 n=%u\n",
                    0x10000000 + sector, s->nor_erases);
            return true;
        }
    }
unmodeled:
    s->nor_cycle = 0; s->nor_mode = Z50_NOR_ARRAY;
    z50_unknown_access(s, addr, size, write, *value);
    return true;
}

static void z50_2016_irq_update(Z50LabState *s)
{
    /* S111 F1/F2: reflect the T10 0x2016-block model line level onto
     * the A15MPCORE GIC (INTID registered by the firmware itself via
     tk_def_int in FUN_102690b8; both 132/133 stay kernel-enabled).
     * No-op unless Z50_2016_MODEL=1 and Z50_2016_IRQ=<intid> are set. */
    int level = z50_v6_input2016_irq_level(&s->v6);
    if (level >= 0 && s->priv) {
        qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv),
                                      s->v6.in2016_irq_id - 32), level);
    }
}
static uint64_t z50_unknown_read(void *opaque, hwaddr addr, unsigned size)
{
    Z50LabState *s = opaque;
    if (addr == 0x0428201c && size == 4 &&
        g_strcmp0(getenv("Z50_ORIENTATION_VARIANT"), "1") == 0) {
        uint32_t pins = 0x400 | (s->bootloader ? 0x200 : 0);
        z50_mmio_trace(addr, size, false, pins);
        return pins;
    }
    if (s->bootloader && size == 4) {
        if (addr == 0x0428201c) { return 0x200; }   /* service-boot pin held */
        unsigned lo12 = addr & 0xfff;
        if (((addr >= 0x20022000 && addr < 0x20025000) || (addr >= 0x20042000 && addr < 0x20045000)) &&
            (lo12 == 0x300 || lo12 == 0x318)) { return 0xffffffff; }   /* PLL/clock ready */
        if (((addr >= 0x20028000 && addr < 0x2002d000) || (addr >= 0x20048000 && addr < 0x2004d000)) &&
            (lo12 == 0x030 || lo12 == 0x830 || lo12 == 0xc30)) { return 0xffffffff; }   /* DDR ready */
        if (addr == 0x2002e300 || addr == 0x2004e300) { return 0xffffffff; }
    }
    int index = z50_early_index(addr);
    uint64_t fill_value = 0;
    if (z50_iip_direct_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_v6_input2016_access(&s->v6, addr, size, false, &fill_value)) { z50_2016_irq_update(s); return fill_value; }
    if (s->isp_stats_replay && addr >= 0x20068000 && addr < 0x2006c000) {
        s->isp_stats.pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
        s->isp_stats.filter_mode = s->capture_filter2_config[0xb0 / 4];
        if (z50_isp_stats_access(&s->isp_stats, addr, size, false, &fill_value)) {
            z50_mmio_trace(addr, size, false, fill_value);
            return fill_value;
        }
    }
    if (s->usb_idle && z50_usb_idle_access(&s->usb, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_exmcu_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_nor_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_capture_control_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_capture_irq_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_sequence_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_capture_sync_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_capture_processing_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_capture_image_channel_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_display_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_graphics_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_peripheral_dma_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_serial_idle_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_serial_sample_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_i2c_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (s->recovery_profile && addr == 0x2016c010 && size == 1) {
        /* 102595de/61e sample bit 1 and bits 4..7 into input-state outputs.
         * All-low external inputs are an unmeasured hypothesis, not completion. */
        z50_mmio_trace(addr, size, false, 0);
        return 0;
    }
    if (s->recovery_profile && addr == 0x24020080 && size == 4) {
        /* Absent processing coprocessor hypothesis: original 1017d402
         * requires signature 0x100 and returns -21 for this zero value.
         * Do not advertise a running processor without its mailbox model. */
        z50_mmio_trace(addr, size, false, 0);
        return 0;
    }
    if (s->recovery_profile && addr == 0x04280000 && size == 4) {
        /* 101f24c0 extracts low six and top four identification bits.
         * Hardware revision zero is an explicit, unmeasured hypothesis. */
        z50_mmio_trace(addr, size, false, 0);
        return 0;
    }
    if (z50_card_gpio_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_h264_trace_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_capture_trace_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_copy_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_channel_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_panel_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_serial_config_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_engine_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (z50_recovery_config_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (s->recovery_profile && addr == 0x04251000 && size == 4) {
        z50_mmio_trace(addr, size, false, s->channel_control[2]);
        return s->channel_control[2];
    }
    if (s->recovery_profile && addr >= 0x12020000 && addr + size <= 0x14000000) {
        fill_value = size == 4 ? UINT32_MAX : ((UINT64_C(1) << (size * 8)) - 1);
        z50_mmio_trace(addr, size, false, fill_value);
        return fill_value;
    }
    if (z50_driver_init_access(s, addr, size, false, &fill_value)) { return fill_value; }
    if (s->driver_fifo_depth && addr >= 0x2c0a0000 && addr < 0x2c0a0b00 && size == 4) {
        unsigned ch = (addr - 0x2c0a0000) / 0x100;
        unsigned off = addr & 0xff;
        if (off == 0x48 && s->serial_initialized[ch]) {
            z50_mmio_trace(addr, size, false, s->driver_fifo_depth);
            return s->driver_fifo_depth;
        }
        if (off == 0x60 && s->serial_initialized[ch]) {
            z50_mmio_trace(addr, size, false, s->serial_disabled[ch]);
            return s->serial_disabled[ch];
        }
    }
    if (z50_event_access(s, addr, size, false, &fill_value)) {
        return fill_value;
    }
    if (z50_platform_access(s, addr, size, false, &fill_value)) {
        return fill_value;
    }
    if (s->boot_profile && size == 4 && (addr == 0x04266008 || addr == 0x0426600c)) {
        uint64_t ticks = (uint64_t)s->early_control[7] << 32 | s->early_control[6];
        if (s->early_control[5] & 1) {
            ticks += muldiv64(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) - s->counter_epoch,
                              48000000, 1000000000);
        }
        fill_value = addr == 0x04266008 ? (uint32_t)ticks : ticks >> 32;
        z50_mmio_trace(addr, size, false, fill_value);
        return fill_value;
    }
    if (s->boot_profile && z50_setup_access(s, addr, size, false, &fill_value)) {
        return fill_value;
    }
    if (s->boot_profile && z50_uart_access(s, addr, size, false, &fill_value)) {
        return fill_value;
    }
    if (s->boot_profile && z50_fill_access(s, addr, size, false, &fill_value)) {
        return fill_value;
    }
    if (s->boot_profile && size == 4 && addr >= 0x20020000 && addr < 0x20060000 && !(addr & 3)) {
        unsigned ddr_index = (addr - 0x20020000) / 4;
        if (s->ddr_written[ddr_index]) {
            z50_mmio_trace(addr, size, false, s->ddr_regs[ddr_index]);
            return s->ddr_regs[ddr_index];
        }
    }
    if (s->boot_profile && size == 4 && (index >= 2 || index == 0)) {
        z50_mmio_trace(addr, size, false, s->early_control[index]);
        return s->early_control[index];
    }
    z50_unknown_access(s, addr, size, false, 0);
    return 0; /* Shutdown is requested; this is not a validated register value. */
}

static void z50_unknown_write(void *opaque, hwaddr addr, uint64_t value, unsigned size)
{
    Z50LabState *s = opaque;
    if (s->bootloader && (addr == 0x04282020 || addr == 0x04282028) && size == 4 && (value & 0x02000000)) {
        fprintf(stderr, "Z50_BOOT_GPIO %s=%u pc=0x%08x\n", addr == 0x04282020 ? "card_led_0x89" : "gpio_0xa9",
                (unsigned)((value >> 9) & 1), current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0);
    }
    if (z50_iip_direct_access(s, addr, size, true, &value)) { return; }
    if (s->iip_video && size == 4 && !(addr & 3) && addr >= 0x20100400 && addr < 0x20100800) {
        z50_iip_video_window(s, addr, value);
    } else if (s->iip_video && size == 4 && addr >= 0x20100800 && addr < 0x20100ea0 && (addr & 31) == 16) {
        s->iip_video->lists[(addr - 0x20100800) >> 5] = value;
    }
    z50_mipu_lut_observe_write(&s->mipu_lut, (uint32_t)addr, (uint32_t)value, size);
    if (z50_v6_input2016_access(&s->v6, addr, size, true, &value)) { z50_2016_irq_update(s); return; }
    if (z50_capture_control_access(s, addr, size, true, &value)) { return; }
    if (s->isp_stats_replay && addr >= 0x20068000 && addr < 0x2006c000) {
        s->isp_stats.pc = current_cpu ? ARM_CPU(current_cpu)->env.regs[15] : 0;
        s->isp_stats.filter_mode = s->capture_filter2_config[0xb0 / 4];
        if (z50_isp_stats_access(&s->isp_stats, addr, size, true, &value)) {
            z50_mmio_trace(addr, size, true, value);
            return;
        }
    }
    if (s->usb_idle && z50_usb_idle_access(&s->usb, addr, size, true, &value)) { return; }
    if (z50_exmcu_access(s, addr, size, true, &value)) { return; }
    if (z50_nor_access(s, addr, size, true, &value)) { return; }
    if (z50_capture_irq_access(s, addr, size, true, &value)) { return; }
    if (z50_capture_sync_access(s, addr, size, true, &value)) { return; }
    if (z50_capture_processing_access(s, addr, size, true, &value)) { return; }
    if (z50_capture_image_channel_access(s, addr, size, true, &value)) { return; }
    if (z50_display_access(s, addr, size, true, &value)) { return; }
    if (z50_graphics_access(s, addr, size, true, &value)) { return; }
    if (z50_sequence_access(s, addr, size, true, &value)) { return; }
    int index = z50_early_index(addr);
    if (z50_peripheral_dma_access(s, addr, size, true, &value)) { return; }
    if (z50_i2c_access(s, addr, size, true, &value)) { return; }
    if (z50_card_gpio_access(s, addr, size, true, &value)) { return; }
    if (z50_h264_trace_access(s, addr, size, true, &value)) { return; }
    if (z50_capture_trace_access(s, addr, size, true, &value)) { return; }
    if (z50_copy_access(s, addr, size, true, &value)) { return; }
    if (z50_channel_access(s, addr, size, true, &value)) { return; }
    if (z50_panel_access(s, addr, size, true, &value)) { return; }
    if (z50_serial_config_access(s, addr, size, true, &value)) { return; }
    if (z50_engine_access(s, addr, size, true, &value)) { return; }
    if (z50_recovery_config_access(s, addr, size, true, &value)) { return; }
    if (s->recovery_profile && size == 4) {
        if (addr == 0x04251000 && !(value & ~UINT64_C(0x11100000))) {
            s->channel_control[2] = value;
            z50_mmio_trace(addr, size, true, value);
            return;
        }
        /* Original 1005b2b6 reset/enable sequence, no channel transfers yet. */
        if ((addr == 0x2c010000 && value <= 1) ||
            (addr == 0x2c010004 && value == 1)) {
            s->channel_control[(addr - 0x2c010000) / 4] = value;
            z50_mmio_trace(addr, size, true, value);
            return;
        }
    }
    if (z50_driver_init_access(s, addr, size, true, &value)) { return; }
    /* 100682a0 initializes eleven channels; 10068302/362 write +60=0/1
     * when opening/closing. Only initialization is modeled. +48 is interpreted
     * as FIFO depth by 100683b6, 100684c0 and 100689ac, but its hardware value
     * is unknown, hence explicitly named 16/64-word hypothesis machines. */
    if (s->driver_fifo_depth && addr >= 0x2c0a0000 && addr < 0x2c0a0b00 &&
        size == 4 && (addr & 0xff) == 0x60 && value <= 1) {
        unsigned ch = (addr - 0x2c0a0000) / 0x100;
        s->serial_disabled[ch] = value;
        s->serial_initialized[ch] = true;
        z50_mmio_trace(addr, size, true, value);
        return;
    }
    if (z50_event_access(s, addr, size, true, &value)) {
        return;
    }
    if (z50_platform_access(s, addr, size, true, &value)) {
        return;
    }
    if (s->boot_profile && z50_setup_access(s, addr, size, true, &value)) {
        return;
    }
    if (s->boot_profile && z50_uart_access(s, addr, size, true, &value)) {
        return;
    }
    if (s->boot_profile && z50_fill_access(s, addr, size, true, &value)) {
        return;
    }
    if (s->boot_profile && size == 4 && z50_ddr_write(s, addr, value)) {
        return;
    }
    if (s->boot_profile && size == 4 && index >= 0) {
        if (index == 8 && value != 48000000) {
            z50_unknown_access(s, addr, size, true, value);
            return;
        }
        if (index == 5 && !(value & 1) && (s->early_control[index] & 1)) {
            uint64_t ticks = ((uint64_t)s->early_control[7] << 32 | s->early_control[6]) +
                muldiv64(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) - s->counter_epoch, 48000000, 1000000000);
            s->early_control[6] = ticks;
            s->early_control[7] = ticks >> 32;
        }
        if (index == 5 && (value & 1) && !(s->early_control[index] & 1)) {
            s->counter_epoch = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
        }
        s->early_control[index] = value;
        z50_mmio_trace(addr, size, true, value);
        return;
    }
    z50_unknown_access(s, addr, size, true, value);
}

/* Passive transaction observer: no device semantics. */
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

/* MMIO callbacks hold the BQL, so the per-transaction diagnostic flag is serial. */
static MemTxResult z50_read_attrs(void *opaque, hwaddr addr, uint64_t *value,
                                unsigned size, MemTxAttrs attrs)
{
    Z50LabState *s = opaque;
    s->debug_rejected = false;
    *value = z50_unknown_read(s, addr, size);
    z50_capture_observe(s, addr, size, false, *value);
    return s->debug_rejected ? MEMTX_DECODE_ERROR : MEMTX_OK;
}

static MemTxResult z50_write_attrs(void *opaque, hwaddr addr, uint64_t value,
                                 unsigned size, MemTxAttrs attrs)
{
    Z50LabState *s = opaque;
    s->debug_rejected = false;
    z50_unknown_write(s, addr, value, size);
    z50_tg_retain_write(s, addr, size, value);
    if (!s->faulted && !s->debug_rejected && size == 4 && !(addr & 3) &&
        ((addr >= 0x20060000 && addr <= 0x20060024) ||
         (addr >= 0x20061200 && addr <= 0x2006128c) ||
         (addr >= 0x20068000 && addr <= 0x20068014) ||
         (addr >= 0x20068500 && addr < 0x20068200 + 0x1e00) ||
         (addr >= 0x2c000000 && addr < 0x2c001000))) {
        z50_frame_update(s);
    }
    z50_capture_observe(s, addr, size, true, value);
    return s->debug_rejected ? MEMTX_DECODE_ERROR : MEMTX_OK;
}

static const MemoryRegionOps z50_unknown_ops = {
    .read_with_attrs = z50_read_attrs,
    .write_with_attrs = z50_write_attrs,
    .endianness = DEVICE_LITTLE_ENDIAN,
    .valid.min_access_size = 1,
    .valid.max_access_size = 4,
    .impl.min_access_size = 1,
    .impl.max_access_size = 4,
};

/* Firmware pool boundaries are allocator boundaries, sometimes unaligned.
 * Give their RAM backing a matching page offset so TCG's IOTLB physical
 * pages stay aligned. The alias exposes exactly the original pool interval;
 * its padding is not mapped and DMA whitelists remain the original bounds. */
static void z50_map_pool(MemoryRegion *sysmem, MemoryRegion *ram, MemoryRegion *alias,
                        const char *name, uint32_t base, uint64_t size)
{
    unsigned prefix = base & 0xfff;
    uint64_t backing = (size + prefix + 0xfff) & ~UINT64_C(0xfff);
    g_autofree char *alias_name = g_strdup_printf("%s-window", name);
    memory_region_init_ram(ram, NULL, name, backing, &error_fatal);
    memory_region_init_alias(alias, NULL, alias_name, ram, prefix, size);
    memory_region_add_subregion(sysmem, base, alias);
}

/* S163 virtual-time pause (idea: qemu-expeed EMU_PAUSE_AT). */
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

static void z50_common_init(MachineState *machine, bool boot_profile, bool gic_v1,
                           bool platform_profile, bool pattern, bool heap_ram,
                           unsigned driver_fifo_depth, bool recovery_profile)
{
    Z50LabState *s = g_new0(Z50LabState, 1);
    z50_vpause_init();
    s->sdes_transitions = g_strcmp0(getenv("Z50_SDES_TRANSITIONS"), "1") == 0;
    s->trace_faults = g_strcmp0(getenv("Z50_TRACE_UNMODELED"), "1") == 0;
    s->isp_stats_replay = g_strcmp0(getenv("Z50_ISP_STATS_MODEL"), "1") == 0;
    if (s->isp_stats_replay) {
        fprintf(stderr, "Z50_ISP_STATS_MODEL replay=stdW1 measured_this_frame=0 hypothesis=1\n");
    }
    s->spi3_idle = g_strcmp0(getenv("Z50_SPI3_IDLE_MODEL"), "1") == 0;
    s->spi3_fifo = g_strcmp0(getenv("Z50_SPI3_FIFO_MODEL"), "1") == 0;
    s->lens_enabled = g_strcmp0(getenv("Z50_VIRTUAL_LENS"), "1") == 0 &&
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
    } else if (s->spi3_fifo) {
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
    fprintf(stderr, "Z50_PORT shared_devices_from_z30=1 z50_platform_validated=0 video_encoding=0\n");
    s->boot_profile = boot_profile;
    s->platform_profile = platform_profile;
    s->driver_fifo_depth = driver_fifo_depth;
    s->recovery_profile = recovery_profile;
    s->graphics_profile = !strcmp(MACHINE_GET_CLASS(machine)->name, "nikon-z50-display");
    if (s->graphics_profile) {
        s->exmcu_test_device = g_strcmp0(getenv("Z50_EXMCU_TEST_DEVICE"), "1") == 0;
        s->exmcu_no_lens = s->exmcu_test_device && g_strcmp0(getenv("Z50_EXMCU_NO_LENS"), "1") == 0;
        s->exmcu_capture_sync_test = s->exmcu_test_device &&
            g_strcmp0(getenv("Z50_EXMCU_CAPTURE_SYNC_TEST"), "1") == 0;
        s->exmcu_image_control_test = s->exmcu_test_device &&
            g_strcmp0(getenv("Z50_EXMCU_IMAGE_CONTROL_TEST"), "1") == 0;
        s->exmcu_capture_sync_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL,
                                                 z50_exmcu_capture_sync_complete, s);
        s->exmcu_boot_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_exmcu_boot_frame, s);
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
        s->exmcu_rtc_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_exmcu_rtc_tick, s);
        s->exmcu_tx_ready = true;
        s->exmcu_gpio_mask = UINT32_MAX;
        if (s->exmcu_test_device) {
            fprintf(stderr, "Z50_EXMCU_TEST_DEVICE transport=spi0_spi1 capcom=2_4 no_lens=%u diagnostic_only=1\n",
                    s->exmcu_no_lens);
        }
        s->gpu = z50_gpu_new();
        s->lcd_scanout_test = g_strcmp0(getenv("Z50_LCD_SCANOUT_TEST"), "1") == 0;
        s->lcd_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_lcd_present, s);
        s->jdsdisp_model = g_strcmp0(getenv("Z50_JDSDISP_MODEL"), "1") == 0;
        if (s->jdsdisp_model) {
            fprintf(stderr, "Z50_JDSDISP_MODEL instance=1 vf_hz=60 host_hz=10 bridge=0 hypothesis=1\n");
            timer_mod(s->lcd_timer, z50_jds_next_tick(qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)));
        } else if (s->lcd_scanout_test) {
            timer_mod(s->lcd_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 100000000);
        }
        s->graphics_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_graphics_complete, s);
        for (unsigned ch = 0; ch <= 9; ch++) {
            if (ch > 1 && ch != 6 && ch != 8 && ch != 9 && !(ch == 3 && s->spi3_fifo) && !(ch == 2 && s->lens_enabled)) { continue; }
            Z50SerialSink *p = &s->serial_sink[ch];
            p->owner = s;
            p->channel = ch;
            p->timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_panel_complete, p);
        }
    }
    if (recovery_profile) {
        s->sequence_stop_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_sequence_stopped, s);
        s->capture_isp_stop_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_isp_stopped, s);
        s->capture_test_pulse = g_strcmp0(getenv("Z50_TG_TEST_PULSE"), "1") == 0;
        s->capture_test_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_capture_test_pulse, s);
        s->capture_periodic_test = g_strcmp0(getenv("Z50_TG_PERIODIC_TEST"), "1") == 0;
        s->capture_periodic_paired_test = g_strcmp0(getenv("Z50_TG_PAIRED_TEST"), "1") == 0;
        s->capture_isp_boundary_test = g_strcmp0(getenv("Z50_ISP_BOUNDARY_TEST"), "1") == 0;
        s->capture_vd_test = g_strcmp0(getenv("Z50_TG_VD_TEST"), "1") == 0;
        s->image_process_test = g_strcmp0(getenv("Z50_IMAGE_PROCESS_TEST"), "1") == 0;
        s->capture_period_ns = s->capture_periodic_paired_test ? 16666667 : 33333333;
        const char *period = getenv("Z50_TG_PERIOD_NS");
        if (period) {
            uint64_t ns;
            if (qemu_strtou64(period, NULL, 10, &ns) || ns < 16666667 || ns > 100000000) {
                error_report("Z50_TG_PERIOD_NS must be 16666667..100000000 (experimental timing)");
                exit(2);
            }
            s->capture_period_ns = ns;
        }
        const char *ingress = getenv("Z50_RAW_INGRESS_TEST");
        if (ingress) {
            struct stat info;
            GError *error = NULL;
            /* Geometry is validated later against the submitted descriptor. */
            if (!s->capture_periodic_test || stat(ingress, &info) ||
                info.st_size <= 0 || info.st_size > 0x2000000 ||
                !g_file_get_contents(ingress, &s->capture_ingress_data, &s->capture_ingress_length, &error) ||
                s->capture_ingress_length != (size_t)info.st_size) {
                error_report("Z50_RAW_INGRESS_TEST needs periodic test and a 1..32MiB input: %s",
                             error ? error->message : "invalid test configuration");
                exit(2);
            }
            fprintf(stderr, "Z50_RAW_INGRESS_TEST_SOURCE bytes=%zu geometry=descriptor packing_verified=0 completion_irq=0\n",
                    s->capture_ingress_length);
        }
        const char *native0 = getenv("Z50_RAW_NATIVE0_TEST");
        if (native0) {
            GError *error = NULL;
            if (!s->capture_periodic_test ||
                !g_file_get_contents(native0, &s->capture_native0_data, &s->capture_native0_length, &error) ||
                !s->capture_native0_length || s->capture_native0_length > 0x2000000) {
                error_report("Z50_RAW_NATIVE0_TEST invalid input: %s", error ? error->message : "size/configuration");
                exit(2);
            }
        }
        s->capture_periodic_test_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_capture_periodic_test, s);
        s->sdes_model = g_strcmp0(getenv("Z50_SDES_MODEL"), "1") == 0;
        z50_v6_models_init(&s->v6);
        z50_mipu_lut_init(&s->mipu_lut);
        s->disp_lut_model = g_strcmp0(getenv("Z50_DISP_LUT_MODEL"), "1") == 0;
        s->copy_fill_model = g_strcmp0(getenv("Z50_COPY_FILL_MODEL"), "1") == 0;
        z50_h264_init(s);
        if (g_strcmp0(getenv("Z50_AUDIO_DMA"), "1") == 0) {
            s->audio_rx_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_audio_rx_complete, s);
            if (s->h264 && (s->h264->uhd25 || s->h264->uhd30 || s->h264->uhd40 ||
                           g_strcmp0(getenv("Z50_AUDIO_FHD60_PACE"), "1") == 0) &&
                s->h264->frame_ns >= 8333333 && s->h264->frame_ns <= 100000000) {
                s->audio_frame_ns = s->h264->frame_ns;
                s->audio_uhd25 = s->h264->uhd25;
                s->audio_uhd30 = s->h264->uhd30;
                s->audio_uhd40 = s->h264->uhd40;
                fprintf(stderr, "Z50_AUDIO_%s_PACE frame_ns=%" PRId64 " hypothesis=1\n",
                        s->audio_uhd40 ? "UHD40" : s->audio_uhd25 ? "UHD25" : s->audio_uhd30 ? "UHD30" : "FHD60",
                        s->audio_frame_ns);
            }
            fprintf(stderr, "Z50_AUDIO_DMA enabled=1 rate=48000 stereo=1 silent=1 hypothesis=1\n");
        }
        z50_jpeg_init(s);
        z50_frame_init(s);
        z50_iip_video_init(s);
        z50_m3_init(s);
        if (s->frame_video && g_strcmp0(getenv("Z50_H264_PREVIEW"), "1") == 0) {
            z50_h264_bind_preview(s->h264, (const uint8_t *)s->frame_video + 32,
                                  s->frame_video_w, s->frame_video_h, s->frame_video_stride,
                                  s->frame_video_frames, ldl_le_p(s->frame_video + 28) & 1);
        }
        s->ppc_frame_model = g_strcmp0(getenv("Z50_PPC_FRAME_MODEL"), "1") == 0;
        if (s->ppc_frame_model) {
            const char *interval = getenv("Z50_PPC_STREAM_PERIOD_NS");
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
            s->ppc_frame_edge = g_strcmp0(getenv("Z50_PPC_FRAME_EDGE"), "1") == 0;
            s->ppc_frame_channels = g_strcmp0(getenv("Z50_PPC_FRAME_CHANNELS"), "1") == 0;
            s->ppc_frame_bank7 = g_strcmp0(getenv("Z50_PPC_FRAME_BANK7"), "1") == 0;
            s->ppc_frame_sdes = g_strcmp0(getenv("Z50_PPC_FRAME_SDES"), "1") == 0;
            s->ppc_frame_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_ppc_frame_tick, s);
            fprintf(stderr, "Z50_PPC_FRAME_MODEL source=camera_s92_bank0_cycle+z6ii_expeed6_sif bank0=21,08,10,40 slots=period/4 bank7=%u sdes=%u sdes_model=%u hypothesis=1\n",
                    s->ppc_frame_bank7, s->ppc_frame_sdes, s->sdes_model);
        }
        s->sdes_mode_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_sdes_mode_complete, s);
        s->sdes_sequence_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_sdes_sequence_complete, s);
        if (s->sdes_model) {
            fprintf(stderr, "Z50_SDES_MODEL source=z6-qemu mode_ack=irq87 sequence_end=irq92 frames=0 hypothesis=1\n");
        }
        if (s->capture_periodic_test) {
            fprintf(stderr, "Z50_TG_PERIODIC_TEST_SOURCE paired=%u edge_period_ns=%u limit=%u diagnostic_only=1\n",
                    s->capture_periodic_paired_test, s->capture_period_ns,
                    (s->capture_native0_data || s->frame_scene || s->frame_video) ? 0 : (s->capture_periodic_paired_test ? 180 : 90));
        }
        if (s->capture_test_pulse) {
            fprintf(stderr, "Z50_TG_TEST_SOURCE delay_ns=1000000 status=0x10 diagnostic_only=1\n");
        }
        s->i2c_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_i2c_complete, s);
        for (unsigned ch = 0; ch < 4; ch++) {
            s->i2c_regs[ch][7] = 0xff;
            s->i2c_regs[ch][8] = 0x2ff;
        }
        s->copy_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_copy_complete, s);
        s->nor_enabled = getenv("Z50_NOR_FLASH") != NULL;
        if (s->nor_enabled) { s->nor = g_malloc(0x4000000); memset(s->nor, 0xff, 0x4000000); }
        if (s->nor_enabled) {
            fprintf(stderr, "Z50_NOR_HYPOTHESIS range=0x10000000-0x1001ffff,0x12020000-0x13ffffff initial=erased_ff amd_x16 ids=0001/227e/2223/2201 size=64MiB sector=0x20000 buffer=32B instant_completion=1\n");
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
                if (!colon) { fprintf(stderr, "Z50_NOR_IMAGE_REJECT reason=format\n"); continue; }
                *colon = 0;
                uint64_t base = g_ascii_strtoull(item, NULL, 16);
                gchar *contents = NULL;
                gsize length = 0;
                if (!g_file_get_contents(colon + 1, &contents, &length, NULL)) {
                    fprintf(stderr, "Z50_NOR_IMAGE_REJECT reason=read path=%s\n", colon + 1);
                    continue;
                }
                if (base < 0x12020000 || base + length > 0x14000000) {
                    fprintf(stderr, "Z50_NOR_IMAGE_REJECT reason=range base=0x%08" PRIx64 " length=0x%zx\n",
                            base, (size_t)length);
                } else {
                    memcpy(s->nor + (base - 0x10000000), contents, length);
                    fprintf(stderr, "Z50_NOR_IMAGE base=0x%08" PRIx64 " length=0x%zx supplied=1\n",
                            base, (size_t)length);
                }
                g_free(contents);
            }
        }
        s->clock_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_clock_complete, s);
        s->engine_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_engine_stopped, s);
        s->image_process_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_image_process_tick, s);
        s->image_drain_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_image_drain_tick, s);
        s->mvd_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_mvd_complete, s);
        s->mvd_model = g_strcmp0(getenv("Z50_MVD_MODEL"), "1") == 0;
        s->mvd_complete_test = !s->mvd_model && g_strcmp0(getenv("Z50_MVD_COMPLETE_TEST"), "1") == 0;
        s->channel_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_channel_expire, s);
        fprintf(stderr, "Z50_RECOVERY_HYPOTHESIS absent_flash_12020000_13ffffff=erased_ff; original_payload_unchanged\n");
    }
    if (driver_fifo_depth) {
        fprintf(stderr, "Z50_DRIVER_HYPOTHESIS serial_fifo_depth=%u system_input_0428002c=0 data_path=unmodeled\n", driver_fifo_depth);
    }
    if (platform_profile) {
        for (unsigned i = 0; i < ARRAY_SIZE(z50_platform_saved_addresses); i++) {
            s->platform_regs[(z50_platform_saved_addresses[i] - 0x20010000) / 4] =
                pattern ? (0x13570000U ^ (i * 0x010101U)) : 0;
        }
        s->platform_regs[0x38 / 4] |= 1;
        for (unsigned i = 0; i < ARRAY_SIZE(s->platform_saved); i++) {
            s->platform_saved[i] = pattern ? (0xa5c30000U ^ (i * 0x010203U)) : 0;
        }
        s->platform_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_platform_complete, s);
        fprintf(stderr, "Z50_PLATFORM_HYPOTHESIS initial_state=%s ready_bit=1 latency_ns=1000\n",
                pattern ? "synthetic-pattern" : "synthetic-zero");
    }
    z50_bus_wait_state = s;
#ifndef Z50_NO_BUS_WAIT
    {
        const char *bw = getenv("Z50_BUS_WAIT");
        const char *ms = getenv("Z50_BUS_WAIT_MS");
        if (bw && strcmp(bw, "1") == 0) {
            machine->cpu_type = TYPE_Z50_BUS_WAIT_CPU;
            z50_bus_wait_enabled = true;
            z50_bus_wait_deadline_ms =
                ms ? g_ascii_strtoll(ms, NULL, 10) : 5000;
            fprintf(stderr, "Z50_BUS_WAIT enabled=1 deadline_ms=%" PRId64
                    " regs=04282014,04282018 source=z62_qemu_port hypothesis=1\n",
                    z50_bus_wait_deadline_ms);
        }
    }
#endif
    MemoryRegion *sysmem = get_system_memory();
    for (unsigned n = 0; n < machine->smp.cpus; n++) {
        Object *cpu = object_new(machine->cpu_type);
        if (boot_profile) {
        /* Provisional placement: firmware discovers this through CBAR, not a
         * fixed literal. Its page table maps 20000000..2fffffff as device memory.
         * 10020324..40 uses CBAR+1000/+2000; this matches the A15 GICv2 layout. */
        object_property_set_int(cpu, "reset-cbar", 0x2c000000, &error_fatal);
        object_property_set_int(cpu, "cntfrq", 48000000, &error_fatal);
        if (gic_v1) { object_property_set_bool(cpu, "has_el2", false, &error_fatal); }
        }
        qdev_realize(DEVICE(cpu), NULL, &error_fatal);
    }
    if (boot_profile) {
        DeviceState *priv = qdev_new(TYPE_A15MPCORE_PRIV);
        s->priv = A15MPCORE_PRIV(priv);
        if (gic_v1) { qdev_prop_set_uint32(DEVICE(&s->priv->gic), "revision", 1); }
        SysBusDevice *bus = SYS_BUS_DEVICE(priv);
        qdev_prop_set_uint32(priv, "num-cpu", machine->smp.cpus);
        qdev_prop_set_uint32(priv, "num-irq", 256);
        sysbus_realize_and_unref(bus, &error_fatal);
        sysbus_mmio_map(bus, 0, 0x2c000000);
        for (unsigned n = 0; n < machine->smp.cpus; n++) {
            DeviceState *cpu = DEVICE(qemu_get_cpu(n));
            sysbus_connect_irq(bus, n, qdev_get_gpio_in(cpu, ARM_CPU_IRQ));
            sysbus_connect_irq(bus, n + machine->smp.cpus, qdev_get_gpio_in(cpu, ARM_CPU_FIQ));
            sysbus_connect_irq(bus, n + 2 * machine->smp.cpus, qdev_get_gpio_in(cpu, ARM_CPU_VIRQ));
            sysbus_connect_irq(bus, n + 3 * machine->smp.cpus, qdev_get_gpio_in(cpu, ARM_CPU_VFIQ));
        }
    }

    memory_region_init_io(&s->unknown, OBJECT(machine), &z50_unknown_ops,
                          s, "z50-lab-unmodeled", UINT64_C(0x100000000));
    memory_region_add_subregion_overlap(sysmem, 0, &s->unknown, -100);
    memory_region_init_rom(&s->main_rom, NULL, "z50-main-rom",
                           0x02200000, &error_fatal);
    memory_region_add_subregion(sysmem, 0x10020000, &s->main_rom);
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
            fprintf(stderr, "Z50_BOOTLOADER path=%s bytes=%u gate_0428201c_bit9=1 ddr_pll_polls=ready\n",
                    bl, (unsigned)bl_len);
        }
    }
    /* Z50 card-detect 104157dc tests SDHCI present-state bit16. Standard
     * clock/reset/interrupt semantics come from QEMU. An optional IF_SD drive
     * is a virtual card; the diagnostic launcher uses a temporary overlay. */
    for (unsigned i=0;i<2;i++) {
        DeviceState *host=qdev_new(TYPE_SYSBUS_SDHCI);
        SysBusDevice *sd=SYS_BUS_DEVICE(host);
        sysbus_realize_and_unref(sd,&error_fatal);
        /* 10415e12..24 admits ADMA2 only for vendor revision 1. QEMU's
         * generic 0x24 vendor byte makes the native setup reject DMA and
         * the backend's multi-sector request consumes only its first block.
         * Keep the standard SDHCI specification version and all data/IRQ
         * semantics; this is a driver-compatible revision, not a silicon ID. */
        SYSBUS_SDHCI(host)->version = (1U << 8) | (SYSBUS_SDHCI(host)->version & 0xff);
        sysbus_mmio_map(sd,0,0x2a100000+i*0x100000);
        /* Native 102aa2d4 registers the first controller at IRQ 0xe6;
         * 102aa270 registers the second at 0xe9. The first controller is
         * not IRQ 0xe8: polling commands can work there but DMA completion
         * never reaches the event object awaited by 104164ba. */
        const unsigned sd_irq[] = { 230, 233 };
        sysbus_connect_irq(sd,0,qdev_get_gpio_in(DEVICE(s->priv),sd_irq[i]-32));
        DriveInfo *di = drive_get(IF_SD, 0, i);
        if (di) {
            DeviceState *card = qdev_new(TYPE_SD_CARD);
            qdev_prop_set_drive_err(card,"drive",blk_by_legacy_dinfo(di),&error_fatal);
            qdev_realize_and_unref(card,qdev_get_child_bus(host,"sd-bus"),&error_fatal);
        }
    }
    for (unsigned i=0;i<ARRAY_SIZE(z50_display_regions);i++) {
        MemoryRegion *ram=g_new0(MemoryRegion,1), *alias=g_new0(MemoryRegion,1);
        g_autofree char *name=g_strdup_printf("z50-display-ram-%08x",z50_display_regions[i].base);
        z50_map_pool(sysmem,ram,alias,name,z50_display_regions[i].base,z50_display_regions[i].size);
    }
    qemu_chr_fe_init(&s->uart,qemu_chr_find("z50uart"),&error_fatal);
    if (machine->firmware) {
        g_autofree gchar *data = NULL;
        gsize length = 0;
        g_autoptr(GError) error = NULL;
        if (!g_file_get_contents(machine->firmware, &data, &length, &error)) {
            error_report("Cannot read main payload: %s", error->message);
            exit(1);
        }
        g_autofree char *hash=g_compute_checksum_for_data(G_CHECKSUM_SHA256,(const guchar *)data,length);
        const char *version = g_getenv("Z50_MODULE_HOST_VERSION");
        const char *expected = "57e834fac8f921c18c99abe0b1469edbaca71cb1957794bb9f138bd223d30fc1";
        gsize expected_length = 31404090;
        const char *research_hash = g_getenv("Z50_RESEARCH_SHA256");
        const char *research_length = g_getenv("Z50_RESEARCH_LENGTH");
        if (research_hash && research_length) {
            expected_length = g_ascii_strtoull(research_length, NULL, 10);
            if (strlen(research_hash) != 64 ||
                strspn(research_hash, "0123456789abcdef") != 64 ||
                expected_length < 31404090 || expected_length > 32 * 1024 * 1024) {
                error_report("Invalid Z50 research identity"); exit(1);
            }
            expected = research_hash;
            fprintf(stderr,"Z50_RESEARCH_IMAGE sha256=%s flash_verified=0\n", expected);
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
            fprintf(stderr,"Z50_RESEARCH_IMAGE %s flash_verified=0\n", version);
        }
        if (length != expected_length || strcmp(hash,expected)) {
            error_report("Wrong Z50 C2.60 main fingerprint"); exit(1);
        }
        rom_add_blob_fixed("z50-main-payload", data, length, 0x10020000);
        /* Initial RAM data is supplied explicitly by the function-test launcher.
         * The boot-probe profile omits those loader devices. */
    }
    /* PC is selected explicitly by QEMU's generic loader, never guessed here. */
}

static void z50_lab_init(MachineState *machine)
{
    z50_common_init(machine, false, false, false, false, false, 0, false);
}

static void z50_boot_init(MachineState *machine)
{
    z50_common_init(machine, true, false, false, false, false, 0, false);
}

static void z50_boot_v1_init(MachineState *machine)
{
    z50_common_init(machine, true, true, false, false, false, 0, false);
}

static void z50_lab_machine_class_init(MachineClass *mc)
{
    mc->desc = "Nikon Z50 function research harness (no EXPEED peripherals)";
    mc->init = z50_lab_init;
    mc->default_cpu_type = ARM_CPU_TYPE_NAME("cortex-a15");
    mc->max_cpus = 1;
    mc->default_cpus = 1;
    mc->no_serial = true;
    mc->no_parallel = true;
}


static void z50_boot_machine_class_init(MachineClass *mc)
{
    z50_lab_machine_class_init(mc);
    mc->desc = "Nikon Z50 main-payload boot experiment (incomplete peripherals)";
    mc->init = z50_boot_init;
    mc->max_cpus = 2;
    mc->default_cpus = 2;
}


static void z50_boot_v1_machine_class_init(MachineClass *mc)
{
    z50_boot_machine_class_init(mc);
    mc->desc = "Nikon Z50 boot experiment with explicit GICv1 hypothesis";
    mc->init = z50_boot_v1_init;
}


static void z50_platform_init(MachineState *machine)
{
    z50_common_init(machine, true, true, true, false, true, 0, false);
}

static void z50_platform_pattern_init(MachineState *machine)
{
    z50_common_init(machine, true, true, true, true, true, 0, false);
}

static void z50_platform_machine_class_init(MachineClass *mc)
{
    z50_boot_v1_machine_class_init(mc);
    mc->desc = "Nikon Z50 platform experiment (GICv1, synthetic initial state)";
    mc->init = z50_platform_init;
}


static void z50_platform_pattern_machine_class_init(MachineClass *mc)
{
    z50_platform_machine_class_init(mc);
    mc->desc = "Nikon Z50 platform experiment (GICv1, diagnostic initial pattern)";
    mc->init = z50_platform_pattern_init;
}


static void z50_platform_no_heap_init(MachineState *machine)
{
    z50_common_init(machine, true, true, true, false, false, 0, false);
}

static void z50_platform_no_heap_machine_class_init(MachineClass *mc)
{
    z50_platform_machine_class_init(mc);
    mc->desc = "Nikon Z50 negative control: platform with missing heap RAM";
    mc->init = z50_platform_no_heap_init;
}


static void z50_drivers16_init(MachineState *machine)
{
    z50_common_init(machine, true, true, true, false, true, 16, false);
}

static void z50_drivers64_init(MachineState *machine)
{
    z50_common_init(machine, true, true, true, false, true, 64, false);
}

static void z50_drivers16_class_init(MachineClass *mc)
{
    z50_platform_machine_class_init(mc);
    mc->desc = "Nikon Z50 driver experiment (synthetic 16-word serial FIFOs)";
    mc->init = z50_drivers16_init;
}


static void z50_drivers64_class_init(MachineClass *mc)
{
    z50_drivers16_class_init(mc);
    mc->desc = "Nikon Z50 driver experiment (synthetic 64-word serial FIFOs)";
    mc->init = z50_drivers64_init;
}


static void z50_recovery_init(MachineState *machine)
{
    z50_common_init(machine, true, true, true, false, true, 16, true);
}

static void z50_recovery_class_init(MachineClass *mc)
{
    z50_drivers16_class_init(mc);
    mc->desc = "Nikon Z50 recovery experiment with explicitly erased missing flash";
    mc->init = z50_recovery_init;
}


static void z50_display_class_init(MachineClass *mc)
{
    z50_recovery_class_init(mc);
    mc->desc = "Nikon Z50 experimental graphics transactions";
}
DEFINE_MACHINE_ARM("nikon-z50-display", z50_display_class_init)
