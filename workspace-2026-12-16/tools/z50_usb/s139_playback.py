"""Read-only timeline of the LCD registers in playback (still of a clip, then Play)."""
import argparse, json, struct, time
from pathlib import Path
from z50_debug import DebugClient
from z50_ptp import WpdCamera
from s137_timeline import LCD

ROOT = Path(__file__).resolve().parents[2]
READS = (('plane', 0x20144200, 0x30), ('scale', 0x20144400, 0x10), ('l5600', 0x20145600, 0x20), ('l6200', 0x20146200, 0x20),
         ('t1', 0x20069e70, 0x10), ('mode', 0xd0395ec0, 0x10), ('disp', 0xc1809e48, 0x30))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--seconds', type=float, default=40)
    a = p.parse_args()
    out = a.out.resolve()
    if not out.is_relative_to(ROOT) or out.exists():
        p.error('A new workspace output directory is required')
    out.mkdir(parents=True)
    DebugClient.extra_ranges = LCD
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam, (out/'playback.jsonl').open('x', encoding='utf8') as log:
        c = DebugClient(cam)
        print(c.probe(), 'D1A6', c.property(0xd1a6), flush=True)
        c.allow_playback_mode()
        start = time.monotonic()
        prev = {}
        while time.monotonic() - start < a.seconds:
            s = dict(t=round(time.monotonic() - start, 2))
            for name, address, n in READS:
                s[name] = ' '.join(f'{x:08x}' for i in range(0, n, 16) for x in struct.unpack('<4I', c.words(address + i)))
            log.write(json.dumps(s) + '\n')
            ch = [k for k in s if k != 't' and s[k] != prev.get(k)]
            if ch:
                print(s['t'], *(f'\n   {k}: {s[k]}' for k in ch), flush=True)
            prev = s


if __name__ == '__main__':
    raise SystemExit(main())