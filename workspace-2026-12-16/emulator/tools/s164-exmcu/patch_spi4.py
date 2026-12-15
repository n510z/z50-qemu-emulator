p = 'ex_mcu.py'; s = open(p, encoding='utf-8').read()
old = """        if a == SPI1 + 0x08:                                  # SPI1_SR: TXE, never busy (DMA does the work)
            return 0x0002
        if a == SPI1 + 0x0C:
            return 0
"""
new = """        if a in SPI_BASES_SR:                                 # SPIx_SR: TXE, never busy (DMA does the work)
            return 0x0002
        if a - 4 in SPI_BASES_SR:                             # SPIx_DR
            return 0
"""
assert old in s; s = s.replace(old, new, 1)
old = """    def _dma_streams(self, direction):
        for n in range(8):
            cr_a = DMA2 + 0x10 + 0x18 * n
            cr = self.ld(cr_a, 4)
            if cr & 1 and self.ld(cr_a + 8, 4) == SPI1 + 0x0C and ((cr >> 6) & 3) == direction:
                yield n, cr_a, cr
"""
new = """    def _dma_streams(self, direction, pars=(SPI1 + 0x0C,)):
        for n in range(8):
            cr_a = DMA2 + 0x10 + 0x18 * n
            cr = self.ld(cr_a, 4)
            if cr & 1 and self.ld(cr_a + 8, 4) in pars and ((cr >> 6) & 3) == direction:
                yield n, cr_a, cr

    def link_tx_poll(self):
        \"\"\"MCU -> SoC: the MCU arms a mem->SPI4_DR (or SPI1_DR) DMA stream with its 256-byte frame and the
        SoC clocks it out. Returns the frame, or None if nothing is armed.\"\"\"
        for n, cr_a, cr in list(self._dma_streams(1, (SPI4 + 0x0C, SPI1 + 0x0C))):
            cnt = self.ld(cr_a + 4, 4) & 0xFFFF
            out = bytes(self.uc.mem_read(self.ld(cr_a + 0xC, 4), cnt))
            self._dma_complete(n, cr_a, cr)
            return out
        return None
"""
assert old in s; s = s.replace(old, new, 1)
s = s.replace("""SPI1 = 0x40013000
""", """SPI1 = 0x40013000
SPI4 = 0x40013400
SPI_BASES_SR = tuple(b + 8 for b in (0x40013000, 0x40003800, 0x40003C00, 0x40013400, 0x40015000, 0x40015400))
""", 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
