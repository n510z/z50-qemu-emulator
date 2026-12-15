# SPDX-License-Identifier: GPL-3.0-or-later
"""Does a guest CPU store to an address succeed under the firmware's page tables?

Calls the native memset 0x10173018(dst, len) (zero fill) from a live task on
CPU 02 — a real guest store, unlike gdbstub writes which bypass permissions —
then reads the bytes back and checks UART exception markers. A data abort or
unchanged bytes means the region is not writable by firmware code.
"""
import argparse
import json
from pathlib import Path
import sys

from session_z50 import Session
import record_probe
from guest_evidence import guest_fault_evidence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b

MEMSET = 0x10173018


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--address', action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    s = Session(a.output.stem, firmware=a.firmware, sd_image=ROOT/'emulator/.local/sd-lab.img')
    rows = []
    try:
        s.run_to(0x100531bc)
        s.run_for(1)
        for text in a.address:
            addr = int(text, 16)
            before = s.remote.memory(addr, 16)
            # make the target non-zero first (debugger write, bypasses MMU) so the zero fill is visible
            record_probe.write(s, addr, b'\x5a'*16)
            try:
                r0, _ = record_probe.call_on(s, '02', MEMSET, [addr, 16], seconds=20)
                after = s.remote.memory(addr, 16)
                rows.append(dict(address=hex(addr), before=before.hex(), after=after.hex(),
                                 guest_store_ok=after == bytes(16)))
            except Exception as e:
                rows.append(dict(address=hex(addr), before=before.hex(), error=str(e)[:200], guest_store_ok=False))
            record_probe.write(s, addr, before)
        outcome = 'completed'
    except Exception as e:
        outcome = 'emulation_error'
        rows.append(dict(error=str(e)[:300]))
    finally:
        s.close()
    report = dict(firmware_sha256=b.sha(a.firmware.read_bytes()), outcome=outcome, rows=rows,
                  guest_faults=guest_fault_evidence(s.out),
                  method='native memset from task context; gdbstub only seeds/restores bytes')
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
