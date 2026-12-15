import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
m = CoMcu(); m.boot()
names = {0x40011000:'USART1',0x40004400:'USART2',0x40004800:'USART3',0x40004C00:'UART4',0x40005000:'UART5',0x40011400:'USART6',
         0x40013000:'SPI1',0x40003800:'SPI2',0x40003C00:'SPI3',0x40013400:'SPI4',0x40005400:'I2C1',0x40005800:'I2C2',0x40005C00:'I2C3'}
def dump(tag):
    out = []
    for b, n in names.items():
        regs = {o: m.regs.get(b + o) for o in range(0, 0x20, 4) if m.regs.get(b + o)}
        if regs: out.append('%s %s' % (n, {hex(k): hex(v) for k, v in regs.items()}))
    dma = {hex(a): hex(v) for a, v in m.regs.items() if 0x40026000 <= a < 0x40026800 and v}
    print(tag, '\n  ' + '\n  '.join(out), '\n  DMA', dma)
for ms in range(700):
    if ms == 200:
        dump('before wake'); synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
    m.run_ms(1)
dump('after 500 ms on')
import struct
print('GPIOD MODER %08x AFRL %08x' % (m.ld(0x40020C00, 4), m.ld(0x40020C20, 4)))
for p, nm in ((0x40020000,'A'),(0x40020400,'B'),(0x40020800,'C'),(0x40020C00,'D'),(0x40021000,'E')):
    print(nm, 'MODER %08x AFRL %08x AFRH %08x ODR %04x' % (m.ld(p, 4), m.ld(p + 0x20, 4), m.ld(p + 0x24, 4), m._gpio_odr(p)))
