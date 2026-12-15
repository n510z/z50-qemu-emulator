import sys, os, struct
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, synthetic_call
from unicorn import UC_HOOK_BLOCK
import link_test_lib as L
m = CoMcu(); m.boot()
cnt = Counter(); arm = [False]
stops = Counter()
def bh(uc, a, s, d):
    if arm[0]: cnt[a] += 1
orig = m.uc.emu_start
def es(b, u, timeout=0, count=0):
    orig(b, u, timeout, count)
    if arm[0] and not m.in_irq: stops[hex(m.pc())] += 1
m.uc.emu_start = es
m.uc.hook_add(UC_HOOK_BLOCK, bh)
sent = False
for ms in range(300):
    if ms == 200: synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
    if ms > 200 and not sent and m.link_rx_ready():
        m.link_exchange(L.VERSION_REQ); sent = True; arm[0] = True
    m.run_ms(1)
print('top blocks after frame:', [(hex(a), n) for a, n in cnt.most_common(15)])
print('thread stops', stops.most_common(8)); print('runtsk/schedtsk', [hex(x) for x in struct.unpack('<3I', m.uc.mem_read(0x2001bfb8, 12))])
