# SPDX-License-Identifier: GPL-3.0-or-later
"""Run an emulator probe on a loaded host: every wall-clock wait of the probe lasts K times longer.

The probes wait for guest checkpoints with fixed wall-clock limits (boot 20 s, card mount 6 s). When the
host CPU is busy the guest does not get that far in time ("Checkpoint not reached"). Here time.monotonic
runs K times slower and socket timeouts are K times longer; the guest and the probe logic are unchanged.

  slow_host.py 4 diag_task_probe.py --firmware ... --output ...
"""
import runpy
import socket
import sys
import time
from pathlib import Path

factor = float(sys.argv[1])
script = Path(sys.argv[2]).resolve()
real_monotonic, real_settimeout = time.monotonic, socket.socket.settimeout
start = real_monotonic()
time.monotonic = lambda: start + (real_monotonic() - start) / factor
socket.socket.settimeout = lambda self, value: real_settimeout(self, None if value is None else value * factor)
sys.argv = [str(script), *sys.argv[3:]]
sys.path.insert(0, str(script.parent))
runpy.run_path(str(script), run_name='__main__')
