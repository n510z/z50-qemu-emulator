# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 38: step-37 slot seeding with the FULL v6 model set enabled.

Step 37 (re-run 2026-11-05 on the S109 rebuild) advanced the capture service
to mode 2, ran op-0x13, took slot 10 twice and wrote the TG class config --
then idled polling codec bit 0x2016c010.1 with no frames because only the
diagnostic TG env was set. This runner repeats the sequence with
Z50_V6_ALL_MODELS=1 (sensor ch8 parser, TG/RAW frame generator, resizer,
IMP, H264, finish chain) so frames can actually flow once the firmware
configures the ingress, and prints the finish-chain / frame evidence.
"""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'reports/lv-step38-fullmodels.json'
if out.exists():
    raise SystemExit('output exists')
cmd = [sys.executable, str(ROOT / 'emulator/lv_step26_probe.py'),
       '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
       '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
       '--device-env', 'Z50_NOR_FLASH=1',
       '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1',
       '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
       '--device-env', 'Z50_CAPTURE_TRACE=1',
       '--device-env', 'Z50_V6_ALL_MODELS=1',
       '--device-env', 'Z50_IMP_COMPLETION_BRIDGE=1',
       '--device-env', 'Z50_FRAME_PERIOD_NS=33333333',
       '--prefix', 'lv-step38-fullmodels',
       '--point', '0x10143628', '--point', '0x10140f0c', '--point', '0x101fb53c',
       '--point', '0x101fb350', '--point', '0x1026931e',
       '--seconds', '3', '--call-wait', '1',
       '--output', str(out)]

RECV = (0x101fcd41).to_bytes(4, 'little').hex()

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
    ('ramwrite:0xc23879b1:01', '00'),
    ('0x1005d136:0xc181b090,0@01', '00'),
]
slots = [10, 0x1f, 0x23, 4, 5, 6, 7, 8, 9]
for i, slot in enumerate(slots):
    fixtures.append(('wait:3', '00'))
    addr = 0xc23874fc + slot * 4
    fixtures.append((f'ramwrite:{hex(addr)}:{RECV}', '00'))
fixtures.append(('wait:20', '00'))

for call, payload in fixtures:
    cmd += ['--call-with', call, '--call-payload', payload]
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
report = json.loads(out.read_text(encoding='utf8'))
labels = {'0x10143628': 'fe-op', '0x10140f0c': 'slot10-cont', '0x101fb53c': 'mode-exec',
          '0x101fb350': 'transition', '0x1026931e': 'codec-poll'}
for f in report.get('debugger_fixtures', []):
    hits = f.get('hits', []) + f.get('hits_after', [])
    for h in hits:
        pc = h.get('pc')
        if pc in labels:
            print(labels[pc], {k: h.get(k) for k in ('r0', 'r1', 'lr') if h.get(k)})
exc = report.get('guest_faults', {}).get('exceptions', [])
print('exceptions:', [(e.get('task'), e.get('pc')) for e in exc])
print('emulation_error:', str(report.get('emulation_error'))[:200])
print('done, code', code)
