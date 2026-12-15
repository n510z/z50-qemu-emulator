# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 26 runner: the op-0x13 driver path, light vs real (byte+1 set before)."""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
import argparse

ap = argparse.ArgumentParser()
ap.add_argument('--real', action='store_true', help='set the substate byte before the chain')
ap.add_argument('--tag', required=True)
args = ap.parse_args()

out = ROOT / f'reports/lv-step26-{args.tag}.json'
if out.exists():
    raise SystemExit('output exists')
cmd = [sys.executable, str(ROOT / 'emulator/lv_step26_probe.py'),
       '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
       '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
       '--device-env', 'Z50_NOR_FLASH=1',
       '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1', '--device-env', 'Z50_TG_PERIODIC_TEST=1',
       '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
       '--prefix', f'lv-step26-{args.tag}',
       '--point', '0x10140e18', '--point', '0x10140e5e', '--point', '0x10140e6a',
       '--point', '0x10140e80', '--point', '0x10140e89', '--point', '0x10140e94',
       '--point', '0x10140eb2', '--point', '0x10140ec4', '--point', '0x10140ef2',
       '--point', '0x10140ef6', '--point', '0x10143628', '--point', '0x101fb53c',
       '--seconds', '5', '--call-wait', '1',
       '--output', str(out)]
fixtures = [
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
    ('ramwrite:0xc261ee60:0008048a', '00'),
    ('0x100e4c88:0x1136a49c,0x29@01', '00'),
]
if args.real:
    fixtures.append(('ramwrite:0xc23879b1:01', '00'))
fixtures += [
    ('0x1005d136:0xc181b090,0@01', '00'),
    ('wait:25', '00'),
]
for call, payload in fixtures:
    cmd += ['--call-with', call, '--call-payload', payload]
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
report = json.loads(out.read_text(encoding='utf-8'))
labels = {'0x10140e18': 'driver-entry', '0x10140e5e': 'call-op13', '0x10140e6a': 'dispatch',
          '0x10140e80': 'st0', '0x10140e89': 'st1', '0x10140e94': 'st2', '0x10140eb2': 'st3',
          '0x10140ec4': 'st4', '0x10140ef2': 'send-notify', '0x10140ef6': 'driver-exit',
          '0x10143628': 'fe-op', '0x101fb53c': 'mode-exec'}
for f in report.get('debugger_fixtures', []):
    hits = f.get('hits', []) + f.get('hits_after', [])
    for h in hits:
        pc = h.get('pc')
        if pc in labels:
            print(labels[pc], {k: h.get(k) for k in ('r0', 'r1', 'lr', 'driver_state') if h.get(k)})
exc = report.get('guest_faults', {}).get('exceptions', [])
print('exceptions:', [(e.get('task'), e.get('pc')) for e in exc])
print('emulation_error:', str(report.get('emulation_error'))[:150])
print('done, code', code)
