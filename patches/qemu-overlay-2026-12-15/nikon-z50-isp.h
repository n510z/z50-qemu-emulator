/* Z50 port: device behavior and address comments inherited from Z30;
 * validate each against Z50 traces before treating it as Z50 evidence. */
/* Ported from WonderLantern Z7 C3.80: hardware semantics are
 * compatibility hypotheses until observed with Z50 C1.20. See NOTICE.md. */
/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Opt-in functional ISP experiment. This models a complete raster transaction
 * across the observed 2038 -> tiled 40000000 stream -> 2010 pipeline. It reads
 * guest RAW DMA buffers and writes only native submitted output descriptors.
 * RGGB/u16, sRGB tone response and NV12 are explicit layout/algorithm hypotheses,
 * not an implementation of Nikon's proprietary denoise/calibration operators.
 * No GUI pixels or exposure reports are synthesized here. */

/* Native reset/drain uses a separate, bounded in-place format-2 transfer.
 * Ported from upstream/z6-qemu/qemu/nikon-functional-isp.h. */
static bool z50_image_dummy_ready(Z50LabState *s)
{
    uint32_t *r = s->image_processor_config[0];
    return s->image_process_test && (r[8 / 4] & 1) &&
        r[0x48 / 4] == 0x0014000e && r[0x300 / 4] == 2 &&
        r[0x3e8 / 4] == 2 && r[0x30c / 4] == 32 && r[0x3f0 / 4] == 32 &&
        r[0x310 / 4] == r[0x3ec / 4] && z50_copy_ram_range(r[0x310 / 4], 448);
}

static bool z50_image_process_ready(Z50LabState *s)
{
    return s->image_process_test && s->capture_test_running &&
        s->capture_native0_frames > s->image_process_last_input &&
        (s->image_processor_config[0][8 / 4] & 1) &&
        /* Z7 C3.80 enabled bank1; Z50 C1.20 (lv279) enables only bank0. */
        ((s->image_command_config[0][0] & 1) || (s->image_command_config[1][0] & 1)) &&
        (s->image_sequence_config[8 / 4] & 1) && s->capture_native0_frames;
}

static void z50_image_process_schedule(Z50LabState *s)
{
    if (z50_image_process_ready(s) || z50_image_dummy_ready(s)) {
        timer_mod(s->image_process_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000);
    }
}

static void z50_image_raw_irq(Z50LabState *s)
{
    uint32_t *r = s->image_processor_config[0];
    qemu_set_irq(qdev_get_gpio_in(DEVICE(s->priv), 99 - 32),
                 (r[0x24 / 4] & r[0x20 / 4]) != 0);
}

static void z50_image_drain_tick(void *opaque)
{
    Z50LabState *s = opaque;
    if (s->image_drain_requests != 15) { return; }
    s->image_drain_requests = 0;
    /* Native101059f6 requests drain on54/60/6c/78. 100d5652 accumulates
     * status014a0000, calls10105a2a, then wakes IMPMIPU0's stop wait80.
     * Raster DMA is synchronous in this functional model; after cancelling
     * its timer all four channels are idle, even when TG has already stopped.
     * No new frame or pixel completion is implied by this stop handshake. */
    s->image_processor_config[0][8 / 4] &= ~1u;
    s->image_processor_config[0][0x24 / 4] |= 0x014a0000;
    z50_image_raw_irq(s);
    fprintf(stderr, "Z50_IMAGE_DRAIN_COMPLETE irq99_status=0x014a0000 channels=4 new_frames=0\n");
}

static void z50_image_process_tick(void *opaque)
{
    Z50LabState *s = opaque;
    g_autofree uint8_t *raw = NULL;
    if (z50_image_dummy_ready(s)) {
        uint32_t *r = s->image_processor_config[0];
        uint8_t data[448], readback[448];
        cpu_physical_memory_read(r[0x310 / 4], data, sizeof(data));
        cpu_physical_memory_write(r[0x3ec / 4], data, sizeof(data));
        cpu_physical_memory_read(r[0x3ec / 4], readback, sizeof(readback));
        g_assert(!memcmp(data, readback, sizeof(data)));
        r[8 / 4] &= ~1u;
        r[0x24 / 4] |= 2;
        z50_image_raw_irq(s);
        fprintf(stderr, "Z50_IMAGE_DUMMY_DRAIN bytes=448 source=%x irq99_status=2 new_frames=0 packing_verified=0 hypothesis=1\n", r[0x310 / 4]);
        return;
    }
    if (!z50_image_process_ready(s)) { return; }
    int64_t host_start = g_get_monotonic_time();
    uint32_t *raw_regs = s->image_processor_config[0];
    /* Source window from the submitted descriptor: +48 = width<<16|height in
     * LE-u16 samples, +30c = row stride in bytes (Z7 traced 1380x918/5568,
     * Z50 C1.20 lv279 1398x932/3776). Window origin (0,0) and RGGB order
     * are hypotheses. Validate every transaction before writing anything. */
    const unsigned raw_stride = raw_regs[0x30c / 4];
    const unsigned win_w = raw_regs[0x48 / 4] >> 16, win_h = raw_regs[0x48 / 4] & 0xffff;
    const size_t raw_bytes = (size_t)raw_stride * win_h;
    if (!win_w || !win_h || (win_w & 1) || (win_h & 1) || win_w > 8192 || win_h > 8192 ||
        raw_stride < win_w * 2 || raw_stride > 0x8000 || (raw_stride & 3)) { goto unsupported; }
    /* Output transfer channels whose command-list entries are addresses.
     * Z7 used channels 3..5; Z50 C1.20 submits 1..3 (channel 8 has the
     * non-address marker 80000000). The first three valid ones are used. */
    unsigned channels[3], nchannels = 0;
    for (unsigned channel = 0; channel < 16 && nchannels < 3; channel++) {
        uint32_t *r = s->image_transfer_config[channel];
        uint32_t dst = s->image_command_lists[0][channel];
        if (r[0] == 0x09000201 && dst && dst != 0x80000000) { channels[nchannels++] = channel; }
    }
    if (!nchannels) { goto unsupported; }
    for (unsigned frame = 0; frame < 4; frame++) {
        uint32_t src = raw_regs[0x310 / 4 + frame];
        if (!z50_display_ram_range(src, raw_bytes)) { goto unsupported; }
        for (unsigned i = 0; i < nchannels; i++) {
            unsigned channel = channels[i];
            uint32_t *r = s->image_transfer_config[channel];
            unsigned w = r[8] & 0x7fff, h = r[8] >> 16, stride = r[4];
            uint32_t dst = s->image_command_lists[0][frame * 16 + channel];
            uint64_t uv = (uint64_t)dst + r[10];
            if (r[0] != 0x09000201 || !w || !h || (w & 1) || (h & 1) ||
                w > 1920 || h > 1280 || stride < w || stride > 2048 ||
                r[10] < (uint64_t)stride * h || uv > UINT32_MAX ||
                !z50_copy_ram_range(dst, (uint64_t)stride * h) ||
                !z50_copy_ram_range(uv, (uint64_t)stride * (h / 2))) { goto unsupported; }
        }
    }
    if (!s->image_pixels) {
        s->image_pixels = z50_isp_images_new(g_strcmp0(getenv("Z50_ISP_DISABLE_CACHE"), "1") == 0);
    }
    raw = g_malloc(raw_bytes);
    for (unsigned frame = 0; frame < 4; frame++) {
        uint32_t src = raw_regs[0x310 / 4 + frame];
        cpu_physical_memory_read(src, raw, raw_bytes);
        z50_isp_images_input(s->image_pixels, raw, raw_bytes, win_w / 2, win_h / 2, raw_stride);
        fprintf(stderr, "Z50_IMAGE_PROCESS_INPUT frame=%u source=0x%08x window=%ux%u stride=%u bytes=%zu sha256=%s\n",
                frame, src, win_w, win_h, raw_stride, raw_bytes, s->image_pixels->sha);
        for (unsigned i = 0; i < nchannels; i++) {
            unsigned channel = channels[i];
            uint32_t *r = s->image_transfer_config[channel];
            unsigned w = r[8] & 0x7fff, h = r[8] >> 16, stride = r[4];
            uint32_t dst = s->image_command_lists[0][frame * 16 + channel];
            size_t ybytes = (size_t)stride * h, uvbytes = ybytes / 2;
            const uint8_t *yplane = z50_isp_images_output(s->image_pixels, i, w, h, stride);
            if (!yplane) { goto unsupported; }
            const uint8_t *uvplane = yplane + ybytes;
            cpu_physical_memory_write(dst, yplane, ybytes);
            cpu_physical_memory_write(dst + r[10], uvplane, uvbytes);
            fprintf(stderr, "Z50_IMAGE_PROCESS_OUTPUT frame=%u channel=%u y=0x%08x uv=0x%08x width=%u height=%u stride=%u layout=NV12_hypothesis\n",
                    frame, channel, dst, dst + r[10], w, h, stride);
        }
    }
    ++s->image_process_batches;
    s->image_process_last_input = s->capture_native0_frames;
    /* Native table a1801dd0 maps status20100020 bit2 -> logical1
     * (bank0 / VMAP callback100a4716), bit3 -> logical80 (bank1 /
     * callback100a475a). Both command banks participate in this raster.
     * Bank0's submitted job a2357d88 has callback100a4717 at +3c.
     * Report only enabled banks, after the actual output writes above.
     * Per-unit2010001c dispatches a different event42173082. */
    uint32_t bank_complete = 8;
    if (s->image_command_config[0][0] & 1) { bank_complete |= 4; }
    s->engine_regs[8] |= bank_complete;
    z50_engine_irq(s);
    /* 101053cc -> 100d5652 -> 100a4fac event42170805: bit1 is
     * RAW input completion; bit12 at100a5168 completes MIPU processing
     * and wakes a23307c8/0x200000. Both are enabled by native mask1402.
     * This functional transaction has completed input AND output DMA.
     * Bit10 is a separate stop indication, not a frame completion. */
    raw_regs[0x24 / 4] |= 0x1002;
    z50_image_raw_irq(s);
    s->image_process_host_us += g_get_monotonic_time() - host_start;
    fprintf(stderr, "Z50_IMAGE_PROCESS_BATCH batches=%u raw_inputs=4 outputs=%u irq102_status20=0x%x irq99=0x1002 bit_accurate=0 host_us=%" PRId64 " cache_hits=%" PRIu64 " cache_misses=%" PRIu64 "\n",
            s->image_process_batches, 4 * nchannels, bank_complete, s->image_process_host_us, s->image_pixels->hits, s->image_pixels->misses);
    return;
unsupported:
    fprintf(stderr, "Z50_IMAGE_PROCESS_REJECT unsupported_geometry_or_unmapped_descriptor completion=0\n");
}
