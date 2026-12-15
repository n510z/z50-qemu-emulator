# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 22 runner: lv_assist recipe + queue-post/mode-enqueue watch points."""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'reports/lv-step22-post.json'
if out.exists():
    raise SystemExit('output exists')
cmd = [sys.executable, str(ROOT / 'emulator/lv_step22_post_probe.py'),
       '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
       '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
       '--device-env', 'Z50_NOR_FLASH=1',
       '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1', '--device-env', 'Z50_TG_PERIODIC_TEST=1',
       '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
       '--prefix', 'lv-step22-post',
       '--point', '0x1005fc8c', '--point', '0x101fb27a', '--point', '0x101fcd40',
       '--point', '0x101fb53c',
       '--dump', '0xc18c09b0:0x180', '--dump', '0xc23878c8:0x40',
       '--seconds', '4', '--call-wait', '1', '--task-stacks',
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
    ('wait:20', '00'),
    ('dump:0xc18c05f8:0x40', '00'),
    ('dump:0xc18c0e1c:0x20', '00'),
]:
    cmd += ['--call-with', call, '--call-payload', payload]
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
report = json.loads(out.read_text(encoding='utf-8'))
for f in report.get('debugger_fixtures', []):
    hits = f.get('hits', []) + f.get('hits_after', [])
    for h in hits:
        if h.get('pc') == '0x1005fc8c' and h.get('r0') == '0x101fb53c':
            print('MODE-0 POSTER:', {k: h.get(k) for k in ('lr', 'r0', 'r1', 'r2', 'r3', 'queue_post')})
print('done, code', code)
