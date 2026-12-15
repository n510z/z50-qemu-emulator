/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * AUDIT v10: partial experimental models, not full acceptance. Fragmented sensor
 * packets, timed RAW DMA and horizontal/vertical resizer DMA are exercised in
 * QEMU. Autonomous LV, final ISP, CP15 hooks, codec and recorder/MOV integration
 * remain unverified or unimplemented. The historical T1-T7 labels below are
 * v6 labels, not completion claims or the task numbering of any TZ.
 *
 * TZ v10 additions (2026-11-02):
 *   T4b: resizer line-buffer parameter b (T2 +0x68 -> 0x20069eec high half)
 *        acceptance table: Nikon ROM records (Z50/Z30/Z6/Z7, reports/resizer-
 *        records.json embedded below with provenance) plus camera-verified pairs
 *        (4000,492)=ok, (4000,280)=ok S45, (3446,738)=ok S73, (3446,492)=stall
 *        S63..S72 (8 output lines). Unknown (width,b) refuses the frame instead
 *        of succeeding. The linear hypotheses b ~ C - 4*out_w (Z50 6779/6795,
 *        Z6 6499/6515, Z7 9251/9267) are printed as hypotheses only.
 *   T8: IMP0/IMP1 image processor units (0x20380000 + n*0x40000) register file
 *        from live S70R/S71/S76 USB dumps: +0x48 (W<<16)|H, +0xb4 flags,
 *        +0xbc tile count, +0xc0 overlap 0x28, +0xc4/+0xc8/+0xcc first/mid/last
 *        tile width, +0x30c stride, +0x218../+0x320.. slots, +0x350/+0x354 read
 *        addresses, +0x360 progress lines<<16|tile width, +0x368.. output rings,
 *        +0x18 active-channel mask (S82 correction), dual mode,
 *        experimental done bits 0x14a0000 in IRQ group 1.
 *        Pixel transform is NOT modeled; the hardware error path (S76: group-1
 *        interrupt without done bits -> driver release) stays unimplemented (D)
 *        despite the later S88 rectangle finding; exact IRQ semantics remain open.
 *   T5b: encoder geometry bridge 0x24070e00 = 0x8000|W and MB count 0x24070c80
 *        (S60: 3328x2160 -> 28080 MB), fed by callers from the native encoder
 *        input descriptor (0x101271c4) / size table 0x1136b184.
 *
 * Nikon Z50 (EXPEED 6, C2.60) opt-in functional hardware models for TZ v6 (T1-T7):
 *   T1: Live View FrontEnd/MVD/SDES/ISP dummy-drain readiness without guest RAM patches
 *       (ported from upstream/z6-qemu/qemu/nikon-functional-isp.h and nikon-z6-display.c)
 *   T2: Sensor serial channel 8 (0x2c0a0800) frame parser (0x81, reg_hi, reg_lo, data...)
 *       and register 0x0000 window decoder (data+10 = first_row, data+12 = row_count, u16 LE;
 *       tools/build_diag_s47.py, tools/read_diag_s48.py, docs/research/DIAG-S28-RU.md)
 *   T3: TG (0x20061234..0x2006127c) & RAW DMA (0x20068508..0x2006986c) frame generator
 *   T4: ISP vertical polyphase resizer (0x20069d00..0x20069efc, writers 0x10115636 & 0x10115704,
 *       ROM tables T1 0x1136e4dc & T2 0x1136e564, output 0x20069a00, line counter 0x20069548)
 *   T5: H.264 hardware encoder block (0x24070000, status 0x240704f0, bitstream output)
 *   T6: 2D fill engine (0x20070010) and EX MCU key injection queue
 *   T7: CP15 c7 data cache clean tracking vs DMA reads (catches S28 uncleaned cache bug)
 *   T9: per-frame ISP status word (bit 6 vs T2 width 4000, TZ-S109 Э2) and the
 *       MOV file-finish chain distinguishing closed vs hung recordings (Э5)
 *
 * All models are strictly opt-in via environment variables (Z50_*_MODEL=1 or Z50_V6_ALL_MODELS=1)
 * and never modify guest RAM variables directly (only hardware DMA buffers configured by firmware
 * and MMIO registers).
 */

#ifndef NIKON_Z50_V6_MODELS_H
#define NIKON_Z50_V6_MODELS_H

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>

#define Z50_SENSOR_MAX_REGS       0x10000
#define Z50_SENSOR_MAX_PKT        32
#define Z50_ISP_RESIZER_WORDS     (0x200 / 4)
#define Z50_H264_WORDS            (0x10000 / 4)
#define Z50_CACHE_LINE_BYTES      64
#define Z50_CACHE_MAX_DIRTY       4096
#define Z50_IMP_UNITS             2
#define Z50_IMP_BASE              0x20380000u
#define Z50_IMP_STRIDE            0x40000u
#define Z50_IMP_REGS              (0x1400 / 4)   /* camera S120: IMP0 has 156 live words in +0x800..+0x13ff */
#define Z50_IMP_DONE_BITS         0x014a0000u

typedef struct Z50SensorRegBlob {
    uint8_t data[Z50_SENSOR_MAX_PKT];
    uint8_t len;
} Z50SensorRegBlob;

typedef struct Z50V6Models {
    bool sensor_model;      /* Z50_SENSOR_MODEL=1 (T2) */
    bool frame_model;       /* Z50_FRAME_MODEL=1  (T3) */
    bool resizer_model;     /* Z50_RESIZER_MODEL=1 (T4) */
    bool h264_model;        /* Z50_H264_MODEL=1   (T5) */
    bool gui_fill_model;    /* Z50_GUI_FILL_MODEL=1 (T6) */
    bool cache_model;       /* Z50_CACHE_MODEL=1  (T7) */
    bool imp_model;         /* Z50_IMP_MODEL=1    (T8) */
    bool imp_completion_bridge; /* Explicit C experiment, never implied by ALL_MODELS. */
    bool input2016_model;   /* Z50_2016_MODEL=1 (T10), never implied by ALL_MODELS. */

    /* T10: 0x2016 multi-channel input block (S110 ЭМ-1). Byte banks retained
     * from firmware writes; bit 1 of 0x2016c010 is hardware-only and modeled
     * as an explicit hypothesis (see the T10 section below). */
    uint8_t  in2016_chan[0x1000];     /* 0x2016c000..0x2016cfff (banks c000/c400/c800/cc00) */
    uint8_t  in2016_irq1[0x20];       /* 0x20160400..0x2016041f */
    uint8_t  in2016_irq2[0x20];       /* 0x20162000..0x2016201f */
    uint8_t  in2016_sibling[0x100];   /* 0x2017f800..0x2017f8ff (ISR data regs +0x80..9c) */
    uint8_t  in2016_ctl7[0x100];      /* 0x20170000..0x201700ff (sibling control, e.g. +4) */
    uint32_t in2016_status_reads;     /* reads of 0x2016c010 */
    uint32_t in2016_access_logs;
    bool     in2016_ready;            /* bit 1 latch [HYPOTHESIS] */
    bool     in2016_ready_fired;
    uint8_t  in2016_input_lines;      /* bits 4..7 [HYPOTHESIS, default 0] */
    uint8_t  in2016_hypothesis;       /* 'p' = ready after power (first reads), 't' = transfer */
    uint32_t in2016_ready_reads;      /* 'p': reads before ready (default 1) */
    /* Transfer-done byte 0x2016c0a8: FUN_10269176 clears it (strb 0) then
     * polls up to 0x1000 times for nonzero = success (verified disasm).
     * The model answers nonzero after N polls. [HYPOTHESIS] */
    bool     in2016_done_pending;
    uint32_t in2016_done_addr;        /* armed ack register */
    uint32_t in2016_done_reads;
    uint32_t in2016_done_reads_target;
    /* S111 Ф1/Ф2: IRQ-delivery hypothesis. FUN_102690b8 (module init) calls
     * tk_def_int(INTID 0x84 -> dispatcher 0x10268fd2, 0x85 -> 0x10268e78)
     * and creates event flag 0xc1d36c40; the kernel enables both INTIDs in
     * GICD_ISENABLER (step-40 dumps: ISER4=0x7fffc03e). The dispatcher reads
     * word 0x201605c0 (bit 2 -> ISR 0x10268efc); the ISR reads byte
     * 0x20160414 (bit 2 -> tk_set_flg(0xc1d36c40, 1)); waiter FUN_102696b6
     * wakes and reads response BYTES 0x2017f8c0/0x2017f8c4. All static
     * evidence (Ghidra export read in place); the block is unsafe to read on
     * camera (S86 [К]) — every transition logs Z50_2016_HYPOTHESIS. */
    uint32_t in2016_irq_id;           /* Z50_2016_IRQ GIC INTID (132/133); 0 = off */
    uint32_t in2016_irq_asserts;      /* sibling command writes that raised the line */
    bool     in2016_irq_level;        /* model line level (tied to master cause bit 2) */
    uint8_t  in2016_mcause_reads;     /* reads of 0x201605c0 since last assert */
    uint8_t  in2016_sub_reads;        /* reads of 0x20160414 since last assert */
    uint8_t  in2016_resp0, in2016_resp1; /* response bytes [SYNTHETIC, default 0] */
    uint8_t  in2016_irq1b[0x20];      /* 0x20160420..0x2016043f (dispatcher bit-3 reads) */
    uint8_t  in2016_mcause_bank[0x20];/* 0x201605c0..0x201605df (master cause) */

    /* T2: Sensor serial channel 8 (0x2c0a0800) state */
    uint8_t sensor_tx_buf[256];
    unsigned sensor_tx_len;
    uint32_t sensor_read_offset;
    uint8_t sensor_rx_fifo[64];
    unsigned sensor_rx_head;
    unsigned sensor_rx_tail;
    uint16_t sensor_regs[Z50_SENSOR_MAX_REGS];
    bool sensor_reg_written[Z50_SENSOR_MAX_REGS];
    /* Register addresses name packets, not an undocumented auto-incrementing
     * halfword bus. Keep the complete last payload for every addressed register. */
    Z50SensorRegBlob sensor_blobs[Z50_SENSOR_MAX_REGS];
    uint32_t sensor_unsupported_packets;
    Z50SensorRegBlob reg_0000;
    Z50SensorRegBlob reg_042a;
    Z50SensorRegBlob reg_0800;
    Z50SensorRegBlob reg_0883;
    Z50SensorRegBlob reg_0887;
    Z50SensorRegBlob reg_089d;
    Z50SensorRegBlob reg_0a2b;
    uint32_t sensor_packets_received;
    uint32_t sensor_exposure_groups;
    uint32_t sensor_window_y0;
    uint32_t sensor_window_rows;
    uint32_t sensor_active_rows;
    uint32_t sensor_active_width;
    uint32_t sensor_decimation;
    char sensor_mode_name[32];
    /* S116 Я4 unit 1: the camera-captured 24-mode record table
     * (hardware-evidence/camera/s112-sensor-blob/sensor_modes_24.bin,
     * 24 x 0x50 bytes; halfword 28 = width, halfword 12 = height).
     * Loaded explicitly (QEMU: Z50_SENSOR_BLOB=path; ctypes wrapper:
     * z50_v6_load_sensor_blob). Observability only: the decoded ch8 window
     * is cross-checked against the table, nothing is fabricated. */
    uint8_t sensor_blob[24 * 80];
    bool sensor_blob_loaded;
    int sensor_blob_match;      /* last mode id whose height matched, -1 none */

    /* T3: TG & RAW DMA frame generator state */
    uint32_t tg_regs[0x90 / 4];
    uint32_t raw_win_xy;        /* 0x20068508: (y0 << 16) | x0 */
    uint32_t raw_win_wh;        /* 0x2006850c: (rows << 16) | width */
    uint32_t raw_y0_dup;        /* 0x20068814: y0 */
    uint32_t raw_stride;        /* 0x20069808: bytes per line */
    uint32_t raw_bank;          /* 0x2006983c: active ring bank */
    uint32_t raw_slots[8];      /* 0x20069850..0x2006986c: 2 banks x 4 slots */
    uint32_t raw_frames_generated;
    uint32_t frame_period_ns;   /* computed from TG 0x2006123c / 0x2006127c */

    /* T4: ISP Resizer (0x20069d00..0x20069efc) & output channel 0x20069a00 */
    uint32_t isp_resizer_regs[Z50_ISP_RESIZER_WORDS];
    uint32_t isp_out_slots[8];  /* 0x20069a50..6c: two banks of four addresses */
    uint32_t isp_out_stride;    /* 0x20069a08: bytes per row, writer 1010a2e4 */
    uint32_t isp_out_bank;      /* 0x20069a3c, bank selector hypothesis */
    uint32_t isp_out_ptr_a;     /* 0x20069a78: bytes written in current frame */
    uint32_t isp_out_ptr_b;     /* 0x20069a7c: bytes written in current frame */
    uint32_t isp_line_count;    /* 0x20069548: lines output by resizer */
    uint32_t isp_status_8210;   /* 0x20068210: stall bit 0x100 */
    uint32_t isp_status_8270;   /* 0x20068270: stall bit 0x10 */
    uint32_t isp_status_82f4;   /* 0x200682f4: stall bit 0x200 */
    bool isp_stalled;
    uint32_t isp_stall_word;    /* when stalled, 0x20069d00..0x20069efc read back one value */
    uint32_t isp_frames_processed;
    uint32_t isp_active_out_rows; /* output rows containing non-empty sensor lines */
    uint32_t isp_failure;       /* 1 incomplete, 2 capacity, 3 filter, 4 input extent */

    /* T5: H.264 Codec (0x24070000..0x2407ffff) */
    uint32_t h264_regs[Z50_H264_WORDS];
    uint32_t h264_frames_encoded;
    uint32_t h264_last_bytes;
    /* T5b: geometry bridge state (0x24070e00 / 0x24070c80) */
    uint32_t encoder_coded_w, encoder_coded_h;

    /* T8: IMP0/IMP1 image processor units (0x20380000 + n*0x40000).
     * Register file values are those the firmware wrote (0 before that);
     * only the documented frame-progress side effects are computed. */
    struct {
        uint32_t regs[Z50_IMP_REGS];
        uint32_t frames_completed;
    } imp[Z50_IMP_UNITS];
    uint32_t imp_b_unknown_pair;   /* last refused (width,b): width<<16|b */
    uint32_t imp_b_refusals;
    /* S115 П2: explicit opt-in acceptance of b values on the camera-fit
     * 4/9 line (Z50_RESIZER_B_PREDICTED=1). The rule reproduces all four
     * camera line points exactly (4000/492, 3968/506, 3446/738, 3440/741;
     * 3446 also accepts up to 1392 = window, not line) but is a hypothesis
     * until width 3248 is verified on hardware; every acceptance logs
     * hypothesis=1. */
    bool     resizer_b_predicted;
    uint32_t imp_b_predicted_accepts;

    /* T9: MOV file-finish chain (TZ-S109 Э5) + per-frame ISP status (Э2).
     * Bookkeeping state machine over camera facts only; no pixels/bitstream. */
    uint32_t finish_state;          /* Z50_FINISH_* below */
    uint32_t finish_frames_done;    /* frames completed in the BACKEND queues */
    uint32_t finish_frames_stuck;   /* frames that never completed (bit 6 lost) */
    uint32_t finish_arrived_mask;   /* sub-events seen; Z50_FINISH_REQUIRED_MASK */
    uint32_t finish_thumbnails;     /* embedded JPEG thumbnails completed (0..4) */
    bool     finish_event_40;       /* recorder finalize event 0x40 posted */
    uint32_t finish_jpeg_mask;      /* diagnostic job mask 0xc18c0654 class */

    /* T6: GUI 2D fill engine (0x20070000..0x20070033) */
    uint32_t gui_fill_regs[0x34 / 4];
    uint32_t gui_fill_ops;

    /* T7: Cache clean/invalidate tracking (CP15 c7 + DMA verification) */
    struct {
        uint32_t base;
        uint32_t len;
        uint32_t pc;
        bool dirty;
    } dirty_regions[Z50_CACHE_MAX_DIRTY];
    unsigned dirty_count;
    bool cache_tracking_overflow;
    uint32_t cache_clean_calls;
    uint32_t cache_dma_violations;
    uint32_t last_violation_addr;
    uint32_t last_violation_pc;
} Z50V6Models;

static inline void z50_v6_models_init(Z50V6Models *m)
{
    memset(m, 0, sizeof(*m));
    m->sensor_blob_match = -1;
    const char *blob_path = getenv("Z50_SENSOR_BLOB");
    if (blob_path && *blob_path) {
        FILE *f = fopen(blob_path, "rb");
        if (f) {
            size_t got = fread(m->sensor_blob, 1, sizeof(m->sensor_blob), f);
            fclose(f);
            m->sensor_blob_loaded = (got == sizeof(m->sensor_blob));
            fprintf(stderr, "Z50_SENSOR_BLOB loaded=%d bytes=%zu path=%s hypothesis=0\n",
                    m->sensor_blob_loaded, got, blob_path);
        } else {
            fprintf(stderr, "Z50_SENSOR_BLOB open failed path=%s\n", blob_path);
        }
    }
    bool all = getenv("Z50_V6_ALL_MODELS") && strcmp(getenv("Z50_V6_ALL_MODELS"), "1") == 0;
    m->sensor_model   = all || (getenv("Z50_SENSOR_MODEL")   && strcmp(getenv("Z50_SENSOR_MODEL"), "1") == 0);
    m->frame_model    = all || (getenv("Z50_FRAME_MODEL")    && strcmp(getenv("Z50_FRAME_MODEL"), "1") == 0);
    m->resizer_model  = all || (getenv("Z50_RESIZER_MODEL")  && strcmp(getenv("Z50_RESIZER_MODEL"), "1") == 0);
    m->h264_model     = all || (getenv("Z50_H264_MODEL")     && strcmp(getenv("Z50_H264_MODEL"), "1") == 0);
    m->gui_fill_model = all || (getenv("Z50_GUI_FILL_MODEL") && strcmp(getenv("Z50_GUI_FILL_MODEL"), "1") == 0);
    m->cache_model    = all || (getenv("Z50_CACHE_MODEL")    && strcmp(getenv("Z50_CACHE_MODEL"), "1") == 0);
    m->imp_model      = all || (getenv("Z50_IMP_MODEL")      && strcmp(getenv("Z50_IMP_MODEL"), "1") == 0);
    m->imp_completion_bridge = getenv("Z50_IMP_COMPLETION_BRIDGE") &&
                              strcmp(getenv("Z50_IMP_COMPLETION_BRIDGE"), "1") == 0;
    m->resizer_b_predicted = getenv("Z50_RESIZER_B_PREDICTED") &&
                             strcmp(getenv("Z50_RESIZER_B_PREDICTED"), "1") == 0;
    m->input2016_model = getenv("Z50_2016_MODEL") &&
                         strcmp(getenv("Z50_2016_MODEL"), "1") == 0;
    m->in2016_hypothesis = 'p';
    m->in2016_ready_reads = 1;
    m->in2016_input_lines = 0;
    m->in2016_done_reads_target = 1;
    if (m->input2016_model) {
        const char *h = getenv("Z50_2016_HYPOTHESIS");
        if (h && h[0] == 't') { m->in2016_hypothesis = 't'; }
        const char *r = getenv("Z50_2016_READY_READS");
        if (r && atoi(r) > 0) { m->in2016_ready_reads = (uint32_t)atoi(r); }
        const char *l = getenv("Z50_2016_INPUTS");
        if (l) { m->in2016_input_lines = (uint8_t)strtoul(l, NULL, 16) & 0xf; }
        const char *d = getenv("Z50_2016_DONE_READS");
        if (d && atoi(d) > 0) { m->in2016_done_reads_target = (uint32_t)atoi(d); }
        const char *iq = getenv("Z50_2016_IRQ");
        if (iq && *iq) {
            m->in2016_irq_id = (uint32_t)strtoul(iq, NULL, 0);
            const char *r0 = getenv("Z50_2016_RESP0");
            const char *r1 = getenv("Z50_2016_RESP1");
            if (r0) { m->in2016_resp0 = (uint8_t)strtoul(r0, NULL, 0); }
            if (r1) { m->in2016_resp1 = (uint8_t)strtoul(r1, NULL, 0); }
            fprintf(stderr,
                    "Z50_2016_MODEL irq_delivery=1 intid=%u resp=0x%02x,0x%02x "
                    "note=line_and_response_synthetic [SYNTHETIC]\n",
                    m->in2016_irq_id, m->in2016_resp0, m->in2016_resp1);
        }
        fprintf(stderr,
                "Z50_2016_MODEL armed hypothesis=%c ready_reads=%u inputs=0x%x "
                "done_reads=%u note=bit1_semantics_unverified\n",
                m->in2016_hypothesis, m->in2016_ready_reads, m->in2016_input_lines,
                m->in2016_done_reads_target);
    }

    /* Unconfigured reset defaults; updated when firmware sends channel-8 packets. */
    m->sensor_window_y0    = 0;
    m->sensor_window_rows  = 0;
    m->sensor_active_rows  = 0;
    m->sensor_active_width = 0;
    m->sensor_decimation   = 1;
    snprintf(m->sensor_mode_name, sizeof(m->sensor_mode_name), "unconfigured");

    /* No DMA destination or cadence exists before the guest configures it. */
    m->isp_out_stride = 0;
    m->frame_period_ns = 0;

    if (m->sensor_model || m->frame_model || m->resizer_model ||
        m->h264_model || m->gui_fill_model || m->cache_model || m->imp_model) {
        fprintf(stderr,
                "Z50_V6_MODELS sensor=%d frame=%d resizer=%d h264=%d gui_fill=%d cache=%d imp=%d hypothesis=1\n",
                m->sensor_model, m->frame_model, m->resizer_model,
                m->h264_model, m->gui_fill_model, m->cache_model, m->imp_model);
    }
}

/* ============================================================================
 * T2: Sensor Serial Channel 8 Model (0x2c0a0800)
 *
 * Protocol established by S47-diag and S48-diag on camera
 * (hardware-evidence/camera/s47-sensor-commands.json, tools/read_diag_s48.py):
 *   - Frame wire header: 0x81, reg_hi, reg_lo, data[0..N-1]
 *     (big-endian 16-bit register address after 0x81: e.g. 81 08 00 ... = 0x0800).
 *   - Register 0x0000 (24-byte packet = 3-byte header + 21 data bytes):
 *     data + 10 (16-bit LE) = first_row (106 in photo LV, 308 in 4K)
 *     data + 12 (16-bit LE) = row_count (1132 in photo LV, 3174 in 4K)
 *   - Mode setup registers from camera S47/S48 logs:
 *     0x0800 (7B: 03 01 3b 01 58 00 08 in photo LV; 02 00 3b 01 58 00 08 in 4K),
 *     0x0883 (1B: 06 in photo LV; 04 in 4K),
 *     0x0887 (12B), 0x089d (8B), 0x0a2b (8B: 30 00... in photo LV; 18 00... in 4K).
 * ============================================================================ */

static inline void z50_v6_sensor_save_blob(Z50SensorRegBlob *dst, const uint8_t *payload, unsigned len)
{
    dst->len = len > Z50_SENSOR_MAX_PKT ? Z50_SENSOR_MAX_PKT : (uint8_t)len;
    if (dst->len) {
        memcpy(dst->data, payload, dst->len);
    }
}

/* S116 Я4: real camera mode geometry from the captured 24-record table.
 * Returns 1 and fills w/h when the table is loaded and the mode id is in
 * range. Halfword 28 = width, halfword 12 = height (byte offsets 56/24). */
static inline int z50_v6_sensor_blob_geometry(const Z50V6Models *m, unsigned mode,
                                               unsigned *w, unsigned *h)
{
    if (!m->sensor_blob_loaded || mode >= 24) {
        return 0;
    }
    const uint8_t *rec = m->sensor_blob + mode * 80;
    *w = (unsigned)rec[56] | ((unsigned)rec[57] << 8);
    *h = (unsigned)rec[24] | ((unsigned)rec[25] << 8);
    return 1;
}

/* Cross-check the decoded ch8 window against the blob table (first mode with
 * a matching height). Observability only: no window value is altered. */
static inline void z50_v6_sensor_blob_crosscheck(Z50V6Models *m)
{
    if (!m->sensor_blob_loaded || !m->sensor_window_rows) {
        return;
    }
    m->sensor_blob_match = -1;
    unsigned w = 0, h = 0;
    for (unsigned mode = 0; mode < 24; mode++) {
        if (z50_v6_sensor_blob_geometry(m, mode, &w, &h) && h == m->sensor_window_rows) {
            m->sensor_blob_match = (int)mode;
            break;
        }
    }
    if (m->sensor_blob_match < 0) {
        fprintf(stderr, "Z50_SENSOR_BLOB_MISMATCH rows=%u no_mode_height hypothesis=1\n",
                m->sensor_window_rows);
    } else if (w != m->sensor_active_width && m->sensor_active_width) {
        fprintf(stderr, "Z50_SENSOR_BLOB_WIDTH mode=%d blob_w=%u active_w=%u hypothesis=1\n",
                m->sensor_blob_match, w, m->sensor_active_width);
    }
}

static inline void z50_v6_sensor_recompute_window(Z50V6Models *m)
{
    if (m->reg_0000.len < 14) {
        m->sensor_window_y0 = m->sensor_window_rows = m->sensor_active_rows = 0;
    }
    /* Determine readout decimation from 0x0800 / 0x0883 / 0x0a2b if written by firmware */
    bool photo_decimated = false;
    if (m->reg_0800.len >= 2 && m->reg_0800.data[0] == 0x03 && m->reg_0800.data[1] == 0x01) {
        photo_decimated = true;
    } else if (m->reg_0800.len < 2) {
        /* Once the mode selector is present it takes precedence over stale
         * auxiliary registers during a photo -> movie transition. */
        photo_decimated = (m->reg_0883.len >= 1 && m->reg_0883.data[0] == 0x06) ||
                          (m->reg_0a2b.len >= 1 && m->reg_0a2b.data[0] == 0x30);
    }

    /* Decode window from register 0x0000 (24-byte packet: payload+10 = first_row, payload+12 = row_count, u16 LE) */
    if (m->reg_0000.len >= 14) {
        uint16_t first_row = (uint16_t)m->reg_0000.data[10] | ((uint16_t)m->reg_0000.data[11] << 8);
        uint16_t row_count = (uint16_t)m->reg_0000.data[12] | ((uint16_t)m->reg_0000.data[13] << 8);
        m->sensor_window_y0   = first_row;
        m->sensor_window_rows = row_count;
    }

    if (photo_decimated) {
        m->sensor_decimation   = 3;
        m->sensor_active_width = 1864;
        /* Full-frame readout with 3x3 decimation covers the full 3:2 height (3728 lines) */
        /* Physical field of view is not a count of samples delivered to DMA.
         * Keep the transmitted window; do not synthesize 3728 output rows. */
        m->sensor_active_rows = m->sensor_window_rows;
        snprintf(m->sensor_mode_name, sizeof(m->sensor_mode_name), "photo_lv_full_decimated");
    } else if (m->sensor_window_rows > 0) {
        m->sensor_decimation   = 1;
        m->sensor_active_width = 5600;
        m->sensor_active_rows  = m->sensor_window_rows;
        if (m->sensor_window_rows == 3174) {
            snprintf(m->sensor_mode_name, sizeof(m->sensor_mode_name), "uhd_4k_3174");
        } else if (m->sensor_window_rows >= 3728) {
            snprintf(m->sensor_mode_name, sizeof(m->sensor_mode_name), "open_gate_3728");
        } else {
            snprintf(m->sensor_mode_name, sizeof(m->sensor_mode_name), "window_%u", m->sensor_window_rows);
        }
    }
}

static inline void z50_v6_sensor_commit_packet(Z50V6Models *m, const uint8_t *buf, unsigned len)
{
    if (!m->sensor_model || len < 3) {
        return;
    }
    uint8_t cmd = buf[0];
    /* Wire order on channel 8 (tools/read_diag_s48.py): 0x81, reg_hi, reg_lo, data... */
    uint16_t reg = ((uint16_t)buf[1] << 8) | (uint16_t)buf[2];
    const uint8_t *payload = buf + 3;
    unsigned payload_len = len - 3;
    m->sensor_packets_received++;

    if (cmd == 0x81 && payload_len && payload_len <= Z50_SENSOR_MAX_PKT) {
        /* Stock boot also sends the CS-delimited 81 00 00 04. Only byte
         * zero was clocked; the window fields at +10..13 retain their values. */
        Z50SensorRegBlob *stored = &m->sensor_blobs[reg];
        if (reg == 0 && payload_len == 1 && stored->len) {
            stored->data[0] = payload[0];
        } else {
            z50_v6_sensor_save_blob(stored, payload, payload_len);
        }
        if (reg == 0x0000) {
            m->reg_0000 = *stored;
        } else if (reg == 0x042a) {
            z50_v6_sensor_save_blob(&m->reg_042a, payload, payload_len);
        } else if (reg == 0x0800) {
            z50_v6_sensor_save_blob(&m->reg_0800, payload, payload_len);
        } else if (reg == 0x0883) {
            z50_v6_sensor_save_blob(&m->reg_0883, payload, payload_len);
        } else if (reg == 0x0887) {
            z50_v6_sensor_save_blob(&m->reg_0887, payload, payload_len);
        } else if (reg == 0x089d) {
            z50_v6_sensor_save_blob(&m->reg_089d, payload, payload_len);
        } else if (reg == 0x0a2b) {
            z50_v6_sensor_save_blob(&m->reg_0a2b, payload, payload_len);
        }

        /* Legacy diagnostic first word. Serial reads return the packet payload
         * using the 0x82/three-header-word contract of C2.60 1018bb82. */
        m->sensor_regs[reg] = stored->data[0] | (stored->len > 1 ? stored->data[1] << 8 : 0);
        m->sensor_reg_written[reg] = true;

        if (reg >= 0x0200 && reg <= 0x0230) {
            m->sensor_exposure_groups++;
        }
        z50_v6_sensor_recompute_window(m);
        z50_v6_sensor_blob_crosscheck(m);
        fprintf(stderr,
                "Z50_SENSOR_CH8_PACKET pkt=%u cmd=0x%02x reg=0x%04x payload_bytes=%u mode=%s win_y0=%u win_rows=%u active_rows=%u dec=%u hypothesis=1\n",
                m->sensor_packets_received, cmd, reg, payload_len,
                m->sensor_mode_name, m->sensor_window_y0, m->sensor_window_rows,
                m->sensor_active_rows, m->sensor_decimation);
    } else {
        m->sensor_unsupported_packets++;
        fprintf(stderr, "Z50_SENSOR_COMMAND_UNMODELED cmd=0x%02x reg=0x%04x hypothesis=1\n", cmd, reg);
    }
}

/* Serial FIFO drains are not chip-select transaction boundaries. In particular
 * the 24-byte mode packet exceeds the inherited controller's 16-word FIFO.
 * Known packet lengths come from the explicitly packaged S48 input schema;
 * other register writes are committed only at controller deactivation. */
static inline unsigned z50_v9_sensor_packet_length(const uint8_t *p, unsigned n)
{
    if (n < 3 || p[0] != 0x81) { return 0; }
    switch (p[1]*256 + p[2]) {
    case 0x0000: return 24;
    case 0x0800: return 10;
    case 0x0883: return 4;
    case 0x0887: return 15;
    case 0x089d: case 0x0a2b: return 11;
    default: return 0;
    }
}

static inline void z50_v9_sensor_serial_end(Z50V6Models *m)
{
    if (m->sensor_tx_len) {
        unsigned expected = z50_v9_sensor_packet_length(m->sensor_tx_buf, m->sensor_tx_len);
        if (m->sensor_tx_len >= 3 && m->sensor_tx_buf[0] == 0x82) {
            fprintf(stderr,"Z50_SENSOR_CH8_READ reg=0x%02x%02x bytes=%u hypothesis=1\n",
                    m->sensor_tx_buf[1],m->sensor_tx_buf[2],m->sensor_read_offset);
        } else if (m->sensor_tx_len == 4 && expected == 24) {
            z50_v6_sensor_commit_packet(m, m->sensor_tx_buf, 4);
        } else if (m->sensor_tx_len < 3 || (expected && expected != m->sensor_tx_len)) {
            m->sensor_unsupported_packets++;
            fprintf(stderr,"Z50_SENSOR_COMMAND_UNMODELED reason=incomplete_packet hypothesis=1\n");
        } else {
            z50_v6_sensor_commit_packet(m, m->sensor_tx_buf, m->sensor_tx_len);
        }
        m->sensor_tx_len = 0;
        m->sensor_read_offset = 0;
    }
}

static inline void z50_v9_sensor_serial_bytes(Z50V6Models *m, const uint8_t *p, unsigned n)
{
    if (!m->sensor_model) { return; }
    if (n > sizeof(m->sensor_tx_buf) - m->sensor_tx_len) {
        m->sensor_unsupported_packets++; m->sensor_tx_len = 0;
        fprintf(stderr,"Z50_SENSOR_COMMAND_UNMODELED reason=transaction_overflow hypothesis=1\n");
        return;
    }
    memcpy(m->sensor_tx_buf+m->sensor_tx_len,p,n);
    m->sensor_tx_len += n;
    if (m->sensor_tx_len < 3 || m->sensor_tx_buf[0] != 0x81) { return; }
    unsigned expected = z50_v9_sensor_packet_length(m->sensor_tx_buf, m->sensor_tx_len);
    if (expected && m->sensor_tx_len == expected) { z50_v9_sensor_serial_end(m); }
    else if (expected && m->sensor_tx_len > expected) {
        m->sensor_unsupported_packets++; m->sensor_tx_len=0;
        fprintf(stderr,"Z50_SENSOR_COMMAND_UNMODELED reason=packet_length hypothesis=1\n");
    }
}

/* C2.60 1018bb82..1018bc20 emits 82, register high, register low,
 * clocks len+3 words and copies RX starting at word 3 (1018bbf8).
 * Only previously written payload bytes are known. Unwritten registers and
 * bytes beyond a stored payload retain the controller's idle bus value;
 * no sensor ID, readiness flag or calibration response is manufactured.
 * CS rising (04282004, bit 11 with write mask bit 27) or controller
 * deactivation terminates a read, including a short read. */
static inline uint32_t z50_v9_sensor_shift(Z50V6Models *m, uint8_t tx, uint32_t idle)
{
    if (!m->sensor_model) { return idle; }
    if (m->sensor_tx_len && m->sensor_tx_buf[0] == 0x82) {
        if (m->sensor_tx_len < 3) {
            m->sensor_tx_buf[m->sensor_tx_len++] = tx;
        } else {
            unsigned reg = m->sensor_tx_buf[1]*256 + m->sensor_tx_buf[2];
            const Z50SensorRegBlob *blob = &m->sensor_blobs[reg];
            unsigned pos = m->sensor_read_offset++;
            if (pos < blob->len) { return blob->data[pos]; }
            if (pos == blob->len) {
                m->sensor_unsupported_packets++;
                fprintf(stderr,"Z50_SENSOR_COMMAND_UNMODELED reason=unknown_read_byte reg=0x%04x offset=%u hypothesis=1\n",reg,pos);
            }
        }
    } else {
        z50_v9_sensor_serial_bytes(m, &tx, 1);
    }
    return idle;
}

static inline void z50_v9_sensor_cs_write(Z50V6Models *m, uint32_t addr,
                                         unsigned size, uint64_t value)
{
    /* Native init 1018b9ac selects resource 0x1a via 1018bf62/101bbfb4.
     * Stock GPIO object c18028bc has bit=11, output register=04282004.
     * 101af0d4 writes a high-half mask plus the pin value. */
    if (m->sensor_model && addr == 0x04282004 && size == 4 &&
        (value & (1u << 27)) && (value & (1u << 11))) {
        z50_v9_sensor_serial_end(m);
    }
}

/* The SoC serial controller (z50_panel_access/complete) owns FIFO, status,
 * transfer timing and IRQ. Device packets arrive once from its completion path.
 * Do not implement a second, incompatible SPI controller in this model. */

/* ============================================================================
 * T7: Cache Clean / DMA Coherency Model (CP15 c7 + DMA reads)
 * ============================================================================ */

/* Dirty intervals use exclusive 64-bit ends so the last 32-bit address does
 * not wrap. Capacity exhaustion is conservative: subsequent DMA stays suspect.
 * This is a unit-level contract tracker; CP15/CPU-store hooks are still required. */
static inline void z50_v6_cache_add(Z50V6Models *m, uint64_t start,
                                    uint64_t end, uint32_t pc)
{
    if (start >= end) { return; }
    unsigned slot = m->dirty_count;
    for (unsigned i = 0; i < m->dirty_count; i++) {
        if (!m->dirty_regions[i].dirty) { slot = i; break; }
        if (m->dirty_regions[i].base == start &&
            m->dirty_regions[i].len == end - start) {
            m->dirty_regions[i].pc = pc;
            return;
        }
    }
    if (slot == Z50_CACHE_MAX_DIRTY || end - start > UINT32_MAX) {
        m->cache_tracking_overflow = true;
        return;
    }
    m->dirty_regions[slot].base = start;
    m->dirty_regions[slot].len = end - start;
    m->dirty_regions[slot].pc = pc;
    m->dirty_regions[slot].dirty = true;
    if (slot == m->dirty_count) { m->dirty_count++; }
}

static inline void z50_v6_cache_mark_cpu_write(Z50V6Models *m, uint32_t addr,
                                               uint32_t len, uint32_t pc)
{
    if (!m->cache_model || !len) { return; }
    uint64_t end = (uint64_t)addr + len;
    if (end > (UINT64_C(1) << 32)) {
        m->cache_tracking_overflow = true;
        return;
    }
    uint64_t start = addr & ~(Z50_CACHE_LINE_BYTES - 1u);
    end = (end + Z50_CACHE_LINE_BYTES - 1) & ~(uint64_t)(Z50_CACHE_LINE_BYTES - 1);
    z50_v6_cache_add(m, start, end, pc);
}

static inline void z50_v6_cache_clean_range(Z50V6Models *m, uint32_t addr, uint32_t len)
{
    if (!m->cache_model || !len) { return; }
    m->cache_clean_calls++;
    uint64_t start = addr & ~(Z50_CACHE_LINE_BYTES - 1u);
    uint64_t end = ((uint64_t)addr + len + Z50_CACHE_LINE_BYTES - 1) &
                   ~(uint64_t)(Z50_CACHE_LINE_BYTES - 1);
    if (end > (UINT64_C(1) << 32)) { return; }
    unsigned count = m->dirty_count;
    for (unsigned i = 0; i < count; i++) {
        if (!m->dirty_regions[i].dirty) { continue; }
        uint64_t rs = m->dirty_regions[i].base;
        uint64_t re = rs + m->dirty_regions[i].len;
        if (start >= re || end <= rs) { continue; }
        if (start <= rs && end >= re) {
            m->dirty_regions[i].dirty = false;
        } else if (start <= rs) {
            m->dirty_regions[i].base = end;
            m->dirty_regions[i].len = re - end;
        } else if (end >= re) {
            m->dirty_regions[i].len = start - rs;
        } else {
            uint32_t pc = m->dirty_regions[i].pc;
            m->dirty_regions[i].len = start - rs;
            z50_v6_cache_add(m, end, re, pc);
        }
    }
}

static inline unsigned z50_v6_cache_check_dma_read(Z50V6Models *m, uint32_t addr,
                                                   uint32_t len, const char *engine)
{
    if (!m->cache_model || !len) { return 0; }
    uint64_t end = (uint64_t)addr + len;
    unsigned violations = m->cache_tracking_overflow || end > (UINT64_C(1) << 32);
    for (unsigned i = 0; i < m->dirty_count; i++) {
        if (!m->dirty_regions[i].dirty) { continue; }
        uint64_t rs = m->dirty_regions[i].base;
        uint64_t re = rs + m->dirty_regions[i].len;
        if (addr < re && end > rs) {
            violations++;
            m->last_violation_addr = rs > addr ? rs : addr;
            m->last_violation_pc = m->dirty_regions[i].pc;
        }
    }
    m->cache_dma_violations += violations;
    if (violations) {
        fprintf(stderr, "Z50_CACHE_DMA_VIOLATION engine=%s addr=0x%08x len=%u count=%u overflow=%d hypothesis=1\n",
                engine ? engine : "dma", addr, len, violations, m->cache_tracking_overflow);
    }
    return violations;
}

/* ============================================================================
 * T3: TG & RAW DMA Frame Generator (0x20061234..0x2006127c, 0x20068508..0x2006986c)
 * ============================================================================ */

static inline void z50_v6_tg_write(Z50V6Models *m, uint32_t addr, uint32_t val)
{
    if (addr >= 0x20061200 && addr < 0x20061290 && !(addr & 3)) {
        m->tg_regs[(addr - 0x20061200) / 4] = val;
        /* Clock source/blanking are not decoded yet. A row count does not
         * determine a frame rate; zero explicitly means unknown cadence. */
    }
}

static inline void z50_v6_raw_reg_write(Z50V6Models *m, uint32_t addr, uint32_t val)
{
    if (addr == 0x20068508) {
        m->raw_win_xy = val;
    } else if (addr == 0x2006850c) {
        m->raw_win_wh = val;
    } else if (addr == 0x20068814) {
        m->raw_y0_dup = val;
    } else if (addr == 0x20069808) {
        m->raw_stride = val;
    } else if (addr == 0x2006983c) {
        m->raw_bank = val & 1;
    } else if (addr >= 0x20069850 && addr <= 0x2006986c && !(addr & 3)) {
        m->raw_slots[(addr - 0x20069850) / 4] = val;
    }
}

static inline void z50_v6_synthesize_bayer_line(uint8_t *dst, unsigned width_bytes,
                                                unsigned row, unsigned active_rows,
                                                unsigned frame_seq)
{
    if (row >= active_rows) {
        /* Rows outside the sensor's active readout window are empty (zero) */
        memset(dst, 0, width_bytes);
        return;
    }
    if (width_bytes & 1) { dst[width_bytes - 1] = 0; }
    for (unsigned x = 0; x + 1 < width_bytes; x += 2) {
        unsigned px = x / 2;
        uint16_t sample;
        if ((row & 1) == 0) {
            sample = (px & 1) == 0
                     ? (uint16_t)(512 + ((px * 5 + row * 3 + frame_seq * 17) & 0x7ff))
                     : (uint16_t)(1024 + ((px * 3 + row * 7 + frame_seq * 13) & 0x7ff));
        } else {
            sample = (px & 1) == 0
                     ? (uint16_t)(1024 + ((px * 3 + row * 7 + frame_seq * 13) & 0x7ff))
                     : (uint16_t)(640 + ((px * 7 + row * 5 + frame_seq * 19) & 0x7ff));
        }
        sample &= 0x0fff;
        if (sample == 0) {
            sample = 0x100;
        }
        dst[x]     = (uint8_t)(sample & 0xff);
        dst[x + 1] = (uint8_t)((sample >> 8) & 0x0f);
    }
}

/* ============================================================================
 * T4: Functional ISP Resizer Model (0x20069d00..0x20069efc)
 *
 * Register layout from S39/S41/S43 camera logs and ROM tables T1 (0x1136e4dc,
 * writer 0x10115636) and T2 (0x1136e564, writer 0x10115704):
 *   0x20069d00: in_h << 16 (low 16 bits = 0)
 *   0x20069d04: in_w << 16 (low 16 bits = 0)
 *   0x20069e70: (out_w << 16) | in_w   (0x0fa015e0 = 4000<<16 | 5600)
 *   0x20069e78: in_h << 16
 *   0x20069e7c: out_w << 16
 *   0x20069e80: phase setup word (packed from T2 +0x04..+0x07)
 *   0x20069e84..0x20069ea8: Bayer parity 0 polyphase tap counts (8B at 0xe84..0xe88)
 *                           and signed tap coefficients in 1/128 (24B at 0xe94..0xea8)
 *   0x20069eac..0x20069ed0: Bayer parity 1 polyphase tap counts (8B at 0xeac..0xeb0)
 *                           and signed tap coefficients in 1/128 (24B at 0xebc..0xed0)
 *   0x20069ed4: out_h (2268 for 4K record, 794 for 4K preview, 932 for photo, 1058 for 1080p)
 *   0x20069ee8: (filter_a << 16) | step_num   (0x00110007 for 7/5, 0x000f0003 for 3/2)
 *   0x20069eec: (filter_b << 16) | (step_den << 1) | flag (0x01ec000b for Z50 7/5, 0x01180005 for Z6 3/2)
 * ============================================================================ */

/* ============================================================================
 * T4b: Resizer line-buffer parameter b acceptance table.
 *
 * b travels in the vertical T2 record tail (+0x7c) and reaches register
 * 0x20069eec (high half) through native writer 0x10115704. Camera evidence:
 *   - every Nikon record below works on its own camera (Z50/Z30/Z6/Z7 share
 *     the resizer IP; provenance strings name the ROM record);
 *   - S45 (3/2 copied from Z6, width 4000) records; S51 (8/5) and S54/S70R
 *     (13/8) record at width 4000 with b=492; S73..S76 override b=738 at
 *     width 3446 and the resizer produces full frames again;
 *   - S63..S72 keep b=492 at width 3446 and the engine stops after 8 output
 *     lines with the whole config block reading back in_h<<16 (0x0e900000).
 * A pair outside this table is refused (unknown), never silently accepted.
 * ============================================================================ */
typedef struct Z50ResizerBPair {
    uint16_t width;
    uint16_t b;
    int8_t verdict;     /* 1 accepted, 0 refused */
    const char *source;
} Z50ResizerBPair;

static const Z50ResizerBPair Z50_RESIZER_B_PAIRS[] = {
    /* Z50 C2.60 records (also identical in Z30 C1.20) */
    {  940, 3019, 1, "Z50 4/1 0x1136dc28" },
    { 1398, 1638, 1, "Z50 4/3 0x1136dd50" },
    { 1400,  394, 1, "Z50 4/3 0x1136dfa0" },
    { 1400, 1195, 1, "Z50 4/1 0x1136df0c" },
    { 1864,  819, 1, "Z50 1/1 0x1136e440" },
    { 1864, 1125, 1, "Z50 1/1 0x1136e318" },
    { 1866,  333, 1, "Z50 1/1 0x1136e034" },
    { 4000,  492, 1, "Z50 7/5 0x1136e0c8" },
    /* Z6 C3.80 records */
    {  988, 2547, 1, "Z6 4/1 0x1152deb0" },
    {  996, 2515, 1, "Z6 4/1 0x1152d97c" },
    { 1016, 2451, 1, "Z6 4/1 0x1152da10" },
    { 1514, 1491, 1, "Z6 4/3 0x1152db38" },
    { 1516,  140, 1, "Z6 4/3 0x1152df44" },
    { 1516,  435, 1, "Z6 4/1 0x1152de1c" },
    { 1976, 1279, 1, "Z6 2/1 0x1152e2bc" },
    { 2020,  633, 1, "Z6 1/1 0x1152e50c" },
    { 2022,  153, 1, "Z6 1/1 0x1152e228" },
    { 3952,  637, 1, "Z6 1/1 0x1152e194" },
    { 4042,  280, 1, "Z6 3/2 0x1152e100" },
    /* Z7 C3.80 records */
    { 1358, 1554, 1, "Z7 4/3 0x11529c3c" },
    { 1362, 2477, 1, "Z7 4/3 0x1152979c" },
    { 1364, 1019, 1, "Z7 4/1 0x11529b14" },
    { 1364, 3795, 1, "Z7 4/1 0x115294b8" },
    { 1380, 1621, 1, "Z7 1/1 0x11529708" },
    { 1380, 1859, 1, "Z7 2/1 0x11529ba8" },
    { 1388, 3699, 1, "Z7 4/1 0x115295e0" },
    { 1732, 2323, 1, "Z7 4/1 0x1152954c" },
    { 1812, 1165, 1, "Z7 1/1 0x11529f20" },
    { 2070, 1238, 1, "Z7 4/3 0x11529e8c" },
    { 2072,  241, 1, "Z7 1/1 0x1152a170" },
    { 2072,  979, 1, "Z7 4/1 0x11529674" },
    { 2072, 2347, 1, "Z7 4/1 0x11529a80" },
    { 2760,  381, 1, "Z7 1/1 0x1152a298" },
    { 3826, 1323, 1, "Z7 13/6 0x11529d64" },
    { 4092,  338, 1, "Z7 4/3 0x11529df8" },
    { 4144,  487, 1, "Z7 2/1 0x1152a204" },
    /* camera-verified pairs not in any stock table */
    { 4000,  280, 1, "camera S45 3/2 width 4000" },
    { 3446,  738, 1, "camera S73..S76 13/8 override b=738" },
    { 3446, 1392, 1, "camera S93 live sweep: accepted window at 3446 is b 738..1392" },
    { 3440,  741, 1, "camera S84/S88 13/8, full 2268 lines; recording not verified" },
    { 3968,  506, 1, "camera S87/S89 7/5, full 2268 lines; finalization fails" },
    { 4000,  506, 1, "camera S88 4000-b506 control closes movie" },
    /* S117/S118 live hang dump (2026-11-08, reports/usb-captures/
     * 20261108-072827-s117-4k30-hang): resizer itself accepts (3248, 826)
     * and transfers full 2268 lines (0x2006953c = 0xa89ae0), while movie
     * finalization hangs because T2 +0x1a (0x20069e7c) != 4000 suppresses
     * ISP frame-end bit 6 (0x40), just like (3968, 506) above. */
    { 3248,  826, 1, "camera S117/S118: full 2268 lines (0xa89ae0); finalization fails (T2!=4000)" },
    { 3446,  492, 0, "camera S63..S72 stall: 8 lines, block reads in_h<<16" },
    { 3446, 2708, 0, "camera S93 live sweep: 2708 stalls the resizer" },
};

/* Returns 1 accepted, 0 refused, -1 unknown (also refused). The linear rule
 * b + 4*out_w ~ const per camera+step class (Z50 6779/6795, Z6 6499/6515,
 * Z7 9251/9267) reproduces most records but has +16 outliers and one same-
 * width conflict (Z7 1364: b 1019 vs 3795), so it is a logged hypothesis
 * only and never an acceptance path. */
static inline int z50_v6_isp_b_verdict(unsigned out_w, unsigned filter_b)
{
    for (unsigned i = 0; i < sizeof(Z50_RESIZER_B_PAIRS) / sizeof(Z50_RESIZER_B_PAIRS[0]); i++) {
        if (Z50_RESIZER_B_PAIRS[i].width == out_w && Z50_RESIZER_B_PAIRS[i].b == filter_b) {
            return Z50_RESIZER_B_PAIRS[i].verdict;
        }
    }
    return -1;
}

/* S115 П2 hypothesis: b(W) = round(492 + (4000-W)*4/9), integer form
 * (20432 - 4*W) / 9. Exact at all four camera line points (492/506/738/741);
 * the acceptance window above the line is wide (3446 takes 738..1392), so
 * only the line itself is predicted, never a window. Returns -1 outside the
 * plausible width range. */
static inline int z50_v6_isp_b_predicted(unsigned out_w)
{
    if (out_w < 512 || out_w > 5000) {
        return -1;
    }
    int num = 20432 - (int)(4u * out_w);
    return num > 0 ? num / 9 : -1;
}

/* Positive triangle-kernel hypothesis, based on firmware tap layouts. No
 * whitelist of ratios: a/b are retained but their meanings are not established. */
static inline bool z50_v6_isp_parity_bank_valid(const uint32_t *tc_words, const uint32_t *coef_words,
                                                uint16_t expected_phases, uint16_t num, uint16_t den)
{
    uint8_t tc[8];
    uint8_t coef[24];
    for (unsigned i = 0; i < 2; i++) {
        uint32_t w = tc_words[i];
        tc[i * 4 + 0] = (uint8_t)(w & 0xff);
        tc[i * 4 + 1] = (uint8_t)((w >> 8) & 0xff);
        tc[i * 4 + 2] = (uint8_t)((w >> 16) & 0xff);
        tc[i * 4 + 3] = (uint8_t)((w >> 24) & 0xff);
    }
    for (unsigned i = 0; i < 6; i++) {
        uint32_t w = coef_words[i];
        coef[i * 4 + 0] = (uint8_t)(w & 0xff);
        coef[i * 4 + 1] = (uint8_t)((w >> 8) & 0xff);
        coef[i * 4 + 2] = (uint8_t)((w >> 16) & 0xff);
        coef[i * 4 + 3] = (uint8_t)((w >> 24) & 0xff);
    }

    unsigned phases = 0;
    unsigned tap_idx = 0;
    for (unsigned p = 0; p < 8; p++) {
        if (tc[p] == 0) {
            break;
        }
        phases++;
        /* An open support interval of length 2*num/den contains either
         * ceil(length)-1 or ceil(length) integer samples. Stale 7/5 taps
         * include a 2-tap phase and cannot describe an 8/5 kernel. */
        unsigned ceil_support = (2u * num + den - 1u) / den;
        if (tc[p] < ceil_support - 1u || tc[p] > ceil_support) { return false; }
        int sum = 0;
        for (unsigned t = 0; t < tc[p]; t++) {
            if (tap_idx >= 24) {
                return false;
            }
            sum += (int)coef[tap_idx++];
        }
        /* Every phase's tap coefficients are in units of 1/128 and must sum to 128 */
        if (sum != 128) {
            return false;
        }
    }
    if (phases == 0 || expected_phases > 5) {
        return false;
    }
    return phases == expected_phases;
}

static inline bool z50_v6_isp_filter_valid(const Z50V6Models *m,
                                           uint16_t step_num, uint16_t step_den,
                                           uint16_t filter_a, uint16_t filter_b)
{
    (void)filter_a;
    (void)filter_b;
    if (!step_num || !step_den) {
        return false;
    }
    const uint32_t *r = m->isp_resizer_regs;
    const uint32_t *tc0   = &r[(0x20069e84 - 0x20069d00) / 4];
    const uint32_t *coef0 = &r[(0x20069e94 - 0x20069d00) / 4];
    const uint32_t *tc1   = &r[(0x20069eac - 0x20069d00) / 4];
    const uint32_t *coef1 = &r[(0x20069ebc - 0x20069d00) / 4];

    /* Each bank advances two output rows. P = den/gcd(den, 2), verified
     * against the actual S13/S45 T2 records, not the incorrect v8 fixture. */
    unsigned phases = step_den / ((step_den & 1) ? 1 : 2);
    return z50_v6_isp_parity_bank_valid(tc0, coef0, phases, step_num, step_den) &&
           z50_v6_isp_parity_bank_valid(tc1, coef1, phases, step_num, step_den);
}

static inline bool z50_v6_isp_resizer_access(Z50V6Models *m, uint32_t addr, unsigned size,
                                             bool write, uint64_t *value)
{
    if (!m->resizer_model || size != 4 || (addr & 3)) {
        return false;
    }
    if (addr == 0x20069548) {
        if (!write) {
            *value = m->isp_line_count;
            return true;
        }
        m->isp_line_count = (uint32_t)*value;
        return true;
    }
    if (addr == 0x20068210) {
        if (!write) { *value = m->isp_status_8210; return true; }
        m->isp_status_8210 &= ~(uint32_t)*value;
        return true;
    }
    if (addr == 0x20068270) {
        if (!write) { *value = m->isp_status_8270; return true; }
        m->isp_status_8270 &= ~(uint32_t)*value;
        return true;
    }
    if (addr == 0x200682f4) {
        if (!write) { *value = m->isp_status_82f4; return true; }
        m->isp_status_82f4 &= ~(uint32_t)*value;
        return true;
    }
    if (addr >= 0x20069a50 && addr <= 0x20069a6c) {
        unsigned idx = (addr - 0x20069a50) / 4;
        if (write) { m->isp_out_slots[idx] = (uint32_t)*value; }
        else       { *value = m->isp_out_slots[idx]; }
        return true;
    }
    if (addr == 0x20069a08) {
        if (write) { m->isp_out_stride = (uint32_t)*value; }
        else       { *value = m->isp_out_stride; }
        return true;
    }
    if (addr == 0x20069a3c) {
        if (write) { m->isp_out_bank = (uint32_t)*value; }
        else { *value = m->isp_out_bank; }
        return true;
    }
    if (addr == 0x20069a78) {
        if (write) { m->isp_out_ptr_a = (uint32_t)*value; }
        else       { *value = m->isp_out_ptr_a; }
        return true;
    }
    if (addr == 0x20069a7c) {
        if (write) { m->isp_out_ptr_b = (uint32_t)*value; }
        else       { *value = m->isp_out_ptr_b; }
        return true;
    }
    if (addr >= 0x20069d00 && addr <= 0x20069efc) {
        unsigned idx = (addr - 0x20069d00) / 4;
        if (write) {
            m->isp_resizer_regs[idx] = (uint32_t)*value;
            if (addr == 0x20069d00 || addr == 0x20069ee8 || addr == 0x20069eec) {
                m->isp_stalled = false;
                m->isp_status_8210 &= ~0x100u;
                m->isp_status_8270 &= ~0x10u;
                m->isp_status_82f4 &= ~0x200u;
            }
        } else {
            *value = m->isp_stalled ? m->isp_stall_word : m->isp_resizer_regs[idx];
        }
        return true;
    }
    return false;
}

/* Horizontal banks are emitted by native 10115578, not the vertical writer.
 * Each mask selects coefficient slots; the corresponding end marker must name
 * its highest slot. Keep the banks separate to preserve Bayer column parity.
 * Sampling alignment/edge extension are functional hypotheses, not Nikon DSP. */
typedef struct Z50HorizontalBank {
    uint32_t masks[7];
    uint8_t coef[24];
    unsigned phases;
} Z50HorizontalBank;

static inline bool z50_v9_horizontal_bank(const Z50V6Models *m, unsigned parity,
                                         Z50HorizontalBank *bank)
{
    const uint32_t *r = m->isp_resizer_regs + (0xd0 + parity * 0x50) / 4;
    memset(bank, 0, sizeof(*bank));
    for (unsigned i = 0; i < 24; i++) {
        bank->coef[i] = (r[14 + i / 4] >> (8 * (i % 4))) & 255;
    }
    bool ended = false;
    uint32_t used = 0;
    for (unsigned p = 0; p < 7; p++) {
        uint32_t mask = r[p], end = r[7 + p];
        if (!mask) { if (end) { return false; } ended = true; continue; }
        if (ended || (mask & ~0xffffffu) || (mask & used)) { return false; }
        unsigned sum = 0;
        uint32_t highest = 0;
        for (unsigned t = 0; t < 24; t++) {
            if (mask & (1u << t)) { sum += bank->coef[t]; highest = 1u << t; }
        }
        if (sum != 128 || highest != end) { return false; }
        bank->masks[p] = mask;
        bank->phases++;
        used |= mask;
    }
    /* Native T1 +0x176 supplies the coefficient-cycle span at e74[7:0].
     * Every slot in that cycle must belong to one phase, including repeated
     * photo-LV phases. This structural check does not predict hardware's exact
     * stall line; the functional error latch below remains a hypothesis. */
    unsigned span = m->isp_resizer_regs[0x174 / 4] & 255;
    if (!span || span > 24 || used != ((1u << span) - 1)) { return false; }
    /* Native photo-LV T1 repeats the three 4/3 phases twice (six masks).
     * Count distinct cyclic phases, not uploaded mask words. This observation
     * comes from the stock 10115578 writer, not a camera success label. */
    for (unsigned period = 1; period < bank->phases; period++) {
        if (bank->phases % period) { continue; }
        bool same = true;
        for (unsigned p = period; p < bank->phases && same; p++) {
            uint32_t a = bank->masks[p], b = bank->masks[p % period];
            unsigned ai = 0, bi = 0;
            while (a && b) {
                while (!(a & 1)) { a >>= 1; ai++; }
                while (!(b & 1)) { b >>= 1; bi++; }
                if (bank->coef[ai] != bank->coef[bi]) { same = false; break; }
                a >>= 1; b >>= 1; ai++; bi++;
            }
            if (a || b) { same = false; }
        }
        if (same) { bank->phases = period; break; }
    }
    return bank->phases && bank->phases <= 5;
}

/* Widths are rounded down in the firmware tables. Recover the smallest
 * rational step consistent with both width and number of Bayer phases.
 * No build names, camera-result lookup or whitelist of working ratios. */
static inline bool z50_v9_horizontal_step(unsigned iw, unsigned ow, unsigned phases,
                                         unsigned *num, unsigned *den)
{
    for (unsigned d = 1; d <= 10; d++) {
        if (d / ((d & 1) ? 1 : 2) != phases) { continue; }
        for (unsigned n = 1; n <= 64; n++) {
            if ((uint64_t)iw * d / n == ow) { *num = n; *den = d; return true; }
        }
    }
    return false;
}

static inline unsigned z50_v9_horizontal_pixel(const uint8_t *row, unsigned iw,
                                               unsigned x, unsigned num, unsigned den,
                                               const Z50HorizontalBank *bank)
{
    unsigned phase = (x / 2) % bank->phases;
    unsigned sx = ((uint64_t)(x / 2) * num / den) * 2 + (x & 1);
    uint32_t mask = bank->masks[phase], acc = 0;
    unsigned tap = 0;
    for (unsigned t = 0; t < 24; t++) {
        if (!(mask & (1u << t))) { continue; }
        unsigned tx = sx + 2 * tap++;
        /* Extend the last sample of the same CFA parity at the right edge. */
        if (tx >= iw) { tx = iw - 1; if ((tx & 1) != (x & 1) && tx) { tx--; } }
        unsigned sample = (row[2 * tx] | row[2 * tx + 1] << 8) & 4095;
        acc += sample * bank->coef[t];
    }
    return (acc + 64) >> 7;
}

static inline bool z50_v6_isp_resizer_run_frame(Z50V6Models *m,
                                                const uint8_t *raw_in, size_t raw_in_bytes,
                                                unsigned raw_stride,
                                                uint8_t *resizer_out, size_t resizer_out_cap)
{
    if (!m->resizer_model) {
        return false;
    }
    const uint32_t *r = m->isp_resizer_regs;
    /* S39/S41 camera registers: 0x20069d00 and 0x20069e78 store in_h in upper 16 bits */
    uint32_t in_h_d00 = (r[(0x20069d00 - 0x20069d00) / 4] >> 16) & 0xffff;
    uint32_t in_h_e78 = (r[(0x20069e78 - 0x20069d00) / 4] >> 16) & 0xffff;
    uint32_t in_h = in_h_e78;
    uint32_t w_reg = r[(0x20069e70 - 0x20069d00) / 4];
    uint32_t in_w = w_reg & 0xffff, out_w = w_reg >> 16;
    uint32_t out_h = r[(0x20069ed4 - 0x20069d00) / 4] & 0xffff;
    uint32_t ee8 = r[(0x20069ee8 - 0x20069d00) / 4];
    uint32_t eec = r[(0x20069eec - 0x20069d00) / 4];
    uint16_t step_num = ee8 & 0xffff, filter_a = ee8 >> 16;
    uint16_t step_den = (eec >> 1) & 0x7fff, filter_b = eec >> 16;
    unsigned out_stride = m->isp_out_stride;
    m->isp_failure = 1;
    /* Host buffers in this API are u16 RAW input and packed RAW12 output.
     * Validate complete transactions before changing buffers or completion state. */
    if (!in_h || !in_h_d00 || in_h != in_h_d00 || !in_w || !out_w || !out_h ||
        !step_num || !step_den || !m->sensor_window_rows ||
        !raw_in || !resizer_out || raw_stride < in_w * 2u ||
        out_stride < (out_w * 12u + 7u) / 8u ||
        (uint64_t)out_stride * out_h > resizer_out_cap ||
        (uint64_t)raw_stride * in_h > raw_in_bytes) {
        return false;
    }

    Z50HorizontalBank horizontal[2];
    unsigned hnum = 1, hden = 1;
    bool has_horizontal = r[0xd0 / 4] || r[0x120 / 4];
    bool horizontal_ok = !has_horizontal && in_w == out_w;
    if (has_horizontal) {
        horizontal_ok = z50_v9_horizontal_bank(m, 0, &horizontal[0]) &&
                        z50_v9_horizontal_bank(m, 1, &horizontal[1]) &&
                        horizontal[0].phases == horizontal[1].phases;
        if (horizontal_ok && !z50_v9_horizontal_step(in_w, out_w, horizontal[0].phases, &hnum, &hden)) {
            /* The T1 record carries the step itself: cycle span S (0x20069e74 low byte,
             * S = 2 * step * P for every Nikon record) over P phases. Widths that are not
             * floor(in/step) (S83: 3440 at 13/8) were refused by the width-ratio search
             * above. Accept when the output consumes no more than the input, as the
             * vertical 13/8 does on camera (S54: 2268 * 13/8 < 3728). Hypothesis only. */
            unsigned span = r[(0x20069e74 - 0x20069d00) / 4] & 0xff;
            unsigned num = span, den = 2u * horizontal[0].phases, a = num, b = den;
            while (b) { unsigned t = a % b; a = b; b = t; }
            horizontal_ok = span && a && (uint64_t)out_w * (num / a) <= (uint64_t)in_w * (den / a);
            if (horizontal_ok) {
                hnum = num / a; hden = den / a;
                fprintf(stderr, "Z50_ISP_HSTEP_FROM_RECORD in_w=%u out_w=%u step=%u/%u span=%u phases=%u hypothesis=1\n",
                        in_w, out_w, hnum, hden, span, horizontal[0].phases);
            }
        }
    }
    if (!horizontal_ok || !z50_v6_isp_filter_valid(m, step_num, step_den, filter_a, filter_b)) {
        m->isp_failure = 3;
        /* Invalid step/filter combination (S42/S43-diag 8/5 with a=17, or S44 3/2
         * with 5-phase 7/5 filter coefficients): resizer stalls after 10 lines. */
        m->isp_stalled     = true;
        m->isp_stall_word  = r[0]; /* S43-diag: 0x20069d00..0x20069efc reads 0x0e900000 */
        m->isp_line_count  = out_h < 10 ? out_h : 10;
        m->isp_out_ptr_a   = (m->isp_line_count * out_stride) & ~127u; /* 0xea00 bytes (~10 lines of 6000B) as in S43-diag */
        m->isp_out_ptr_b   = m->isp_out_ptr_a;
        m->isp_status_8210 |= 0x100u;
        m->isp_status_8270 |= 0x10u;
        m->isp_status_82f4 |= 0x200u;
        m->isp_active_out_rows = 0;
        fprintf(stderr,
                "Z50_ISP_RESIZER_STALL in=%ux%u out=%ux%u step=%u/%u a=%u b=%u lines=%u bytes=%u status_8210=0x%x status_8270=0x%x status_82f4=0x%x hypothesis=1\n",
                in_w, in_h, out_w, out_h, step_num, step_den, filter_a, filter_b,
                m->isp_line_count, m->isp_out_ptr_a,
                m->isp_status_8210, m->isp_status_8270, m->isp_status_82f4);
        return false;
    }

    /* T4b: accept the (t2_out_w, b) line-buffer pair only on listed evidence.
     * Both fields belong to the T2 vertical stage record (+0x1a -> 0x20069e7c
     * upper halfword, +0x7c -> 0x20069eec upper halfword). Camera S93 split-t1,
     * t1-3446, S94, S108, S114-r1 and S118-live-fix prove T1 out_w 3446 with
     * T2 out_w 4000 and b=492 runs cleanly; camera S63..S72 stalled at 8 lines
     * when T2 out_w was also narrowed to 3446 with b=492. Fall back to out_w
     * only when minimal C unit fixtures leave 0x20069e7c unpopulated (0). */
    {
        uint32_t t2_out_w = (r[(0x20069e7c - 0x20069d00) / 4] >> 16) & 0xffff;
        uint32_t b_w = t2_out_w ? t2_out_w : out_w;
        int b_verdict = z50_v6_isp_b_verdict(b_w, filter_b);
        if (b_verdict < 0 && m->resizer_b_predicted) {
            /* S115 П2: opt-in hypothesis acceptance of the 4/9 line value.
             * Evidence class stays D until the camera run at this width. */
            int predicted = z50_v6_isp_b_predicted(b_w);
            if (predicted > 0 && (unsigned)predicted == filter_b) {
                m->imp_b_predicted_accepts++;
                fprintf(stderr,
                        "Z50_ISP_RESIZER_B_PREDICTED out_w=%u b=%u evidence=D hypothesis=1\n",
                        b_w, filter_b);
                b_verdict = 1;
            }
        }
        if (b_verdict < 0) {
            /* Missing evidence is not the measured 3446/492 hardware fault.
             * Block this experiment without inventing IRQs/progress/status. */
            m->isp_failure = 6;
            m->imp_b_unknown_pair = (b_w << 16) | (filter_b & 0xffff);
            m->imp_b_refusals++;
            fprintf(stderr, "Z50_ISP_RESIZER_B_UNKNOWN_PAIR out_w=%u b=%u evidence=D\n",
                    b_w, filter_b);
            return false;
        }
        if (b_verdict != 1) {
            m->isp_failure = 5;
            m->imp_b_unknown_pair = (b_w << 16) | (filter_b & 0xffff);
            m->imp_b_refusals++;
            m->isp_stalled     = true;
            m->isp_stall_word  = r[0];
            m->isp_line_count  = out_h < 8 ? out_h : 8;
            m->isp_out_ptr_a   = (m->isp_line_count * out_stride) & ~127u;
            m->isp_out_ptr_b   = m->isp_out_ptr_a;
            m->isp_status_8210 |= 0x100u;
            m->isp_status_8270 |= 0x10u;
            m->isp_status_82f4 |= 0x200u;
            m->isp_active_out_rows = 0;
            fprintf(stderr,
                    "Z50_ISP_RESIZER_B_%s out_w=%u b=%u step=%u/%u lines=%u bytes=%u status_8210=0x%x hypothesis=1\n",
                    b_verdict == 0 ? "REFUSED_CAMERA_STALL" : "UNKNOWN_PAIR",
                    out_w, filter_b, step_num, step_den,
                    m->isp_line_count, m->isp_out_ptr_a, m->isp_status_8210);
            return false;
        }
    }

    uint32_t raw_h = (m->raw_win_wh >> 16) & 0xffff;
    if (!raw_h) {
        raw_h = in_h;
    }
    uint32_t effective_in_rows = raw_h < in_h ? raw_h : in_h;
    /* A missing sensor row is a blank sample; addressing outside the RAW
     * transaction is a different error and must never complete the frame. */
    if ((uint64_t)(out_h - 1) * step_num / step_den >= effective_in_rows) {
        m->isp_failure = 4;
        m->isp_stalled = true;
        m->isp_line_count = 0;
        return false;
    }
    uint32_t active_sensor_rows = m->sensor_active_rows;
    if (active_sensor_rows > effective_in_rows) {
        active_sensor_rows = effective_in_rows;
    }

    /* Extract polyphase filter coefficients for Bayer parities 0 and 1 if present */
    uint8_t coef0[24], coef1[24];
    uint8_t tc0[8], tc1[8];
    for (unsigned i = 0; i < 2; i++) {
        uint32_t w0 = r[(0x20069e84 - 0x20069d00) / 4 + i];
        uint32_t w1 = r[(0x20069eac - 0x20069d00) / 4 + i];
        for (unsigned b = 0; b < 4; b++) {
            tc0[i * 4 + b] = (uint8_t)((w0 >> (8 * b)) & 0xff);
            tc1[i * 4 + b] = (uint8_t)((w1 >> (8 * b)) & 0xff);
        }
    }
    for (unsigned i = 0; i < 6; i++) {
        uint32_t w0 = r[(0x20069e94 - 0x20069d00) / 4 + i];
        uint32_t w1 = r[(0x20069ebc - 0x20069d00) / 4 + i];
        for (unsigned b = 0; b < 4; b++) {
            coef0[i * 4 + b] = (uint8_t)((w0 >> (8 * b)) & 0xff);
            coef1[i * 4 + b] = (uint8_t)((w1 >> (8 * b)) & 0xff);
        }
    }
    unsigned phases = step_den / ((step_den & 1) ? 1 : 2);
    uint32_t active_out = 0;
    for (uint32_t y = 0; y < out_h; y++) {
        uint32_t src_y = (y * (uint32_t)step_num) / step_den;
        bool row_has_scene = src_y < active_sensor_rows;
        if (row_has_scene) { active_out = y + 1; }
        uint8_t *dst = resizer_out + (size_t)y * out_stride;
        /* S163 (audit S131 7.1 C): clear only the hardware write footprint of the
         * row (out_w RAW12 samples); bytes up to out_stride keep their old value. */
        memset(dst, 0, (out_w * 12u + 7u) / 8u);
        if (!row_has_scene) { continue; }
        unsigned parity = y & 1, phase = (y / 2) % phases;
        const uint8_t *tc = parity ? tc1 : tc0;
        const uint8_t *coef = parity ? coef1 : coef0;
        unsigned offset = 0;
        for (unsigned p = 0; p < phase; p++) { offset += tc[p]; }
        for (unsigned x = 0; x < out_w; x++) {
            uint32_t acc = 0;
            for (unsigned t = 0; t < tc[phase]; t++) {
                /* Tap alignment is a functional hypothesis, not bit-accurate
                 * calibration. Zero extension preserves valid edge contributions. */
                uint32_t ty = (src_y & ~1u) + parity + 2 * t;
                if (ty >= in_h) {
                    ty = in_h - 1;
                    if ((ty & 1) != parity && ty) { ty--; }
                }
                if (ty >= active_sensor_rows || ty >= in_h) { continue; }
                const uint8_t *q = raw_in + (size_t)ty * raw_stride;
                unsigned pix = has_horizontal ?
                    z50_v9_horizontal_pixel(q, in_w, x, hnum, hden, &horizontal[x & 1]) :
                    ((unsigned)q[2*x] | ((unsigned)q[2*x+1] << 8)) & 0xfff;
                acc += pix * coef[offset + t];
            }
            unsigned pix = (acc + 64) >> 7;
            if (pix > 4095) { pix = 4095; }
            /* Little-endian contiguous 12-bit sample hypothesis. */
            unsigned byte = (x * 12) / 8;
            unsigned shift = (x & 1) * 4;
            dst[byte] |= (uint8_t)(pix << shift);
            dst[byte + 1] |= (uint8_t)(pix >> (8 - shift));
        }
    }

    m->isp_stalled          = false;
    m->isp_failure          = 0;
    m->isp_line_count       = out_h;
    m->isp_out_ptr_a        = out_h * out_stride;
    m->isp_out_ptr_b        = out_h * out_stride;
    m->isp_active_out_rows  = active_out;
    m->isp_frames_processed++;
    fprintf(stderr,
            "Z50_ISP_RESIZER_FRAME frame=%u in=%ux%u out=%ux%u step=%u/%u a=%u b=%u active_in=%u active_out=%u/%u bytes=%u hypothesis=1\n",
            m->isp_frames_processed, in_w, in_h, out_w, out_h,
            step_num, step_den, filter_a, filter_b,
            active_sensor_rows, active_out, out_h, m->isp_out_ptr_a);
    return true;
}

/* ============================================================================
 * T5: H.264 Codec Model (0x24070000..0x2407ffff)
 * ============================================================================ */

/* T9 finish-chain helpers (defined below; armed from the encoder setup). */
static inline void z50_v6_finish_start(Z50V6Models *m);
static inline void z50_v6_finish_frame(Z50V6Models *m);
static inline void z50_v6_finish_stop(Z50V6Models *m);
static inline const char *z50_v6_finish_state_name(const Z50V6Models *m);


/* Codec register protocol and DMA destination are not established. The v8
 * byte generator was not H.264 and its successful completion/IRQ was fabricated.
 * Keep opt-in readback for investigation; never assert encoded data or completion. */
static inline size_t z50_v6_h264_synthesize_access_unit(uint8_t *dst, size_t cap,
                                                        uint16_t width, uint16_t height,
                                                        uint32_t frame_index,
                                                        uint16_t active_lines_ratio_permille)
{
    (void)dst; (void)cap; (void)width; (void)height;
    (void)frame_index; (void)active_lines_ratio_permille;
    return 0;
}

static inline bool z50_v6_h264_access(Z50V6Models *m, uint32_t addr, unsigned size,
                                      bool write, uint64_t *value, bool *raise_irq)
{
    if (raise_irq) { *raise_irq = false; }
    if (!m->h264_model || addr < 0x24070000 || addr >= 0x24080000 ||
        size != 4 || (addr & 3) || (addr >= 0x24074000 && addr < 0x24074800)) {
        return false;
    }
    unsigned index = (addr - 0x24070000) / 4;
    if (write) {
        m->h264_regs[index] = (uint32_t)*value;
        fprintf(stderr, "Z50_H264_UNMODELED addr=0x%08x value=0x%08x encoded=0 hypothesis=1\n",
                addr, (uint32_t)*value);
        /* TZ-S109 Э5: the coded-geometry register (0x24070e00 = 0x8000|W) is
         * written by the native encoder setup, i.e. when recording starts.
         * Arm the finish chain there; frames are counted by the resizer
         * transport, stop by the frame-stream teardown. */
        if (addr == 0x24070e00 && (*value & 0x8000u)) {
            z50_v6_finish_start(m);
            fprintf(stderr, "Z50_FINISH_CHAIN event=start coded_w=%u state=%s\n",
                    (unsigned)(*value & 0x7fffu), z50_v6_finish_state_name(m));
        }
    } else {
        *value = (addr == 0x240704f0 || addr == 0x240704f4) ? 0 : m->h264_regs[index];
    }
    return true;
}

/* ============================================================================
 * T8: IMP0/IMP1 Image Processor Units (0x20380000 + n*0x40000)
 *
 * Live-USB evidence (S70R working 4K, S71/S72 stalled, S76 snapshot):
 *   +0x08/+0x0c/+0x10  enables, written 1 by init, cleared on release
 *   +0x18              active-channel mask (S82 control); not a frame counter
 *   +0x20              written 0x3fffbfff by the dual-mode setup (0x1011102e
 *                      path); IMP1 stays unconfigured outside dual 4K record
 *   +0x48              (W<<16)|H, e.g. 0xfa008dc = 4000x2268, 0xd7608dc =
 *                      3446x2268, 0x74a0422 = 1866x1058
 *   +0xb4              per-mode flags (0x1d1f 4K, 0x553f/0x55ff FHD)
 *   +0xbc              tile count (6 for 4000 dual, 4 for 3446, 2 FHD)
 *   +0xc0              overlap 0x28; tile geometry: W = first + mid*(n-2) +
 *                      last - 2*overlap*(n-1) (native split 0x100bc20a)
 *   +0xc4/+0xc8/+0xcc  first/mid/last tile width
 *   +0x30c             input stride (6000 4K, 5184 at 3446, 2112 preview)
 *   +0x218..+0x234,+0x320..+0x32c  slot address groups
 *   +0x350/+0x354      current read addresses (engine-updated)
 *   +0x360             progress: lines<<16 | current tile width
 *   +0x368..+0x3e0     output rings/write cursors (engine-rotated)
 *   dual mode seen as 0x203800d0 = 1 (S67/S76 dumps)
 * Frame completion ORs done bits 0x14a0000 into capture IRQ group 1
 * (S70R/S76 ISR chain). The hardware ERROR path (group-1 interrupt without
 * done bits -> driver 0x100e17e4 releases both IMPs) is deliberately NOT
 * modeled. S88 rectangle validation reports a model diagnostic, not IRQ 0x2000.
 * ============================================================================ */

static inline unsigned z50_v6_imp_index(uint32_t addr)
{
    return (addr - Z50_IMP_BASE) / Z50_IMP_STRIDE;
}

static inline bool z50_v6_imp_access(Z50V6Models *m, uint32_t addr, unsigned size,
                                     bool write, uint64_t *value)
{
    if (!m->imp_model || size != 4 || (addr & 3)) { return false; }
    if (addr < Z50_IMP_BASE || addr >= Z50_IMP_BASE + Z50_IMP_UNITS * Z50_IMP_STRIDE) { return false; }
    unsigned unit = z50_v6_imp_index(addr);
    unsigned index = (addr - Z50_IMP_BASE - unit * Z50_IMP_STRIDE) / 4;
    if (index >= Z50_IMP_REGS) { return false; }
    if (write) {
        m->imp[unit].regs[index] = (uint32_t)*value;
    } else {
        *value = m->imp[unit].regs[index];
    }
    return true;
}

/* Geometric contract, independent of width, tile count, stride or build.
 * 0 = incomplete, 1 = fits, -1 = output rectangle exceeds input.
 * Camera S87/S88 and native 0x10111910 establish +0x400/+0x40c.
 * This checks configuration only: it does not transform pixels or deliver IRQs. */
static inline int z50_v6_imp_rectangle_contract(const Z50V6Models *m, unsigned unit)
{
    if (!m->imp_model || unit >= Z50_IMP_UNITS) { return 0; }
    const uint32_t *r = m->imp[unit].regs;
    unsigned iw = r[0x48 / 4] >> 16, ih = r[0x48 / 4] & 0xffff;
    unsigned x = r[0x40c / 4] & 0xffff, w = r[0x40c / 4] >> 16;
    unsigned y = r[0x400 / 4] >> 16, h = r[0x400 / 4] & 0xffff;
    if (!iw || !ih || !w || !h) { return 0; }
    return x + w <= iw && y + h <= ih ? 1 : -1;
}

static inline uint32_t z50_v6_imp_error_flag(const Z50V6Models *m);

static inline uint32_t z50_v6_imp_frame(Z50V6Models *m, unsigned unit)
{
    if (!m->imp_model || !m->imp_completion_bridge || unit >= Z50_IMP_UNITS) { return 0; }
    /* The explicit completion experiment must not contradict the captured
     * failing configuration. Do not synthesize an unknown hardware IRQ word. */
    if (z50_v6_imp_rectangle_contract(m, unit) != 1) { return 0; }
    uint32_t *r = m->imp[unit].regs;
    uint32_t size_word = r[0x48 / 4];
    unsigned height = size_word & 0xffff;
    unsigned tiles = r[0xbc / 4];
    unsigned last_tile = r[0xcc / 4] & 0xffff;
    /* Same release-state contract as the S71 dump: an unconfigured unit
     * (size or tiles zero) must not report progress or done bits. */
    if (!(size_word >> 16) || !height || !tiles || tiles > 255 ||
        !(r[0x08 / 4] & r[0x0c / 4] & r[0x10 / 4] & 1u)) { return 0; }
    /* Tile identity from native split 0x100bc20a: the configured widths must
     * tile the frame exactly (session package corroboration of the S72
     * refutation: forcing 6 tiles at 3446 still failed on camera). */
    unsigned overlap = r[0xc0 / 4];
    unsigned first = r[0xc4 / 4] & 0xffff, mid = r[0xc8 / 4] & 0xffff;
    if (tiles == 1) {
        if (first != (size_word >> 16)) { return 0; }
    } else if ((int64_t)first + (int64_t)mid * (tiles - 2) + last_tile
               - 2 * (int64_t)overlap * (tiles - 1) != (size_word >> 16)) {
        return 0;
    }
    /* +0x18 is the active-channel mask (S82 control), not a frame count. */
    r[0x18 / 4] = 0;
    r[0x360 / 4] = (height << 16) | (last_tile & 0xffff);
    m->imp[unit].frames_completed++;
    fprintf(stderr,
            "Z50_IMP_FRAME unit=%u size=0x%08x tiles=%u overlap=%u stride=%u"
            " frames=%u progress=0x%08x pixels_transformed=0 evidence=C\n",
            unit, size_word, tiles, overlap, r[0x30c / 4],
            m->imp[unit].frames_completed, r[0x360 / 4]);
    return Z50_IMP_DONE_BITS;
}

/* Diagnostic service-error mask, NOT a generated interrupt or hardware status.
 * Hardware status 0x2000 was observed at frame sync; scheduling it requires
 * an actual IMP pixel/IRQ model, which remains unimplemented. */
static inline uint32_t z50_v6_imp_error_flag(const Z50V6Models *m)
{
    for (unsigned unit = 0; unit < Z50_IMP_UNITS; unit++) {
        if (z50_v6_imp_rectangle_contract(m, unit) < 0) { return 0x100u; }
    }
    return 0;
}

/* ============================================================================
 * T5b: encoder geometry bridge (TZ v10 item 3).
 * Register semantics from the static accessor sites (S58/S60 research):
 * 0x24070e00 = 0x8000 | coded_width; 0x24070c80 = macroblock count
 * (3328x2160 -> 208*135 = 28080, AGENTS S60). The coded size itself comes
 * from the native encoder-input descriptor (0x101271c4) fed by table
 * 0x1136b184; callers pass the descriptor values they measured. The final
 * ISP crop after IMP (S60: 3328 is a crop of the 3840-scaled picture, not a
 * rescale; source register still unknown) is NOT applied here.
 * ============================================================================ */
static inline bool z50_v6_encoder_set_geometry(Z50V6Models *m, unsigned coded_w, unsigned coded_h)
{
    if (!m->h264_model || !coded_w || !coded_h || coded_w % 16 || coded_h % 16 ||
        coded_w >= 0x8000 || coded_h > 0xffff ||
        (uint64_t)(coded_w / 16) * (coded_h / 16) > 0xffff) { return false; }
    m->h264_regs[0xe00 / 4] = 0x8000u | coded_w;
    m->h264_regs[0xc80 / 4] = (coded_w / 16) * (coded_h / 16);
    m->encoder_coded_w = coded_w;
    m->encoder_coded_h = coded_h;
    fprintf(stderr,
            "Z50_ENCODER_GEOMETRY coded=%ux%u reg_e00=0x%08x mb=%u source=caller_descriptor bitstream_encoded=0\n",
            coded_w, coded_h, m->h264_regs[0xe00 / 4], m->h264_regs[0xc80 / 4]);
    return true;
}

/* ============================================================================
 * T9: Per-frame ISP status word (Э2) and the MOV file-finish chain (Э5).
 *
 * Camera evidence, S90-r1 .. S93 (2026-11-04, docs/OPEN-GATE-STATUS-20261104):
 *   [К] Every frame brings ISP status bits 0x21, 0x8 and 0x10; bit 0x40
 *       ("bit 6") disappears from the first frame when the T2 output width is
 *       not 4000. T1 width 3446 does not affect bit 6 (S93).
 *   [К] Without bit 6 frames never complete in the three BACKEND queues:
 *       at Stop the 0x2240 notification never arrives, the embedded JPEG
 *       thumbnail job never starts (job mask 0xc18c0654 == 0x19, queued
 *       frames 422 vs 5 in the closing control), CaptureService never posts
 *       event 0x40, FUN_10256f12 never runs and the MOV stays open (state=2).
 *   [К] With width 4000 (S88 control, S97) Stop completes: 0x2240 arrives,
 *       four JPEG thumbnails are built from record frames, event 0x40 is
 *       posted and the file closes.
 * The chain is a deterministic bookkeeping model of exactly these facts.
 * It distinguishes closing from hanging; it does not encode pixels, bitstream
 * or timing, and a CLOSED verdict still is not a decoded-movie proof.
 * ============================================================================ */
#define Z50_FINISH_IDLE        0u
#define Z50_FINISH_RECORDING   1u
#define Z50_FINISH_STOPPING    2u
#define Z50_FINISH_HUNG        3u   /* recorder waits forever; MOV stays open */
#define Z50_FINISH_CLOSED      4u   /* FUN_10256f12 finalize path ran */

/* Five camera-observed sub-events must arrive for a frame stream to close:
 * 0x21 status, 0x8 status, 0x10 status, bit 6 -> FrontEnd completion, and the
 * 0x2240 stop notification. "Mask 0x1f" is this bookkeeping interpretation. */
#define Z50_FINISH_REQUIRED_MASK 0x1fu
#define Z50_FINISH_STATUS_BITS   0x07u   /* bits for the always-present statuses */
#define Z50_FINISH_BIT6          0x08u
#define Z50_FINISH_STOP_2240     0x10u
#define Z50_T2_REQUIRED_WIDTH    4000u   /* S91..S93: only 4000 keeps bit 6 */

static inline uint32_t z50_v6_isp_t2_out_width(const Z50V6Models *m)
{
    /* T2 record +0x1a -> e7c high half. e70 is T1 output/input width.
     * An unconfigured T2 stays zero: never borrow T1's width for completion. */
    return m->isp_resizer_regs[(0x20069e7c - 0x20069d00) / 4] >> 16;
}

static inline uint32_t z50_v6_isp_frame_status(const Z50V6Models *m)
{
    /* Per-frame ISP status word (Э2). Depends on the T2 output width ONLY:
     * T1 3446 must not change the verdict (camera S93), so it is not read. */
    uint32_t status = 0x21u | 0x8u | 0x10u;
    if (z50_v6_isp_t2_out_width(m) == Z50_T2_REQUIRED_WIDTH) {
        status |= 0x40u;
    }
    return status;
}

static inline void z50_v6_finish_start(Z50V6Models *m)
{
    m->finish_state = Z50_FINISH_RECORDING;
    m->finish_frames_done = 0;
    m->finish_frames_stuck = 0;
    m->finish_arrived_mask = 0;
    m->finish_thumbnails = 0;
    m->finish_event_40 = false;
    m->finish_jpeg_mask = 0;
}

static inline void z50_v6_finish_frame(Z50V6Models *m)
{
    /* One frame through the ISP while recording. The always-present statuses
     * arrive regardless; bit 6 depends on the Э2 width rule. Frames without
     * bit 6 never retire from the BACKEND queues (S91: 422 stuck in control 5). */
    if (m->finish_state != Z50_FINISH_RECORDING) {
        return;
    }
    uint32_t status = z50_v6_isp_frame_status(m);
    bool bit6 = (status & 0x40u) != 0;
    m->finish_arrived_mask |= Z50_FINISH_STATUS_BITS | (bit6 ? Z50_FINISH_BIT6 : 0);
    if (bit6) {
        m->finish_frames_done++;
    } else {
        m->finish_frames_stuck++;
    }
}

static inline void z50_v6_finish_stop(Z50V6Models *m)
{
    /* Stop pressed. Closing requires every stuck-free stream: 0x2240 is
     * delivered only when no frame is missing bit 6 (S91-S93). */
    if (m->finish_state != Z50_FINISH_RECORDING) {
        return;
    }
    m->finish_state = Z50_FINISH_STOPPING;
    if (m->finish_frames_stuck == 0 && m->finish_frames_done > 0) {
        m->finish_arrived_mask |= Z50_FINISH_STOP_2240;
        /* JPEG job runs on the queued frames: four thumbnails, then the
         * CaptureService posts event 0x40 and FUN_10256f12 closes the file. */
        m->finish_thumbnails = 4;
        m->finish_jpeg_mask = 0x00;   /* job ran and completed (job-start mask is 0x19 when it never starts) */
        m->finish_event_40 = true;
        m->finish_state = Z50_FINISH_CLOSED;
    } else {
        /* Measured hang: job mask 0x19, thumbnails never built, no 0x40. */
        m->finish_jpeg_mask = 0x19;
        m->finish_state = Z50_FINISH_HUNG;
    }
}

static inline const char *z50_v6_finish_state_name(const Z50V6Models *m)
{
    switch (m->finish_state) {
    case Z50_FINISH_RECORDING: return "recording";
    case Z50_FINISH_STOPPING:  return "stopping";
    case Z50_FINISH_HUNG:      return "hung_open_file";
    case Z50_FINISH_CLOSED:    return "closed";
    default:                   return "idle";
    }
}

/* ============================================================================
 * Э3 (TZ-S109): IMP frame-sync status word 0x2000 (S78..S88 camera series).
 *
 * Camera facts:
 *   [К] Working 4K (stock, IMP input 4000x2268, rectangle x10 y14 w3980
 *       h2240): every tile column ends with status 0x8 and the frame sync
 *       reports 0xa (0x8 | frame-done 0x2).
 *   [К] S78..S87 (rectangles wider than the input, e.g. stock w3980 at
 *       input width 3968/3440): all tile columns still end 0x8, but the
 *       frame sync REPLACES the done word with 0x2000 (+0xa4 = 2) and the
 *       channel mask +0x18 never clears -- hang.
 *   [К] S88 shrank the output rectangle: 0x2000 is gone even at width
 *       3968. The measured constraint is "the rectangle fits into (W-20)":
 *       w3980 <= 4000-20 holds in stock and w3980 > 3968-20 fails.
 * This models the OBSERVED status word only; it schedules no interrupt and
 * does not explain the hardware mechanism behind bit 13.
 * ============================================================================ */
#define Z50_IMP_SYNC_WORKING   0x0au   /* column-done 0x8 | frame-done 0x2 */
#define Z50_IMP_SYNC_RECT_FAIL 0x2000u
#define Z50_IMP_RECT_MARGIN    20u

static inline int z50_v6_imp_rectangle_fits(const Z50V6Models *m, unsigned unit)
{
    /* Rectangle must fit into (input - 20) in BOTH axes (camera S88; the
     * stock rectangle sits exactly at the width boundary: 3980 = 4000-20). */
    if (!m->imp_model || unit >= Z50_IMP_UNITS) { return 0; }
    const uint32_t *r = m->imp[unit].regs;
    unsigned iw = r[0x48 / 4] >> 16, ih = r[0x48 / 4] & 0xffff;
    unsigned x = r[0x40c / 4] & 0xffff, w = r[0x40c / 4] >> 16;
    unsigned y = r[0x400 / 4] >> 16, h = r[0x400 / 4] & 0xffff;
    if (!iw || !ih || !w || !h) { return 0; }
    return w <= iw - Z50_IMP_RECT_MARGIN && h <= ih - Z50_IMP_RECT_MARGIN &&
           x + w <= iw && y + h <= ih;
}

static inline uint32_t z50_v6_imp_sync_status(const Z50V6Models *m, unsigned unit)
{
    if (!m->imp_model || unit >= Z50_IMP_UNITS) { return 0; }
    const uint32_t *r = m->imp[unit].regs;
    if (!(r[0x48 / 4])) { return 0; }              /* unconfigured: no word */
    return z50_v6_imp_rectangle_fits(m, unit) ? Z50_IMP_SYNC_WORKING
                                              : Z50_IMP_SYNC_RECT_FAIL;
}

/* ============================================================================
 * Э4 (TZ-S109): resizer b window, phase limit and the 3728-row input extent.
 *
 * Camera facts:
 *   [К] b window at out width 3446: b 738 and 1392 produce full frames;
 *       b 492 (stock) and 2708 stall the resizer after 8 lines (S63..S72,
 *       S73, S84-era sweep). At 4000: b 280/492/506 all work (S45, stock,
 *       S88). Values strictly between measured bounds are interpolations.
 *   [К] Vertical T2 phases: 1, 3, 4 and 5 work; 7 fails (S53 blue artifacts
 *       and hang) -- already enforced by z50_v6_isp_parity_bank_valid.
 *   [К] Input extent: the resizer must not read beyond the last sensor row
 *       (3728). S52/S55 (5/3, out 2236) and S53 (23/14) fail; S54 (13/8,
 *       out 2268, consumed 3686) works. Camera-consumed rows are
 *       ceil(out_h*num/den) rounded up with the tap overhang: we model the
 *       bound conservatively as ceil(out_h*num/den) + max_taps - 1.
 * ============================================================================ */
#define Z50_SENSOR_MAX_ROWS 3728u

static inline int z50_v6_isp_b_window(unsigned out_w, unsigned filter_b, bool *interior)
{
    /* Camera-measured acceptance windows; -1 unknown width, 1 accepted,
     * 0 refused. Interior points carry *interior = true (hypothesis). */
    if (interior) { *interior = false; }
    if (out_w == 4000) {
        if (filter_b >= 280 && filter_b <= 506) {
            if (interior) { *interior = !(filter_b == 280 || filter_b == 492 || filter_b == 506); }
            return 1;   /* S45 / stock / S88 camera-verified endpoints */
        }
        return 0;
    }
    if (out_w == 3446) {
        if (filter_b >= 738 && filter_b <= 1392) {
            if (interior) { *interior = !(filter_b == 738 || filter_b == 1392); }
            return 1;   /* S73..S76 / S84-era sweep camera-verified endpoints */
        }
        return 0;       /* 492 and 2708 measured as 8-line stalls */
    }
    return -1;
}

static inline bool z50_v6_isp_phase_count_valid(unsigned phases)
{
    /* Camera: 1, 3, 4, 5 accepted; 7 (S53) fails. 2 never observed. */
    return phases == 1 || phases == 3 || phases == 4 || phases == 5;
}

static inline bool z50_v6_isp_vertical_extent_ok(unsigned out_h, unsigned num,
                                                 unsigned den, unsigned max_taps,
                                                 unsigned sensor_rows, unsigned *consumed)
{
    /* Conservative bound: last input row touched =
     * ceil(out_h*num/den) + max_taps - 1 (S54 anchor: 3686 + 3 - 1 = 3688). */
    if (!out_h || !num || !den || !max_taps) { return false; }
    unsigned rows = (unsigned)(((uint64_t)out_h * num + den - 1) / den) + max_taps - 1;
    if (consumed) { *consumed = rows; }
    return rows <= sensor_rows;
}



/* ============================================================================
 * T10 (S110 ЭМ-1): 0x2016 multi-channel input block + sibling 0x2017f800.
 *
 * Firmware protocol (verified statically by Ghidra export + capstone, Z50
 * C2.60; both tools agree, S110 session):
 *   - Driver module 0x10268e78..0x1026ab00, manager struct at 0xc1801500,
 *     7 channel slots at [[mgr+0x10]+n*4]. acquire(n)=FUN_10268e30 powers the
 *     block ON when the first slot is taken (GPIO pair FUN_101d9250([mgr+4],
 *     0x11) and (...,0x2002000d); bits 17/13 of the 0x042811/12 GPIO block),
 *     release(n)=FUN_10268ddc powers it OFF when the last slot is freed.
 *   - Poll FUN_10269302: acquire(2), read byte 0x2016c010, release(2),
 *     returns bit 1 (lsls #0x1e). FUN_10269342: acquire(3), maps bits 4..7
 *     of the same byte to flags 1/2/4/8 (input lines).
 *   - ISR 0x10268efc: reads 0x2016c010 (pool 0x10269200 = 0x2016c014, -4),
 *     writes the byte BACK (ACK), and if bit 1 is set drains 8 bytes from
 *     0x2017f880..0x2017f89c into a 0x80-byte ring.
 *   - The firmware NEVER writes 0x2016c010 as data (all 24 refs are reads;
 *     the only write is the ISR ACK). The byte is hardware-only.
 *   - IRQ group regs 0x20160400 (status; a 32-bit read crashed USB+camera
 *     S86 [К]), 0x20160404/08/18/1c and 0x2016201c (enable+ACK RMW by
 *     FUN_1026a8ca/0x1026a8f2). Transfer regs 0x2016c080..c098 written by
 *     FUN_102693b8 (0x2016c098 = 0x10 trigger). Config bank c0a4..c0cc.
 *
 * NOTHING about the byte semantics is camera-verified: the block was never
 * read on hardware (0x20160400 is unsafe, S86 [К]). This model is opt-in
 * (Z50_2016_MODEL=1, never implied by Z50_V6_ALL_MODELS) and every
 * ready-transition logs Z50_2016_HYPOTHESIS so no run can present the bit
 * as established fact. Bits 4..7 default to 0 (upstream z6/z30 hypothesis
 * "all-low external inputs").
 * ============================================================================ */
#define Z50_2016_STATUS_BYTE 0x2016c010u
#define Z50_2016_TRIGGER_REG 0x2016c098u
#define Z50_2016_READY_BIT   0x02u

static inline uint8_t *z50_v6_input2016_bank(Z50V6Models *m, uint32_t addr, unsigned *off,
                                             unsigned *bank_size)
{
    if (addr >= 0x2016c000 && addr < 0x2016d000) { *off = addr - 0x2016c000; *bank_size = 0x1000; return m->in2016_chan; }
    if (addr >= 0x20160400 && addr < 0x20160420) { *off = addr - 0x20160400; *bank_size = 0x20; return m->in2016_irq1; }
    if (addr >= 0x20160420 && addr < 0x20160440) { *off = addr - 0x20160420; *bank_size = 0x20; return m->in2016_irq1b; }
    if (addr >= 0x201605c0 && addr < 0x201605e0) { *off = addr - 0x201605c0; *bank_size = 0x20; return m->in2016_mcause_bank; }
    if (addr >= 0x20162000 && addr < 0x20162020) { *off = addr - 0x20162000; *bank_size = 0x20; return m->in2016_irq2; }
    if (addr >= 0x2017f800 && addr < 0x2017f900) { *off = addr - 0x2017f800; *bank_size = 0x100; return m->in2016_sibling; }
    if (addr >= 0x20170000 && addr < 0x20170100) { *off = addr - 0x20170000; *bank_size = 0x100; return m->in2016_ctl7; }
    return NULL;
}

/* FUN_10269176 transfer-done poll (disasm-verified): the driver clears
 * 0x2016c0a8 with a zero write, then reads it up to 0x1000 times; a nonzero
 * read means success. The model answers 1 after done_reads_target polls.
 * S110 run 3 showed the SAME write-then-poll-nonzero pattern on the sibling
 * command register 0x2017f824 (write 0x10269160, poll 0x10269166, 47 polls),
 * so the mechanism is generalized over both driver-verified ack registers. */
#define Z50_2016_DONE_BYTE 0x2016c0a8u
#define Z50_2016_ACK_BYTE2 0x2017f824u

/* S111 Ф1/Ф2 delivery chain (all [HYPOTHESIS], static evidence only).
 * LIVE trigger (observed in lv-step39/42 runs): FUN_10269708 sets
 * 0x2017f810 |= 0x20 then waits flag 0xc1d36c40 for event 0x10 (TMO 100).
 * Hardware raises master cause 0x201605c0 bit 2 (word) and sub-status
 * 0x20160414 bit 1 (byte); dispatcher 0x10268fd2 (INTID 0x84) sees cause
 * bit 2, ISR 0x10268efc sees sub bit 1 and sets event flag value 0x10
 * (unarmed path; the armed path appends byte 0x2017f80c into the ring at
 * 0xc1d36c4c instead). The 0x80-byte result is later copied FROM that ring
 * (FUN_1026a2dc). STATIC trigger (dead code in this image — no callers, no
 * pointer): FUN_102696b6 writes 0x11 to 0x2017f850 and waits event 1, which
 * the ISR sets from sub bit 2; response bytes 0x2017f8c0/f8c4. The
 * dispatcher/ISR pair never writes an ACK back to these registers (Ghidra),
 * so the model self-clears the latches on the SECOND read after each assert
 * — bounded at two IRQ deliveries per command, no live-locked line. */
#define Z50_2016_SIBLING_CMD  0x2017f850u
#define Z50_2016_SIBLING_GO   0x2017f810u
#define Z50_2016_GO_CMD_BIT   0x20u
#define Z50_2016_MCAUSE_REG   0x201605c0u
#define Z50_2016_SUB_REG      0x20160414u
#define Z50_2016_CAUSE_BIT    0x04u
#define Z50_2016_SUB_CMD_BIT  0x02u   /* event 0x10 (live FUN_10269708 path) */
#define Z50_2016_RESP0_ADDR   0x2017f8c0u
#define Z50_2016_RESP1_ADDR   0x2017f8c4u

static inline int z50_v6_input2016_irq_level(Z50V6Models *m)
{
    if (!m->input2016_model || !m->in2016_irq_id) { return -1; }
    return m->in2016_irq_level ? 1 : 0;
}

static inline void z50_v6_input2016_cause_update(Z50V6Models *m, const char *why)
{
    bool level = (m->in2016_mcause_bank[0] & Z50_2016_CAUSE_BIT) != 0;
    if (level != m->in2016_irq_level) {
        m->in2016_irq_level = level;
        fprintf(stderr, "Z50_2016_HYPOTHESIS event=irq_%s intid=%u level=%u "
                "cause=0x%02x sub=0x%02x note=latch_semantics_unverified\n",
                why, m->in2016_irq_id, level ? 1u : 0u,
                m->in2016_mcause_bank[0], m->in2016_irq1[0x14]);
    }
}

static inline bool z50_v6_input2016_is_ack_reg(uint32_t a)
{
    return a == Z50_2016_DONE_BYTE || a == Z50_2016_ACK_BYTE2;
}

static inline bool z50_v6_input2016_access(Z50V6Models *m, uint32_t addr, unsigned size,
                                           bool write, uint64_t *value)
{
    if (!m->input2016_model) { return false; }
    unsigned off, bank_size;
    uint8_t *bank = z50_v6_input2016_bank(m, addr, &off, &bank_size);
    if (!bank || size == 0 || size > 4 || off + size > bank_size) { return false; }
    if (m->in2016_access_logs < 64) {
        m->in2016_access_logs++;
        fprintf(stderr, "Z50_2016_ACCESS %c addr=0x%08x size=%u value=0x%08" PRIx64 "\n",
                write ? 'W' : 'R', addr, size, write ? *value : 0);
    }
    if (write) {
        for (unsigned i = 0; i < size; i++) { bank[off + i] = (uint8_t)(*value >> (8 * i)); }
        if (m->in2016_irq_id && (addr == Z50_2016_SIBLING_CMD ||
                                 (addr == Z50_2016_SIBLING_GO &&
                                  ((uint8_t)*value & Z50_2016_GO_CMD_BIT)))) {
            /* Command written — arm the [HYPOTHESIS] completion. LIVE path:
             * FUN_10269708 f810 |= 0x20 -> event 0x10 (sub bit 1). STATIC
             * path: FUN_102696b6 0x11 -> f850 -> event 1 (sub bit 2).
             * Cause/sub/response bytes are all synthetic; the IRQ line itself
             * rises via the device layer (z50_2016_irq_update). */
            uint8_t sub_bit = (addr == Z50_2016_SIBLING_CMD)
                              ? Z50_2016_CAUSE_BIT : Z50_2016_SUB_CMD_BIT;
            m->in2016_irq_asserts++;
            m->in2016_mcause_bank[0] |= Z50_2016_CAUSE_BIT;
            m->in2016_irq1[0x14] |= sub_bit;
            if (addr == Z50_2016_SIBLING_CMD) {
                m->in2016_sibling[0xc0] = m->in2016_resp0;
                m->in2016_sibling[0xc4] = m->in2016_resp1;
            }
            m->in2016_mcause_reads = 0;
            m->in2016_sub_reads = 0;
            if (!m->in2016_irq_level) {
                m->in2016_irq_level = true;
                fprintf(stderr, "Z50_2016_HYPOTHESIS event=irq_assert intid=%u "
                        "cause_bit=2 sub_bit=%u resp=0x%02x,0x%02x "
                        "note=line_and_response_synthetic [SYNTHETIC]\n",
                        m->in2016_irq_id,
                        sub_bit == Z50_2016_CAUSE_BIT ? 2 : 1,
                        m->in2016_resp0, m->in2016_resp1);
            }
        }
        if (m->in2016_irq_id && size == 1 &&
            (addr == Z50_2016_MCAUSE_REG || addr == Z50_2016_SUB_REG)) {
            /* Write-back ACK [HYPOTHESIS]: writing 1s clears those latches. */
            uint8_t *latch = (addr == Z50_2016_MCAUSE_REG)
                             ? &m->in2016_mcause_bank[0] : &m->in2016_irq1[0x14];
            *latch &= (uint8_t)~(*value);
            z50_v6_input2016_cause_update(m, "ack_write");
        }
        if (size == 1 && z50_v6_input2016_is_ack_reg(addr)) {
            m->in2016_done_pending = true;
            m->in2016_done_reads = 0;
            m->in2016_done_addr = addr;
        }
        if (addr == Z50_2016_STATUS_BYTE && size == 1) {
            /* ISR write-back ACK: writing the byte clears its set bits. */
            uint8_t ack = (uint8_t)*value;
            if (ack & Z50_2016_READY_BIT && m->in2016_ready) {
                m->in2016_ready = false;
                fprintf(stderr, "Z50_2016_HYPOTHESIS event=ack_clears_bit1 "
                        "note=data_source_unmodeled_bit_will_stay_low\n");
            }
        }
        if (m->in2016_hypothesis == 't' && addr == Z50_2016_TRIGGER_REG) {
            /* [HYPOTHESIS 'transfer']: the block raises bit 1 once a transfer
             * is triggered via 0x2016c098 (FUN_102693b8 writes 0x10 there). */
            if (!m->in2016_ready) {
                m->in2016_ready = true;
                fprintf(stderr, "Z50_2016_HYPOTHESIS event=ready_after_trigger "
                        "addr=0x%08x value=0x%08" PRIx64 " note=unverified\n",
                        addr, *value);
            }
        }
        return true;
    }
    /* read */
    uint64_t v = 0;
    for (unsigned i = 0; i < size; i++) { v |= (uint64_t)bank[off + i] << (8 * i); }
    if (m->in2016_irq_id && addr == Z50_2016_MCAUSE_REG) {
        /* Dispatcher read: deliver the cause on the first read, self-clear on
         * the second (no firmware ACK exists for this register pair). */
        m->in2016_mcause_reads++;
        if (m->in2016_mcause_reads >= 2 && (m->in2016_mcause_bank[0] & Z50_2016_CAUSE_BIT)) {
            m->in2016_mcause_bank[0] &= (uint8_t)~Z50_2016_CAUSE_BIT;
            z50_v6_input2016_cause_update(m, "guard_mcause_reads");
        }
    }
    if (m->in2016_irq_id && addr == Z50_2016_SUB_REG) {
        m->in2016_sub_reads++;
        if (m->in2016_sub_reads >= 2 && (m->in2016_irq1[0x14] & 0x06)) {
            m->in2016_irq1[0x14] &= (uint8_t)~0x06;
            z50_v6_input2016_cause_update(m, "guard_sub_reads");
        }
    }
    if (size == 1 && m->in2016_done_pending && addr == m->in2016_done_addr) {
        m->in2016_done_reads++;
        if (m->in2016_done_reads >= m->in2016_done_reads_target) {
            m->in2016_done_pending = false;
            bank[off] = 1;
            v = 1;
            fprintf(stderr, "Z50_2016_HYPOTHESIS event=ack_reg_done addr=0x%08x n=%u "
                    "note=command_done_semantics_unverified\n",
                    addr, m->in2016_done_reads);
        }
    }
    if (addr == Z50_2016_STATUS_BYTE && size == 1) {
        m->in2016_status_reads++;
        if (m->in2016_hypothesis == 'p' && !m->in2016_ready_fired &&
            m->in2016_status_reads >= m->in2016_ready_reads) {
            /* [HYPOTHESIS 'power']: the driver takes channel slots (which
             * powers the block on via the GPIO pair) immediately before the
             * first poll, so "bit 1 = ready after power-on" is modeled as
             * a ONE-SHOT at the Nth status read: after an ISR ACK the bit
             * stays low (no data source is modeled). Unverified on hardware. */
            m->in2016_ready = true;
            m->in2016_ready_fired = true;
            fprintf(stderr, "Z50_2016_HYPOTHESIS event=ready_after_reads n=%u "
                    "note=bit1_semantics_unverified one_shot=1\n", m->in2016_status_reads);
        }
        v = (v & ~(uint64_t)(Z50_2016_READY_BIT | 0xf0u)) |
            (m->in2016_ready ? Z50_2016_READY_BIT : 0) |
            ((uint64_t)(m->in2016_input_lines & 0xf) << 4);
    }
    *value = v;
    return true;
}


/* ============================================================================
 * T6: GUI 2D Fill Engine (0x20070000..0x20070033)
 * ============================================================================ */

/* GUI/BSS fill uses z50_fill_access in generated nikon-z50-display.c,
 * including bounded physical DMA writes, completion status and IRQ103. */

#endif /* NIKON_Z50_V6_MODELS_H */
