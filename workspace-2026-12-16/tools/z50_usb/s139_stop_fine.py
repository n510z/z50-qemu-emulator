"""USB record, fine timeline of the LCD plane around the record stop. Read-only memory."""
import argparse, json, struct, time
from pathlib import Path
from z50_debug import DebugClient
from z50_ptp import WpdCamera
from s137_timeline import LCD

ROOT = Path(__file__).resolve().parents[2]
READS = (('mode', 0xd0395ec0), ('t1', 0x20069e70), ('plane', 0x20144200), ('addr', 0x20144210), ('scale', 0x20144400))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    out = a.out.resolve()
    if not out.is_relative_to(ROOT) or out.exists():
        p.error('A new workspace output directory is required')
    out.mkdir(parents=True)
    DebugClient.extra_ranges = LCD
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam, (out/'fine.jsonl').open('x', encoding='utf8') as log:
        c = DebugClient(cam)
        start = time.monotonic()

        def run(phase, seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                s = dict(t=round(time.monotonic() - start, 2), phase=phase)
                for name, address in READS:
                    s[name] = ' '.join(f'{x:08x}' for x in struct.unpack('<4I', c.words(address)))
                log.write(json.dumps(s) + '\n')
                print(s['t'], phase, s['mode'][18:35], s['t1'][:8], s['plane'][9:17], s['addr'][:8], s['scale'][:17], flush=True)

        c.probe()
        print('D1F0', hex(cam.write(0x1016, (0xd1f0,), b'\x01')[0]), 'LV', hex(cam.send(0x9201)[0]))
        run('preview', 3)
        code, _ = cam.send(0x920a)
        print('StartMovieRecord', hex(code))
        if code == 0x2001:
            try:
                run('record', 5)
            finally:
                print('EndMovieRecord', hex(cam.send(0x920b)[0]))
            run('after', 12)
        print('EndLiveView', hex(cam.send(0x9202)[0]))


if __name__ == '__main__':
    raise SystemExit(main())