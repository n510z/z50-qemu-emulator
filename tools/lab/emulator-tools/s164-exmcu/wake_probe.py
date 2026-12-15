"""S164: boot the EX MCU, wait for the dispatcher, then post PowMg 0x10 (POWER-ON) and watch."""
import sys, os, time, argparse, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, USART2, synthetic_call

ap = argparse.ArgumentParser()
ap.add_argument('--ms', type=int, default=3000)
ap.add_argument('--wake-at', type=int, default=200)
ap.add_argument('--trace', default='', help='comma list of function addresses to trace (entry args, return r0)')
ap.add_argument('--skip-pmic', action='store_true', help='make precondition 0x0802E3E8 return 1 (ok) (emulator only)')
a = ap.parse_args()
m = CoMcu(trace_gpio=True)
if a.skip_pmic:
    m.uc.mem_write(0x0802E3E8, bytes.fromhex('01207047'))   # movs r0,#1 ; bx lr (nonzero = PMIC ok)
m.boot()
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *
def tracer(fa):
    def ent(uc, addr, size, ud):
        lr = uc.reg_read(UC_ARM_REG_LR) & ~1
        args = [uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
        print('  CALL %08x(%s) from %08x' % (fa, ','.join('%x' % x for x in args), lr), flush=True)
        def ret(uc2, a2, s2, ud2):
            print('  RET  %08x -> r0=%x' % (fa, uc2.reg_read(UC_ARM_REG_R0)), flush=True)
            uc2.hook_del(h[0])
        h = [uc.hook_add(UC_HOOK_CODE, ret, begin=lr, end=lr)]
    return ent
from unicorn import UC_HOOK_MEM_WRITE
def wwatch(uc, acc, addr, size, val, ud):
    print('  WRITE %08x <- %08x size %d pc %08x' % (addr, val, size, uc.reg_read(UC_ARM_REG_PC)), flush=True)
ap2 = os.environ.get('S165_WWATCH')   # RAM write watches corrupt IT state in Unicorn 2.1.4 - debug only
if ap2: m.uc.hook_add(UC_HOOK_MEM_WRITE, wwatch, begin=0x20014ce8, end=0x20014e5f)
for s in filter(None, a.trace.split(',')):
    fa = int(s, 16)
    m.uc.hook_add(UC_HOOK_CODE, tracer(fa), begin=fa, end=fa)
t0 = time.time()
st = lambda: m.uc.mem_read(0x2000F878, 2).hex()
for ms in range(a.ms):
    if ms == a.wake_at:
        print('PowMg state before', st(), 'idle', m.idle(), flush=True)
        r0, end = synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
        print('posted 0x10 -> r0 %08x end %08x' % (r0, end), flush=True)
    m.run_ms(1)
    if ms % 250 == 249:
        print('ms %5d pc %08x PowMg %s usart2 CR1 %s tx %d gpio %d %.0fs' % (
            ms + 1, m.pc(), st(), hex(m.regs.get(USART2 + 0xC, 0)), len(m.tx), len(m.gpio_trace), time.time() - t0), flush=True)
print('gpio trace'); [print('  ', g) for g in m.gpio_trace[:60]]
print('tx', m.tx[:256].hex())
import struct as _s
tb = _s.unpack('<I', m.uc.mem_read(0x20014e1c, 4))[0]
print('PowMg timer object %08x' % tb)
try:
    base = _s.unpack('<I', m.uc.mem_read(tb, 4))[0]
    print('timer base %08x' % base, {n: hex(m.ld(base + o, 4)) for n, o in (('CR1', 0), ('DIER', 0xC), ('SR', 0x10), ('PSC', 0x28), ('ARR', 0x2C), ('CCR1', 0x34), ('CCR2', 0x38), ('CCR3', 0x3C), ('CCR4', 0x40))}, 'cnt', m.tim_cnt.get(base))
except Exception as ex:
    print('timer read', ex)
print('ISER', [hex(m.regs.get(0xE000E100 + 4 * i, 0)) for i in range(3)])
print('tim events', m.tim_events[:20])
from collections import Counter
print('irq counts', Counter((w, i) for _, w, i in m.irq_log).most_common(12))
