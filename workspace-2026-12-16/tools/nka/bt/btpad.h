/* SPDX-License-Identifier: GPL-3.0-or-later
 * Bluetooth gamepad for NKA applications: the HID host HIDH926 (hidh926.c) in the ARM926 + the stock classic
 * Bluetooth of the camera (mv10/apps/btscan: start, inquiry, events). Docs: docs/research/BT-GAMEPAD-RU.md.
 *
 * 1. btpad_begin: while the ARM926 is held in reset (0x0428105c bit 0 [S 0x101d95d2], the EG loader 0x102f9874 has
 *    copied the stock blob to 0xc1000000) the HIDH926 image is written to 0xc1235d00, the stack handler of
 *    CAM_SetDebugMode (0xc110a420) and the 566 BL sites of the stack log are pointed to it. Then the stock
 *    BluetoothService "mode 0" + "start classic" requests start the ARM926 and CAM_Init [Рљ BTSCAN v5].
 *    The A7 maps 0xc1000000.. non-cacheable (static L1 0x10030000: TEX 4, C 0, B 0) - no A7 cache maintenance;
 *    the ARM926 caches its own image (its L1 0xc1238000: C 1, B 1), so HIDH926 cleans/invalidates by line.
 * 2. btpad_scan: CAM_Inquiry (0x4006 device records, 0x4007 end) [Рљ BTSCAN v5: 8BitDo Pro 2 found].
 * 3. btpad_connect: CAM_SetDebugMode(op) runs hidh_command in the stack task: ACL link, L2CAP 0x11 then 0x13.
 *    Pairing questions (0x4002) are answered yes from btpad_tick (not from the event task).
 * 4. Reports: event 0x4009 p2 'R' -> slot in the shared block; copied to btpad.report.
 * 5. btpad_end: close, stop Bluetooth, stock event handlers back. The ARM926 image stays until the next ARM926
 *    start; a later btpad_begin finds it by magic and version.
 * NOT verified on the camera: everything after the inquiry. [S] static, [U] Unicorn, [Рљ] camera.
 */
#ifndef NKA_BTPAD_H
#define NKA_BTPAD_H
#include <stdint.h>
#include "z50.h"
#include "hidh926.h"
#include "hidh926_blob.h"

#define BT_REGISTER   ((void (*)(uint32_t, void *))0x102fa2cbu)
#define BT_EVENT_SLOT ((uint32_t (*)(uint32_t))0x102fa24du)          /* code -> cell index, 0x57 = none */
#define BT_EVENT_TABLE 0xc1d89270u
#define BT_INQUIRY    ((int32_t (*)(uint32_t, uint32_t, void *))0x102fa50bu)
#define BT_CANCEL     ((int32_t (*)(void *))0x102fa52du)
#define BT_DEBUGMODE  ((int32_t (*)(uint32_t, void *))0x102fa463u)   /* cmd 9, answer 0x1009 */
#define BT_SSPCONFIRM ((int32_t (*)(uint32_t, uint32_t, void *))0x102fa4a5u)
#define BT_START      ((int32_t (*)(const uint32_t *, void *))0x102e77b1u)
#define BT_STOP       ((int32_t (*)(const uint32_t *, void *))0x102e77f9u)
#define BT_MODE       ((int32_t (*)(const uint8_t *, void *))0x102e762du)
#define BT_SVC_CALLBACK  (*(volatile uint32_t *)0xc2963f24u)
#define BT_MODE_CALLBACK (*(volatile uint32_t *)0xc2963f18u)
#define BT_PENDING_CODE  (*(volatile uint16_t *)0xc180e824u)
#define ARM926_RESET     (*(volatile uint32_t *)0x0428105cu)
#define HIDH             ((volatile hidh_shared_t *)HIDH_BASE)
#define BTPAD_DEVICES    6u
#define BTPAD_TEXT       16384u

enum { BTPAD_OFF, BTPAD_STARTING, BTPAD_ON, BTPAD_SEARCHING, BTPAD_CONNECTING, BTPAD_CONNECTED, BTPAD_FAILED };

typedef struct {
    uint8_t address[6];
    char name[22];
    uint32_t cod;
} btpad_device_t;

typedef struct {
    const app_api_t *api;
    volatile uint32_t state, failure, installed;
    volatile uint32_t answers, answer_code, answer_p1, inquiry_done, device_count;
    volatile uint32_t confirm_pending, confirm_device, confirms, pairing, pairing_status;
    volatile uint32_t hid_state, hid_status, hid_events, report_seq, report_length;
    volatile uint8_t report[HIDH_REPORT_MAX];
    btpad_device_t devices[BTPAD_DEVICES];
    uint8_t target[6];
    uint32_t want, retry_at, command_seq, inquiry_at;
    uint32_t old[5];
    char text[BTPAD_TEXT];
    uint32_t text_used, log_seen;
} btpad_t;

static btpad_t btpad;
static const uint16_t BTPAD_CODES[5] = { 0x4002, 0x4005, 0x4006, 0x4007, HIDH_EVENT };

/* ---- journal A:\BTPAD.TXT ---- */
static void bp_put(const char *s)
{
    while (*s && btpad.text_used < BTPAD_TEXT - 3u) { btpad.text[btpad.text_used++] = *s++; }
}
static void bp_hex(uint32_t v, uint32_t digits)
{
    char b[9];
    for (uint32_t i = 0; i < digits; i++) { b[i] = "0123456789ABCDEF"[(v >> ((digits - 1u - i) * 4u)) & 15u]; }
    b[digits] = 0;
    bp_put(b);
}
static void bp_dec(int32_t v)
{
    char b[12]; uint32_t n = 0, u = v < 0 ? 0u - (uint32_t)v : (uint32_t)v;
    if (v < 0) { bp_put("-"); }
    do { b[n++] = (char)('0' + u % 10u); u /= 10u; } while (u);
    while (n) { char c[2] = { b[--n], 0 }; bp_put(c); }
}
static void bp_line(const char *s) { bp_put(s); bp_put("\r\n"); }
static void bp_kv(const char *k, uint32_t v) { bp_put(k); bp_put("="); bp_hex(v, 8); bp_put("\r\n"); }

/* One line of the ARM926 stack log: printf of the stock format with r2, r3 and three stack words. */
static void bp_stack_line(const volatile hidh_log_t *l)
{
    const char *tag = (const char *)(uintptr_t)l->tag, *f = (const char *)(uintptr_t)l->format;
    uint32_t arg = 0;
    if (l->tag < 0xc1000000u || l->tag >= 0xc1240000u || l->format < 0xc1000000u || l->format >= 0xc1240000u) {
        bp_put(" ? "); bp_hex(l->lr, 8); bp_put("\r\n");
        return;
    }
    bp_put(" "); bp_put(tag); bp_put(": ");
    for (uint32_t n = 0; *f && n < 160u; f++, n++) {
        if (*f != '%') { char c[2] = { *f, 0 }; if (*f != '\n' && *f != '\r') { bp_put(c); } continue; }
        f++;
        while (*f == '-' || *f == '#' || *f == '0' || (*f >= '1' && *f <= '9') || *f == 'l' || *f == 'h') { f++; }
        uint32_t v = arg < 5u ? l->arg[arg] : 0;
        arg++;
        if (*f == 'd' || *f == 'i') { bp_dec((int32_t)v); }
        else if (*f == 'u') { bp_dec((int32_t)v); }
        else if (*f == 'x' || *f == 'X' || *f == 'p') { bp_hex(v, 8); }
        else if (*f == 'c') { char c[2] = { (char)v, 0 }; bp_put(c); }
        else if (*f == 's') { if (v >= 0xc1000000u && v < 0xc1240000u) { bp_put((const char *)(uintptr_t)v); } else { bp_hex(v, 8); } }
        else if (*f == '%') { bp_put("%"); arg--; }
        else if (!*f) { break; }
    }
    bp_put("\r\n");
}

static void bp_stack_log(void)
{
    uint32_t n = HIDH->log_count;
    if (!btpad.installed || HIDH->magic != HIDH_MAGIC) { return; }
    if (n < btpad.log_seen) { btpad.log_seen = 0; }                 /* the ARM926 started again */
    if (n - btpad.log_seen > HIDH_LOG) { bp_put(" ... "); bp_dec((int32_t)(n - btpad.log_seen - HIDH_LOG)); bp_line(" lines lost"); btpad.log_seen = n - HIDH_LOG; }
    for (; btpad.log_seen != n; btpad.log_seen++) { bp_stack_line(&HIDH->log[btpad.log_seen & (HIDH_LOG - 1u)]); }
}

static void bp_save(void)
{
    z50_save(btpad.api, "A:\\BTPAD.TXT", btpad.text, btpad.text_used);
}

/* ---- event handlers: they run in the task that receives the ARM926 messages; copy and return ---- */
static void bp_on_answer(uint32_t code, uint32_t p1, uint32_t p2)
{
    (void)p2;
    btpad.answer_code = code;
    btpad.answer_p1 = p1;
    btpad.answers++;
}

static void bp_on_event(uint32_t code, uint32_t p1, uint32_t p2)
{
    if (code == 0x4002u) {                                          /* CAM_CONFIRM_REQ: p1 = device, p2 = number */
        btpad.confirm_device = p1;
        btpad.confirm_pending = 1;
    } else if (code == 0x4005u) {                                   /* CAM_PAIRING_COMPLETE */
        btpad.pairing++;
        btpad.pairing_status = p2;
    } else if (code == 0x4006u) {                                   /* CAM_INQUIRY_DEVICE: record of 0x110 bytes */
        const uint8_t *r = (const uint8_t *)(uintptr_t)p1;
        uint32_t i = 0, n = btpad.device_count;
        if (p1 < 0xc0000000u || p1 >= 0xd0000000u - 0x110u) { return; }
        for (; i < n; i++) {
            uint32_t k = 0;
            while (k < 6 && btpad.devices[i].address[k] == r[1 + k]) { k++; }
            if (k == 6) { break; }
        }
        if (i >= BTPAD_DEVICES) { return; }
        for (uint32_t k = 0; k < 6; k++) { btpad.devices[i].address[k] = r[1 + k]; }
        btpad.devices[i].cod = *(const uint32_t *)(const void *)(r + 8);
        if (r[0] & 1u) {
            uint32_t k = 0;
            for (; k + 1u < sizeof btpad.devices[i].name && r[0x10 + k]; k++) { btpad.devices[i].name[k] = (char)r[0x10 + k]; }
            btpad.devices[i].name[k] = 0;
        }
        if (i == n) { btpad.device_count = n + 1u; }
    } else if (code == 0x4007u) {
        btpad.inquiry_done = 1;
    } else if (code == HIDH_EVENT && (p2 & 0xff000000u) == HIDH_TAG_REPORT) {
        uint32_t length = p2 & 0xffu;
        const volatile hidh_report_t *slot = (const volatile hidh_report_t *)(uintptr_t)p1;
        if (p1 < HIDH_BASE + HIDH_OFFSET_RING || p1 >= HIDH_BASE + HIDH_OFFSET_LOGN || length > HIDH_REPORT_MAX) { return; }
        btpad.report_seq++;                                         /* odd while the copy is not complete */
        for (uint32_t i = 0; i < length; i++) { btpad.report[i] = slot->data[i]; }
        btpad.report_length = length;
        btpad.report_seq++;
    } else if (code == HIDH_EVENT && (p2 & 0xff000000u) == HIDH_TAG_STATUS) {
        btpad.hid_state = p1 & 0xffffu;
        btpad.hid_status = p1 >> 16;
        btpad.hid_events++;
    }
}

/* Latest report into out (HIDH_REPORT_MAX bytes); returns its length, 0 = none yet. */
static uint32_t btpad_report(uint8_t *out)
{
    for (uint32_t tries = 0; tries < 4u; tries++) {
        uint32_t seq = btpad.report_seq, n = btpad.report_length;
        if (seq & 1u) { continue; }
        for (uint32_t i = 0; i < n; i++) { out[i] = btpad.report[i]; }
        if (seq == btpad.report_seq) { return seq ? n : 0; }
    }
    return 0;
}

/* ---- the stock BluetoothService ---- */
static volatile uint32_t bp_done, bp_ok;
static void bp_on_service(uint32_t code, const uint32_t *result)
{
    (void)code;
    bp_ok = (uint32_t)(uintptr_t)result >= 0xc0000000u && (uint32_t)(uintptr_t)result < 0xd0000000u ? *result : 0xbadu;
    bp_done = 1;
}

static uint32_t bp_wait(uint32_t tenths)
{
    for (uint32_t i = 0; i < tenths && !bp_done; i++) { btpad.api->tk_dly_tsk(100); }
    return bp_done && bp_ok == 1u;
}

/* ---- installing HIDH926 into the ARM926 RAM ---- */
static int32_t bp_install(void)
{
    volatile uint8_t *area = (volatile uint8_t *)HIDH_BASE;
    volatile uint32_t *table = (volatile uint32_t *)HIDH_TABLE_WORD;
    if (HIDH->magic == HIDH_MAGIC && HIDH->version == HIDH_VERSION && *table == HIDH_ENTRY_COMMAND) {
        return 2;                                                   /* the ARM926 runs it already */
    }
    if (!(ARM926_RESET & 1u)) { return -1; }                        /* the ARM926 runs the stock code */
    if (*table != HIDH_TABLE_STOCK) { return -2; }
    for (uint32_t i = 0; i < HIDH_IMAGE_SIZE; i++) { if (area[i]) { return -3; } }
    for (uint32_t i = 0; i < HIDH_LOG_SITES; i++) {
        volatile uint16_t *h = (volatile uint16_t *)HIDH_SITES[i].at;
        if (h[0] != HIDH_SITES[i].stock[0] || h[1] != HIDH_SITES[i].stock[1]) { return -4; }
    }
    for (uint32_t i = 0; i < HIDH_IMAGE_SIZE; i++) { area[i] = HIDH_IMAGE[i]; }
    for (uint32_t i = 0; i < HIDH_LOG_SITES; i++) {
        volatile uint16_t *h = (volatile uint16_t *)HIDH_SITES[i].at;
        h[0] = HIDH_SITES[i].hook[0];
        h[1] = HIDH_SITES[i].hook[1];
    }
    *table = HIDH_ENTRY_COMMAND;
    __asm__ volatile("dsb" ::: "memory");
    if (!(ARM926_RESET & 1u)) { return -5; }                        /* started while writing: state unknown */
    for (uint32_t i = 0; i < HIDH_IMAGE_SIZE; i++) { if (area[i] != HIDH_IMAGE[i]) { return -6; } }
    return 1;
}

static void bp_handlers(int on)
{
    for (uint32_t i = 0; i < 5u; i++) {
        uint32_t cell = BT_EVENT_SLOT(BTPAD_CODES[i]);
        if (cell >= 0x57u) { continue; }
        if (on) { btpad.old[i] = *(volatile uint32_t *)(BT_EVENT_TABLE + cell * 4u); BT_REGISTER(BTPAD_CODES[i], (void *)bp_on_event); }
        else { BT_REGISTER(BTPAD_CODES[i], (void *)(uintptr_t)btpad.old[i]); }
    }
}

/* Writes the command line and runs CAM_SetDebugMode(op); the answer is hidh_command's result. */
static uint32_t bp_command(uint32_t op)
{
    volatile hidh_command_t *c = &HIDH->command;
    uint32_t seen;
    for (uint32_t i = 0; i < 30u && BT_PENDING_CODE != 0xffffu; i++) { btpad.api->tk_dly_tsk(50); }
    c->magic = HIDH_COMMAND_MAGIC;
    c->seq = ++btpad.command_seq;
    c->op = op;
    for (uint32_t i = 0; i < 6u; i++) { c->address[i] = btpad.target[i]; }
    __asm__ volatile("dsb" ::: "memory");
    seen = btpad.answers;
    int32_t r = BT_DEBUGMODE(op, (void *)bp_on_answer);
    bp_put("cmd "); bp_dec((int32_t)op); bp_put(" ret="); bp_dec(r);
    if (r != 2) { bp_line(""); return 0xffff0000u | (uint32_t)r; }
    for (uint32_t i = 0; i < 40u && btpad.answers == seen; i++) { btpad.api->tk_dly_tsk(50); }
    bp_put(" answer="); bp_hex(btpad.answer_code, 4); bp_put(":"); bp_hex(btpad.answer_p1, 8); bp_line("");
    bp_stack_log();
    return btpad.answers != seen && btpad.answer_code == 0x1009u ? btpad.answer_p1 : 0xfffe0000u;
}

/* Starts Bluetooth with HIDH926. Returns 1, or 0 with btpad.failure set (shown to the user). */
static int btpad_begin(const app_api_t *api)
{
    static const uint8_t mode = 0;
    uint32_t request[6] = { 1, 0, 0, 0, 0, 0 };
    btpad.api = api;
    if (btpad.state != BTPAD_OFF) { return btpad.state != BTPAD_FAILED; }
    btpad.state = BTPAD_STARTING;
    bp_line("BTPAD v1");
    bp_kv("arm926 reset", ARM926_RESET);
    bp_kv("pending", BT_PENDING_CODE);
    int32_t r = bp_install();
    bp_put("install "); bp_dec(r); bp_line("");
    if (r < 0) { btpad.failure = 0x100u + (uint32_t)-r; btpad.state = BTPAD_FAILED; bp_save(); return 0; }
    btpad.installed = 1;
    btpad.log_seen = HIDH->log_count;
    bp_handlers(1);
    bp_save();
    bp_done = 0; bp_ok = 0;
    BT_MODE(&mode, (void *)bp_on_service);
    uint32_t ok = bp_wait(100);
    bp_kv("mode0", ok | bp_done << 4);
    bp_done = 0; bp_ok = 0;
    BT_START(request, (void *)bp_on_service);
    ok = bp_wait(450);
    bp_kv("start", ok | bp_done << 4);
    bp_kv("arm926 reset", ARM926_RESET);
    if (!ok) { btpad.failure = 0x200u; btpad.state = BTPAD_FAILED; bp_stack_log(); bp_save(); return 0; }
    api->tk_dly_tsk(1500);
    uint32_t s = bp_command(HIDH_OP_STATUS);
    bp_kv("hidh status", s);
    bp_kv("hidh commands", HIDH->status_line.commands);
    bp_kv("stack log lines", HIDH->log_count);
    bp_stack_log();
    bp_save();
    if (s != 0) { btpad.failure = 0x300u; btpad.state = BTPAD_FAILED; return 0; }
    btpad.state = BTPAD_ON;
    return 1;
}

static void btpad_scan(void)
{
    if (btpad.state < BTPAD_ON || btpad.state == BTPAD_FAILED) { return; }
    btpad.inquiry_done = 0;
    int32_t r = BT_INQUIRY(8, 20, (void *)bp_on_answer);
    bp_put("inquiry ret="); bp_dec(r); bp_line("");
    btpad.inquiry_at = z50_ms();
    if (r == 2) { btpad.state = BTPAD_SEARCHING; }
}

static void btpad_connect(const uint8_t *address)
{
    if (btpad.state < BTPAD_ON || btpad.state == BTPAD_FAILED) { return; }
    if (btpad.state == BTPAD_SEARCHING) {
        BT_CANCEL((void *)bp_on_answer);
        for (uint32_t i = 0; i < 30u && BT_PENDING_CODE != 0xffffu; i++) { btpad.api->tk_dly_tsk(100); }
    }
    for (uint32_t i = 0; i < 6u; i++) { btpad.target[i] = address[i]; }
    btpad.want = 1;
    btpad.state = BTPAD_CONNECTING;
    uint32_t r = bp_command(HIDH_OP_OPEN);
    bp_kv("open", r);
    btpad.retry_at = z50_ms() + 8000u;
    if (r != 0 && r != 2u) { btpad.state = BTPAD_ON; }
}

/* Call often from the application's task: answers pairing questions, follows the HID state. */
static void btpad_tick(void)
{
    if (btpad.state < BTPAD_ON || btpad.state == BTPAD_FAILED) { return; }
    if (btpad.confirm_pending) {
        btpad.confirm_pending = 0;
        int32_t r = BT_SSPCONFIRM(btpad.confirm_device, 1, (void *)bp_on_answer);
        btpad.confirms++;
        bp_put("ssp confirm ret="); bp_dec(r); bp_line("");
    }
    if (btpad.state == BTPAD_SEARCHING && (btpad.inquiry_done || z50_ms() - btpad.inquiry_at > 20000u)) {
        btpad.state = BTPAD_ON;
    }
    if (btpad.state == BTPAD_CONNECTING && btpad.hid_state == HIDH_READY) { btpad.state = BTPAD_CONNECTED; bp_line("connected"); }
    if (btpad.state == BTPAD_CONNECTED && btpad.hid_state != HIDH_READY) { btpad.state = BTPAD_ON; bp_line("lost"); }
    if (btpad.state == BTPAD_CONNECTING && (int32_t)(z50_ms() - btpad.retry_at) > 0 && btpad.hid_state != HIDH_READY) {
        btpad.state = BTPAD_ON;                                     /* gave up for now; the caller may retry */
        bp_kv("connect timeout, hid state", btpad.hid_state | btpad.hid_status << 16);
    }
}

static void btpad_end(void)
{
    uint32_t request[2] = { 1, 0 };
    if (btpad.state == BTPAD_OFF) { return; }
    if (btpad.installed && btpad.state != BTPAD_FAILED) {
        if (btpad.state == BTPAD_SEARCHING) { BT_CANCEL((void *)bp_on_answer); }
        bp_kv("close", bp_command(HIDH_OP_CLOSE));
        btpad.api->tk_dly_tsk(500);
    }
    for (uint32_t i = 0; i < 40u && BT_PENDING_CODE != 0xffffu; i++) { btpad.api->tk_dly_tsk(100); }
    if (btpad.installed) { bp_handlers(0); }
    bp_stack_log();                                                 /* before the stop: the ARM926 may be reset */
    bp_done = 0;
    BT_STOP(request, (void *)bp_on_service);
    bp_wait(100);
    if (BT_SVC_CALLBACK == (uint32_t)(uintptr_t)bp_on_service) { BT_SVC_CALLBACK = 0; }
    if (BT_MODE_CALLBACK == (uint32_t)(uintptr_t)bp_on_service) { BT_MODE_CALLBACK = 0; }
    bp_kv("stopped", bp_done);
    bp_kv("arm926 reset", ARM926_RESET);
    bp_kv("reports", btpad.report_seq / 2u);
    bp_save();
    btpad.state = BTPAD_OFF;
}
#endif
