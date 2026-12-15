# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 23b runner: who fires the mode-0 shim, and the op-4 gate outcome.

Known-good lv_assist recipe (honest-wait, no extra fixtures), register-only
capture. Points:
  0x101437b0  gate(0) result in case 0xa (r0 != 0 = success)
  0x101437ce  case-0xa FAIL path
  0x1013c89e  flag barrier: request-5 result send
  0x1013c8d8  flags 0x1f -> op-5 call
  0x1020501c  the mode-0 shim itself (LR = caller!)
  0x101fec76  watchdog mode-0 block
  0x101fcf6e  receiver trampoline (mode-0 shim poster)
  0x10143628  FrontEnd op handler
  0x101fcd40  capture notification receiver
"""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'reports/lv-step23-shim.json'
if out.exists():
    raise SystemExit('output exists')
cmd = [sys.executable, str(ROOT / 'emulator/lv_assist_probe.py'),
       '--honest-wait', '30', '--init-image-memory',
       '--output', str(out), '--prefix', 'lv-step23-shim',
       '--seconds', '6',
       '--point', '0x101437b0', '--point', '0x101437ce', '--point', '0x1013c89e',
       '--point', '0x1013c8d8', '--point', '0x1020501c', '--point', '0x101fec76',
       '--point', '0x101fcf6e', '--point', '0x10143628', '--point', '0x101fcd40']
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
report = json.loads(out.read_text(encoding='utf-8'))
labels = {'0x101437b0': 'gate-result', '0x101437ce': 'gate-FAIL', '0x1013c89e': 'barrier:req5',
          '0x1013c8d8': 'barrier:op5', '0x1020501c': 'SHIM-mode0', '0x101fec76': 'watchdog-m0',
          '0x101fcf6e': 'trampoline-m0', '0x10143628': 'fe-op', '0x101fcd40': 'notify'}
for f in report.get('debugger_fixtures', []):
    hits = f.get('hits', []) + f.get('hits_after', [])
    for h in hits:
        pc = h.get('pc')
        if pc in labels:
            print(labels[pc], {k: h.get(k) for k in ('r0', 'r1', 'r2', 'lr') if h.get(k)})
print('emulation_error:', report.get('emulation_error'))
print('done, code', code)
