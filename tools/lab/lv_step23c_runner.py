# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 23c: does anything WRITE the FrontEnd transition table 0xc18c09b0?

Uses the write-watch probe (Z2) on the 0x12-state table (0x168 bytes) with the
known-good lv_assist device env. Boot window + post-checkpoint window.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'reports/watch-fetable.json'
if out.exists():
    raise SystemExit('output exists')
cmd = [sys.executable, str(ROOT / 'emulator/watch_write_probe.py'),
       '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
       '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
       '--device-env', 'Z50_NOR_FLASH=1',
       '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1', '--device-env', 'Z50_TG_PERIODIC_TEST=1',
       '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
       '--watch', '0xc18c09b0:0x168',
       '--seconds', '12',
       '--prefix', 'watch-fetable',
       '--output', str(out)]
code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
print('done, code', code)
