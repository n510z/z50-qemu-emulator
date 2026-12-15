"""Changes in a s141_audio_state.py timeline, mic level words left out."""
import json, sys
BASE = dict(driver=0xc1808b10, buffers=0xc1d496e0, sound=0xc18170f0, paths=0xc1f8c530)
SKIP = {0xc1817108, 0xc181710c, 0xc1817110, 0xc1817114, 0xc1817118, 0xc181711c}
prev = None
for line in open(sys.argv[1], encoding='utf8'):
    s = json.loads(line)
    if prev:
        for name, base in BASE.items():
            d = [(base + 4*i, a, b) for i, (a, b) in enumerate(zip(prev[name], s[name])) if a != b and base + 4*i not in SKIP]
            if d:
                print(s['t'], ' '.join(f'{at:08x}:{a:08x}>{b:08x}' for at, a, b in d))
    else:
        for name, base in BASE.items():
            print('first', name, ' '.join(f'{v:08x}' for v in s[name]))
    prev = s
