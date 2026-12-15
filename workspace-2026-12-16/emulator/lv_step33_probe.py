# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 33 probe: capture r0-r3 at the TG poll-wait function entry (0x100208d4)."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_probe
import storage_probe

BASE_CAPTURE = storage_probe.capture


def capture(remote, regs):
    item = BASE_CAPTURE(remote, regs)
    if int(regs['r15'], 16) == 0x100208d4:
        item['poll_args'] = {'reg': regs['r0'], 'mask': regs['r1'], 'timeout': regs['r2']}
    return item


def main():
    storage_probe.capture = capture
    record_probe.capture = capture
    return storage_probe.main()


if __name__ == '__main__':
    raise SystemExit(main())
