# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 23 runner: known-good lv_assist recipe + gate-check watch points.

No new fixtures, no memory reads in the capture hook (timing-sensitive).
Points on the op-4 completion gate 0x101432fe results:
  0x10143344 r0 = property 0x1a0b value
  0x1014336c r0 = 0x101ca3fc result
  0x1014339c branch when 0x1007c3a0() == 1 (fail)
  0x101433f8 fail path 0x1007c3f6({0}) == 1
  0x101433fa common exit, r5 = gate result
"""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'reports/lv-step23-gate.json'
if out.exists():
    raise SystemExit('output exists')
cmd = [sys.executable, str(ROOT / 'emulator/lv_assist_probe.py'),
       '--honest-wait', '30', '--init-image-memory',
       '--output', str(out), '--prefix', 'lv-step23-gate',
       '--seconds', '6',
       '--point', '0x10143344', '--point', '0x1014336c', '--point', '0x1014339c',
       '--point', '0x101433f8', '--point', '0x101433fa',
       '--point', '0x10143628', '--point', '0x101fb53c', '--point', '0x101fcd40']
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
report = json.loads(out.read_text(encoding='utf-8'))
labels = {'0x10143344': 'gate:0x1a0b', '0x1014336c': 'gate:ca3fc',
          '0x1014339c': 'gate:c3a0==1', '0x101433f8': 'gate:c3f6==1',
          '0x101433fa': 'gate:exit', '0x10143628': 'fe-op',
          '0x101fb53c': 'mode-exec', '0x101fcd40': 'notify'}
for f in report.get('debugger_fixtures', []):
    hits = f.get('hits', []) + f.get('hits_after', [])
    for h in hits:
        pc = h.get('pc')
        if pc in labels:
            print(labels[pc], {k: h.get(k) for k in ('r0', 'r1', 'r5', 'lr') if h.get(k)})
print('emulation_error:', report.get('emulation_error'))
print('done, code', code)
