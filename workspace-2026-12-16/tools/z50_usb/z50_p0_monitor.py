# SPDX-License-Identifier: GPL-3.0-or-later
"""P0 checklist monitor: watches the camera over USB while the user presses
buttons (mode switches, button record, photo, playback).

Logs every second: Nikon GetEvent events + key properties (D1A6 movie gate,
D1A2 recording, D0A0 size, D0A4 prohibit, D1F0 app mode). Every --lv-every
seconds saves a live-view JPEG (0x9203) while movie LV is up. PTP errors are
recorded with timestamps and the loop keeps trying - a hang shows up as a
repeating error/timeout in the log. Read-only: no commands that change state.

Usage: python z50_p0_monitor.py --label p0-run1 --duration 1800
Output: reports/usb-captures/<label>/ (log.jsonl, lv-*.jpg, summary.json)
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera, PtpError  # noqa: E402
from z50_probe import decode_events  # noqa: E402

PROPS = (0xd1a6, 0xd1a2, 0xd0a0, 0xd0a4, 0xd1f0)


def utc():
    return datetime.now(timezone.utc).isoformat()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--label', required=True)
    p.add_argument('--duration', type=float, default=1800)
    p.add_argument('--lv-every', type=float, default=5)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    root = a.out or (Path(__file__).resolve().parents[2] /
                     'reports/usb-captures' / a.label)
    root.mkdir(parents=True, exist_ok=True)
    log = open(root / 'log.jsonl', 'w', encoding='utf8')
    camera = None
    errors, events_all, lv_count = 0, 0, 0
    t0 = time.monotonic()
    last_lv = 0.0

    def write(rec):
        rec['t'] = round(time.monotonic() - t0, 1)
        rec['utc'] = utc()
        log.write(json.dumps(rec, ensure_ascii=False) + '\n')
        log.flush()

    write(dict(kind='start', label=a.label))
    while time.monotonic() - t0 < a.duration:
        try:
            if camera is None:
                camera = WpdCamera()
                write(dict(kind='connected'))
            # events
            try:
                data, resp = camera.read(0x90c7)
                if resp[0] == 0x2001:
                    evs = decode_events(data)
                    if evs:
                        events_all += len(evs)
                        write(dict(kind='events', events=evs))
            except (PtpError, OSError) as e:
                write(dict(kind='event_error', error=repr(e)))
            # properties
            props = {}
            for code in PROPS:
                try:
                    data, resp = camera.read(0x1015, (code,))
                    if resp[0] == 0x2001 and data:
                        props[hex(code)] = int.from_bytes(data[:8], 'little')
                except (PtpError, OSError) as e:
                    props[hex(code)] = repr(e)
            write(dict(kind='props', **props))
            # live view frame
            if time.monotonic() - last_lv >= a.lv_every and \
                    props.get('0xd1a6') == 1 and props.get('0xd1a2') == 0:
                try:
                    data, resp = camera.read(0x9203)
                    soi = data.find(b'\xff\xd8\xff')
                    if resp[0] == 0x2001 and soi >= 0:
                        name = 'lv-%06d.jpg' % int(time.monotonic() - t0)
                        (root / name).write_bytes(data[soi:])
                        lv_count += 1
                        last_lv = time.monotonic()
                        write(dict(kind='lv', file=name))
                except (PtpError, OSError) as e:
                    write(dict(kind='lv_error', error=repr(e)))
        except (PtpError, OSError) as e:
            errors += 1
            write(dict(kind='error', error=repr(e)))
            try:
                camera = None
            except Exception:
                pass
            time.sleep(2)
        time.sleep(1)
    write(dict(kind='stop', errors=errors, events=events_all, lv=lv_count))
    log.close()
    (root / 'summary.json').write_text(json.dumps(
        dict(label=a.label, duration=a.duration, errors=errors,
             events=events_all, lv_frames=lv_count, utc_end=utc()), indent=1),
        encoding='utf8')
    print(json.dumps(dict(label=a.label, errors=errors, events=events_all,
                          lv=lv_count, folder=str(root))))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
