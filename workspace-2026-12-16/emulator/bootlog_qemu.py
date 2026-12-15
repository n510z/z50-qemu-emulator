# SPDX-License-Identifier: GPL-3.0-or-later
"""S155: boot the journal firmware (mv10 EG1630WN, S155-LOG) in QEMU and read its RAM journal.

The same ring the camera fills at power-on (0xd0388000) is read here over the debugger, decoded by
mv10/apps/usb/z50_bootlog.py, so the camera's and the emulator's power-on sequences can be compared
line by line. Optional: the camera MCU status (z50_input.camera_status_env) and the diagnostic
force_power_on bypass, to see the journal of that path too.

  python -B bootlog_qemu.py --firmware ...EG1630WN.BIN --output report.json [--camera-status] [--force]
"""
import argparse
import json
import os
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, 'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session            # noqa: E402
import z50_input                           # noqa: E402
import z50_bootlog                         # noqa: E402


def read_log(s):
    header = s.remote.memory(z50_bootlog.RING, z50_bootlog.HEADER)
    words = struct.unpack('<32I', header)
    count = min(words[1], words[2]) if words[0] == z50_bootlog.MAGIC else 0
    body = b''.join(s.remote.memory(z50_bootlog.RING + z50_bootlog.HEADER + o, min(0x800, count * 64 - o))
                    for o in range(0, max(64, count * 64), 0x800))
    return z50_bootlog.decode(header, body)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--camera-status', action='store_true')
    p.add_argument('--force', action='store_true')
    p.add_argument('--seconds', type=float, default=15)
    a = p.parse_args()
    env = z50_input.camera_status_env() if a.camera_status else {}
    s = Session(a.output.stem, firmware=a.firmware, device_env=env)
    report = dict(firmware=str(a.firmware), camera_status=a.camera_status, force=a.force)
    try:
        s.run_to(0x100531bc, seconds=240)
        report['checkpoint_reached'] = True
        s.run_for(a.seconds)
        report['boot'] = read_log(s)
        report['power_state_boot'] = list(z50_input.power_state(s)[:2])
        if a.force:
            report['force_steps'] = z50_input.force_power_on(s)
            s.run_for(a.seconds)
            report['after_force'] = read_log(s)
        report['lcd'] = z50_input.lcd(s)
        report['pc'] = s.remote.registers()['r15']
    except Exception as e:
        report['error'] = str(e)[:300]
    finally:
        s.close()
    log = (s.out / 'devices.log').read_text(encoding='utf-8', errors='replace')
    report['guest_faults'] = [l for l in log.splitlines() if 'abort' in l.lower() or 'undefined' in l.lower()][:10]
    a.output.write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    for key in ('boot', 'after_force'):
        if key in report:
            print(f'== {key}')
            z50_bootlog.print_log(report[key])
    print(json.dumps({k: report.get(k) for k in ('checkpoint_reached', 'power_state_boot', 'error', 'guest_faults')}))


if __name__ == '__main__':
    main()
