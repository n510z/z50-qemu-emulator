# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 26 probe: the op-0x13 driver path with the state values. Observation only."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_probe
import storage_probe

BASE_CAPTURE = storage_probe.capture

POINTS_DEC = {
    0x10140e18: 'driver-entry',
    0x10140e5e: 'call-op13',
    0x10140e6a: 'dispatch',
    0x10140e80: 'st0',
    0x10140e89: 'st1',
    0x10140e94: 'st2',
    0x10140eb2: 'st3',
    0x10140ec4: 'st4',
    0x10140ef2: 'send-notify',
    0x10140ef6: 'driver-exit',
}


def capture(remote, regs):
    item = BASE_CAPTURE(remote, regs)
    pc = int(regs['r15'], 16)
    if pc in POINTS_DEC:
        item['driver_state'] = remote.memory(0xc18c05f8, 4).hex()
    return item


def main():
    storage_probe.capture = capture
    record_probe.capture = capture
    return storage_probe.main()


if __name__ == '__main__':
    raise SystemExit(main())
