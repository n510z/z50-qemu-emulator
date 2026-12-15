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


def main():
    overlay=ROOT/'qemu';overlay.mkdir(exist_ok=True)
    # Canonical device model lives outside generated output. Rebuilding an empty
    # overlay must reproduce the header and record its identity in the manifest.
    shutil.copyfile(ROOT/'models/nikon-z50-v6-models.h', overlay/'nikon-z50-v6-models.h')
    shutil.copyfile(ROOT/'models/nikon-z50-frame-device.h', overlay/'nikon-z50-frame-device.h')
    shutil.copyfile(ROOT/'models/nikon-z50-bus-wait.h', overlay/'nikon-z50-bus-wait.h')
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
            old = '    unsigned uvh = nv12 ? h/2 : h;'
            assert text.count(old) == 1
            text = text.replace(old, '''    bool z50_camera_nv12 = nv12 && w == 720 && h == 480 && ys == 768 && us == 768;
    unsigned uvh = nv12 ? h/2 : h;''')
            old = '!((w == 1024 && h == 682) || z50_preview) || ys != w || us != w ||'
            assert text.count(old) == 1
            text = text.replace(old, '''(!z50_camera_nv12 &&
         (!((w == 1024 && h == 682) || z50_preview) || ys != w || us != w)) ||''')
            # S154 camera LCD layout (USB reads of the controller on a camera,
            # mv10/docs/04-USB-RU.md 8.8-8.9 [K]): the GUI overlay 720x480,
            # format 0x30006 ([Y0,Y1,U,V] per pixel pair + alpha plane) is the
            # whole screen; the live layer is 720x404 NV12 (format 0x300004,
            # stride 768) placed at LCD +0x0600 = y<<16|x (0x00260000, 38 rows
            # down). The overlay is shown even with the live layer off (menus).
            # Older layouts (live as large as the overlay) keep their path.
            marker = '/* Read only the native LCD source/overlay descriptors.'
            assert text.count(marker) == 1
            text = text.replace(marker, '''/* S154: camera layout (see prepare_z50.py). Returns false to leave the
 * frame to the older path. Buffers are read, never written. */
static bool z50_lcd_present_camera(Z50LabState *s, uint32_t *r)
{
    unsigned w = r[0x2204/4] & 0xffff, h = r[0x2204/4] >> 16;
    unsigned lw = r[0x204/4] & 0xffff, lh = r[0x204/4] >> 16;
    bool live_on = r[0x110/4] & 1, nv12 = r[0x200/4] == 0x300004;
    if (!(r[0x2110/4] & 1) || r[0x2200/4] != 0x30006 || w != 720 || h != 480 ||
        r[0x2500/4] != w*2 || r[0x2540/4] != w) { return false; }
    if (live_on && !(nv12 && lh < h)) { return false; }
    uint32_t ca = r[0x2440/4], aa = r[0x24c0/4];
    if (!z50_gpu_range(ca, (uint64_t)w*h*2, false) || !z50_gpu_range(aa, (uint64_t)w*h, false)) {
        return false;
    }
    unsigned bank = (r[0x260/4] >> 8) & 3;
    uint32_t ya = r[0x210/4 + bank], ua = r[0x220/4 + bank];
    unsigned ys = r[0x240/4], us = r[0x250/4];
    unsigned x0 = r[0x600/4] & 0xffff, y0 = r[0x600/4] >> 16;
    bool live = live_on && lw && lh && ys >= lw && us >= lw && x0 + lw <= w && y0 + lh <= h &&
        z50_gpu_range(ya, (uint64_t)ys*lh, false) && z50_gpu_range(ua, (uint64_t)us*(lh/2), false);
    g_autofree uint8_t *cp = g_malloc((size_t)w*h*2), *ap = g_malloc((size_t)w*h);
    g_autofree uint8_t *yp = live ? g_malloc((size_t)ys*lh) : NULL;
    g_autofree uint8_t *up = live ? g_malloc((size_t)us*(lh/2)) : NULL;
    cpu_physical_memory_read(ca, cp, (size_t)w*h*2);
    cpu_physical_memory_read(aa, ap, (size_t)w*h);
    if (live) {
        cpu_physical_memory_read(ya, yp, (size_t)ys*lh);
        cpu_physical_memory_read(ua, up, (size_t)us*(lh/2));
    }
    if (!s->gpu->lcd_scanout) {
        s->gpu->lcd_scanout = true;
        qemu_console_resize(s->gpu->console, w, h);
    }
    DisplaySurface *surface = qemu_console_surface(s->gpu->console);
    uint8_t *out = surface_data(surface);
    for (unsigned y = 0; y < h; y++) {
        for (unsigned x = 0; x < w; x++) {
            uint8_t pixel[4] = {0, 0, 0, 255}, top[4];
            if (live && x >= x0 && x < x0 + lw && y >= y0 && y < y0 + lh) {
                unsigned lx = x - x0, ly = y - y0;
                size_t uv = (size_t)(ly/2)*us + (lx & ~1U);
                z50_yuv_rgb(yp[(size_t)ly*ys+lx], up[uv], up[uv+1], pixel);
            }
            z50_gpu_pixel_read(cp, ap, 0x107, false, (size_t)y*w+x, top);
            for (unsigned c = 0; c < 3; c++) {
                pixel[c] = (top[c]*top[3] + pixel[c]*(255-top[3]) + 127)/255;
            }
            stl_p(out + y*surface_stride(surface) + x*4, (pixel[0]<<16) | (pixel[1]<<8) | pixel[2]);
        }
    }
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
            text = text.replace(old, old + '    if (z50_lcd_present_camera(s, r)) { return; }\n')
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
        } else { *value = (*value & ~0x8000ULL) | (s->exmcu_tx_ack ? 0x8000 : 0); }'''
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
     * returns bit 0 set after any write to the TG block — an explicit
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
    }
    uint8_t response = valid && tx[0] == 9 && tx[8] == 2 && length == 6 ? 3 :'''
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
            edits['        s->copy_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_copy_complete, s);\n']='''        s->copy_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_copy_complete, s);
        s->nor_enabled = getenv("Z50_NOR_FLASH") != NULL;
        if (s->nor_enabled) { s->nor = g_malloc(0x4000000); memset(s->nor, 0xff, 0x4000000); }
        if (s->nor_enabled) {
            fprintf(stderr, "Z50_NOR_HYPOTHESIS range=0x10000000-0x1001ffff,0x12020000-0x13ffffff initial=erased_ff amd_x16 ids=0001/227e/2223/2201 size=64MiB sector=0x20000 buffer=32B instant_completion=1\\n");
        }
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
    if (!enabled) { return; }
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
    /* Ghidra DAT_c1800024 is the kernel int-table BASE (entry (intno-0x20)*0x10,
     * byte +4 in {1,2} = registered [S FUN_101aeea6]; def_int(86/87/88) is
     * registered by init 0x10117444 [S]). Unmapped reads return 0xff -> defer. */
    uint8_t kind = 0;
    cpu_physical_memory_read(0xc1800024 + (unsigned)(intno - 0x20) * 0x10 + 4, &kind, 1);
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
                 '#include "nikon-z50-isp-pixels.h"\n#include "nikon-z50-v6-models.h"\n'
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
                # S110 ЭМ-1 (T10): dispatch the 0x2016/0x2017f8 input-block model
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
                 '    if (z50_v6_input2016_access(&s->v6, addr, size, false, &fill_value)) '
                 '{ z50_2016_irq_update(s); return fill_value; }\n'),
                ('static void z50_unknown_write(void *opaque, hwaddr addr, uint64_t value, unsigned size)\n'
                 '{\n'
                 '    Z50LabState *s = opaque;\n',
                 'static void z50_unknown_write(void *opaque, hwaddr addr, uint64_t value, unsigned size)\n'
                 '{\n'
                 '    Z50LabState *s = opaque;\n'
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
                 'static bool z50_h264_trace_access(Z50LabState *s, hwaddr addr, unsigned size, bool write, uint64_t *value)\n{\n'
                 '    bool h264_irq = false;\n'
                 '    if (z50_v6_imp_access(&s->v6, addr, size, write, value)) {\n'
                 '        return true;\n'
                 '    }\n'
                 '    if (z50_v6_h264_access(&s->v6, addr, size, write, value, &h264_irq)) {\n'
                 '        if (h264_irq && s->priv) {\n'
                 '            qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 106 - 32), 1);\n'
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
                 '    QEMUTimer *frame_timer;\n'
                 '    uint64_t frame_period_override;\n'
                 '    unsigned frame_slot, frame_problem;\n'
                 '    bool frame_was_running;\n'),
                ('static void z50_capture_ingress_test(Z50LabState *s)\n',
                 '#include "nikon-z50-frame-device.h"\n\n'
                 'static void z50_capture_ingress_test(Z50LabState *s)\n'),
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
                assert text.count(old_isp) == 1, old_isp[:70]
                text = text.replace(old_isp, new_isp)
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
    frame_header = overlay/'nikon-z50-frame-device.h'
    manifest['sources'][frame_header.name] = hashlib.sha256(frame_header.read_bytes()).hexdigest()
    if SOURCE.exists():
        shutil.copyfile(frame_header, SOURCE/'hw/arm'/frame_header.name)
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
