/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Z50 Virtual Bus-Wait: honest freeze of a core that polls an EXMCU GPIO
 * register whose bits no model drives. Ported from
 * Fly-beep-256/z62_qemu (hw/arm/nikon-z6ii-cpu-wait.h + their TCG patch in
 * accel/tcg/cputlb.c / include/accel/tcg/cpu-ops.h), GPL-2.0-or-later.
 *
 * Behavior (all opt-in via Z50_BUS_WAIT=1, default machine unchanged):
 *  - a 4-byte LOAD of 0x04282014 / 0x04282018 whose "known" bits (models
 *    actually driving the line) do not cover the needed mask freezes ONLY
 *    the reading core: registers/CPSR/instruction bytes are saved, the CPU
 *    halts (EXCP_HLT) and a virtual-clock timer re-checks every 100 us;
 *  - when a model later drives the bits (EXMCU SYSTEM peer activity), the
 *    core resumes with CF_MEMI_ONLY|CF_NOIRQ so exactly the original load
 *    re-executes and its normal MMIO callback supplies the real value;
 *  - after Z50_BUS_WAIT_MS (default 5000) the wait reports a named timeout
 *    (Z50_BUS_WAIT_TIMEOUT) and the core stays halted: a hang with a name
 *    instead of a silent spin. No pin level is ever fabricated
 *    (GPIO_level_supplied=0 guest_state_injected=0).
 */
#ifndef NIKON_Z50_BUS_WAIT_H
#define NIKON_Z50_BUS_WAIT_H

#include "exec/translation-block.h"  /* CF_MEMI_ONLY, CF_NOIRQ, CF_COUNT_MASK */
#include "system/reset.h"            /* qemu_register_reset */
#include "hw/core/sysemu-cpu-ops.h"   /* SysemuCPUOps */
#include "accel/tcg/cpu-ops.h"         /* TCGCPUOps (with our before_mmio) */

/* Bridges implemented in our accel/tcg/cputlb.c patch (target-private
 * helpers are not on the hw/ include path). */
uint32_t z50_bus_wait_curr_cflags(CPUState *cpu);
void z50_bus_wait_cpu_loop_exit(CPUState *cpu) __attribute__((noreturn));

#define TYPE_Z50_BUS_WAIT_CPU ARM_CPU_TYPE_NAME("nikon-z50-bus-wait")

typedef struct Z50BusWait {
    bool active, reported;
    hwaddr physical_address;
    vaddr address;
    uint32_t needed, regs[16], cpsr, pending_seen;
    uint8_t instruction[4];
    unsigned instruction_bytes;
    int64_t begin, deadline;
} Z50BusWait;

typedef struct Z50BusWaitCPU {
    ARMCPU parent;
    Z50BusWait wait;
    QEMUTimer *wait_timer;
} Z50BusWaitCPU;

/* Set by the machine when Z50_BUS_WAIT=1; implemented in this file against
 * the model-armed flags the generated device owns. */
static bool z50_bus_wait_enabled;
static int64_t z50_bus_wait_poll_ns = 100000;
static int64_t z50_bus_wait_deadline_ms = 5000;

/* Bits actually driven by armed models for the EXMCU GPIO block. The
 * generated device fills this in (idle-test -> 0x40 on 0x04282014,
 * capture-sync -> 0x80; the SYSTEM peer counts as an active model world). */
static uint32_t z50_exmcu_known_mask(hwaddr pa);
static void z50_bus_wait_stop(Z50BusWaitCPU *cpu, const char *why);

/* Retrying a multi-transfer instruction could repeat an earlier side effect:
 * only a single scalar LDR without base writeback may stall (z62 rule). */
static bool z50_bus_wait_instruction(CPUState *cs, Z50BusWait *wait)
{
    CPUARMState *env = &ARM_CPU(cs)->env;
    if (cpu_memory_rw_debug(cs, env->regs[15], wait->instruction, 4, false)) {
        return false;
    }
    uint16_t first = lduw_le_p(wait->instruction);
    uint16_t second = lduw_le_p(wait->instruction + 2);
    if (env->thumb) {
        wait->instruction_bytes = 2;
        if ((first & 0xf800) == 0x6800 ||   /* ldr Rt,[Rn,#imm5] */
            (first & 0xfe00) == 0x5800 ||   /* ldr Rt,[Rn,Rm]    */
            (first & 0xf800) == 0x9800 ||   /* ldr Rt,[sp,#imm8] */
            (first & 0xf800) == 0x4800) {   /* ldr Rt,[pc,#imm8] */
            return true;
        }
        wait->instruction_bytes = 4;
        if ((second >> 12) == 15) { return false; }   /* base writeback */
        return (first & 0xfff0) == 0xf8d0 ||           /* ldr.w Rt,[Rn,#imm12] */
               ((first & 0xfff0) == 0xf850 &&
                ((second & 0x0fc0) == 0 ||
                 (second & 0x0d00) == 0x0c00));        /* ldr.w reg/imm no wb */
    }
    uint32_t insn = ldl_le_p(wait->instruction);
    wait->instruction_bytes = 4;
    return (insn & 0x0d700000) == 0x05100000 && ((insn >> 12) & 15) != 15;
}

static void z50_bus_wait_poll(void *opaque)
{
    Z50BusWaitCPU *cpu = opaque;
    CPUState *cs = CPU(&cpu->parent);
    Z50BusWait *wait = &cpu->wait;
    if (!wait->active) { return; }
    int64_t now = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    uint32_t known = z50_exmcu_known_mask(wait->physical_address);
    wait->pending_seen |= cs->interrupt_request;
    if ((known & wait->needed) != wait->needed) {
        if (now < wait->deadline) {
            timer_mod(cpu->wait_timer, MIN(now + z50_bus_wait_poll_ns, wait->deadline));
            return;
        }
        if (!wait->reported) {
            wait->reported = true;
            error_report("Z50_BUS_WAIT_TIMEOUT cpu=%d pc=%08x addr=%08" HWADDR_PRIx
                         " needed=%08x known=%08x begin_ns=%" PRId64
                         " virtual_ns=%" PRId64 " GPIO_level_supplied=0"
                         " guest_state_injected=0 named_hang=1",
                         cs->cpu_index, wait->regs[15], wait->physical_address,
                         wait->needed, known, wait->begin, now);
        }
        timer_mod(cpu->wait_timer, now + 100000000LL);  /* re-check, no spam */
        return;
    }
    uint8_t instruction[4];
    if (!cs->halted || memcmp(wait->regs, ARM_CPU(cs)->env.regs, sizeof(wait->regs)) ||
        wait->cpsr != cpsr_read(&ARM_CPU(cs)->env) ||
        cpu_memory_rw_debug(cs, wait->regs[15], instruction,
                            wait->instruction_bytes, false) ||
        memcmp(instruction, wait->instruction, wait->instruction_bytes)) {
        z50_bus_wait_stop(cpu, "suspended load context changed");
        return;
    }
    wait->active = false;
    cs->halted = 0;
    /* Only the original load executes before pending IRQ entry; its normal
     * MMIO callback supplies the actual modeled line value on the retry. */
    cs->cflags_next_tb = (z50_bus_wait_curr_cflags(cs) & ~CF_COUNT_MASK) |
                         CF_MEMI_ONLY | CF_NOIRQ | 1;
    cpu_interrupt(cs, CPU_INTERRUPT_EXITTB);
    fprintf(stderr, "Z50_BUS_WAIT_RESUME cpu=%d pc=%08x addr=%08" HWADDR_PRIx
            " needed=%08x known=%08x begin_ns=%" PRId64 " virtual_ns=%" PRId64
            " pending_IRQ_mask=%08x original_load_retry=1 "
            "wait_arch_context_unchanged=1 model_store_required=1 "
            "host_sleep=0 guest_state_injected=0\n",
            cs->cpu_index, wait->regs[15], wait->physical_address,
            wait->needed, known, wait->begin, now, wait->pending_seen);
}

static void z50_bus_wait_before_mmio(CPUState *cs, MMUAccessType type,
                                     vaddr address, MemoryRegion *mr,
                                     hwaddr offset, unsigned size,
                                     uint64_t value, uintptr_t ra)
{
    if (!z50_bus_wait_enabled || type != MMU_DATA_LOAD || size != 4 ||
        (offset != 0x04282014 && offset != 0x04282018)) {
        return;
    }
    /* Needed bits: 0x04282014 bit6 serial idle + bit7 CAPCOM completion;
     * 0x04282018 has no read-back model at all. */
    uint32_t needed = offset == 0x04282014 ? 0xc0 : 0x100;
    if ((z50_exmcu_known_mask(offset) & needed) == needed) {
        return;
    }
    Z50BusWaitCPU *cpu = (Z50BusWaitCPU *)cs;
    Z50BusWait *wait = &cpu->wait;
    if (wait->active) { return; }
    if (!ra || !cpu_restore_state(cs, ra) ||
        !z50_bus_wait_instruction(cs, wait)) {
        /* Not a restorable scalar load: keep the stock behaviour. */
        fprintf(stderr, "Z50_BUS_WAIT_PASSTHROUGH cpu=%d addr=%08" HWADDR_PRIx
                " reason=not_restorable_scalar_load hypothesis=1\n",
                cs->cpu_index, offset);
        return;
    }
    CPUARMState *env = &cpu->parent.env;
    wait->address = address;
    wait->physical_address = offset;
    wait->needed = needed;
    memcpy(wait->regs, env->regs, sizeof(wait->regs));
    wait->cpsr = cpsr_read(env);
    wait->pending_seen = cs->interrupt_request;
    wait->begin = qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL);
    wait->deadline = wait->begin + z50_bus_wait_deadline_ms * INT64_C(1000000);
    wait->active = true;
    if (!cpu->wait_timer) {
        cpu->wait_timer = timer_new_ns(QEMU_CLOCK_VIRTUAL, z50_bus_wait_poll, cpu);
    }
    timer_mod(cpu->wait_timer, MIN(wait->begin + z50_bus_wait_poll_ns, wait->deadline));
    cs->halted = 1;
    cs->exception_index = EXCP_HLT;
    fprintf(stderr, "Z50_BUS_WAIT_BEGIN cpu=%d pc=%08x addr=%08" HWADDR_PRIx
            " vaddr=%08" VADDR_PRIx " needed=%08x begin_ns=%" PRId64
            " deadline_ns=%" PRId64 " state_restored_once=1 load_committed=0"
            " other_CPUs_continue=1 IRQ_delivery_deferred=1"
            " virtual_bus_wait_hypothesis=1 source=z62_qemu_port\n",
            cs->cpu_index, env->regs[15], offset, address, wait->needed,
            wait->begin, wait->deadline);
    /* cpu_restore_state already repaired icount; do not restore twice. */
    z50_bus_wait_cpu_loop_exit(cs);
}

static void z50_bus_wait_stop(Z50BusWaitCPU *cpu, const char *why)
{
    CPUState *cs = CPU(&cpu->parent);
    cpu->wait.active = false;
    cs->halted = 0;
    error_report("Z50_BUS_WAIT_INCONSISTENT cpu=%d why=%s", cs->cpu_index, why);
    cpu_interrupt(cs, CPU_INTERRUPT_EXITTB);
}

static void z50_bus_wait_reset(void *opaque)
{
    Z50BusWaitCPU *cpu = opaque;
    if (cpu->wait_timer) { timer_del(cpu->wait_timer); }
    cpu->wait.active = false;
    cpu->wait.reported = false;
}

static void z50_bus_wait_instance_init(Object *obj)
{
    qemu_register_reset(z50_bus_wait_reset, obj);
}

static void z50_bus_wait_instance_finalize(Object *obj)
{
    Z50BusWaitCPU *cpu = (Z50BusWaitCPU *)obj;
    qemu_unregister_reset(z50_bus_wait_reset, obj);
    if (cpu->wait_timer) { timer_free(cpu->wait_timer); }
}

static const SysemuCPUOps *z50_bus_wait_parent_sysemu_ops;
static const TCGCPUOps *z50_bus_wait_parent_tcg_ops;
static SysemuCPUOps z50_bus_wait_sysemu_ops;
static TCGCPUOps z50_bus_wait_tcg_ops;

static bool z50_bus_wait_has_work(CPUState *cs)
{
    Z50BusWaitCPU *cpu = (Z50BusWaitCPU *)cs;
    if (cpu->wait.active) {
        cpu->wait.pending_seen |= cs->interrupt_request;
        return false;
    }
    return z50_bus_wait_parent_sysemu_ops->has_work(cs);
}

static bool z50_bus_wait_exec_halt(CPUState *cs)
{
    Z50BusWaitCPU *cpu = (Z50BusWaitCPU *)cs;
    if (cpu->wait.active) {
        cpu->wait.pending_seen |= cs->interrupt_request;
        return false;
    }
    return z50_bus_wait_parent_tcg_ops->cpu_exec_halt(cs);
}

static void z50_bus_wait_class_init(ObjectClass *klass, const void *data)
{
    CPUClass *cc = CPU_CLASS(klass);
    z50_bus_wait_parent_sysemu_ops = cc->sysemu_ops;
    z50_bus_wait_parent_tcg_ops = cc->tcg_ops;
    g_assert(z50_bus_wait_parent_sysemu_ops && z50_bus_wait_parent_tcg_ops);
    z50_bus_wait_sysemu_ops = *z50_bus_wait_parent_sysemu_ops;
    z50_bus_wait_tcg_ops = *z50_bus_wait_parent_tcg_ops;
    g_assert(!z50_bus_wait_tcg_ops.before_mmio);
    z50_bus_wait_sysemu_ops.has_work = z50_bus_wait_has_work;
    z50_bus_wait_tcg_ops.cpu_exec_halt = z50_bus_wait_exec_halt;
    z50_bus_wait_tcg_ops.before_mmio = z50_bus_wait_before_mmio;
    cc->sysemu_ops = &z50_bus_wait_sysemu_ops;
    cc->tcg_ops = &z50_bus_wait_tcg_ops;
}

static void z50_bus_wait_register_type(void)
{
    static const TypeInfo info = {
        .name = TYPE_Z50_BUS_WAIT_CPU,
        .parent = ARM_CPU_TYPE_NAME("cortex-a15"),
        .instance_size = sizeof(Z50BusWaitCPU),
        .instance_init = z50_bus_wait_instance_init,
        .instance_finalize = z50_bus_wait_instance_finalize,
        .class_init = z50_bus_wait_class_init,
    };
    type_register_static(&info);
}
type_init(z50_bus_wait_register_type)

#endif /* NIKON_Z50_BUS_WAIT_H */
