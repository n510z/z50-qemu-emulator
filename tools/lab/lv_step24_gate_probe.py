# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 24 probe: capture every mode-change gate decision. Observation only."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_probe
import storage_probe

BASE_CAPTURE = storage_probe.capture


def capture(remote, regs):
    item = BASE_CAPTURE(remote, regs)
    pc = int(regs['r15'], 16)
    if pc == 0x101fb1ca:
        item['gate_entry_mode_struct'] = remote.memory(0xc23879b0, 4).hex()
    return item


def main():
    storage_probe.capture = capture
    record_probe.capture = capture
    return storage_probe.main()


if __name__ == '__main__':
    raise SystemExit(main())
