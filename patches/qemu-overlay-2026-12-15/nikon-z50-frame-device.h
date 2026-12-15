/* SPDX-License-Identifier: GPL-2.0-or-later */
/* QEMU transport for the opt-in sensor/RAW/resizer experiment.
 * Included after the board's IRQ and range helpers. Native contracts:
 * 1010a2e4..1010a412: channel stride +08, addresses +50..6c, bank +3c;
 * 1010bc16 / 1010b634: submit/enable gates; 1010bb4e..76: IRQ94..98.
 * Physical timing, RAW packing, bank cursor and CFA filter alignment remain
 * hypotheses. No RAM service state, descriptor, firmware or MOV is fabricated.
 */
#ifndef NIKON_Z50_FRAME_DEVICE_H
#define NIKON_Z50_FRAME_DEVICE_H

static bool z50_frame_running(Z50LabState *s)
{
    return s->v6.frame_model && s->capture_control[2] &&
           !(s->capture_control[0] & 3) &&
           !(s->capture_isp_gate[0] & 0x400) &&
           (s->capture_isp_gate[1] & s->capture_isp_gate[2] & 0x400);
}

static void z50_frame_problem(Z50LabState *s, unsigned reason, const char *message)
{
    if (s->frame_problem != reason) {
        fprintf(stderr, "Z50_FRAME_BLOCKED reason=%s code=%u frames=%u hypothesis=1\n",
                message, reason, s->v6.raw_frames_generated);
    }
    s->frame_problem = reason;
}

static void z50_pack12(uint8_t *dst, const uint8_t *src, unsigned width, unsigned stride)
{
    memset(dst, 0, stride);
    for (unsigned x = 0; x < width; x++) {
        unsigned v = (src[2*x] | src[2*x+1] << 8) & 4095;
        unsigned at = x * 12 / 8, shift = (x & 1) * 4;
        dst[at] |= v << shift;
        dst[at+1] |= v >> (8-shift);
    }
}

static void z50_unpack12(uint8_t *dst, const uint8_t *src, unsigned width)
{
    for (unsigned x = 0; x < width; x++) {
        unsigned at = x * 12 / 8, shift = (x & 1) * 4;
        unsigned v = ((src[at] | src[at+1] << 8) >> shift) & 4095;
        dst[2*x] = v; dst[2*x+1] = v >> 8;
    }
}

/* Atomic functional DMA. Preflight every descriptor before touching RAM.
 * One slot per frame, not the old workaround that rewrote all four at once. */
static bool z50_frame_transfer(Z50LabState *s)
{
    Z50V6Models *m = &s->v6;
    unsigned w = m->raw_win_wh & 65535, h = m->raw_win_wh >> 16;
    unsigned stride = m->raw_stride, tg_h = m->tg_regs[0x3c/4];
    unsigned slot = s->frame_slot & 3;
    uint32_t src = m->raw_slots[(m->raw_bank & 1)*4 + slot];
    uint64_t bytes = (uint64_t)stride * h;
    bool packed = stride < w * 2;
    if (!m->sensor_model || !m->sensor_window_rows || !w || !h || !tg_h) {
        z50_frame_problem(s, 1, "sensor_or_tg_unconfigured"); return false;
    }
    if (w > 8192 || h > 8192 || tg_h > 8192 ||
        stride < (w*12+7)/8 || stride > 32768 || bytes > 128*1024*1024 ||
        !z50_copy_ram_range(src, bytes)) {
        z50_frame_problem(s, 2, "raw_descriptor_invalid"); return false;
    }
    bool resize = m->resizer_model &&
        !(s->capture_isp_gate[0] & 0x200) &&
        (s->capture_isp_gate[1] & s->capture_isp_gate[2] & 0x200);
    unsigned oh = m->isp_resizer_regs[0x1d4/4] & 65535;
    uint32_t dst = m->isp_out_slots[(m->isp_out_bank & 1)*4 + slot];
    uint64_t out_bytes = (uint64_t)m->isp_out_stride * oh;
    if (resize && (!oh || oh > 8192 || !out_bytes || out_bytes > 64*1024*1024 ||
        !z50_copy_ram_range(dst, out_bytes) ||
        ((uint64_t)dst < src+bytes && (uint64_t)src < dst+out_bytes))) {
        z50_frame_problem(s, 3, "resizer_descriptor_invalid_or_overlapping"); return false;
    }
    g_autofree uint8_t *row = g_malloc(w*2);
    g_autofree uint8_t *wire = g_malloc(stride);
    /* RAW offsets define a crop in the readout coordinate system. Sensor y0
     * is an optical/CFA origin, not an absolute RAW buffer row offset. */
    unsigned raw_y = m->raw_win_xy >> 16;
    unsigned raw_x = m->raw_win_xy & 65535;
    /* Optional moving video sequence (Z50_FRAME_VIDEO, .z50vid format):
     * 32-byte header "Z50V" {magic, vw, vh, vstride, nframes, fps_num, fps_den, flags}
     * followed by nframes x (vh * vstride) LE16 RGGB12 planes. */
    const uint8_t *vframe = NULL;
    if (s->frame_video && s->frame_video_frames > 0 && s->frame_video_w >= 2 && s->frame_video_h >= 2) {
        unsigned fidx = m->raw_frames_generated % s->frame_video_frames;
        vframe = (const uint8_t *)s->frame_video + 32u + (size_t)fidx * s->frame_video_stride * s->frame_video_h;
    }
    if (s->frame_scene && (w > 5600 || h > 3728)) {
        z50_frame_problem(s, 6, "scene_does_not_cover_descriptor"); return false;
    }
    for (unsigned y = 0; y < h; y++) {
        bool active = y < m->sensor_window_rows && y < tg_h;
        if (vframe && active) {
            /* Bayer-phase-preserving mapping from video frame into sensor window (5600x3728). */
            unsigned top = (h < 3728u) ? (((3728u - h) / 2u) & ~1u) : 0u;
            unsigned left = (w < 5600u) ? (((5600u - w) / 2u) & ~1u) : 0u;
            unsigned sy = (unsigned)((uint64_t)(top + y) * s->frame_video_h / 3728u);
            sy = (sy & ~1u) | (y & 1u);
            if (sy >= s->frame_video_h) { sy = (s->frame_video_h - 2u) | (y & 1u); }
            const uint8_t *vrow = vframe + (size_t)sy * s->frame_video_stride;
            for (unsigned x = 0; x < w; x++) {
                unsigned sx = (unsigned)((uint64_t)(left + x) * s->frame_video_w / 5600u);
                sx = (sx & ~1u) | (x & 1u);
                if (sx >= s->frame_video_w) { sx = (s->frame_video_w - 2u) | (x & 1u); }
                row[2u * x]     = vrow[2u * sx];
                row[2u * x + 1] = vrow[2u * sx + 1];
            }
        } else if (vframe) {
            memset(row, 0, w * 2);
        } else if (s->frame_scene && active) {
            /* Centered lab scene in readout coordinates. Preserve CFA phase. */
            unsigned left = ((5600 - w) / 2) & ~1u;
            unsigned top = ((3728 - h) / 2) & ~1u;
            memcpy(row, s->frame_scene + ((top + y) * 5600 + left) * 2, w * 2);
        } else if (s->frame_scene) {
            memset(row, 0, w * 2);
        } else {
            z50_v6_synthesize_bayer_line(row, w*2,
                y + m->sensor_window_y0, active ? UINT32_MAX : 0,
                m->raw_frames_generated);
        }
        /* Distinct row/column markers are produced by the Bayer ramp itself.
         * The untranslated RAW crop origin is logged until its units are known. */
        if (packed) { z50_pack12(wire, row, w, stride); }
        else { memset(wire, 0, stride); memcpy(wire, row, w*2); }
        cpu_physical_memory_write(src+(uint64_t)y*stride, wire, stride);
    }
    m->raw_frames_generated++;
    /* A real RAM write precedes the raw-complete cause. */
    s->capture_isp_irq_status[3] |= 0x80000000;
    z50_isp_irq(s);
    s->capture_irq_status[1] |= 0x90;
    z50_capture_irq(s, 1);
    if (resize) {
        g_autofree uint8_t *raw = g_malloc((size_t)w*2*h);
        g_autofree uint8_t *out = g_malloc(out_bytes);
        /* S163: start from the destination's current RAM so the row tail outside
         * the resizer write footprint (stale data of this bank) survives. */
        cpu_physical_memory_read(dst, out, out_bytes);
        z50_v6_cache_check_dma_read(m, src, bytes, "resizer");
        for (unsigned y = 0; y < h; y++) {
            cpu_physical_memory_read(src+(uint64_t)y*stride, wire, stride);
            if (packed) { z50_unpack12(raw+(size_t)y*w*2, wire, w); }
            else { memcpy(raw+(size_t)y*w*2, wire, w*2); }
        }
        if (!z50_v6_isp_resizer_run_frame(m, raw, (size_t)w*2*h, w*2, out, out_bytes)) {
            s->capture_isp_irq_status[0] |= m->isp_status_8210;
            s->capture_isp_irq_status[3] |= m->isp_status_8270;
            z50_isp_irq(s);
            z50_frame_problem(s, 4, "resizer_incomplete_or_stalled"); return false;
        }
        cpu_physical_memory_write(dst, out, out_bytes);
        if (s->frame_scene && !s->frame_scene_dumped && getenv("Z50_FRAME_DIR")) {
            g_autofree char *path = g_strdup_printf("%s/resizer.raw12", getenv("Z50_FRAME_DIR"));
            cpu_physical_memory_read(dst, out, out_bytes);
            if (!g_file_set_contents(path, (const char *)out, out_bytes, NULL)) {
                error_report("Failed to save resizer DMA readback");
            }
            s->frame_scene_dumped = true;
        }
        s->capture_isp_irq_status[4] |= 0x100;
        z50_isp_irq(s);
        /* IMP consumes the resizer output channel. Completion raises the
         * camera's done bits (0x14a0000) in capture IRQ group 1; IMP1 stays
         * idle outside the dual 4K-record configuration (S70R dumps). The
         * hardware error path stays unmodeled until the S77 journal. */
        if (s->v6.imp_model && s->v6.imp_completion_bridge) {
            uint32_t done = 0;
            for (unsigned unit = 0; unit < Z50_IMP_UNITS; unit++) {
                done |= z50_v6_imp_frame(&s->v6, unit);
            }
            if (done) {
                s->capture_irq_status[1] |= done;
                z50_capture_irq(s, 1);
            }
        }
        /* TZ-S109 Э2/Э5 live bookkeeping: one completed frame through the
         * chain. The per-frame ISP status word derives bit 6 from the T2
         * output width the FIRMWARE configured (0x20069e7c), so a run of a
         * narrow-T2 build shows the missing bit exactly as the camera does. */
        z50_v6_finish_frame(&s->v6);
        {
            uint32_t total = m->finish_frames_done + m->finish_frames_stuck;
            if (total == 1 || total % 30 == 0) {
                fprintf(stderr, "Z50_FINISH_CHAIN event=frame status=0x%x bit6=%u"
                        " done=%u stuck=%u t2_out_w=%u\n",
                        z50_v6_isp_frame_status(m),
                        (z50_v6_isp_frame_status(m) & 0x40u) ? 1u : 0u,
                        m->finish_frames_done, m->finish_frames_stuck,
                        z50_v6_isp_t2_out_width(m));
            }
        }
    }
    if (s->sdes_model && !s->capture_ingress_done) {
        s->capture_ingress_done = true;
        timer_mod(s->sdes_sequence_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+2000000);
    }
    /* Opt-in LCD live-preview bridge (Z50_LCD_LIVE_BRIDGE=1): demosaic the
     * active virtual sensor/video frame into the firmware's configured LCD LCH
     * NV12/NV16 buffer so live_camera.py displays moving video under real OSD. */
    if (s->lcd_live_bridge && (vframe || s->frame_scene)) {
        uint32_t *lr = s->display_regs + 0x4000 / 4;
        if (lr[0x110 / 4] & 1u) {
            unsigned lw = lr[0x204 / 4] & 0xffffu, lh = lr[0x204 / 4] >> 16;
            unsigned bank = (lr[0x260 / 4] >> 8) & 3u;
            uint32_t ya = lr[0x210 / 4 + bank], ua = lr[0x220 / 4 + bank];
            unsigned ys = lr[0x240 / 4], us = lr[0x250 / 4];
            bool nv12 = lr[0x200 / 4] == 0x300004u || lr[0x200 / 4] == 0x300104u;
            unsigned uvh = nv12 ? (lh / 2u) : lh;
            if (lw >= 16u && lh >= 16u && lw <= 1024u && lh <= 682u &&
                ys >= lw && us >= lw && ys <= 4096u && us <= 4096u &&
                z50_copy_ram_range(ya, (uint64_t)ys * lh) &&
                z50_copy_ram_range(ua, (uint64_t)us * uvh)) {
                g_autofree uint8_t *yp = g_malloc0((size_t)ys * lh);
                g_autofree uint8_t *up = g_malloc((size_t)us * uvh);
                memset(up, 128, (size_t)us * uvh);
                const uint8_t *src_plane = vframe ? vframe : (const uint8_t *)s->frame_scene;
                unsigned sw = vframe ? s->frame_video_w : 5600u;
                unsigned sh = vframe ? s->frame_video_h : 3728u;
                unsigned sstride = vframe ? s->frame_video_stride : 11200u;
                unsigned act_h = MIN(h, MIN(m->sensor_window_rows, tg_h));
                unsigned top_f = (act_h < 3728u) ? ((3728u - act_h) / 2u) : 0u;
                unsigned left_f = (w < 5600u) ? ((5600u - w) / 2u) : 0u;
                for (unsigned ly = 0; ly < lh; ly++) {
                    unsigned fy = top_f + (unsigned)((uint64_t)ly * act_h / lh);
                    unsigned cy = ((unsigned)((uint64_t)fy * sh / 3728u)) & ~1u;
                    if (cy + 1u >= sh) { cy = sh - 2u; }
                    const uint8_t *r0 = src_plane + (size_t)cy * sstride;
                    const uint8_t *r1 = src_plane + (size_t)(cy + 1u) * sstride;
                    for (unsigned lx = 0; lx < lw; lx += 2u) {
                        unsigned fx = left_f + (unsigned)((uint64_t)lx * w / lw);
                        unsigned cx = ((unsigned)((uint64_t)fx * sw / 5600u)) & ~1u;
                        if (cx + 1u >= sw) { cx = sw - 2u; }
                        unsigned rv = (lduw_le_p(r0 + cx * 2u) & 4095u) >> 4;
                        unsigned gv = (((lduw_le_p(r0 + (cx + 1u) * 2u) & 4095u) +
                                        (lduw_le_p(r1 + cx * 2u) & 4095u)) >> 5);
                        unsigned bv = (lduw_le_p(r1 + (cx + 1u) * 2u) & 4095u) >> 4;
                        uint8_t yv = (uint8_t)CLAMP(((66 * (int)rv + 129 * (int)gv + 25 * (int)bv + 128) >> 8) + 16, 16, 235);
                        uint8_t cb = (uint8_t)CLAMP(((-38 * (int)rv - 74 * (int)gv + 112 * (int)bv + 128) >> 8) + 128, 16, 240);
                        uint8_t cr = (uint8_t)CLAMP(((112 * (int)rv - 94 * (int)gv - 18 * (int)bv + 128) >> 8) + 128, 16, 240);
                        yp[(size_t)ly * ys + lx] = yv;
                        if (lx + 1u < lw) { yp[(size_t)ly * ys + lx + 1u] = yv; }
                        size_t uvy = nv12 ? (ly / 2u) : ly;
                        up[uvy * us + lx] = cb;
                        if (lx + 1u < lw) { up[uvy * us + lx + 1u] = cr; }
                    }
                }
                cpu_physical_memory_write(ya, yp, (size_t)ys * lh);
                cpu_physical_memory_write(ua, up, (size_t)us * uvh);
            }
        }
    }
    fprintf(stderr, "Z50_FRAME_DMA seq=%u slot=%u raw=0x%08x bytes=%" PRIu64
            " size=%ux%u raw_origin=%u,%u origin_units_verified=0 packing=%s"
            " resized=%u output=0x%08x hypothesis=1\n",
            m->raw_frames_generated, slot, src, bytes, w, h, raw_x, raw_y,
            packed ? "RAW12" : "LE16", resize, resize ? dst : 0);
    s->frame_slot++;
    s->frame_problem = 0;
    return true;
}

static uint64_t z50_frame_period(Z50LabState *s)
{
    /* Native movie timer 10 is known to use 1668333 ticks at a hypothesised
     * 50 MHz. TG clock select/blanking has not been measured. Use only an
     * explicitly selected test period, or the guest-programmed running timer;
     * an unconfigured stream must not silently become 29.97 fps. */
    if (s->frame_period_override) { return s->frame_period_override; }
    if (s->channel_clocked[10]) {
        uint64_t ns = ((uint64_t)s->channel_config[10][1][2]+1)*z50_channel_tick(s,10)/1000;
        if (ns >= 1000000 && ns <= 1000000000) { return ns; }
    }
    return 0;
}

static void z50_frame_tick(void *opaque)
{
    Z50LabState *s = opaque;
    if (!z50_frame_running(s)) { return; }
    uint64_t period = z50_frame_period(s);
    if (!period) { z50_frame_problem(s, 5, "cadence_unknown"); return; }
    s->v6.frame_period_ns = period;
    if (!z50_frame_transfer(s)) { return; }
    timer_mod(s->frame_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+period);
}

static void z50_frame_update(Z50LabState *s)
{
    if (!s->v6.frame_model || !s->frame_timer) { return; }
    if (!z50_frame_running(s)) {
        timer_del(s->frame_timer);
        if (s->frame_was_running) {
            s->frame_slot = 0; s->capture_ingress_done = false;
            /* TZ-S109 Э5: the frame stream stopped (record stop or LV exit).
             * Close the finish chain and journal the verdict: closed needs
             * bit 6 on every frame; a single stuck frame predicts the
             * camera's open-file hang (S89/S91). */
            if (s->v6.finish_state == Z50_FINISH_RECORDING) {
                z50_v6_finish_stop(&s->v6);
                fprintf(stderr, "Z50_FINISH_CHAIN event=stop verdict=%s mask=0x%x"
                        " thumbs=%u event40=%u done=%u stuck=%u jpeg_mask=0x%x\n",
                        z50_v6_finish_state_name(&s->v6), s->v6.finish_arrived_mask,
                        s->v6.finish_thumbnails, s->v6.finish_event_40 ? 1u : 0u,
                        s->v6.finish_frames_done, s->v6.finish_frames_stuck,
                        s->v6.finish_jpeg_mask);
            }
        }
        s->frame_was_running = false;
        return;
    }
    s->frame_was_running = true;
    if (!timer_pending(s->frame_timer)) {
        uint64_t period = z50_frame_period(s);
        if (!period) { z50_frame_problem(s, 5, "cadence_unknown"); return; }
        timer_mod(s->frame_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL)+period);
    }
}

static void z50_frame_init(Z50LabState *s)
{
    const char *scene = getenv("Z50_FRAME_SCENE");
    if (scene) {
        gsize length;
        if (!s->v6.frame_model || !g_file_get_contents(scene, &s->frame_scene, &length, NULL) ||
            length != 5600u * 3728u * 2u) {
            error_report("Z50_FRAME_SCENE requires frame model and 5600x3728 LE16 input");
            exit(1);
        }
    }
    const char *video = getenv("Z50_FRAME_VIDEO");
    if (video) {
        gsize length;
        if (!s->v6.frame_model || !g_file_get_contents(video, &s->frame_video, &length, NULL) ||
            length < 32u || memcmp(s->frame_video, "Z50V", 4) != 0) {
            error_report("Z50_FRAME_VIDEO requires frame model and valid .z50vid file");
            exit(1);
        }
        s->frame_video_w      = ldl_le_p(s->frame_video + 4);
        s->frame_video_h      = ldl_le_p(s->frame_video + 8);
        s->frame_video_stride = ldl_le_p(s->frame_video + 12);
        s->frame_video_frames = ldl_le_p(s->frame_video + 16);
        uint64_t plane = (uint64_t)s->frame_video_stride * s->frame_video_h;
        if (s->frame_video_w < 2u || s->frame_video_h < 2u ||
            s->frame_video_stride < (uint64_t)s->frame_video_w * 2u || !s->frame_video_frames ||
            plane > (length - 32u) / s->frame_video_frames) {
            error_report("Z50_FRAME_VIDEO header/length mismatch");
            exit(1);
        }
        fprintf(stderr, "Z50_FRAME_VIDEO path=%s size=%ux%u stride=%u frames=%u hypothesis=1\n",
                video, s->frame_video_w, s->frame_video_h, s->frame_video_stride, s->frame_video_frames);
    }
    s->lcd_live_bridge = g_strcmp0(getenv("Z50_LCD_LIVE_BRIDGE"), "1") == 0;
    if (s->lcd_live_bridge) {
        fprintf(stderr, "Z50_LCD_LIVE_BRIDGE enabled=1 hypothesis=1\n");
    }
    s->frame_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_frame_tick, s);
    const char *p = getenv("Z50_FRAME_PERIOD_NS");
    if (s->v6.frame_model && p) {
        char *end;
        uint64_t value = g_ascii_strtoull(p, &end, 10);
        if (*end || value < 1000000 || value > 1000000000) {
            error_report("Z50_FRAME_PERIOD_NS must be 1000000..1000000000"); exit(1);
        }
        s->frame_period_override = value;
        fprintf(stderr, "Z50_FRAME_CADENCE period_ns=%" PRIu64
                " source=explicit_fixture hypothesis=1\n", value);
    }
}
#endif
