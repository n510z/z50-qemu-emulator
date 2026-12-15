/* SPDX-License-Identifier: GPL-3.0-or-later
 * HIDH926: Bluetooth HID host for the Z50 ARM926 (C2.60 blob, runs at 0xc1000000), put into the ARM926 RAM by an
 * NKA application while the ARM926 is held in reset (EG loader 0x102f9874 copies the stock blob before every start).
 * Nothing of this is in the flash: the next ARM926 start runs the stock blob again.
 *
 * Stock functions (static, mv10/BT-HID-RU.md):
 *   0xc1076a08 L2CAP_RegisterPsm(psm)       psm {+0 callback(cid, info), +4 psm, +6 localMtu, +8 minRemoteMtu, +0xc, +0x10}
 *   0xc1076a4a L2CAP_ConnectReq(psm, remote psm, remDev, settings, &cid)   2 = pending
 *   0xc1076ac6 L2CAP_ConnectRsp(cid, result, settings)
 *   0xc1076af6 L2CAP_DisconnectReq(cid)
 *   0xc1054090 CMGR_RegisterHandler(h, cb)  cb(h, event, status): 1 = data link up (SPP 0xc1057d74)
 *   0xc105444c CMGR_CreateDataLink(h, addr) 0 = link exists, 2 = pending
 *   0xc1053c3e CMGR_GetRemoteDevice(h)
 *   0xc1096c06 answer of a CAM command (channel 2), 0xc1096c1e event to the EG (code, p1, p2)
 * L2CAP callback info (RFCOMM 0xc108840c): +0 event (1 connect ind, 2 connected, 4 disconnected, 5 data),
 *   +2 status, +4 remDev, +0x10 data length, +0x1c data.
 * Entry: the stack-task handler of CAM_SetDebugMode (class 1 code 0x0b, table word 0xc110a420); the parameter is the
 * operation, its arguments are in the command line of the shared block, written by the EG before the call.
 * Log: every call of the disabled stack log 0xc11047ec (566 BL sites) is pointed to hidh_log.
 */
#include <stdint.h>
#include "hidh926.h"

#define FW(a) ((uintptr_t)(a) | 1u)
#define REGISTER_PSM   ((int32_t (*)(void *))FW(0xc1076a08))
#define CONNECT_REQ    ((int32_t (*)(void *, uint32_t, void *, void *, uint16_t *))FW(0xc1076a4a))
#define CONNECT_RSP    ((int32_t (*)(uint32_t, uint32_t, void *))FW(0xc1076ac6))
#define DISCONNECT_REQ ((int32_t (*)(uint32_t))FW(0xc1076af6))
#define CMGR_REGISTER  ((int32_t (*)(void *, void *))FW(0xc1054090))
#define CMGR_LINK      ((int32_t (*)(void *, const uint8_t *))FW(0xc105444c))
#define CMGR_DEVICE    ((void *(*)(void *))FW(0xc1053c3e))
#define CAM_ANSWER     ((void (*)(uint32_t, uint32_t, uint32_t, const uint32_t *))FW(0xc1096c06))
#define CAM_EVENT      ((void (*)(uint32_t, uint32_t, uint32_t))FW(0xc1096c1e))

#define PSM_HID_CONTROL   0x11u
#define PSM_HID_INTERRUPT 0x13u

static uint32_t psm[16];            /* L2capPsm; the stack keeps the pointer */
static uint32_t cmgr[0xb4 / 4];     /* CmgrHandler */
static uint8_t device[8];           /* BD_ADDR, stack order (least significant byte first) */
static void *remote;
static uint32_t registered;

__attribute__((section(".shared"), used)) hidh_shared_t hidh = {
    .magic = HIDH_MAGIC, .version = HIDH_VERSION,
};

/* ---- ARM926 cache, by line (ARMv5: cp15 c7) ---- */
__attribute__((target("arm"), noinline)) static void line_clean(const volatile void *p)
{
    __asm__ volatile("mcr p15, 0, %0, c7, c10, 1\n\tmcr p15, 0, %1, c7, c10, 4" :: "r"(p), "r"(0) : "memory");
}

__attribute__((target("arm"), noinline)) static void line_drop(const volatile void *p)
{
    __asm__ volatile("mcr p15, 0, %0, c7, c6, 1" :: "r"(p) : "memory");
}

static void publish(void)
{
    hidh.status_line.stamp++;
    line_clean(&hidh.status_line);
}

static void status_event(uint32_t detail)
{
    publish();
    CAM_EVENT(HIDH_EVENT, hidh.status_line.state | hidh.status_line.status << 16, HIDH_TAG_STATUS | (detail & 0xffffu));
}

static void fail(uint32_t status, uint32_t detail)
{
    hidh.status_line.state = HIDH_ERROR;
    hidh.status_line.status = status;
    status_event(detail);
}

static void connect_control(void)
{
    uint16_t cid = 0;
    int32_t r;
    remote = CMGR_DEVICE(cmgr);
    if (!remote) { fail(0x11, 0x101); return; }
    r = CONNECT_REQ(psm, PSM_HID_CONTROL, remote, 0, &cid);
    if (r != 2) { fail((uint32_t)r, 0x102); return; }
    hidh.status_line.cid_control = cid;
    hidh.status_line.state = HIDH_CONTROL;
    status_event(0x103);
}

static void on_link(void *handler, uint32_t event, uint32_t status)
{
    (void)handler;
    hidh.status_line.link_events++;
    hidh.status_line.last_link = event | status << 16;
    if (event == 1u) {
        if (status) { fail(status, 0x201); } else if (hidh.status_line.state == HIDH_LINKING) { connect_control(); }
    } else {
        publish();
    }
}

static void report(const uint8_t *data, uint32_t length)
{
    uint32_t seq = hidh.status_line.reports, i;
    hidh_report_t *slot = &hidh.ring[seq & (HIDH_RING - 1u)];
    if (length > HIDH_REPORT_MAX) { length = HIDH_REPORT_MAX; }
    slot->length = (uint8_t)length;
    slot->seq = (uint8_t)seq;
    for (i = 0; i < length; i++) { slot->data[i] = data[i]; }
    line_clean(slot);
    hidh.status_line.reports = seq + 1u;
    CAM_EVENT(HIDH_EVENT, (uint32_t)(uintptr_t)slot, HIDH_TAG_REPORT | (seq & 0xffffu) << 8 | length);
}

static void on_channel(uint32_t cid, const uint8_t *info)
{
    uint32_t event = info[0], status = *(const uint16_t *)(const void *)(info + 2);
    hidh_status_t *s = &hidh.status_line;
    s->channel_events++;
    s->last_channel = event | cid << 16;
    if (event == 1u) {                                     /* the pad opens a channel itself (reconnection) */
        if (!s->cid_control) { s->cid_control = (uint16_t)cid; } else { s->cid_interrupt = (uint16_t)cid; }
        remote = *(void *const *)(const void *)(info + 4);
        CONNECT_RSP(cid, 0, 0);
        status_event(0x301);
    } else if (event == 2u) {
        if (cid == s->cid_control && !s->cid_interrupt) {
            uint16_t intr = 0;
            int32_t r;
            if (!remote) { remote = *(void *const *)(const void *)(info + 4); }
            r = CONNECT_REQ(psm, PSM_HID_INTERRUPT, remote, 0, &intr);
            if (r != 2) { fail((uint32_t)r, 0x302); return; }
            s->cid_interrupt = intr;
            s->state = HIDH_INTERRUPT;
            status_event(0x303);
        } else if (cid == s->cid_interrupt) {
            s->state = HIDH_READY;
            s->status = 0;
            status_event(0x304);
        }
    } else if (event == 4u) {
        if (cid == s->cid_interrupt) { s->cid_interrupt = 0; }
        if (cid == s->cid_control) { s->cid_control = 0; }
        if (!s->cid_control && !s->cid_interrupt) { s->state = HIDH_IDLE; }
        s->status = status;
        status_event(0x305);
    } else if (event == 5u) {
        uint32_t length = *(const uint16_t *)(const void *)(info + 0x10);
        const uint8_t *data = *(const uint8_t *const *)(const void *)(info + 0x1c);
        if (cid == s->cid_interrupt && data && length >= 2u && data[0] == 0xa1u) { report(data + 1, length - 1u); }
    } else {
        publish();
    }
}

static uint32_t open_link(void)
{
    hidh_command_t *c = &hidh.command;
    int32_t r;
    for (uint32_t i = 0; i < 6; i++) { device[i] = c->address[5 - i]; }   /* EG order: most significant first */
    if (!(registered & 1u)) {
        psm[0] = (uint32_t)(uintptr_t)on_channel;
        psm[1] = PSM_HID_CONTROL | 672u << 16;             /* psm, localMtu */
        psm[2] = 48u;                                       /* minRemoteMtu */
        r = REGISTER_PSM(psm);
        if (r) { return (uint32_t)r | 0x1000u; }
        registered |= 1u;
    }
    if (!(registered & 2u)) {
        r = CMGR_REGISTER(cmgr, (void *)on_link);
        if (r) { return (uint32_t)r | 0x2000u; }
        registered |= 2u;
    }
    hidh.status_line.cid_control = hidh.status_line.cid_interrupt = 0;
    remote = 0;
    hidh.status_line.state = HIDH_LINKING;
    r = CMGR_LINK(cmgr, device);
    if (r == 0) { connect_control(); return 0; }
    if (r != 2) { hidh.status_line.state = HIDH_ERROR; return (uint32_t)r | 0x3000u; }
    return 2;
}

static uint32_t close_link(void)
{
    hidh_status_t *s = &hidh.status_line;
    if (s->cid_interrupt) { DISCONNECT_REQ(s->cid_interrupt); }
    if (s->cid_control) { DISCONNECT_REQ(s->cid_control); }
    if (s->state != HIDH_IDLE) { s->state = HIDH_CLOSING; }
    return 0;
}

/* Handler of the stack message class 1 code 0x0b: body[0] = -1 when the stack refused, body[1] = parameter. */
int32_t hidh_command(uint32_t unused, const uint32_t *body)
{
    uint32_t result = 1, op = body[1];
    uint32_t answer[2];
    (void)unused;
    line_drop(&hidh.command);
    if (body[0] + 1u && hidh.command.magic == HIDH_COMMAND_MAGIC && hidh.command.op == op) {
        if (op == HIDH_OP_OPEN) { result = open_link(); }
        else if (op == HIDH_OP_CLOSE) { result = close_link(); }
        else if (op == HIDH_OP_STATUS) { result = 0; }
        else { result = 0x12; }
    }
    hidh.status_line.commands++;
    hidh.status_line.last_command = op | hidh.command.seq << 8;
    hidh.status_line.result = result;
    publish();
    answer[0] = (uint32_t)(uintptr_t)&result;
    answer[1] = 4;
    CAM_ANSWER(2, 0x0b, 1, answer);
    return 0;
}

/* Stack log: log(tag, format, ...) from 566 sites. Arguments beyond r3 are read from the caller's stack. */
void hidh_log(const char *tag, const char *format, uint32_t a, uint32_t b, uint32_t c, uint32_t d, uint32_t e)
{
    uint32_t n = hidh.log_count;
    hidh_log_t *l = &hidh.log[n & (HIDH_LOG - 1u)];
    l->lr = (uint32_t)(uintptr_t)__builtin_return_address(0);
    l->tag = (uint32_t)(uintptr_t)tag;
    l->format = (uint32_t)(uintptr_t)format;
    l->arg[0] = a; l->arg[1] = b; l->arg[2] = c; l->arg[3] = d; l->arg[4] = e;
    line_clean(l);
    hidh.log_count = n + 1u;
    line_clean(&hidh.log_count);
}
