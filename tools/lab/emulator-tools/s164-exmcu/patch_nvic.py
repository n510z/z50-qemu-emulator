p = 'ex_mcu.py'; s = open(p, encoding='utf-8').read()
old = """    # ---------- S165: SoC link = SPI1 slave + DMA2"""
new = """    def ppb_write(self, uc, off, size, val, ud):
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

    # ---------- S165: SoC link = SPI1 slave + DMA2"""
assert old in s; s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
