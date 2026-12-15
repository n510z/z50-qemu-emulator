# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 24d: dump runtime bytes of the gate tbb table right after boot."""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'reports/lv-step24-tbbrt.json'
if out.exists():
    raise SystemExit('output exists')
cmd = [sys.executable, str(ROOT / 'emulator/lv_step24_gate_probe.py'),
       '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
       '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
       '--device-env', 'Z50_NOR_FLASH=1',
       '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1', '--device-env', 'Z50_TG_PERIODIC_TEST=1',
       '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
       '--prefix', 'lv-step24-tbbrt',
       '--seconds', '3', '--call-wait', '1',
       '--output', str(out)]
# early dump right after the boot-time fixtures, before the mode machinery runs
for call, payload in [
    ('dump:0x101fb1dc:0x10', '00'),
    ('dump:0x101fb5ba:0x10', '00'),
    ('dump:0x10075ac0:0x10', '00'),
]:
    cmd += ['--call-with', call, '--call-payload', payload]
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
report = json.loads(out.read_text(encoding='utf-8'))
for f in report.get('debugger_fixtures', []):
    if f.get('call', '').startswith('dump:'):
        print(f['call'], '->', f.get('readback'))
print('done, code', code)
