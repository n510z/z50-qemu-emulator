/* SPDX-License-Identifier: GPL-3.0-or-later
 * Stopping the camera UI tasks while an application owns the screen and the keys.
 *
 * tk_sus_tsk / tk_rsm_tsk have no wrapper in the Nikon image (the firmware never suspends a task).
 * Function codes by the numbering of this kernel (firewere symbols/tkernel/z50-svc.json: ref_tsk 0x17,
 * slp_tsk 0x1b, wup_tsk 0x1c; official order ... ref_tsk, [task exceptions absent], sus, rsm, frsm, slp):
 * sus_tsk 0x18, rsm_tsk 0x19. Proven in native QEMU with SUSTEST.NKA (reports/s139/sus-probe-r2.json:
 * both return 0, the worker's counter stands still while suspended and runs again after the resume).
 * Wrapper shape = stock wrappers (0x100364b8 tk_ter_tsk).
 *
 * Task table: pointer 0xc18fff98, cells of 0xd8 bytes, +8 task id, +0xcc object name (8 chars).
 * Read on the camera over USB 2026-11-12 (reports/s137/tasks-playback.jsonl).
 */
#ifndef NKA_EXCLUSIVE_H
#define NKA_EXCLUSIVE_H
#include <stdint.h>

#define TASK_TABLE_POINTER 0xc18fff98u
#define TASK_CELL          0xd8u
#define TASK_CELLS         256u

__attribute__((naked, noinline, target("arm"))) static int32_t tk_sus_tsk(int32_t id)
{
    (void)id;
    __asm__("push {r4}\n add r4, sp, #4\n push {lr}\n ldr ip, =0x80180100\n svc #6\n pop {lr}\n pop {r4}\n bx lr\n .ltorg");
}

__attribute__((naked, noinline, target("arm"))) static int32_t tk_rsm_tsk(int32_t id)
{
    (void)id;
    __asm__("push {r4}\n add r4, sp, #4\n push {lr}\n ldr ip, =0x80190100\n svc #6\n pop {lr}\n pop {r4}\n bx lr\n .ltorg");
}

/* Task id by object name (up to 8 characters), 0 when there is no such task. */
static int32_t task_by_name(const char *name)
{
    uint32_t table = *(volatile uint32_t *)TASK_TABLE_POINTER;
    if (table < 0xc0000000u || table >= 0xd0000000u || (table & 3u)) { return 0; }
    for (uint32_t i = 0; i < TASK_CELLS; i++) {
        const uint8_t *cell = (const uint8_t *)(table + i * TASK_CELL);
        uint32_t k = 0;
        while (k < 8 && name[k] && cell[0xcc + k] == (uint8_t)name[k]) { k++; }
        if ((k == 8 || !name[k]) && (k == 8 || !cell[0xcc + k]) && k) {
            return (int32_t)*(const uint32_t *)(cell + 8);
        }
    }
    return 0;
}

/* Camera UI tasks (object names read on the camera, reports/s137/tasks-playback.jsonl): they take the key
 * messages and repaint the overlay. Suspended while an application owns the screen, resumed in reverse order. */
#define UI_TASK_COUNT 6u
static const char *const UI_TASKS[UI_TASK_COUNT] = { "APPIDLE", "APPMENU", "APPPLAY", "APPLV", "APPMSG", "APPTHUMB" };

static void ui_suspend(int32_t id[UI_TASK_COUNT])
{
    for (uint32_t i = 0; i < UI_TASK_COUNT; i++) {
        id[i] = task_by_name(UI_TASKS[i]);
        if (id[i] > 0 && tk_sus_tsk(id[i]) < 0) { id[i] = 0; }
    }
}

static void ui_resume(const int32_t id[UI_TASK_COUNT])
{
    for (uint32_t i = UI_TASK_COUNT; i-- > 0;) {
        if (id[i] > 0) { tk_rsm_tsk(id[i]); }
    }
}
#endif
