p = 'ex_mcu.py'; s = open(p, encoding='utf-8').read()
old = """    def idle(self):
        return IDLE_LO <= self.pc() < IDLE_HI
"""
new = """    def hook_block(self, uc, address, size, user_data):
        # S165: stop only for a pending IRQ that is enabled in the NVIC. The base stopped for any pending
        # IRQ, so a pending-but-disabled one (e.g. EXTI0) made every slice end at its first block (livelock).
        self.ninstr_blocks = address
        if self.pending_irqs and not self.in_irq and any(self.irq_enabled(i) for i in self.pending_irqs):
            uc.emu_stop()

    def idle(self):
        return IDLE_LO <= self.pc() < IDLE_HI
"""
assert old in s; s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
