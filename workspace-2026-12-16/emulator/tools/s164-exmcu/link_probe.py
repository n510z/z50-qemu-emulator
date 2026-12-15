import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
m = CoMcu(); m.boot()
for ms in range(600):
    if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
    m.run_ms(1)
print('EXTI IMR %x EMR %x RTSR %x FTSR %x PR %x' % tuple(m.ld(0x40013C00 + o, 4) for o in (0, 4, 8, 0xC, 0x14)))
print('SYSCFG EXTICR', [hex(m.ld(0x40013808 + 4 * i, 4)) for i in range(4)])
print('NVIC ISER', [hex(m.regs.get(0xE000E100 + 4 * i, 0)) for i in range(3)])
L = 0x200147fc
w = struct.unpack('<16I', m.uc.mem_read(L, 64))
print('link struct', [hex(x) for x in w])
for off in (0x14, 0x18):
    d = struct.unpack('<I', m.uc.mem_read(L + off, 4))[0]
    port, pin = struct.unpack('<IH', m.uc.mem_read(d + 8, 6))
    print('pin @+%x desc %08x port %08x pin %04x ODR %04x' % (off, d, port, pin, m._gpio_odr(port)))
h = struct.unpack('<I', m.uc.mem_read(0x2001495c, 4))[0]
print('SPI handle Instance %08x' % h, 'raw', bytes(m.uc.mem_read(0x2001495c, 0x60)).hex())
print('flag word @0x20014840', bytes(m.uc.mem_read(0x20014840, 16)).hex())
print('pc', hex(m.pc()), 'recent', [hex(b[0]) for b in m.recent_blocks[-8:]])
