"""S164: run the EX MCU for N simulated ms, optionally feed a SoC frame, print USART2 traffic."""
import sys, os, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, USART2

ap = argparse.ArgumentParser()
ap.add_argument('--ms', type=int, default=2000)
ap.add_argument('--feed-at', type=int, default=0, help='ms at which to feed the version request (0 = never)')
a = ap.parse_args()
m = CoMcu(trace_gpio=False)
m.boot()
t0 = time.time()
for ms in range(a.ms):
    if a.feed_at and ms == a.feed_at:
        f = bytearray(256); f[0] = 1; f[1] = 2; f[2] = 0x18; f[8] = 1; f[252] = f[253] = 1
        f[255] = (0xff - sum(f[:255])) & 0xff
        m.rxq += f
        print('fed version request at ms', ms, flush=True)
    m.run_ms(1)
    if ms % 250 == 249:
        r = m.regs
        print('ms %5d pc %08x in_irq %d usart2 CR1 %s tx %d rxq %d blocks %d %.0fs' % (
            ms + 1, m.pc(), m.in_irq, hex(r.get(USART2 + 0xC, 0)), len(m.tx), len(m.rxq), len(m.blocks), time.time() - t0), flush=True)
print('tx', m.tx[:300].hex())
print('gpio events', len(m.gpio_trace))
for g in m.gpio_trace[:40]: print('  ', g)
from collections import Counter
print('irq counts', Counter((w, i) for _, w, i in m.irq_log).most_common(12))
print('ring', ' '.join('%08x' % x for x in m.ring[-30:]))
