# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 22: identify who posts the capture mode-0 rollback work item.

Runs the lv_assist recipe (honest-wait) with extra observation points and a
capture hook that reads:
- 0x1005fc8c (deferred-call queue post): r0..r3 and LR - who queues what;
- 0x101fb27a (capture mode request enqueue): r0/r1 and LR;
- 0x101fcd40 (capture notification receiver): notification payload bytes.
Only observation is added; no guest state is written.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_probe
import storage_probe

BASE_CAPTURE = storage_probe.capture


def capture(remote, regs):
    item = BASE_CAPTURE(remote, regs)
    pc = int(regs['r15'], 16)
    if pc == 0x101fcd40:
        item['notification_payload'] = remote.memory(int(regs['r1'], 16), 0x10).hex()
    if pc == 0x1005fc8c:
        item['queue_post'] = {'fn': regs['r0'], 'a': regs['r1'], 'b': regs['r2'], 'dedup': regs['r3']}
    if pc == 0x101fb27a:
        item['mode_enqueue'] = {'mode': regs['r0'], 'arg': regs['r1']}
    return item


def main():
    sys.argv = [sys.argv[0]] + sys.argv[1:]
    storage_probe.capture = capture
    record_probe.capture = capture
    return storage_probe.main()


if __name__ == '__main__':
    raise SystemExit(main())
