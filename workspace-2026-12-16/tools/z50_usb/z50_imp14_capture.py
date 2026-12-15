# SPDX-License-Identifier: GPL-3.0-or-later
"""TZ-S121 step 2: full IMP register file dumps (+0x000..+0x1400) on S120.

All previous IMP dumps (s108-impdeep, s112-p1) stopped at +0x7ff, but the IMP
polyphase scaler writers (0x10112422..0x10112c50) program +0x800..+0x1378
(bases 0x2038(3c)0900/09b4/0b00/1100/1224/1328/1378). This capture reads the
whole 0x1400-byte register file of IMP0 and IMP1 in preview and during a USB
recording, in two modes (4K and 1080p), to expose the horizontal scale config
by diffing 3980->3840 against 1866->1920.

Read-only memory access via z50_debug.DebugClient (D1A6==1 checked per read).
Usage: python tools/z50_usb/z50_imp14_capture.py --label 4k30 --size 0 --app-mode
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera  # noqa: E402
from z50_debug import DebugClient, save_report  # noqa: E402
from z50_record_capture import snapshot, props  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]

# IMP register file 0x1400 words each + minimal context to confirm dual mode
# and live pipeline state at snapshot time. imp_service via FEE2 words
# (--ram-via-words) keeps FEE0 out of the loop (S76 hang precedent).
IMP14 = [('isp_status', 0x20068210, 0x10, 'words'),
         ('line_count', 0x20069540, 0x10, 'words'),
         ('out_channel', 0x20069a00, 0x80, 'words'),
         ('imp0_size', 0x20380040, 0x10, 'words'),
         ('imp0_tiles', 0x203800b0, 0x20, 'words'),
         ('imp1_size', 0x203c0040, 0x10, 'words'),
         ('imp1_tiles', 0x203c00b0, 0x20, 'words'),
         ('imp_service', 0xc180afc0, 0x60, 'ram'),
         ('imp0', 0x20380000, 0x1400, 'words'),
         ('imp1', 0x203c0000, 0x1400, 'words')]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--label', required=True)
    p.add_argument('--at', type=float, default=1.0, help='seconds after record start for the IMP snapshot')
    p.add_argument('--app-mode', action='store_true', help='set D1F0=1 (volatile) so 920A is allowed')
    p.add_argument('--size', type=int, choices=range(13), help='set movie size D0A0 first (0 4K30, 2 4K24, 7 1080p30)')
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    folder = (a.out or ROOT / 'reports/usb-captures' / f'{datetime.now():%Y%m%d-%H%M%S}-imp14-{a.label}').resolve()
    folder.mkdir(parents=True, exist_ok=False)
    report = dict(schema=1, kind='imp14_capture', label=a.label, read_only_memory=True, snapshots=[],
                  steps=[], outcome='in_progress', tz_ref='docs/TZ-S121-RU.md step 2 (path A)')

    def step(name, value):
        report['steps'].append(dict(utc=datetime.now(timezone.utc).isoformat(), step=name, value=value))
        save_report(folder / 'report.json', report)
        print(name, value, flush=True)

    client = None
    try:
        with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
            info = camera.device_info()
            report['camera'] = dict(model=info['model'], version=info['version'], ops=len(info['operations']))
            client = DebugClient(camera)
            client.ram_via_words = True  # FEE2 only (S76 FEE0 hang precedent)
            step('identify', client.probe())
            step('props_before', props(client))
            if a.size is not None:
                if a.app_mode:
                    step('set_D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
                step('set_D0A0', [a.size, hex(camera.write(0x1016, (0xd0a0,), bytes([a.size]))[0])])
                time.sleep(2)
                step('D0A0', client.property(0xd0a0))
            step('StartLiveView', hex(camera.send(0x9201)[0]))
            time.sleep(1.5)
            report['snapshots'].append(snapshot(client, IMP14, folder, 'preview'))
            step('preview_snapshot', report['snapshots'][-1]['seconds'])
            step('D0A4', client.property(0xd0a4))
            if a.app_mode:
                step('set_D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
            code, params = camera.send(0x920a)
            t0 = time.monotonic()
            step('StartMovieRecord', [hex(code), list(params)])
            if code == 0x2001:
                try:
                    time.sleep(max(0, a.at - (time.monotonic() - t0)))
                    snap = snapshot(client, IMP14, folder, 'rec')
                    snap['t_record'] = round(time.monotonic() - t0, 3)
                    report['snapshots'].append(snap)
                    step('rec_snapshot', [snap['seconds'], snap['t_record']])
                finally:
                    code, params = camera.send(0x920b)
                    step('EndMovieRecord', [hex(code), list(params), round(time.monotonic() - t0, 2)])
                time.sleep(2)
                report['snapshots'].append(snapshot(client, IMP14, folder, 'after-stop'))
                step('after_snapshot', report['snapshots'][-1]['seconds'])
            step('props_after', props(client))
            report['outcome'] = 'done'
    except Exception as exc:
        report.update(outcome='error', error=repr(exc))
    finally:
        if client:
            report['transactions'] = len(client.audit)
        save_report(folder / 'report.json', report)
    print(json.dumps(dict(outcome=report['outcome'], error=report.get('error'), folder=str(folder))))
    return int(report['outcome'] != 'done')


if __name__ == '__main__':
    raise SystemExit(main())
