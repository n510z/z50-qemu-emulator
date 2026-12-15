"""Read-only timeline of the 4K preview / record / stop sequence. No memory writes, no USB record.

The owner works the camera by hand (movie mode, an Open Gate row chosen):
  0-10 s  preview, do nothing
  record ~5 s, stop
  wait ~10 s, press the shutter fully once, wait
Every sample reads the mode words, the sensor request, the resizer (T1/T2), TG rows, RAW size and
the LCD plane/scaler registers through FEE2 (16 bytes per read) and is appended to timeline.jsonl.
"""
import argparse
import json
import struct
import time
from pathlib import Path

from z50_debug import DebugClient
from z50_ptp import WpdCamera

ROOT = Path(__file__).resolve().parents[2]
BLOCKS = (
    ('mode', 0xd0395ec0, 0x20),          # REQ, ACT, LAST, COUNT, kick triple
    ('request', 0xc18fae0c, 0x10),       # sensor request
    ('tg', 0x20061230, 0x10),            # +0xc rows
    ('raw', 0x20068500, 0x10),           # +8 start, +0xc size
    ('rs_in', 0x20069d00, 0x10),
    ('t1', 0x20069e70, 0x10),            # +0 T1 out|in, +8 in H, +0xc T2
    ('rs_out', 0x20069ed0, 0x20),        # +4 out H, +0x18 / +0x1c step
    ('lcd_plane', 0x20144200, 0x70),
    ('lcd_scale', 0x20144400, 0x10),
    ('lcd_5600', 0x20145600, 0x20),
    ('lcd_6200', 0x20146200, 0x20),
    ('lcd_6500', 0x20146500, 0x10),
    ('osd_enable', 0x20146110, 0x10),    # GUI overlay: enable, planes, alpha stride (SNAKE.NKA draws there)
    ('osd_color', 0x20146440, 0x10),
    ('osd_alpha', 0x201464c0, 0x10),
    ('osd_alpha_stride', 0x20146540, 0x10),
    ('keys', 0xc25565e8, 0x10),
    ('app', 0xd0395ee0, 0x10),           # S138 loader: run flag, stop request, last result, last log
)
FAST = ('mode', 'request', 'tg', 'raw', 't1', 'rs_out', 'lcd_5600', 'lcd_6200', 'keys')
LCD = ((0x20144200, 0x20144270), (0x20145600, 0x20145620), (0x20144400, 0x20144410),
       (0x20146200, 0x20146220), (0x20146500, 0x20146510), (0x20146110, 0x20146120), (0x20146440, 0x20146450),
       (0x201464c0, 0x201464d0), (0x20146540, 0x20146550))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--seconds', type=float, default=75)
    p.add_argument('--fast', action='store_true', help='only the mode, sensor, resizer, LCD scaler and key blocks')
    a = p.parse_args()
    out = a.out.resolve()
    if not out.is_relative_to(ROOT) or out.exists():
        p.error('A new workspace output directory is required')
    out.mkdir(parents=True)
    DebugClient.extra_ranges = LCD
    previous = None
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam, (out/'timeline.jsonl').open('x', encoding='utf8') as log:
        c = DebugClient(cam)
        log.write(json.dumps(dict(probe=c.probe(), memory_writes=False)) + '\n')
        start = time.monotonic()
        while time.monotonic() - start < a.seconds:
            sample = dict(t=round(time.monotonic() - start, 2))
            try:
                for name, address, length in BLOCKS:
                    if a.fast and name not in FAST:
                        continue
                    data = b''.join(c.words(address + i) for i in range(0, length, 16))
                    sample[name] = [f'{x:08x}' for x in struct.unpack(f'<{length//4}I', data)]
            except Exception as exc:                         # photo mode, playback, busy camera: keep the timeline
                sample['error'] = repr(exc)
            sample['t_end'] = round(time.monotonic() - start, 2)
            log.write(json.dumps(sample) + '\n')
            log.flush()
            state = {k: v for k, v in sample.items() if k not in ('t', 't_end')}
            if state != previous:
                changed = [k for k in state if previous is None or state.get(k) != previous.get(k)]
                print(f"{sample['t']:6.1f} s  changed: {', '.join(changed)}", flush=True)
            previous = state
    print(json.dumps(dict(file=str(out/'timeline.jsonl'))))


if __name__ == '__main__':
    raise SystemExit(main())

