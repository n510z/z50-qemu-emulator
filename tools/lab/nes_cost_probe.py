"""Guest code executed per NES frame by NES.NKA (Unicorn block hook): bytes of Thumb code per frame."""
import sys
sys.path[:0] = [r'Z:\proshivka\emulator\emulator', r'Z:\proshivka\emulator\tools', r'Z:\proshivka\emulator\tools\nka\nes']
import test_apps_s140 as t
from unicorn import UC_HOOK_BLOCK

t.Apps.setUpClass()
total = [0]
marks = []


def scenario(m, n):
    marks.append(total[0])
    if n == 61:
        m.keys('menu')
    elif n == 63:
        m.keys()


m = t.Machine(t.Apps.nes, {'A:\\GAME.NES': t.Apps.rom}, on_wait=scenario)
m.u.hook_add(UC_HOOK_BLOCK, lambda u, a, size, _: total.__setitem__(0, total[0] + size))
m.run()
per = [(b - a) for a, b in zip(marks[20:59], marks[21:60])]
print('code bytes per frame: min %d max %d; ~instructions %d' % (min(per), max(per), max(per)//3))
