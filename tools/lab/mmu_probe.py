# SPDX-License-Identifier: GPL-3.0-or-later
"""Check which guest virtual addresses the firmware's own MMU tables map.

Boots the selected EG in full QEMU to a task checkpoint and reads each address
through the gdbstub, which translates with the live guest page tables. A read
error means unmapped for the CPU (a camera-side logger would data-abort there).
Frame-buffer pool bases come from S30 hardware logs; this says nothing about
cacheability or which agent writes them.
"""
import argparse
import json
from pathlib import Path
import sys

from session_z50 import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b

# Controls: 0x0/0x20000000/0x50000000..0x7ffff000/0xfffff000 return E14 (unmapped) on S30,
# which shows the gdbstub translates through the live guest page tables.
CONTROLS = [0x00000000, 0x20000000, 0x50000000, 0x70000000, 0xfffff000]
DEFAULT = CONTROLS + [0x100531bc, 0xc1f1dbe4, 0xc2b94220, 0xcea00000, 0xd48cb400, 0xde5bf000, 0xdfff0000,
           0xe1000000, 0xede3b000, 0xefc2c000, 0xf1e37000,
           0x80000000, 0x87cb1400, 0x88a00000, 0x88a4a400, 0x89e4d800, 0x8a450800, 0xbb4e8000]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--address', action='append', default=[])
    a = p.parse_args()
    addresses = [int(x, 16) for x in a.address] or DEFAULT
    s = Session(a.output.stem, firmware=a.firmware, sd_image=ROOT/'emulator/.local/sd-lab.img')
    rows = []
    try:
        s.run_to(0x100531bc)
        s.run_for(1)
        for addr in addresses:
            try:
                data = s.remote.memory(addr, 16)
                rows.append(dict(address=hex(addr), mapped=True, first16=data.hex()))
            except Exception as e:
                rows.append(dict(address=hex(addr), mapped=False, error=str(e)[:120]))
        outcome = 'completed'
    except Exception as e:
        outcome, rows = 'emulation_error', rows + [dict(error=str(e))]
    finally:
        s.close()
    report = dict(firmware_sha256=b.sha(a.firmware.read_bytes()), outcome=outcome, method='gdbstub virtual read', rows=rows)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    for r in rows:
        print(r)


if __name__ == '__main__':
    main()
