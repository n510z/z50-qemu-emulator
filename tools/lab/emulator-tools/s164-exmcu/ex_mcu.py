"""S164: EX MCU (ex1630, STM32F407-class) core for co-simulation with the Z50 QEMU.

Builds on mv10/tmp/exemu/run_ex1630.py (Unicorn, F4 peripherals stub) and fixes:
- exception entry from a PSP task must set EXC_RETURN 0xFFFFFFFD (was 0xFFFFFFF9 -> PC 0 crash);
- SysTick is delivered as time passes (1 ms = LOAD+1 cycles), RTOS tasks now wake up.
"""
import sys, struct
sys.path.insert(0, r'Z:/proshivka/mv10/tmp/exemu')
import run_ex1630 as base
from unicorn import *
from unicorn.arm_const import *


class ExMcu(base.Emu):
    """Base exception model (CONTROL bit 0 is used as the SP-select shadow by run_ex1630), with the
    EXC_RETURN fixed: a frame pushed on PSP must return through 0xFFFFFFFD."""
    def __init__(self, *a, **kw):
        # S165: drop the base's logging UC_HOOK_MEM_WRITE hooks (0x20014000.., 0x2000DD20..). When one
        # fires on a conditional store inside an IT block, Unicorn 2.1.4 restores the IT state into the
        # CPU and never clears it; the next translated block inherits the condition (memclr's
        # 'push {lr}' became conditional -> skipped -> return to 0x6). Never add RAM write hooks here.
        orig = Uc.hook_add
        def filt(uc, htype, cb, *ha, **hk):
            if htype == UC_HOOK_MEM_WRITE and getattr(cb, '__name__', '') in ('hook_w14', 'hook_dd20'):
                return 0
            return orig(uc, htype, cb, *ha, **hk)
        Uc.hook_add = filt
        try:
            super().__init__(*a, **kw)
        finally:
            Uc.hook_add = orig

    def inject_irq(self, force=False):
        on_psp = (not self.in_irq) and self.cur_spsel()
        sp0, pc0 = self.uc.reg_read(UC_ARM_REG_SP), self.uc.reg_read(UC_ARM_REG_PC)
        done = super().inject_irq(force)
        if done and on_psp:
            self.uc.reg_write(UC_ARM_REG_LR, 0xFFFFFFFD)
        if done:
            self.__dict__.setdefault('sp_check', []).append((sp0, pc0, on_psp, self.pending_note()))
        return done

    def pending_note(self):
        return self.irq_log[-1][2] if self.irq_log else None

    def do_exception_return(self, magic):
        super().do_exception_return(magic)
        chk = self.__dict__.get('sp_check')
        if chk:
            sp0, pc0, on_psp, irq = chk.pop()
            sp1, pc1 = self.uc.reg_read(UC_ARM_REG_SP), self.uc.reg_read(UC_ARM_REG_PC)
            if (sp1 != sp0 or (pc1 | 1) != (pc0 | 1)) and len(self.__dict__.setdefault('sp_bad', [])) < 50:
                self.sp_bad.append((self.ms, irq, hex(magic), hex(sp0), hex(sp1), hex(pc0), hex(pc1), on_psp))


IDLE_LO, IDLE_HI = 0x080200F4, 0x0802011E     # TOPPERS dispatcher idle loop inside PendSV (basepri 0x10 <-> 0)
USART2 = 0x40004400
SPI1 = 0x40013000
SPI4 = 0x40013400
SPI_BASES_SR = tuple(b + 8 for b in (0x40013000, 0x40003800, 0x40003C00, 0x40013400, 0x40015000, 0x40015400))
DMA2 = 0x40026400
EXTI = 0x40013C00
SYSTICK = -3
INSTR_PER_MS = 50_000
BLOCK_STOPS = True                             # S165: end slices at block boundaries, not by count                          # SysTick LOAD 0xC34F + 1


# STM32F4 general/advanced timers: base -> (update IRQ, capture/compare IRQ)
TIMERS = {0x40000000: (28, 28), 0x40000400: (29, 29), 0x40000800: (30, 30), 0x40000C00: (50, 50),
          0x40001000: (54, 54), 0x40001400: (55, 55), 0x40001800: (43, 43), 0x40001C00: (44, 44),
          0x40002000: (45, 45), 0x40010000: (25, 27), 0x40010400: (44, 46), 0x40014000: (24, 24),
          0x40014400: (25, 25), 0x40014800: (26, 26)}
TIMER_CLOCK_PER_MS = 50_000     # same as the instruction proxy: SysTick LOAD+1 per ms


class CoMcu(ExMcu):
    """Time-stepped EX MCU: SysTick every simulated ms, nested IRQs while the dispatcher idles,
    polled USART2 (the firmware's HAL driver polls SR.RXNE/TXE, no DMA)."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.rxq = bytearray()
        self.tx = bytearray()
        self.ms = 0
        self.total = 0
        self.block_budget = None
        self.dma_isr = [0, 0]
        self.link_cs_line = 0                          # EXTI0 = PG0 (assumed SoC strobe/CS)
        self.uc.hook_add(UC_HOOK_BLOCK, self._yield_hook)
        self.started = False
        self.tim_cnt = {}
        self.tim_events = []

    def i2c_value(self, base):
        return getattr(self, 'i2c_default', 0)

    def adc_value(self, base):
        """12-bit reading. Default: 0x800 (mid-scale); rail/battery meaning is not modeled."""
        return getattr(self, 'adc_default', 0x800)

    def _timers_ms(self):
        for base, (irq_up, irq_cc) in TIMERS.items():
            cr1 = self.ld(base, 4)
            if not cr1 & 1:
                continue
            psc = self.ld(base + 0x28, 4) & 0xFFFF
            arr = self.ld(base + 0x2C, 4) or 0xFFFFFFFF
            old = self.tim_cnt.get(base, 0)
            new = old + TIMER_CLOCK_PER_MS / (psc + 1)
            dier, sr = self.ld(base + 0x0C, 4), self.ld(base + 0x10, 4)
            fire_up = fire_cc = False
            if new > arr:
                new %= (arr + 1)
                sr |= 1
                fire_up = bool(dier & 1)
            for ch in range(4):
                ccr = self.ld(base + 0x34 + 4 * ch, 4)
                hit = (old < ccr <= new) if new >= old else (ccr > old or ccr <= new)
                if hit:
                    sr |= 2 << ch
                    if dier & (2 << ch):
                        fire_cc = True
            self.st(base + 0x10, 4, sr)
            self.tim_cnt[base] = new
            self.__dict__.setdefault('tim_sub', {})[base] = 0
            if fire_up:
                self.pend_irq(irq_up, 'TIM%x-UP' % base)
            if fire_cc:
                self.pend_irq(irq_cc, 'TIM%x-CC' % base)
            if (fire_up or fire_cc) and len(self.tim_events) < 2000:
                self.tim_events.append((self.ms, hex(base), fire_up, fire_cc))

    def hook_block(self, uc, address, size, user_data):
        # S165: stop only for a pending IRQ that is enabled in the NVIC. The base stopped for any pending
        # IRQ, so a pending-but-disabled one (e.g. EXTI0) made every slice end at its first block (livelock).
        self.ninstr_blocks = address
        if self.pending_irqs and not self.in_irq and any(self.irq_enabled(i) for i in self.pending_irqs):
            uc.emu_stop()

    def idle(self):
        return IDLE_LO <= self.pc() < IDLE_HI

    def can_inject(self):
        return bool(self.pending_irqs) and (not self.in_irq or self.idle())

    def _yield_hook(self, uc, address, size, ud):
        # S165: slice budget is spent here and the slice ends only at a block boundary. Unicorn's
        # count= stop (mid-block) corrupted execution after resume (push {lr} skipped in memclr).
        if self.block_budget is not None:
            self.block_budget -= (size + 2) // 3
            if self.block_budget <= 0:
                self.block_budget = None
                uc.emu_stop()
                return
        if getattr(self, 'resume_sp', None) is not None:
            sp_now = uc.reg_read(UC_ARM_REG_SP)
            if sp_now != self.resume_sp and len(self.__dict__.setdefault('resume_bad', [])) < 40:
                self.resume_bad.append((self.ms, hex(address), hex(self.resume_sp), hex(sp_now), self.in_irq,
                                        uc.reg_read(UC_ARM_REG_CONTROL)))
            self.resume_sp = None
        rb = self.__dict__.setdefault('recent_blocks', [])
        rb.append((address, uc.reg_read(UC_ARM_REG_SP), uc.reg_read(UC_ARM_REG_LR)))
        if len(rb) > 64:
            del rb[0]
        if self.in_irq and self.pending_irqs and IDLE_LO <= address < IDLE_HI:
            uc.emu_stop()

    def inject_irq(self, force=False):
        nested = self.in_irq
        if nested and not self.idle():
            return False
        done = super().inject_irq(force=True) if nested else super().inject_irq()
        if done and nested:
            self.uc.reg_write(UC_ARM_REG_LR, 0xFFFFFFF1)
        return done

    GPIO_LO, GPIO_HI = 0x40020000, 0x40022000

    def _gpio_odr(self, port):
        return self.__dict__.setdefault('odr', {}).get(port, 0)

    def periph_read(self, uc, off, size, ud):
        a = 0x40000000 + off
        if self.GPIO_LO <= a < self.GPIO_HI and (a & 0x3FF) in (0x10, 0x14):
            port = a & ~0x3FF
            moder = self.ld(port, 4)
            out = 0
            for pin in range(16):
                if ((moder >> (2 * pin)) & 3) == 1:
                    out |= 1 << pin
            odr = self._gpio_odr(port)
            if (a & 0x3FF) == 0x14:
                return odr
            return (odr & out) | (self.__dict__.get('idr_in', {}).get(port, 0xFFFF) & ~out & 0xFFFF)
        base = a & ~0x3FF
        if base in TIMERS and (a & 0x3FF) == 0x24:
            # S165: CNT advances smoothly inside the ms (1 tick per read, capped at the per-ms step),
            # so firmware busy-polls that sample a pin every N ticks see a realistic number of samples.
            psc = self.ld(base + 0x28, 4) & 0xFFFF
            step = TIMER_CLOCK_PER_MS / (psc + 1)
            sub = self.__dict__.setdefault('tim_sub', {})
            extra = min(sub.get(base, 0) + 1, max(step - 1, 0))
            sub[base] = extra
            arr = self.ld(base + 0x2C, 4) or 0xFFFFFFFF
            return int(self.tim_cnt.get(base, 0) + extra) % (arr + 1) & 0xFFFFFFFF
        if (a & ~0xFFF) in (0x40005000,) and (a & 0xC00) in (0x400, 0x800, 0xC00):   # I2C1/2/3
            r = a & 0x3FF
            if r == 0x14:      # SR1: SB|ADDR|BTF|RXNE|TXE - every transfer step completes, never AF
                return 0x00C7
            if r == 0x18:      # SR2: not busy
                return 0x0000
            if r == 0x10:      # DR: slave data (PMIC/expander registers - not modeled)
                self.i2c_reads = getattr(self, 'i2c_reads', 0) + 1
                return self.i2c_value(a & ~0x3FF)
        if 0x40012000 <= a < 0x40012300 and (a & 0xFF) == 0x00:      # ADCx_SR: EOC|STRT done
            return 0x12
        if 0x40012000 <= a < 0x40012300 and (a & 0xFF) == 0x4C:      # ADCx_DR
            self.adc_reads = getattr(self, 'adc_reads', 0) + 1
            return self.adc_value(a & ~0xFF)
        if a in SPI_BASES_SR:                                 # SPIx_SR: TXE, never busy (DMA does the work)
            return 0x0002
        if a - 4 in SPI_BASES_SR:                             # SPIx_DR
            return 0
        if a in (DMA2 + 0x00, DMA2 + 0x04):                   # DMA2 LISR/HISR
            return self.dma_isr[(a - DMA2) // 4]
        if a == USART2:
            return 0xC0 | (0x20 if self.rxq else 0)          # TXE|TC, RXNE when data waits
        if a == USART2 + 4:
            return self.rxq.pop(0) if self.rxq else 0
        return super().periph_read(uc, off, size, ud)

    def periph_write(self, uc, off, size, val, ud):
        a = 0x40000000 + off
        if self.GPIO_LO <= a < self.GPIO_HI:
            port, r = a & ~0x3FF, a & 0x3FF
            odr = self._gpio_odr(port)
            if r == 0x14:
                odr = val & 0xFFFF
            elif r == 0x18:
                odr = (odr | (val & 0xFFFF)) & ~((val >> 16) & 0xFFFF) if size == 4 else odr
                if size == 2:
                    odr = (odr | val) & 0xFFFF if off & 2 == 0 else odr & ~val & 0xFFFF
            self.odr[port] = odr & 0xFFFF
        base = a & ~0x3FF
        if base in TIMERS:
            r = a & 0x3FF
            if r == 0x24:
                self.tim_cnt[base] = val
            elif r == 0x10:            # SR: rc_w0
                self.st(a, 4, self.ld(a, 4) & val)
                return
        if a in (DMA2 + 0x08, DMA2 + 0x0C):                   # DMA2 LIFCR/HIFCR: write 1 clears
            self.dma_isr[(a - DMA2 - 8) // 4] &= ~val
            return
        if a == EXTI + 0x14:                                  # EXTI_PR: rc_w1
            self.st(a, 4, self.ld(a, 4) & ~val)
            return
        if a == USART2 + 4:
            self.tx.append(val & 0xFF)
            return
        return super().periph_write(uc, off, size, val, ud)

    def ppb_write(self, uc, off, size, val, ud):
        # S165: NVIC set/clear semantics (base stored ISER writes verbatim, so each write wiped the other
        # enables of that word, and ICER never disabled anything).
        a = 0xE0000000 + off
        if 0xE000E100 <= a < 0xE000E120:                      # ISER: write 1 enables
            self.st(a, 4, self.ld(a, 4) | val)
            return
        if 0xE000E180 <= a < 0xE000E1A0:                      # ICER: write 1 disables
            self.st(a - 0x80, 4, self.ld(a - 0x80, 4) & ~val)
            return
        if 0xE000E280 <= a < 0xE000E2A0:                      # ICPR: write 1 clears pending
            base_irq = (a - 0xE000E280) // 4 * 32
            for i in range(32):
                if val & (1 << i) and (base_irq + i) in self.pending_irqs:
                    self.pending_irqs.remove(base_irq + i)
            return
        return super().ppb_write(uc, off, size, val, ud)

    def ppb_read(self, uc, off, size, ud):
        a = 0xE0000000 + off
        if 0xE000E180 <= a < 0xE000E1A0:
            return self.ld(a - 0x80, 4)
        if 0xE000E200 <= a < 0xE000E220 or 0xE000E280 <= a < 0xE000E2A0:
            base_irq = ((a - 0xE000E200) % 0x80) // 4 * 32
            return sum(1 << (i - base_irq) for i in self.pending_irqs if base_irq <= i < base_irq + 32)
        return super().ppb_read(uc, off, size, ud)

    # ---------- S165: SoC link = SPI1 slave + DMA2 (RX stream 0 ch3, 256-byte frames) ----------
    DMA_FLAG_SHIFT = (0, 6, 16, 22)
    DMA2_IRQ = (56, 57, 58, 59, 60, 68, 69, 70)

    def _dma_streams(self, direction, pars=(SPI1 + 0x0C,)):
        for n in range(8):
            cr_a = DMA2 + 0x10 + 0x18 * n
            cr = self.ld(cr_a, 4)
            if cr & 1 and self.ld(cr_a + 8, 4) in pars and ((cr >> 6) & 3) == direction:
                yield n, cr_a, cr

    def link_tx_poll(self):
        """MCU -> SoC: the MCU arms a mem->SPI4_DR (or SPI1_DR) DMA stream with its 256-byte frame and the
        SoC clocks it out. Returns the frame, or None if nothing is armed."""
        for n, cr_a, cr in list(self._dma_streams(1, (SPI4 + 0x0C, SPI1 + 0x0C))):
            cnt = self.ld(cr_a + 4, 4) & 0xFFFF
            out = bytes(self.uc.mem_read(self.ld(cr_a + 0xC, 4), cnt))
            self._dma_complete(n, cr_a, cr)
            return out
        return None

    def _dma_complete(self, n, cr_a, cr):
        self.st(cr_a + 4, 4, 0)                               # NDTR -> 0
        if not cr & 0x100:                                    # not circular: EN auto-clears
            self.st(cr_a, 4, cr & ~1)
        self.dma_isr[n // 4] |= (0x30) << self.DMA_FLAG_SHIFT[n % 4]   # TCIF|HTIF
        if cr & 0x10:
            self.pend_irq(self.DMA2_IRQ[n], 'DMA2S%d-TC' % n)

    def link_rx_ready(self):
        return any(True for _ in self._dma_streams(0))

    def link_exchange(self, frame):
        """SoC clocks one 256-byte frame into SPI1. Returns the bytes the MCU shifted out (TX DMA), or None."""
        out = None
        for n, cr_a, cr in list(self._dma_streams(1)):
            cnt = self.ld(cr_a + 4, 4) & 0xFFFF
            out = bytes(self.uc.mem_read(self.ld(cr_a + 0xC, 4), cnt))
            self._dma_complete(n, cr_a, cr)
            break
        for n, cr_a, cr in list(self._dma_streams(0)):
            cnt = self.ld(cr_a + 4, 4) & 0xFFFF
            self.uc.mem_write(self.ld(cr_a + 0xC, 4), bytes(frame[:cnt]).ljust(cnt, b'\x00'))
            self._dma_complete(n, cr_a, cr)
            break
        self.exti_pulse(self.link_cs_line)
        return out

    def exti_pulse(self, line):
        if self.ld(EXTI, 4) & (1 << line):
            self.st(EXTI + 0x14, 4, self.ld(EXTI + 0x14, 4) | (1 << line))
            irq = (6, 7, 8, 9, 10)[line] if line < 5 else (23 if line < 10 else 40)
            self.pend_irq(irq, 'EXTI%d' % line)

    def boot(self):
        sp, reset = struct.unpack_from('<II', self.image, 0)
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        self.msp_shadow = sp
        self.next_pc = reset
        self.started = True

    def _slice(self, count):
        uc = self.uc
        self.resume_sp = uc.reg_read(UC_ARM_REG_SP)
        self.block_budget = count if BLOCK_STOPS else None
        try:
            uc.emu_start(self.next_pc | 1, 0, count=0 if BLOCK_STOPS else count)
        except UcError as e:
            pc = self.pc()
            if 0xFFFFFFF0 <= pc <= 0xFFFFFFFE:
                self.do_exception_return(pc | 1)
                self.next_pc = self.pc()
                return
            tail = ' '.join('%08x/sp%08x/lr%08x' % b for b in self.__dict__.get('recent_blocks', [])[-24:])
            irqs = list(getattr(self, 'irq_log', [])[-12:])
            raise RuntimeError('EX MCU fault %s at pc=%08x in_irq=%s\nrecent: %s\nirqs: %s\nsp_bad: %s' % (e, pc, self.in_irq, tail, irqs, self.__dict__.get('resume_bad')))
        pc = self.pc()
        if 0xFFFFFFF0 <= pc <= 0xFFFFFFFE:
            self.do_exception_return(pc | 1)
            pc = self.pc()
        if self.in_irq and (uc.reg_read(UC_ARM_REG_XPSR) & 0x1FF) == 0:
            self.in_irq = False
        self.next_pc = pc
        if self.can_inject():
            self.inject_irq()
            self.next_pc = self.pc()

    def run_ms(self, ms=1, chunk=10_000):
        for _ in range(ms):
            if self.kernel_started:
                self.pend_irq(SYSTICK, 'TICK')
            budget = INSTR_PER_MS
            while budget > 0:
                self.ninstr = self.total
                self._slice(min(chunk, budget))
                budget -= chunk
                self.total += chunk
            self.ms += 1
            self._timers_ms()
        if self.halt_reason:
            raise RuntimeError(self.halt_reason)


CALL_STOP = 0x0807FFF0


def _regs():
    return [getattr(sys.modules['unicorn.arm_const'], n) for n in (
        'UC_ARM_REG_R0', 'UC_ARM_REG_R1', 'UC_ARM_REG_R2', 'UC_ARM_REG_R3', 'UC_ARM_REG_R4', 'UC_ARM_REG_R5',
        'UC_ARM_REG_R6', 'UC_ARM_REG_R7', 'UC_ARM_REG_R8', 'UC_ARM_REG_R9', 'UC_ARM_REG_R10', 'UC_ARM_REG_R11',
        'UC_ARM_REG_R12', 'UC_ARM_REG_SP', 'UC_ARM_REG_LR', 'UC_ARM_REG_XPSR', 'UC_ARM_REG_BASEPRI',
        'UC_ARM_REG_PRIMASK', 'UC_ARM_REG_MSP', 'UC_ARM_REG_PSP')]


def synthetic_call(m, func, *args, limit=2_000_000):
    """Call a firmware function from the dispatcher idle loop (handler mode, like an ISR would).
    Registers are restored afterwards; returns r0."""
    uc = m.uc
    regs = _regs()
    saved = [uc.reg_read(r) for r in regs]
    pc = m.next_pc
    for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
        uc.reg_write(r, v)
    uc.reg_write(UC_ARM_REG_SP, (saved[13] - 0x100) & ~7)
    uc.reg_write(UC_ARM_REG_LR, CALL_STOP | 1)
    uc.emu_start(func | 1, CALL_STOP, count=limit)
    r0 = uc.reg_read(UC_ARM_REG_R0)
    end = m.pc()
    for r, v in zip(regs, saved):
        uc.reg_write(r, v)
    m.next_pc = pc
    return r0, end
