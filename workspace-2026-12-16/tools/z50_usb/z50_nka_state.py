# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only: the NKA loader state words (S138+, RAM 0xd0395ee0) over the S70R USB debugger.

Words: [0] run flag ('RUN1' while an application runs), [1] stop request, [2] last result of the loader
(0 ok, -10 file not opened, -11 header read failed, -12 bad header, -13 read failed / no memory, -14 CRC, -15 relocation,
other negative = kernel error of task create/start), [3] pointer to the last log message (read as text if in RAM).
Only GetDeviceInfo, GetDevicePropValue and FEE1/FEE2 are sent. Usage: python z50_nka_state.py [--out file.json]
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera  # noqa: E402
from z50_debug import DebugClient, in_range, RAM_RANGES, ROOT  # noqa: E402

STATE = 0xd0395ee0
RESULTS = {0: 'ok', -10: 'A:\\SNAKE.NKA could not be opened', -11: 'header read failed', -12: 'bad NKA header', -13: 'read failed or no memory',
           -14: 'CRC mismatch', -15: 'bad relocation'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    out = a.out or ROOT/'reports/usb-captures'/(datetime.now().strftime('%Y%m%d-%H%M%S') + '-nka-state.json')
    report = dict(read_only=True, state_address=hex(STATE))
    client = None
    try:
        with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
            report['camera'] = camera.device_info()
            client = DebugClient(camera)
            client.ram_via_words = True
            report['properties'] = {hex(c): client.property(c) for c in (0xd1a6, 0xd0a4)}
            report['debugger'] = client.probe()
            w = struct.unpack('<4I', client.words(STATE))
            result = w[2] - (1 << 32) if w[2] & 0x80000000 else w[2]
            report['state'] = dict(run_flag=hex(w[0]), run_flag_text=struct.pack('<I', w[0]).decode('ascii', 'replace'),
                                   stop_request=w[1], last_result=result,
                                   last_result_meaning=RESULTS.get(result, 'kernel error code' if result < 0 else 'unknown'),
                                   last_log_pointer=hex(w[3]))
            if w[3] and in_range(w[3], 64, RAM_RANGES):
                text = client.ram(w[3], 64)
                report['state']['last_log'] = text.split(b'\0')[0].decode('ascii', 'replace')
            report['outcome'] = 'read'
    except Exception as exc:
        report.update(outcome='error', error=repr(exc))
    finally:
        if client:
            report['transactions'] = client.audit
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: report.get(k) for k in ('outcome', 'debugger', 'properties', 'state', 'error')}, ensure_ascii=False))
    return 0 if report['outcome'] == 'read' else 1


if __name__ == '__main__':
    raise SystemExit(main())
