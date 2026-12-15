"""S164: probe the Unicorn EX MCU (ex1630) state - enabled IRQs, SysTick, USART2, DMA1 regs."""
import sys, os, struct, argparse
sys.path.insert(0, r'Z:/proshivka/mv10/tmp/exemu')
import run_ex1630 as base
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import ExMcu

ap = argparse.ArgumentParser()
ap.add_argument('--slices', type=int, default=60)
ap.add_argument('--tick', type=int, default=None, help='IRQ to pend periodically (-3 SysTick)')
ap.add_argument("--every", type=int, default=1)
ap.add_argument("--count", type=int, default=2_000_000)
a = ap.parse_args()
e = ExMcu(trace_gpio=False)
e.run(max_slices=a.slices, slice_count=a.count, wall_limit_s=900, tick_irq=a.tick, tick_every=a.every)
r = e.regs
print('halt', e.halt_reason, 'pc %08x' % e.pc())
print('ISER', [hex(r.get(0xE000E100 + 4*i, 0)) for i in range(3)])
print('SysTick CTRL/LOAD', hex(r.get(0xE000E010, 0)), hex(r.get(0xE000E014, 0)))
print('VTOR', hex(r.get(0xE000ED08, 0)))
print('USART2', {hex(o): hex(r.get(0x40004400 + o, 0)) for o in range(0, 0x1c, 4)})
dma = {hex(k): hex(v) for k, v in r.items() if 0x40026000 <= k < 0x40026800}
print('DMA', dma)
tims = sorted({k & ~0x3FF for k in r if 0x40000000 <= k < 0x40002400 or 0x40010000 <= k < 0x40014C00})
print('timer/APB blocks touched', [hex(t) for t in tims])
for irq in range(0, 82):
    if (r.get(0xE000E100 + 4*(irq//32), 0) >> (irq % 32)) & 1:
        print('  enabled irq', irq, 'vector', hex(e.vector_for(irq)))
print('SysTick vec', hex(e.vector_for(-3)), 'PendSV vec', hex(e.vector_for(-2)))
print('irq log tail', e.irq_log[-12:])
print('ring', ' '.join('%08x' % x for x in e.ring[-24:]))
print('irq log last 30'); [print('  ', x) for x in e.irq_log[-30:]]
print('in_irq', e.in_irq, 'msp %08x psp %08x' % (e.msp_shadow, e.psp_shadow))
