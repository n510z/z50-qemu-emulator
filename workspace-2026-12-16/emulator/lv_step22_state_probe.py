# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 22b: FrontEnd state before each op + notification payloads.

Observation only: reads the FrontEnd state byte and its transition-table row
when the op handler 0x10143628 fires, and the payload of each notification
delivered to 0x101fcd40.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_probe
import storage_probe

BASE_CAPTURE = storage_probe.capture
TABLE = 0xc18c09b0
STATE = 0xc18c05f8


def capture(remote, regs):
    item = BASE_CAPTURE(remote, regs)
    pc = int(regs['r15'], 16)
    if pc == 0x10143628:
        state = remote.memory(STATE, 0x10)
        item['frontend_state_hex'] = state.hex()
        row_index = state[1] * 20
        item['transition_row'] = remote.memory(TABLE + row_index, 20).hex()
    if pc == 0x101fcd40:
        item['notification_payload'] = remote.memory(int(regs['r1'], 16), 0x10).hex()
    return item


def main():
    storage_probe.capture = capture
    record_probe.capture = capture
    return storage_probe.main()


if __name__ == '__main__':
    raise SystemExit(main())
