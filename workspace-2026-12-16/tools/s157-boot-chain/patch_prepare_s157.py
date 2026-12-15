"""S157: add EX MCU power-on frames (Z50_EXMCU_BOOT_FRAMES) to emulator/prepare_z50.py. Idempotent."""
from pathlib import Path

P = Path(r'Z:/proshivka/emulator/emulator/prepare_z50.py')
text = P.read_text(encoding='utf-8')
if 'Z50_EXMCU_BOOT_FRAMES' in text:
    print('already patched'); raise SystemExit

OLD = '''        if (!version_reply && tx[8] != 8 && tx[8] != 0xa && tx[8] != 0xc) {
            fprintf(stderr, "Z50_EXMCU_SYSTEM_UNMODELED request=%u length=%u\\\\n", tx[8], length);
        }
    }
    uint8_t response = valid && tx[0] == 9 && tx[8] == 2 && length == 6 ? 3 :\'\'\'
'''
NEW = '''        if (!version_reply && tx[8] != 8 && tx[8] != 0xa && tx[8] != 0xc) {
            fprintf(stderr, "Z50_EXMCU_SYSTEM_UNMODELED request=%u length=%u\\\\n", tx[8], length);
        }
        if (version_reply) { z50_exmcu_boot_arm(s); }
    }
    uint8_t response = valid && tx[0] == 9 && tx[8] == 2 && length == 6 ? 3 :\'\'\'
            # S157 EX MCU power-on frames (Z50_EXMCU_BOOT_FRAMES, opt-in). On a
            # camera the MCU sends frames nobody requested: the settings backup on
            # channel 0x10 (EG receiver 0x1008e93a, decoder 0x10242608 -> event
            # 0x03020001 -> groups 0x32/0x33 + setting 0x3400 = 1, which the
            # startup window 0x101fe95c polls) and key frames on channel 2
            # (decoder 0x10245fd6). Without them QEMU waits forever in the startup
            # window. The bodies are caller data (z50_input.camera_status_env,
            # camera dumps); this model only queues them after the version reply.
            edits['    QEMUTimer *exmcu_capture_sync_timer;\\n'] = \'\'\'    QEMUTimer *exmcu_capture_sync_timer;
    QEMUTimer *exmcu_boot_timer;
    bool exmcu_boot_armed;
    unsigned exmcu_boot_next;
\'\'\'
            edits[\'\'\'        s->exmcu_capture_sync_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL,
                                                 z50_exmcu_capture_sync_complete, s);
\'\'\']=\'\'\'        s->exmcu_capture_sync_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL,
                                                 z50_exmcu_capture_sync_complete, s);
        s->exmcu_boot_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_exmcu_boot_frame, s);
\'\'\'
            edits['static void z50_exmcu_packet(Z50LabState *s)\\n{\\n']=\'\'\'/* Z50_EXMCU_BOOT_FRAMES = "delay_ms:channel:route:hexbody;..." - the delay of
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

static void z50_exmcu_boot_frame(void *opaque)
{
    Z50LabState *s = opaque;
    unsigned delay, channel, route;
    int used = 0;
    const char *entry = z50_exmcu_boot_entry(s->exmcu_boot_next, &delay);
    if (!entry || sscanf(entry, "%u:%u:%u:%n", &delay, &channel, &route, &used) != 3 || !used) {
        fprintf(stderr, "Z50_EXMCU_BOOT_FRAME_REJECT index=%u reason=format\\\\n", s->exmcu_boot_next);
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
    fprintf(stderr, "Z50_EXMCU_BOOT_FRAME index=%u channel=%u route=%u length=%u queued=%u supplied=1\\\\n",
            s->exmcu_boot_next, channel, route, length, s->exmcu_rx_count);
    z50_exmcu_irq(s);
    if (z50_exmcu_boot_entry(++s->exmcu_boot_next, &delay)) {
        timer_mod(s->exmcu_boot_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + delay * 1000000LL);
    }
}

static void z50_exmcu_packet(Z50LabState *s)
{
\'\'\'
'''
assert text.count(OLD) == 1, 'anchor'
text = text.replace(OLD, NEW)
P.write_text(text, encoding='utf-8', newline='\n')
print('patched')
