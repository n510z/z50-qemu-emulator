# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded native-stage laboratory for TZ v6 Section 5 (S13..S45).

Every firmware build (S13, S24, S33, S34, S35, S37, S40, S42, S43-diag, S44, S45)
is evaluated by loading its ARM Thumb-2 firmware binary and executing the
firmware's own native code and ROM tables (readout selector 0x1010160a,
coordinate helpers 0x1017fc28/0x1017fc94/0x1017fd1c, sensor request/column/mode
0x1011e0cc/0x1011b8e6/0x119a9f2e, sensor setting block selector 0x1011b69a,
TG register writer 0x100d97bc, RAW window writer 0x101159d8 including the S37
trampoline when present in the binary, ISP T1/T2 resizer records 0x1136c414..
0x1136e564 via 0x10115636 & 0x10115704, and buffer builders 0x10126074 &
0x10125b50).

All MMIO writes performed by the firmware are forwarded into the compiled C
device models (emulator/qemu/nikon-z50-v6-models.h), which then run the sensor
channel-8 model, TG/RAW Bayer generator, and ISP vertical polyphase resizer on
the firmware-written registers.

Scope limits: this does not boot the camera, run a recorder, or observe a MOV.
Sensor packets and RAW configuration remain explicit input fixtures. Native
stage results cannot establish capture cadence, video colour, or field of view.

Evidence constraints:
  - Never reads hardware-evidence/ or reports/ as expected outcomes.
  - Never branches on step name (S13..S45) in evaluate_firmware().
"""
import argparse
import atexit
import binascii
import ctypes
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
from host_gcc import gcc_command
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'emulator'))

BASE = 0x10020000
RAM = 0x50000000  # mapped scratch arena in tools/z50_native.py, never firmware BSS
SENSOR_MODES_PATH = ROOT / 'emulator/hardware-inputs/sensor-modes-s22.json'
SENSOR_WINDOW_PATH = ROOT / 'emulator/hardware-inputs/sensor-reg-window-s48.json'
V6_HEADER_PATH = ROOT / 'emulator/models/nikon-z50-v6-models.h'

# Firmware native entry points and ROM tables
SELECTOR = 0x1010160a
FULL_SIZE = 0x1017fc28
FULL_SIZE_S34_SITE = 0x1017fc58
OFFSET = 0x1017fc94
IMAGE_SIZE = 0x1017fd1c
TG_WRITER = 0x100d97bc
RAW_WRITER = 0x101159d8
RAW_RESUME = 0x101159e0
RAW_HOOK_PROLOGUE = bytes.fromhex('70b51446d74a4b88')
T1_WRITER = 0x10115636
T2_WRITER = 0x10115704
REQUEST_TYPE = 0x1011e0cc
REQUEST_FHD_S24_SITE = 0x1011e122
COLUMN_MAP = 0x1011b8e6
MODE_TABLE = 0x119a9f2e
MODE_ROW_STRIDE = 0x18
SETTING_BLOCK = 0x1011b69a
SETTING_TBB = 0x1011b6c0
STOCK_TBB = bytes.fromhex('090b090f111315171911')
BUFFER_0X1B = 0x10126074
BUFFER_0X22 = 0x10125b50
RESIZER_BUFFER = 0x101244aa
RESIZER_FRAME_BYTES = 0x1012464a

# ROM table addresses for T1 (0x178-byte records) and T2 (0x94-byte records)
T1_RECORDS = {0: 0x1136c414, 3: 0x1136cb6c, 4: 0x1136cce4, 8: 0x1136d14c, 9: 0x1136d2c4}
T2_RECORDS = {0: 0x1136db94, 3: 0x1136de78, 4: 0x1136df0c, 8: 0x1136e0c8, 9: 0x1136e15c}

try:
    from recording_lab import Context as UnicornContext  # noqa: E402
    from readout_geometry_lab import selector_state  # noqa: E402
    from unicorn import UC_HOOK_MEM_WRITE, UC_HOOK_MEM_INVALID  # noqa: E402
    HAS_UNICORN = True
except ImportError:
    HAS_UNICORN = False



C_WRAPPER_SOURCE = r'''
#include "nikon-z50-v6-models.h"

void *z50_v6_alloc(void) {
#ifdef _WIN32
    _putenv_s("Z50_V6_ALL_MODELS", "1");
#else
    setenv("Z50_V6_ALL_MODELS", "1", 1);
#endif
    Z50V6Models *m = (Z50V6Models *)calloc(1, sizeof(Z50V6Models));
    z50_v6_models_init(m);
    return m;
}

/* S115 П2: allocator with the resizer predicted-b acceptance armed
 * (Z50_RESIZER_B_PREDICTED=1, never implied by Z50_V6_ALL_MODELS). The env
 * route stays in the header for QEMU (single process); on Windows the DLL's
 * CRT does not see Python's os.environ, so the flag is armed here and
 * restored after init like z50_v6_alloc_2016 does. */
void *z50_v6_alloc_resizer_b_predicted(void) {
#ifdef _WIN32
    _putenv_s("Z50_V6_ALL_MODELS", "1");
    _putenv_s("Z50_RESIZER_B_PREDICTED", "1");
#else
    setenv("Z50_V6_ALL_MODELS", "1", 1);
    setenv("Z50_RESIZER_B_PREDICTED", "1", 1);
#endif
    Z50V6Models *m = (Z50V6Models *)calloc(1, sizeof(Z50V6Models));
    z50_v6_models_init(m);
#ifdef _WIN32
    _putenv_s("Z50_RESIZER_B_PREDICTED", "");
#else
    unsetenv("Z50_RESIZER_B_PREDICTED");
#endif
    return m;
}

/* S110 ЭМ-1: allocator with the T10 0x2016 model armed (Z50_2016_MODEL=1 is
 * deliberately never implied by Z50_V6_ALL_MODELS). Environment is restored
 * after init so later z50_v6_alloc() calls stay unpolluted. */void *z50_v6_alloc_2016(const char *hypothesis, unsigned ready_reads, unsigned inputs,
                        unsigned done_reads) {
    char buf[16];
#ifdef _WIN32
    _putenv_s("Z50_V6_ALL_MODELS", "1");
    _putenv_s("Z50_2016_MODEL", "1");
    _putenv_s("Z50_2016_HYPOTHESIS", hypothesis);
    sprintf(buf, "%u", ready_reads); _putenv_s("Z50_2016_READY_READS", buf);
    sprintf(buf, "%x", inputs);      _putenv_s("Z50_2016_INPUTS", buf);
    sprintf(buf, "%u", done_reads);  _putenv_s("Z50_2016_DONE_READS", buf);
#else
    setenv("Z50_V6_ALL_MODELS", "1", 1);
    setenv("Z50_2016_MODEL", "1", 1);
    setenv("Z50_2016_HYPOTHESIS", hypothesis, 1);
    sprintf(buf, "%u", ready_reads); setenv("Z50_2016_READY_READS", buf, 1);
    sprintf(buf, "%x", inputs);      setenv("Z50_2016_INPUTS", buf, 1);
    sprintf(buf, "%u", done_reads);  setenv("Z50_2016_DONE_READS", buf, 1);
#endif
    Z50V6Models *m = (Z50V6Models *)calloc(1, sizeof(Z50V6Models));
    z50_v6_models_init(m);
#ifdef _WIN32
    _putenv_s("Z50_2016_MODEL", "");
    _putenv_s("Z50_2016_HYPOTHESIS", "");
    _putenv_s("Z50_2016_READY_READS", "");
    _putenv_s("Z50_2016_INPUTS", "");
    _putenv_s("Z50_2016_DONE_READS", "");
#else
    unsetenv("Z50_2016_MODEL");
    unsetenv("Z50_2016_HYPOTHESIS");
    unsetenv("Z50_2016_READY_READS");
    unsetenv("Z50_2016_INPUTS");
    unsetenv("Z50_2016_DONE_READS");
#endif
    return m;
}

void z50_v6_free(void *p) {
    free(p);
}

void z50_v6_mmio_write(void *p, uint32_t addr, unsigned size, uint64_t val) {
    Z50V6Models *m = (Z50V6Models *)p;
    bool irq = false;
    uint64_t v = val;
    if (addr >= 0x20061200 && addr < 0x20061280 && size == 4) {
        z50_v6_tg_write(m, addr, (uint32_t)val);
        return;
    }
    if ((addr == 0x20068508 || addr == 0x2006850c || addr == 0x20068814 ||
         addr == 0x20069808 || addr == 0x2006983c ||
         (addr >= 0x20069850 && addr <= 0x2006986c)) && size == 4) {
        z50_v6_raw_reg_write(m, addr, (uint32_t)val);
        return;
    }
    if (z50_v6_input2016_access(m, addr, size, true, &v)) {
        return;
    }
    if (z50_v6_imp_access(m, addr, size, true, &v)) {
        return;
    }
    if (z50_v6_isp_resizer_access(m, addr, size, true, &v)) {
        return;
    }
    if (z50_v6_h264_access(m, addr, size, true, &v, &irq)) {
        return;
    }
}

uint32_t z50_v6_imp_frame_export(void *p, unsigned unit) {
    return z50_v6_imp_frame((Z50V6Models *)p, unit);
}

void z50_v6_imp_bridge_enable(void *p, int enabled) {
    ((Z50V6Models *)p)->imp_completion_bridge = enabled != 0;
}

int z50_v6_encoder_set_geometry_export(void *p, unsigned w, unsigned h) {
    return z50_v6_encoder_set_geometry((Z50V6Models *)p, w, h) ? 1 : 0;
}

/* S116 Я4 unit 1: load the captured 24-mode sensor table (24 x 0x50 bytes).
 * The Windows DLL CRT does not see Python's os.environ, so the path is a
 * parameter here (QEMU reads Z50_SENSOR_BLOB itself). */
int z50_v6_load_sensor_blob(void *p, const char *path) {
    Z50V6Models *m = (Z50V6Models *)p;
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    size_t got = fread(m->sensor_blob, 1, sizeof(m->sensor_blob), f);
    fclose(f);
    m->sensor_blob_loaded = (got == sizeof(m->sensor_blob));
    m->sensor_blob_match = -1;
    return m->sensor_blob_loaded;
}

/* TZ-S109 Э2/Э5: per-frame ISP status word and the MOV finish chain. */
uint32_t z50_v6_isp_frame_status_export(void *p) {
    return z50_v6_isp_frame_status((Z50V6Models *)p);
}

void z50_v6_finish_start_export(void *p) {
    z50_v6_finish_start((Z50V6Models *)p);
}

void z50_v6_finish_frame_export(void *p) {
    z50_v6_finish_frame((Z50V6Models *)p);
}

void z50_v6_finish_stop_export(void *p) {
    z50_v6_finish_stop((Z50V6Models *)p);
}

unsigned z50_v6_finish_state_export(void *p) {
    return ((Z50V6Models *)p)->finish_state;
}

uint32_t z50_v6_finish_mask_export(void *p) {
    return ((Z50V6Models *)p)->finish_arrived_mask;
}

uint32_t z50_v6_finish_counters_export(void *p, uint32_t *thumbs, uint32_t *event40,
                                       uint32_t *done, uint32_t *stuck, uint32_t *jpeg_mask) {
    Z50V6Models *m = (Z50V6Models *)p;
    *thumbs = m->finish_thumbnails;
    *event40 = m->finish_event_40 ? 1 : 0;
    *done = m->finish_frames_done;
    *stuck = m->finish_frames_stuck;
    *jpeg_mask = m->finish_jpeg_mask;
    return m->finish_arrived_mask;
}

/* TZ-S109 Э3: IMP frame-sync status word. */
uint32_t z50_v6_imp_sync_status_export(void *p, unsigned unit) {
    return z50_v6_imp_sync_status((Z50V6Models *)p, unit);
}

/* TZ-S109 Э4: b window, phase limit, vertical input extent. */
int z50_v6_isp_b_window_export(unsigned out_w, unsigned filter_b, bool *interior) {
    return z50_v6_isp_b_window(out_w, filter_b, interior);
}

int z50_v6_isp_phase_count_valid_export(unsigned phases) {
    return z50_v6_isp_phase_count_valid(phases);
}

int z50_v6_isp_vertical_extent_export(unsigned out_h, unsigned num, unsigned den,
                                      unsigned max_taps, unsigned sensor_rows,
                                      unsigned *consumed) {
    return z50_v6_isp_vertical_extent_ok(out_h, num, den, max_taps, sensor_rows, consumed);
}

uint64_t z50_v6_mmio_read(void *p, uint32_t addr, unsigned size) {
    Z50V6Models *m = (Z50V6Models *)p;
    bool irq = false;
    uint64_t v = 0;
    if (addr >= 0x20061200 && addr < 0x20061280 && size == 4) {
        return m->tg_regs[(addr - 0x20061200) / 4];
    }
    if (addr == 0x20068508) return m->raw_win_xy;
    if (addr == 0x2006850c) return m->raw_win_wh;
    if (addr == 0x20068814) return m->raw_y0_dup;
    if (z50_v6_input2016_access(m, addr, size, false, &v)) {
        return v;
    }
    if (z50_v6_imp_access(m, addr, size, false, &v)) {
        return v;
    }
    if (z50_v6_isp_resizer_access(m, addr, size, false, &v)) {
        return v;
    }
    if (z50_v6_h264_access(m, addr, size, false, &v, &irq)) {
        return v;
    }
    return 0;
}

/* S110 ЭМ-1 (T10): direct access to the 0x2016 input-block model. */
bool z50_v6_input2016_access_export(void *p, uint32_t addr, unsigned size,
                                    bool write, uint64_t val, uint64_t *out) {
    Z50V6Models *m = (Z50V6Models *)p;
    uint64_t v = val;
    bool ok = z50_v6_input2016_access(m, addr, size, write, &v);
    if (ok && out) { *out = v; }
    return ok;
}

/* S111 Ф1/Ф2: allocator with the T10 IRQ-delivery hypothesis armed
 * (Z50_2016_IRQ=<intid>; response bytes stay explicitly synthetic). */
void *z50_v6_alloc_2016_irq(const char *hypothesis, unsigned ready_reads, unsigned inputs,
                            unsigned done_reads, unsigned irq_id, unsigned resp0,
                            unsigned resp1) {
    char buf[16];
#ifdef _WIN32
    _putenv_s("Z50_V6_ALL_MODELS", "1");
    _putenv_s("Z50_2016_MODEL", "1");
    _putenv_s("Z50_2016_HYPOTHESIS", hypothesis);
    sprintf(buf, "%u", ready_reads); _putenv_s("Z50_2016_READY_READS", buf);
    sprintf(buf, "%x", inputs);      _putenv_s("Z50_2016_INPUTS", buf);
    sprintf(buf, "%u", done_reads);  _putenv_s("Z50_2016_DONE_READS", buf);
    sprintf(buf, "%u", irq_id);      _putenv_s("Z50_2016_IRQ", buf);
    sprintf(buf, "%u", resp0);       _putenv_s("Z50_2016_RESP0", buf);
    sprintf(buf, "%u", resp1);       _putenv_s("Z50_2016_RESP1", buf);
#else
    setenv("Z50_V6_ALL_MODELS", "1", 1);
    setenv("Z50_2016_MODEL", "1", 1);
    setenv("Z50_2016_HYPOTHESIS", hypothesis, 1);
    sprintf(buf, "%u", ready_reads); setenv("Z50_2016_READY_READS", buf, 1);
    sprintf(buf, "%x", inputs);      setenv("Z50_2016_INPUTS", buf, 1);
    sprintf(buf, "%u", done_reads);  setenv("Z50_2016_DONE_READS", buf, 1);
    sprintf(buf, "%u", irq_id);      setenv("Z50_2016_IRQ", buf, 1);
    sprintf(buf, "%u", resp0);       setenv("Z50_2016_RESP0", buf, 1);
    sprintf(buf, "%u", resp1);       setenv("Z50_2016_RESP1", buf, 1);
#endif
    Z50V6Models *m = (Z50V6Models *)calloc(1, sizeof(Z50V6Models));
    z50_v6_models_init(m);
#ifdef _WIN32
    _putenv_s("Z50_2016_MODEL", "");
    _putenv_s("Z50_2016_HYPOTHESIS", "");
    _putenv_s("Z50_2016_READY_READS", "");
    _putenv_s("Z50_2016_INPUTS", "");
    _putenv_s("Z50_2016_DONE_READS", "");
    _putenv_s("Z50_2016_IRQ", "");
    _putenv_s("Z50_2016_RESP0", "");
    _putenv_s("Z50_2016_RESP1", "");
#else
    unsetenv("Z50_2016_MODEL");
    unsetenv("Z50_2016_HYPOTHESIS");
    unsetenv("Z50_2016_READY_READS");
    unsetenv("Z50_2016_INPUTS");
    unsetenv("Z50_2016_DONE_READS");
    unsetenv("Z50_2016_IRQ");
    unsetenv("Z50_2016_RESP0");
    unsetenv("Z50_2016_RESP1");
#endif
    return m;
}

uint32_t z50_v6_input2016_field_export(void *p, const char *field) {
    Z50V6Models *m = (Z50V6Models *)p;
    if (!strcmp(field, "status_reads")) return m->in2016_status_reads;
    if (!strcmp(field, "ready")) return m->in2016_ready ? 1 : 0;
    if (!strcmp(field, "hypothesis")) return m->in2016_hypothesis;
    if (!strcmp(field, "ready_reads")) return m->in2016_ready_reads;
    if (!strcmp(field, "irq_id")) return m->in2016_irq_id;
    if (!strcmp(field, "irq_level")) return m->in2016_irq_level ? 1 : 0;
    if (!strcmp(field, "irq_asserts")) return m->in2016_irq_asserts;
    if (!strcmp(field, "mcause_reads")) return m->in2016_mcause_reads;
    if (!strcmp(field, "sub_reads")) return m->in2016_sub_reads;
    if (!strcmp(field, "resp0")) return m->in2016_resp0;
    if (!strcmp(field, "resp1")) return m->in2016_resp1;
    if (!strcmp(field, "cause")) return m->in2016_mcause_bank[0];
    if (!strcmp(field, "sub")) return m->in2016_irq1[0x14];
    return 0;
}

void z50_v6_send_sensor_packet(void *p, const uint8_t *pkt, unsigned len) {
    Z50V6Models *m = (Z50V6Models *)p;
    z50_v6_sensor_commit_packet(m, pkt, len);
}

int z50_v6_run_pipeline_frame(void *p, unsigned frame_seq) {
    Z50V6Models *m = (Z50V6Models *)p;
    uint32_t raw_w = m->raw_win_wh & 0xffff;
    uint32_t raw_h = (m->raw_win_wh >> 16) & 0xffff;
    if (!raw_w || !raw_h) return 0;
    unsigned raw_stride = m->raw_stride ? m->raw_stride : (raw_w * 2);
    size_t raw_bytes = (size_t)raw_stride * raw_h;
    if (raw_bytes > 128u * 1024 * 1024) return -1;
    uint8_t *raw_buf = (uint8_t *)malloc(raw_bytes);
    if (!raw_buf) return -1;
    for (unsigned y = 0; y < raw_h; y++) {
        z50_v6_synthesize_bayer_line(raw_buf + (size_t)y * raw_stride,
                                     raw_stride, y, m->sensor_active_rows, frame_seq);
    }
    m->raw_frames_generated++;
    unsigned out_h = m->isp_resizer_regs[(0x20069ed4 - 0x20069d00) / 4] & 0xffff;
    size_t out_cap = (size_t)m->isp_out_stride * out_h;
    if (!out_cap || out_cap > 64u * 1024 * 1024) { free(raw_buf); return -1; }
    uint8_t *out_buf = (uint8_t *)malloc(out_cap);
    if (!out_buf) { free(raw_buf); return -1; }
    bool ok = z50_v6_isp_resizer_run_frame(m, raw_buf, raw_bytes, raw_stride, out_buf, out_cap);
    free(out_buf);
    free(raw_buf);
    return ok ? 1 : 0;
}

int z50_v6_process_buffer(void *p, const uint8_t *src, size_t src_bytes,
                           unsigned stride, uint8_t *dst, size_t dst_bytes) {
    return z50_v6_isp_resizer_run_frame(p, src, src_bytes, stride, dst, dst_bytes);
}

void z50_v6_cache_cpu_write(void *p, uint32_t addr, uint32_t len, uint32_t pc) {
    z50_v6_cache_mark_cpu_write((Z50V6Models *)p, addr, len, pc);
}

void z50_v6_cache_clean(void *p, uint32_t addr, uint32_t len) {
    z50_v6_cache_clean_range((Z50V6Models *)p, addr, len);
}

unsigned z50_v6_cache_dma_read(void *p, uint32_t addr, uint32_t len, const char *engine) {
    return z50_v6_cache_check_dma_read((Z50V6Models *)p, addr, len, engine);
}

uint32_t z50_v6_get_u32(void *p, const char *field) {
    Z50V6Models *m = (Z50V6Models *)p;
    if (!strcmp(field, "sensor_packets_received")) return m->sensor_packets_received;
    if (!strcmp(field, "sensor_window_y0")) return m->sensor_window_y0;
    if (!strcmp(field, "sensor_window_rows")) return m->sensor_window_rows;
    if (!strcmp(field, "sensor_active_rows")) return m->sensor_active_rows;
    if (!strcmp(field, "sensor_active_width")) return m->sensor_active_width;
    if (!strcmp(field, "sensor_decimation")) return m->sensor_decimation;
    if (!strcmp(field, "raw_frames_generated")) return m->raw_frames_generated;
    if (!strcmp(field, "frame_period_ns")) return m->frame_period_ns;
    if (!strcmp(field, "isp_line_count")) return m->isp_line_count;
    if (!strcmp(field, "isp_out_ptr_a")) return m->isp_out_ptr_a;
    if (!strcmp(field, "isp_out_ptr_b")) return m->isp_out_ptr_b;
    if (!strcmp(field, "isp_status_8210")) return m->isp_status_8210;
    if (!strcmp(field, "isp_status_8270")) return m->isp_status_8270;
    if (!strcmp(field, "isp_status_82f4")) return m->isp_status_82f4;
    if (!strcmp(field, "isp_stalled")) return m->isp_stalled ? 1 : 0;
    if (!strcmp(field, "isp_stall_word")) return m->isp_stall_word;
    if (!strcmp(field, "isp_failure")) return m->isp_failure;
    if (!strcmp(field, "isp_active_out_rows")) return m->isp_active_out_rows;
    if (!strcmp(field, "h264_frames_encoded")) return m->h264_frames_encoded;
    if (!strcmp(field, "h264_last_bytes")) return m->h264_last_bytes;
    if (!strcmp(field, "gui_fill_ops")) return m->gui_fill_ops;
    if (!strcmp(field, "cache_clean_calls")) return m->cache_clean_calls;
    if (!strcmp(field, "cache_dma_violations")) return m->cache_dma_violations;
    if (!strcmp(field, "last_violation_addr")) return m->last_violation_addr;
    if (!strcmp(field, "imp_b_refusals")) return m->imp_b_refusals;
    if (!strcmp(field, "imp_b_predicted_accepts")) return m->imp_b_predicted_accepts;
    if (!strcmp(field, "sensor_blob_loaded")) return m->sensor_blob_loaded;
    if (!strcmp(field, "sensor_blob_match")) return (unsigned)m->sensor_blob_match;
    if (!strcmp(field, "imp_observed_error_flag")) return z50_v6_imp_error_flag(m);
    if (!strcmp(field, "imp_b_unknown_pair")) return m->imp_b_unknown_pair;
    if (!strcmp(field, "encoder_coded_w")) return m->encoder_coded_w;
    if (!strcmp(field, "encoder_coded_h")) return m->encoder_coded_h;
    if (!strcmp(field, "imp0_frames")) return m->imp[0].frames_completed;
    if (!strcmp(field, "imp1_frames")) return m->imp[1].frames_completed;
    if (!strncmp(field, "imp0_", 5) || !strncmp(field, "imp1_", 5)) {
        char *end;
        unsigned long offset = strtoul(field + 5, &end, 16);
        if (end != field + 5 && !*end && !(offset & 3) && offset / 4 < Z50_IMP_REGS) {
            return m->imp[field[3] - '0'].regs[offset / 4];
        }
    }
    return 0;
}
'''

_COMPILED_LIB = None
_COMPILED_DIR = None


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_c_models_lib():
    """Compile nikon-z50-v6-models.h with gcc -Wall -Wextra -Werror and load via ctypes."""
    global _COMPILED_LIB, _COMPILED_DIR
    if _COMPILED_LIB is not None:
        return _COMPILED_LIB
    local_dir = ROOT / 'emulator/.local'
    local_dir.mkdir(parents=True, exist_ok=True)
    _COMPILED_DIR = tempfile.TemporaryDirectory(dir=local_dir)
    d = Path(_COMPILED_DIR.name)
    c_file = d / 'z50_v6_wrapper.c'
    so_file = d / ('z50_v6_models.dll' if os.name == 'nt' else 'libz50_v6_models.so')
    c_file.write_text(C_WRAPPER_SOURCE, encoding='utf-8')
    cmd = [
        *gcc_command(), '-O2', '-shared', '-fPIC',
        '-Wall', '-Wextra', '-Werror',
        f'-I{V6_HEADER_PATH.parent}',
        str(c_file), '-o', str(so_file),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f'C model compilation failed ({result.returncode}):\n{result.stderr}')
    lib = ctypes.CDLL(str(so_file))
    if os.name == 'nt':
        # Windows locks loaded DLLs. Unload before TemporaryDirectory's finalizer.
        import _ctypes
        atexit.register(_ctypes.FreeLibrary, lib._handle)
    lib.z50_v6_alloc.restype = ctypes.c_void_p
    lib.z50_v6_alloc_resizer_b_predicted.restype = ctypes.c_void_p
    lib.z50_v6_free.argtypes = [ctypes.c_void_p]
    lib.z50_v6_mmio_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint, ctypes.c_uint64]
    lib.z50_v6_mmio_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint]
    lib.z50_v6_mmio_read.restype = ctypes.c_uint64
    lib.z50_v6_send_sensor_packet.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint]
    lib.z50_v6_run_pipeline_frame.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    lib.z50_v6_run_pipeline_frame.restype = ctypes.c_int
    lib.z50_v6_process_buffer.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_size_t, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint8), ctypes.c_size_t]
    lib.z50_v6_process_buffer.restype = ctypes.c_int
    lib.z50_v6_cache_cpu_write.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32]
    lib.z50_v6_cache_clean.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    lib.z50_v6_cache_dma_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_char_p]
    lib.z50_v6_cache_dma_read.restype = ctypes.c_uint
    lib.z50_v6_get_u32.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.z50_v6_get_u32.restype = ctypes.c_uint32
    lib.z50_v6_imp_frame_export.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    lib.z50_v6_imp_frame_export.restype = ctypes.c_uint32
    lib.z50_v6_input2016_access_export.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint, ctypes.c_bool,
        ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint64)]
    lib.z50_v6_input2016_access_export.restype = ctypes.c_bool
    lib.z50_v6_input2016_field_export.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.z50_v6_input2016_field_export.restype = ctypes.c_uint32
    lib.z50_v6_alloc_2016.argtypes = [ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint,
                                    ctypes.c_uint]
    lib.z50_v6_alloc_2016.restype = ctypes.c_void_p
    lib.z50_v6_alloc_2016_irq.argtypes = [ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint,
                                          ctypes.c_uint, ctypes.c_uint, ctypes.c_uint,
                                          ctypes.c_uint]
    lib.z50_v6_alloc_2016_irq.restype = ctypes.c_void_p
    lib.z50_v6_imp_bridge_enable.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.z50_v6_encoder_set_geometry_export.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
    lib.z50_v6_encoder_set_geometry_export.restype = ctypes.c_int
    lib.z50_v6_load_sensor_blob.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.z50_v6_load_sensor_blob.restype = ctypes.c_int
    lib.z50_v6_isp_frame_status_export.argtypes = [ctypes.c_void_p]
    lib.z50_v6_isp_frame_status_export.restype = ctypes.c_uint32
    lib.z50_v6_finish_start_export.argtypes = [ctypes.c_void_p]
    lib.z50_v6_finish_frame_export.argtypes = [ctypes.c_void_p]
    lib.z50_v6_finish_stop_export.argtypes = [ctypes.c_void_p]
    lib.z50_v6_finish_state_export.argtypes = [ctypes.c_void_p]
    lib.z50_v6_finish_state_export.restype = ctypes.c_uint
    lib.z50_v6_finish_mask_export.argtypes = [ctypes.c_void_p]
    lib.z50_v6_finish_mask_export.restype = ctypes.c_uint32
    lib.z50_v6_finish_counters_export.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32)]
    lib.z50_v6_finish_counters_export.restype = ctypes.c_uint32
    lib.z50_v6_imp_sync_status_export.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    lib.z50_v6_imp_sync_status_export.restype = ctypes.c_uint32
    lib.z50_v6_isp_b_window_export.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_bool)]
    lib.z50_v6_isp_b_window_export.restype = ctypes.c_int
    lib.z50_v6_isp_phase_count_valid_export.argtypes = [ctypes.c_uint]
    lib.z50_v6_isp_phase_count_valid_export.restype = ctypes.c_int
    lib.z50_v6_isp_vertical_extent_export.argtypes = [
        ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint,
        ctypes.POINTER(ctypes.c_uint)]
    lib.z50_v6_isp_vertical_extent_export.restype = ctypes.c_int
    _COMPILED_LIB = lib
    return lib


def load_hardware_inputs():
    modes_doc = json.loads(SENSOR_MODES_PATH.read_text(encoding='utf-8'))
    win_doc = json.loads(SENSOR_WINDOW_PATH.read_text(encoding='utf-8'))
    if modes_doc.get('kind') != 'hardware_input_table' or win_doc.get('kind') != 'hardware_input_table':
        raise ValueError('Hardware input tables must carry kind=hardware_input_table')
    modes = {m['mode']: m['halfwords'] for m in modes_doc['modes']}
    return modes, win_doc


def send_sensor_mode_packets(lib, m, win_doc, mode_key, context=None):
    """Send channel-8 0x81,reg_hi,reg_lo,data... packets from sensor-reg-window-s48.json."""
    cam = win_doc['sensor_channel8']['camera_modes'][mode_key]
    r0 = bytearray(21)
    if 'reg_0000_prefix_hex' in cam:
        prefix = bytes.fromhex(cam['reg_0000_prefix_hex'])
        r0[:len(prefix)] = prefix
    struct.pack_into('<HH', r0, 10, cam['reg_0000_first_row'], cam['reg_0000_row_count'])
    packets = [
        b'\x81\x00\x00' + bytes(r0),
        b'\x81\x08\x00' + bytes.fromhex(cam['reg_0800_hex']),
        b'\x81\x08\x83' + bytes.fromhex(cam['reg_0883_hex']),
        b'\x81\x08\x87' + bytes.fromhex(cam['reg_0887_hex']),
        b'\x81\x08\x9d' + bytes.fromhex(cam['reg_089d_hex']),
        b'\x81\x0a\x2b' + bytes.fromhex(cam['reg_0a2b_hex']),
    ]
    for pkt in packets:
        if context is not None:
            # Execute the selected EG's FIFO filler, including its actual
            # window hook. The transaction and idle FIFO are explicit fixtures;
            # the model consumes bytes observed at MMIO, never a build label.
            c = context
            ctx, buf = RAM + 0xf000, RAM + 0xf100
            # S84+ live-param block P (0xd038c000) is consulted by the
            # lineage's sensor/FEE stubs; unarmed (all zero) it passes through.
            # 0x24000 also covers the S115 P4 journal ring at 0xd03a0000.
            c.map(0xd038c000, 0x24000)
            # S117+ relocated the P4 ring into the pool-free span; the journal
            # hooks (unconditional from boot) write there during these runs.
            try:
                c.map(0xd0800000, 0x4000)
            except Exception:
                pass            # already mapped on fixtures that cover the span
            c.write(ctx, bytes(0x40))
            for off, value in ((0x1c, 0x2c0a0800), (0x20, 64),
                               (0x28, buf), (0x2c, len(pkt))):
                c.write(ctx + off, value.to_bytes(4, 'little'))
            c.write(buf, b''.join(value.to_bytes(2, 'little') for value in pkt))
            wire = []
            def capture(uc, access, address, size, value, user):
                wire.append(value & 255)
            hook = c.u.hook_add(UC_HOOK_MEM_WRITE, capture, begin=0x2c0a0800, end=0x2c0a0800)
            try:
                # 10069920..28 requires status bits 2 and 5 (TX ready,
                # RX empty), as the actual QEMU serial controller returns.
                c.write(0x2c0a0814, (0x24).to_bytes(4, 'little'))
                c.call(0x1006990c, (ctx,))
            finally:
                c.u.hook_del(hook)
            if len(wire) != len(pkt):
                raise RuntimeError(f'Incomplete native ch8 transaction: {len(wire)}/{len(pkt)}')
            pkt = bytes(wire)
        arr = (ctypes.c_uint8 * len(pkt))(*pkt)
        lib.z50_v6_send_sensor_packet(m, arr, len(pkt))


def decode_movw_imm16(ins_bytes: bytes) -> int:
    """Decode Thumb-2 movw rd, #imm16 (encoding T3: 11110 i 100100 imm4 0 imm3 rd imm8)."""
    hw1, hw2 = struct.unpack('<HH', ins_bytes[:4])
    i = (hw1 >> 10) & 1
    imm4 = hw1 & 0xf
    imm3 = (hw2 >> 12) & 0x7
    imm8 = hw2 & 0xff
    return (imm4 << 12) | (i << 11) | (imm3 << 8) | imm8


def execute_firmware_stages(image: bytes, mode: str, lib, m):
    """Execute native helpers; fixture boundaries are disclosed in the report."""
    if mode not in ('4k_record', 'fhd_record', 'photo_lv'):
        raise ValueError(f'Unknown capture mode: {mode}')
    if not HAS_UNICORN:
        raise RuntimeError('Unicorn is required; static decoding is not firmware execution')
    sensor_modes, win_doc = load_hardware_inputs()
    if mode == '4k_record':
        fields = dict(mode=1, size=2)
    elif mode == 'fhd_record':
        fields = dict(mode=1, size=1)
    else:
        fields = dict(mode=0)

    if HAS_UNICORN:
        c = UnicornContext(image)
        u = c.u
        mmio_writes = []
        c.map(0x20060000, 0x20000)
        c.map(0x24070000, 0x10000)
        c.map(0x2c0a0000, 0x1000)

        def on_mmio_write(uc, access, address, size, value, user_data):
            v = value & ((1 << (8 * size)) - 1)
            lib.z50_v6_mmio_write(m, address, size, v)
            mmio_writes.append(dict(address=hex(address), size=size, value=hex(v)))

        u.hook_add(UC_HOOK_MEM_WRITE, on_mmio_write, begin=0x20060000, end=0x2007ffff)
        u.hook_add(UC_HOOK_MEM_WRITE, on_mmio_write, begin=0x24070000, end=0x2407ffff)
        u.hook_add(UC_HOOK_MEM_WRITE, on_mmio_write, begin=0x2c0a0000, end=0x2c0a0fff)

        state_addr = RAM
        state = bytearray(selector_state(**fields))
        state[0x490] = 2
        c.write(state_addr, bytes(state))
        readout_type = c.call(SELECTOR, (state_addr,)) & 0xff
        state[0x1402] = readout_type
        c.write(state_addr, bytes(state))

        geom_addr = RAM + 0x8000
        c.write(geom_addr, bytes([readout_type, 2, 0, 0]) + bytes(0x40))
        c.call(FULL_SIZE, (geom_addr, geom_addr + 0x10, geom_addr + 0x14))
        c.call(OFFSET, (geom_addr, geom_addr + 0x20))
        c.call(IMAGE_SIZE, (geom_addr, geom_addr + 0x30))
        full_size = list(struct.unpack('<2H', u.mem_read(geom_addr + 0x10, 4)))
        crop_offset = list(struct.unpack('<2H', u.mem_read(geom_addr + 0x20, 4)))
        image_size = list(struct.unpack('<2H', u.mem_read(geom_addr + 0x30, 4)))

        msg0 = 5 if fields['mode'] == 1 else 1
        req_type = c.call(REQUEST_TYPE, (msg0, 0, fields.get('size', 0), 0, 4, 0)) & 0xff
        req_struct = RAM + 0xa000
        c.write(req_struct, bytes([req_type]) + bytes(0xff))
        column = c.call(COLUMN_MAP, (req_struct,)) & 0xffff
        sensor_mode_id = u.mem_read(MODE_TABLE + MODE_ROW_STRIDE + column, 1)[0]

        tbb_byte = u.mem_read(SETTING_TBB + req_type, 1)[0] if req_type < 10 else 0
        target_ins_addr = SETTING_TBB + 2 * tbb_byte
        ins_hw = struct.unpack('<H', u.mem_read(target_ins_addr, 2))[0]
        lit_addr = ((target_ins_addr + 4) & ~3) + (ins_hw & 0xff) * 4
        setting_block_offset = struct.unpack('<I', u.mem_read(lit_addr, 4))[0]

        ch8_mode = 'photo_lv' if (req_type == 8 or sensor_mode_id == 19) else 'uhd_4k'
        send_sensor_mode_packets(lib, m, win_doc, ch8_mode, c)

        hw = sensor_modes[sensor_mode_id]
        tg_struct = bytearray(0x30)
        tg_x0, tg_y0, tg_rows, tg_f20, tg_w = hw[10], hw[11], hw[12], hw[20], hw[28]
        struct.pack_into('<IIH', tg_struct, 0, tg_w, (tg_y0 << 16) | tg_x0, tg_rows)
        struct.pack_into('<H', tg_struct, 0x28, tg_f20)
        tg_ptr = RAM + 0xb000
        c.write(tg_ptr, bytes(tg_struct))
        c.call(TG_WRITER, (0, tg_ptr))

        if req_type == 5:
            raw_x0, raw_y0, raw_w, raw_rows = 56, 186, 5600, 3174
        elif req_type == 8 or sensor_mode_id == 19:
            raw_x0, raw_y0, raw_w, raw_rows = 20, 36, 1864, 1242
        else:
            raw_x0, raw_y0, raw_w, raw_rows = 56, 110, 5600, 1058
        r1_buf = bytearray(0x40)
        r1_buf[0] = raw_x0
        struct.pack_into('<HHH', r1_buf, 2, raw_y0, raw_w, raw_rows)
        r2_buf = bytearray(0x40)
        struct.pack_into('<H', r2_buf, 2, raw_y0)
        r1_ptr, r2_ptr = RAM + 0xc000, RAM + 0xc040
        c.write(r1_ptr, bytes(r1_buf))
        c.write(r2_ptr, bytes(r2_buf))
        c.call(RAW_WRITER, (0, r1_ptr, r2_ptr))

        t1_addr = T1_RECORDS.get(readout_type, T1_RECORDS[8])
        t2_addr = T2_RECORDS.get(readout_type, T2_RECORDS[8])
        c.call(T1_WRITER, (0, t1_addr, t1_addr + 0x18, t1_addr + 0x28))
        c.call(T2_WRITER, (0, t2_addr, t2_addr + 0x14))
        c.call(0x10115578, (1, t1_addr + 0xd0))
        # Native descriptor and allocation-size helpers are independent of T1.
        # Keep the isolated model's packed stride explicit, and expose the real
        # consumer layout for separate contracts (padding itself is valid).
        out_width = struct.unpack('<H', u.mem_read(t2_addr + 0x1a, 2))[0]
        lib.z50_v6_mmio_write(m, 0x20069a08, 4, (out_width * 12 + 7) // 8)

        obj_1b, holder = RAM + 0xd000, RAM + 0xd100
        c.write(obj_1b, bytes(0x80))
        c.write(holder, struct.pack('<I', 0x40000000))
        c.word(obj_1b + 4, holder)
        stage_errors = []
        resizer_buffer = None
        try:
            desc = RAM + 0xd400
            c.write(desc, bytes(0x100))
            c.call(RESIZER_BUFFER, (desc, state_addr))
            stride, width, height = struct.unpack('<3H', u.mem_read(desc + 2, 6))
            frame_bytes = c.call(RESIZER_FRAME_BYTES, (state_addr, 0))
            resizer_buffer = dict(size=[width, height], stride=stride, frame_bytes=frame_bytes,
                                  descriptor_function=hex(RESIZER_BUFFER),
                                  allocation_function=hex(RESIZER_FRAME_BYTES))
        except Exception as exc:
            stage_errors.append(dict(stage='resizer_buffer', error=str(exc)))
        buf_0x1b_size = buf_0x1b_stride = buf_0x22_size = None
        try:
            c.call(BUFFER_0X1B, (obj_1b, state_addr, 0x1b))
            b1b = bytes(u.mem_read(obj_1b, 0x48))
            buf_0x1b_size = list(struct.unpack_from('<2H', b1b, 0x1e))
            buf_0x1b_stride = struct.unpack_from('<H', b1b, 0x1a)[0]

            obj_22 = RAM + 0xd200
            c.write(obj_22, bytes(0x80))
            c.word(obj_22 + 4, holder)
            c.call(BUFFER_0X22, (obj_22, state_addr, 0x22))
            buf_0x22_size = list(struct.unpack('<2H', u.mem_read(obj_22 + 0x1a, 4)))
        except Exception as exc:
            from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR
            stage_errors.append(dict(stage='buffer_builders', error=str(exc),
                pc=hex(u.reg_read(UC_ARM_REG_PC)), lr=hex(u.reg_read(UC_ARM_REG_LR))))
        return dict(
            readout_type=readout_type,
            full_size=full_size,
            crop_offset=crop_offset,
            image_size=image_size,
            req_type=req_type,
            column=column,
            sensor_mode_id=sensor_mode_id,
            setting_block_offset=setting_block_offset,
            buf_0x1b_size=buf_0x1b_size,
            buf_0x1b_stride=buf_0x1b_stride,
            buf_0x22_size=buf_0x22_size,
            resizer_buffer=resizer_buffer,
            native_mmio_writes=mmio_writes,
            stage_errors=stage_errors,
        )


def evaluate_firmware(image: bytes, mode: str = '4k_record',
                      resizer_b_predicted: bool = False) -> dict:
    """Evaluate a firmware binary by executing its stages and running the C hardware models.

    No step_name parameter exists; all differences arise strictly from the bytes
    inside `image`. `resizer_b_predicted` arms the S115 П2 hypothesis acceptance
    of b values on the camera-fit 4/9 line (explicit opt-in, never default).
    """
    lib = load_c_models_lib()
    m = (lib.z50_v6_alloc_resizer_b_predicted() if resizer_b_predicted
         else lib.z50_v6_alloc())
    try:
        fw = execute_firmware_stages(image, mode, lib, m)
        isp_ok = bool(lib.z50_v6_run_pipeline_frame(m, 0))
        # A host-issued codec command cannot prove firmware recording or a MOV.

        tg_reg_238 = int(lib.z50_v6_mmio_read(m, 0x20061238, 4))
        tg_reg_23c = int(lib.z50_v6_mmio_read(m, 0x2006123c, 4))
        raw_reg_508 = int(lib.z50_v6_mmio_read(m, 0x20068508, 4))
        raw_reg_50c = int(lib.z50_v6_mmio_read(m, 0x2006850c, 4))
        raw_reg_814 = int(lib.z50_v6_mmio_read(m, 0x20068814, 4))

        # Read T1/T2 height before stall lock overrides 0x20069d00..0x20069efc readbacks
        t2_addr = T2_RECORDS.get(fw['readout_type'], T2_RECORDS[8])
        t2_slice = image[t2_addr - BASE:t2_addr - BASE + 0x94]
        configured_in_h = struct.unpack_from('<H', t2_slice, 0x16)[0]
        configured_out_h = struct.unpack_from('<H', t2_slice, 0x14 + 0x58)[0]
        configured_a = t2_slice[0x14 + 0x64]
        configured_num = struct.unpack_from('<H', t2_slice, 0x14 + 0x66)[0]
        configured_b = struct.unpack_from('<H', t2_slice, 0x14 + 0x68)[0]
        configured_den = struct.unpack_from('<H', t2_slice, 0x14 + 0x6a)[0]

        isp_d00_readback = int(lib.z50_v6_mmio_read(m, 0x20069d00, 4))
        isp_e70_readback = int(lib.z50_v6_mmio_read(m, 0x20069e70, 4))
        isp_e78_readback = int(lib.z50_v6_mmio_read(m, 0x20069e78, 4))
        isp_ed4_readback = int(lib.z50_v6_mmio_read(m, 0x20069ed4, 4))
        isp_ee8_readback = int(lib.z50_v6_mmio_read(m, 0x20069ee8, 4))
        isp_eec_readback = int(lib.z50_v6_mmio_read(m, 0x20069eec, 4))

        stalled = bool(lib.z50_v6_get_u32(m, b'isp_stalled'))
        line_count = int(lib.z50_v6_get_u32(m, b'isp_line_count'))
        out_bytes = int(lib.z50_v6_get_u32(m, b'isp_out_ptr_a'))
        active_out = int(lib.z50_v6_get_u32(m, b'isp_active_out_rows'))
        sensor_active_rows = int(lib.z50_v6_get_u32(m, b'sensor_active_rows'))
        h264_frames = int(lib.z50_v6_get_u32(m, b'h264_frames_encoded'))

        movie_h = 2160 if mode == '4k_record' else 1080
        crop_y = fw['crop_offset'][1] if fw['crop_offset'][1] else 16
        crop_h = fw['image_size'][1] if fw['image_size'][1] else 2236
        if stalled or not isp_ok:
            pink_band_start_2160 = 0
            fov_scale = 0.0
        elif active_out >= configured_out_h:
            pink_band_start_2160 = movie_h
            consumed_rows = (configured_out_h * configured_num) / float(configured_den)
            fov_scale = round(min(consumed_rows, float(sensor_active_rows)) / 3174.0, 4)
        else:
            pink_band_start_2160 = int(round(((active_out - 1) - crop_y) * movie_h / float(crop_h)))
            fov_scale = round((configured_num / float(configured_den)) / (7.0 / 5.0), 4)

        buf_0x1b_size = fw['buf_0x1b_size']
        buf_0x22_size = fw['buf_0x22_size']
        quarter_mismatch = None
        if buf_0x1b_size is not None and buf_0x22_size is not None:
            quarter_expected = [round(v / 4.0) for v in buf_0x1b_size]
            quarter_mismatch = any(abs(a - b) > 10 for a, b in zip(buf_0x22_size, quarter_expected))

        return dict(
            outcome='emulation_error' if fw['stage_errors'] else 'unknown',
            stage_errors=fw['stage_errors'],
            execution_backend='unicorn',
            scope='isolated firmware helpers with explicit host fixtures; not camera boot or recording',
            fixtures=['selector state', 'sensor packets from hardware-input table',
                      'TG configuration input', 'RAW writer input', 'buffer allocator holder',
                      'DMA output stride; native horizontal/vertical writers and ch8 FIFO filler'],
            live_view_verified=False,
            recording_verified=False,
            native_mmio_writes=fw['native_mmio_writes'],
            sha256=sha(image),
            mode=mode,
            readout_type=fw['readout_type'],
            full_size=fw['full_size'],
            crop_offset=fw['crop_offset'],
            image_size=fw['image_size'],
            sensor_request=fw['req_type'],
            sensor_column=fw['column'],
            sensor_mode=fw['sensor_mode_id'],
            setting_block_offset=hex(fw['setting_block_offset']),
            sensor_window_y0=int(lib.z50_v6_get_u32(m, b'sensor_window_y0')),
            sensor_window_rows=int(lib.z50_v6_get_u32(m, b'sensor_window_rows')),
            sensor_active_rows=sensor_active_rows,
            tg_0x20061238=hex(tg_reg_238),
            tg_rows_0x2006123c=tg_reg_23c,
            raw_0x20068508=hex(raw_reg_508),
            raw_0x2006850c=hex(raw_reg_50c),
            raw_rows=(raw_reg_50c >> 16) & 0xffff,
            raw_width=raw_reg_50c & 0xffff,
            raw_0x20068814=hex(raw_reg_814),
            isp_0x20069d00_readback=hex(isp_d00_readback),
            isp_0x20069e70_readback=hex(isp_e70_readback),
            isp_0x20069e78_readback=hex(isp_e78_readback),
            isp_0x20069ed4_readback=hex(isp_ed4_readback),
            isp_0x20069ee8_readback=hex(isp_ee8_readback),
            isp_0x20069eec_readback=hex(isp_eec_readback),
            isp_in_h=configured_in_h,
            isp_out_h=configured_out_h,
            step_num=configured_num,
            step_den=configured_den,
            filter_a=configured_a,
            filter_b=configured_b,
            isp_stalled=stalled,
            isp_failure=int(lib.z50_v6_get_u32(m, b'isp_failure')),
            isp_line_count_0x20069548=line_count,
            isp_out_bytes_0x20069a78=out_bytes,
            status_0x20068210=hex(int(lib.z50_v6_get_u32(m, b'isp_status_8210'))),
            status_0x20068270=hex(int(lib.z50_v6_get_u32(m, b'isp_status_8270'))),
            status_0x200682f4=hex(int(lib.z50_v6_get_u32(m, b'isp_status_82f4'))),
            active_out_rows=active_out,
            # These v8 formulas never examined a rendered or encoded image.
            pink_band_start_row_2160=None,
            fov_scale_vs_1080p=None,
            geometry_estimate=dict(active_band_end_row=pink_band_start_2160,
                                   scale=fov_scale, hypothesis=True),
            mov_created=None,
            frame_buffer_0x1b=dict(size=buf_0x1b_size, stride=fw['buf_0x1b_stride']),
            resizer_buffer=fw['resizer_buffer'],
            quarter_buffer_0x22=buf_0x22_size,
            quarter_buffer_mismatch=quarter_mismatch,
            even_frames_3_2=None,
            odd_frames_corrupted=None,
            capture_buffers_fps=None,
            unique_mov_fps=None,
        )
    finally:
        lib.z50_v6_free(m)


def patch_image(base_img: bytes, edits, append: bytes = b'') -> bytes:
    raw = bytearray(base_img[:-2])
    for offset, new_bytes in edits:
        raw[offset:offset + len(new_bytes)] = new_bytes
    raw.extend(append)
    crc = binascii.crc_hqx(raw, 0).to_bytes(2, 'big')
    return bytes(raw) + crc


def build_step_images_from_tools():
    """Load saved real EG artifacts. Missing files are errors, never synthetic substitutes."""
    disk_paths = {
        'S13': ROOT / 'output/install-safe/EG1630SD.BIN',
        'S24': ROOT / 'output/open-gate-s24/EG1630SS.BIN',
        'S33': ROOT / 'output/open-gate-s33/EG1630T2.BIN',
        'S34': ROOT / 'output/open-gate-s34/EG1630T4.BIN',
        'S35': ROOT / 'output/open-gate-s35/EG1630T6.BIN',
        'S37': ROOT / 'output/open-gate-s37/EG1630T9.BIN',
        'S40': ROOT / 'output/open-gate-s40/EG1630TD.BIN',
        'S42': ROOT / 'output/open-gate-s42/EG1630TF.BIN',
        'S43-diag': ROOT / 'output/diag-s43/EG1630TG.BIN',
        'S44': ROOT / 'output/open-gate-s44/EG1630TH.BIN',
        'S45': ROOT / 'output/open-gate-s45/EG1630TI.BIN',
    }
    if all(p.exists() for p in disk_paths.values()):
        return {k: p.read_bytes() for k, p in disk_paths.items()}

    missing = [str(p) for p in disk_paths.values() if not p.is_file()]
    raise FileNotFoundError('Real EG images required; synthetic substitutes are forbidden: ' + ', '.join(missing))


class BlindCheckLab:
    def __init__(self):
        self.images = build_step_images_from_tools()

    def run_all(self):
        results = {}
        for name, img in self.images.items():
            mode = 'fhd_record' if name == 'S24' else '4k_record'
            try:
                results[name] = evaluate_firmware(img, mode=mode)
            except Exception as exc:
                results[name] = dict(sha256=sha(img), mode=mode, outcome='emulation_error',
                                     error=repr(exc), mov_created=None, recording_verified=False)
        return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    lab = BlindCheckLab()
    results = lab.run_all()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(results, indent=2))
    return int(any(v['outcome'] == 'emulation_error' for v in results.values()))


if __name__ == '__main__':
    raise SystemExit(main())
