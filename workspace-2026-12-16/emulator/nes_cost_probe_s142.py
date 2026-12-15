"""Guest code executed per NES frame by NES.NKA S142 with and without sound (Unicorn block hook):
bytes of Thumb code per frame. The cartridge is the picture test cartridge (its sound channels are silent,
the sound processor still runs)."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'emulator'), str(ROOT/'tools'), str(ROOT/'tools/nka/nes')]
import test_apps_s142 as t
from unicorn import UC_HOOK_BLOCK

t.Nes.setUpClass()
for sound in (0, 1):
    total, marks = [0], []

    def scenario(m, n):
        marks.append(total[0])
        if n == 4:
            m.keys('ok')
        elif n == 6:
            m.keys()
        elif n == 90:
            m.u.mem_write(t.TOUCH, b'\x00\x01\x00\x00')
    config = b'NCF1' + bytes((5, sound, 0, 1, 7, 8, 0, 0)) + bytes(24)
    m = t.Camera(t.Nes.app, {'A:\\NES\\GAME.NES': t.Nes.rom, 'A:\\NES.CFG': config}, on_wait=scenario, state=1)
    m.u.hook_add(UC_HOOK_BLOCK, lambda u, a, size, _: total.__setitem__(0, total[0] + size))
    m.run()
    per = [b - a for a, b in zip(marks[30:80], marks[31:81])]
    print('sound %d: code bytes per frame min %d max %d; ~instructions %d' % (sound, min(per), max(per), max(per)//3))
