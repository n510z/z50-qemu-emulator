# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 23d: do the mode sub-state byte+1 writers ever fire in the emulator?

Known-good honest-wait recipe. Points:
  0x101fb0ec  substate writer A (strb [r1,#1])
  0x101fefa8  substate writer B (strb [r2,#1])
  0x101fb54a  executor gate-result branch (cbz r0 -> drop path)
with a 4-byte read of the mode struct 0xc23879b0 at the executor branch.
"""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'reports/lv-step23-substate.json'
if out.exists():
    raise SystemExit('output exists')

sys.path.insert(0, str(ROOT / 'emulator'))
probe = ROOT / 'emulator/lv_step23_substate_probe.py'
cmd = [sys.executable, str(probe),
       '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
       '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
       '--device-env', 'Z50_NOR_FLASH=1',
       '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1', '--device-env', 'Z50_TG_PERIODIC_TEST=1',
       '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
       '--prefix', 'lv-step23-substate',
       '--point', '0x101fb0ec', '--point', '0x101fefa8', '--point', '0x101fb54a',
       '--seconds', '5', '--call-wait', '1',
       '--output', str(out)]
for call, payload in [
    ('0x101acbbc:S@01', '00' * 64),
    ('0x10058e04:0x03040002,S@01', '000000000200000000000000010000000000000002000000000000000000000000000000'),
    ('0x101acb5a:S@01', '00020000' + '00' * 44),
    ('0x10173018:0xc18fbee4,0x80@01', '00'),
    ('0x101c3cfc:0x3dc,1@01', '00'),
    ('0x101c3cfc:0x3dd,1@01', '00'),
    ('0x101c3cdc:0x29e@01', '00'),
    ('0x101c3cfc:0x29e,1@01', '00'),
    ('0x101e500e:0x03020008,0@01', '00'),
    ('0x1005da10:0xc181b090,0x05040016,0@01', '00'),
    ('0x1041e100:0x1a0c,1@01', '00'),
    ('0x101209b8:0@01', '00'),
    ('ramwrite:0xc18faf48:0xe0014:0230@01', '00'),
    ('0x1005d136:0xc181b090,0@01', '00'),
    ('wait:25', '00'),
]:
    cmd += ['--call-with', call, '--call-payload', payload]
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
report = json.loads(out.read_text(encoding='utf-8'))
labels = {'0x101fb0ec': 'writer-A', '0x101fefa8': 'writer-B', '0x101fb54a': 'executor-gate'}
for f in report.get('debugger_fixtures', []):
    hits = f.get('hits', []) + f.get('hits_after', [])
    for h in hits:
        pc = h.get('pc')
        if pc in labels:
            print(labels[pc], {k: h.get(k) for k in ('r0', 'r1', 'r2', 'lr', 'mode_struct') if h.get(k)})
print('emulation_error:', report.get('emulation_error'))
print('done, code', code)
