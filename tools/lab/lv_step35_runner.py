# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 35: slot-10 seed + capture trace — what does the next stage program?"""
from pathlib import Path
import subprocess
import sys
import json
import re

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'reports/lv-step35-slot10-trace.json'
if out.exists():
    raise SystemExit('output exists')
cmd = [sys.executable, str(ROOT / 'emulator/lv_step26_probe.py'),
       '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
       '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
       '--device-env', 'Z50_NOR_FLASH=1',
       '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1', '--device-env', 'Z50_TG_PERIODIC_TEST=1',
       '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
       '--device-env', 'Z50_CAPTURE_TRACE=1',
       '--prefix', 'lv-step35-slot10-trace',
       '--point', '0x10143628', '--point', '0x10140f0c', '--point', '0x101fb53c',
       '--seconds', '6', '--call-wait', '1',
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
    ('ramwrite:0xc261ee60:0008048a', '00'),
    ('0x100e4c88:0x1136a49c,0x29@01', '00'),
    ('ramwrite:0xc23879b1:01', '00'),
    (f"ramwrite:0xc2387524:{(0x101fcd41).to_bytes(4, 'little').hex()}", '00'),
    ('0x1005d136:0xc181b090,0@01', '00'),
    ('wait:25', '00'),
]:
    cmd += ['--call-with', call, '--call-payload', payload]
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
report = json.loads(out.read_text(encoding='utf-8'))
labels = {'0x10143628': 'fe-op', '0x10140f0c': 'slot10-cont', '0x101fb53c': 'mode-exec'}
for f in report.get('debugger_fixtures', []):
    hits = f.get('hits', []) + f.get('hits_after', [])
    for h in hits:
        pc = h.get('pc')
        if pc in labels:
            print(labels[pc], {k: h.get(k) for k in ('r0', 'r1', 'lr') if h.get(k)})
# summarize capture writes
d = ROOT / 'emulator/.local/lv-step35-slot10-trace/devices.log'
if d.exists():
    log = d.read_text(encoding='utf-8', errors='replace')
    cap = [l for l in log.splitlines() if l.startswith('Z50_CAPTURE_TRACE W')]
    print('capture writes:', len(cap))
    blocks = {}
    for line in cap:
        m = re.match(r'Z50_CAPTURE_TRACE W 0x([0-9a-f]+) value=0x([0-9a-f]+) pc=0x([0-9a-f]+)', line)
        if m:
            addr = int(m.group(1), 16)
            block = f'{addr & ~0xfffff:09x}'
            blocks.setdefault(block, []).append(addr)
    for block in sorted(blocks):
        print(f'  {block}: {len(blocks[block])} writes, range {hex(min(blocks[block]))}..{hex(max(blocks[block]))}')
exc = report.get('guest_faults', {}).get('exceptions', [])
print('exceptions:', [(e.get('task'), e.get('pc')) for e in exc])
print('emulation_error:', str(report.get('emulation_error'))[:200])
print('done, code', code)
