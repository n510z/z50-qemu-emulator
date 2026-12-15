# SPDX-License-Identifier: GPL-2.0-or-later
"""Open the live QEMU LCD and operate camera keys. Close the window to stop QEMU."""
import argparse
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import threading

from boot_z50 import make_output
from boot_z50 import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sd-image', type=Path, required=True)
    parser.add_argument('--save-card', type=Path, help='Keep guest writes in a new copy of the supplied card')
    parser.add_argument('--firmware', type=Path, default=ROOT/'firmware/extracted/z50-eg-stock.bin')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--sensor-image', type=Path)
    source.add_argument('--frame-image', type=Path, help='Scene for the full-resolution RAW frame device')
    parser.add_argument('--initial-frame', type=Path, help='Show a labeled saved screen during startup')
    args = parser.parse_args()
    wish = shutil.which('wish') or Path('C:/msys64/mingw64/bin/wish.exe')
    if not Path(wish).is_file():
        parser.error('Tk wish executable is required for the LCD window')
    out = make_output('live-lcd')
    session = before = window = None
    try:
        window = subprocess.Popen([str(wish), str(Path(__file__).with_name('lcd_window.tcl')),
                                   str(out/'graphics/gui-latest.ppm'), str(args.initial_frame or '')],
                                  stdout=subprocess.PIPE, text=True,
                                  env={**os.environ, 'PATH': str(Path(wish).parent)+os.pathsep+os.environ['PATH']})
        from boot_health import calibration_nor
        from camera_console import copy_capture_card
        import fat_list
        from session_z50 import Session
        import z50_input
        env = z50_input.shooting_env()
        env.update(calibration_nor()[0])
        before = copy_capture_card(args.sd_image, args.save_card) if args.save_card else None
        session = Session('live-lcd', firmware=args.firmware, sd_image=args.save_card or args.sd_image,
                          sensor_image=args.sensor_image, frame_image=args.frame_image, device_env=env, output=out)
        pending = queue.Queue()
        def read_keys():
            for line in window.stdout:
                pending.put(line.strip())
        threading.Thread(target=read_keys, daemon=True).start()
        print(session.out, flush=True)
        ready_file = session.graphics/'input-ready'
        ready = False
        while window.poll() is None:
            session.run_for(.2 if ready else 1)
            active = (session.graphics/'gui-latest.ppm').is_file() and z50_input.power_state(session)[0] == 4
            if active != ready:
                if active:
                    ready_file.touch()
                else:
                    ready_file.unlink(missing_ok=True)
                ready = active
            if pending.empty():
                continue
            key = pending.get()
            if not ready:
                continue
            if key.startswith('tap '):
                _, x, y = key.split()
                initialized, (w, h) = z50_input.touch_ready(session)
                if initialized and 0 <= int(x) < 720 and 0 <= int(y) < 480:
                    print(json.dumps(z50_input.tap(session, int(x)*w//720, int(y)*h//480)), flush=True)
            elif key in z50_input.KEYS:
                print(json.dumps(z50_input.live_key(session, key)), flush=True)
    finally:
        if window and window.poll() is None:
            window.terminate()
            window.wait()
        try:
            if session is not None and before is not None:
                session.commit_card_snapshot(args.save_card)
        finally:
            if session is not None:
                session.close()
        if session is not None and before is not None:
            entries = [e for e in fat_list.entries(args.save_card) if e not in before]
            report = dict(card=str(args.save_card.resolve()), new_or_changed_entries=entries)
            (session.out/'card.json').write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
