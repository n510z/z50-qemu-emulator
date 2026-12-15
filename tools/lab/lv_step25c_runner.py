# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 25c: native pool registration for resource 0x29 + real-path run.

Fixtures (explicit, logged):
1. pool29.register: 0x100e4c88(0x1136a49c, 0x29) - the native pool-service
   register with the native ROM config of the PREPRO region
   (base 0x8a450800, span 0x402000, second base 0x8a852800).
2. res29.handle: write 0x8a450800 into handle table [0xc261edbc + 0x29*4]
   (the exact value the native registration loop stores from config+0x10).
3. substate1: byte 0xc23879b1 = 1 (the live-view sub-state).
Everything else runs natively. Goal: the real capture path passes the PREPRO
correction-buffer allocation and proceeds toward sensor commands.
"""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'reports/lv-step25-realpath3.json'
if out.exists():
    raise SystemExit('output exists')
cmd = [sys.executable, str(ROOT / 'emulator/lv_step24_gate_probe.py'),
       '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
       '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
       '--device-env', 'Z50_NOR_FLASH=1',
       '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1', '--device-env', 'Z50_TG_PERIODIC_TEST=1',
       '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
       '--prefix', 'lv-step25-realpath3',
       '--point', '0x10143628', '--point', '0x101fcd40', '--point', '0x101fb53c',
       '--point', '0x101fb350', '--point', '0x101f68d4', '--point', '0x100c6f4e',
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
    ('0x1005d136:0xc181b090,0@01', '00'),
    ('wait:25', '00'),
    ('dump:0xc23879b0:0x10', '00'),
    ('dump:0xc18c05f8:0x40', '00'),
    ('dump:0xc18c0e1c:0x20', '00'),
]:
    cmd += ['--call-with', call, '--call-payload', payload]
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
report = json.loads(out.read_text(encoding='utf-8'))
labels = {'0x10143628': 'fe-op', '0x101fcd40': 'notify', '0x101fb53c': 'mode-exec',
          '0x101fb350': 'transition', '0x101f68d4': 'service->0', '0x100c6f4e': 'PREPRO-buffer-use'}
for f in report.get('debugger_fixtures', []):
    hits = f.get('hits', []) + f.get('hits_after', [])
    if f.get('call', '').startswith(('0x100e4c88', 'ramwrite:0xc261ee60', 'ramwrite:0xc23879b1')):
        print('FIXTURE', f.get('call'), '->', f.get('result'), 'hits:', len(hits))
    for h in hits:
        pc = h.get('pc')
        if pc in labels:
            print(labels[pc], {k: h.get(k) for k in ('r0', 'r1', 'lr') if h.get(k)})
for k in ('0xc23879b0', '0xc18c05f8', '0xc18c0e1c'):
    print(k, '=', report.get('dumps', {}).get(k))
exc = report.get('guest_faults', {}).get('exceptions', [])
print('exceptions:', [(e.get('task'), e.get('pc'), e.get('dfar')) for e in exc])
print('emulation_error:', str(report.get('emulation_error'))[:200])
print('done, code', code)
