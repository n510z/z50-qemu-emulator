# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 29 probe: every frontend_request_store with slot/value/caller. Read-only."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_probe
import storage_probe

BASE_CAPTURE = storage_probe.capture


def capture(remote, regs):
    item = BASE_CAPTURE(remote, regs)
    pc = int(regs['r15'], 16)
    if pc == 0x100758e4:
        item['req_store'] = {'slot': regs['r0'], 'value': regs['r1']}
    return item


def main():
    storage_probe.capture = capture
    record_probe.capture = capture
    return storage_probe.main()


if __name__ == '__main__':
    raise SystemExit(main())
