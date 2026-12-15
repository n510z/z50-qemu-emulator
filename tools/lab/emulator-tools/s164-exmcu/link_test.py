"""S165: deliver one SoC frame over the modelled SPI1/DMA2 link after POWER-ON and watch the MCU react."""
import sys, os, struct, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call, SPI1, DMA2
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *
def frame(ch, route, body):
    f = bytearray(256); f[0] = ch; f[1] = route; f[2:4] = struct.pack('<H', len(body)); f[8:8 + len(body)] = body
    f[0xFC] = 1; f[0xFD] = 1; f[255] = (0xFF - sum(f[:255])) & 0xFF; return bytes(f)
route = int(sys.argv[1]) if len(sys.argv) > 1 else 2
m = CoMcu(); m.boot()
calls = []
def tr(name):
    def h(uc, a, s, d):
        calls.append((m.ms, name, hex(uc.reg_read(UC_ARM_REG_R0)), hex(uc.reg_read(UC_ARM_REG_R1)), hex(uc.reg_read(UC_ARM_REG_LR)), 'irq' if m.in_irq else 'task', [hex(x) for x in struct.unpack('<3I', uc.mem_read(0x2001bfb8, 12))]))
        if name.startswith('k_'):
            lr = uc.reg_read(UC_ARM_REG_LR) & ~1
            def ret(uc2, a2, s2, d2):
                calls.append((m.ms, name + '_ret', hex(uc2.reg_read(UC_ARM_REG_R0))))
                uc2.hook_del(hh[0])
            hh = [uc.hook_add(UC_HOOK_CODE, ret, begin=lr, end=lr)]
    return h
for a, n in ((0x0803e662, 'make_non_wait'), (0x0803fef4, 'chk_cond'), (0x0803fef8, 'chk_ret'), (0x0803feac, 'k_set_flg'), (0x08040548, 'k_wai_flg'), (0x08021406, 'set_flg'), (0x0803496d & ~1, 'dma2s0_isr'), (0x08034a0d & ~1, 'exti0_isr'), (0x0802971c, 'validate'), (0x08029ade, 'wai9'), (0x08029ae2, 'wai9_ret'), (0x08029a86, 'loop_top'), (0x08029a96, 'sem_wait'), (0x08029a9e, 'mbx?'), (0x08029aa2, 'after_mbx'), (0x0802131c, 'errlog'), (0x08029960, 'restart'), (0x08038524, 'spi_rx_dma')):
    m.uc.hook_add(UC_HOOK_CODE, tr(n), begin=a, end=a)
pins = lambda: 'PD %04x PB %04x' % (m._gpio_odr(0x40020C00), m._gpio_odr(0x40020400))
sent = False; t0 = time.time(); outs = []
for ms in range(400):
    if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
    if ms > 200 and not sent and m.link_rx_ready():
        print('ms', ms, 'RX armed', pins(), flush=True)
        out = m.link_exchange(frame(1, route, bytes([1]) + b'02.60.00 Z 50'.ljust(23, b'\0')))
        sent = True; print('  exchange out', out[:16].hex() if out else None, flush=True)
    elif sent:
        out = m.link_tx_poll()
        if out:
            outs.append((ms, out)); print('ms', ms, 'MCU TX frame', out[:48].hex(), 'tail', out[0xF8:].hex(), 'sum', sum(out) & 0xFF, flush=True)
            print('   ascii', bytes(c if 32 <= c < 127 else 46 for c in out[8:64]))
    m.run_ms(1)
    if ms % 100 == 99: print('ms', ms + 1, pins(), 'calls', calls[-4:], '%.0fs' % (time.time() - t0), flush=True)
print('late calls', [c for c in calls if c[0] >= 233 and c[1] not in ('set_flg',) and c[2] not in ('0x2000f2c0',)][:40])
print('irqs used', sorted(set(w for _, w, i in m.irq_log if 'DMA' in str(w) or 'EXTI' in str(w))))
print('ISER', [hex(m.regs.get(0xE000E100 + 4 * i, 0)) for i in range(3)])
print('inject 56/6', [e for e in m.irq_log if e[2] in (56, 6)][:10], 'log len', len(m.irq_log))
print('pending', m.pending_irqs, 'DMA isr', [hex(x) for x in m.dma_isr], 'S0CR %x NDTR %x' % (m.ld(0x40026410, 4), m.ld(0x40026414, 4)))
fo = 0x2001aef4 + 3 * 32
w = struct.unpack('<8I', m.uc.mem_read(fo, 32))
print('flag4 obj', [hex(x) for x in w])
q = w[0]
if q != fo:
    t = struct.unpack('<20I', m.uc.mem_read(q, 80))
    print('waiting tcb', hex(q), [hex(x) for x in t])
rt = struct.unpack('<3I', m.uc.mem_read(0x2001bfb8, 12))
print('dspflg/runtsk/schedtsk?', [hex(x) for x in rt], 'intnest', hex(struct.unpack('<I', m.uc.mem_read(0x2001d8bc, 4))[0]))
for t in (0x2001c22c, 0x2001c29c):
    print('tcb %08x' % t, [hex(x) for x in struct.unpack('<18I', m.uc.mem_read(t, 72))])
for n in range(8):
    b = 0x40026410 + 0x18 * n
    cr, nd, par, m0 = (m.ld(b + o, 4) for o in (0, 4, 8, 0xC))
    if cr or par: print('DMA2 S%d CR %08x NDTR %x PAR %08x M0AR %08x' % (n, cr, nd, par, m0))
print('SPI1 CR1 %x CR2 %x' % (m.ld(0x40013000, 4), m.ld(0x40013004, 4)))
