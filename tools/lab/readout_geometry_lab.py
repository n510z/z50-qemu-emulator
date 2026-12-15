# SPDX-License-Identifier: GPL-3.0-or-later
"""Native readout-type selector and geometry tables. Not a sensor or ISP model.

Executes stock code on synthetic capture-state bytes: 0x1010160a (state ->
readout type), 0x101016a2 (type, area -> 8-word scale row), and the coordinate
size helpers 0x1017fc28/0x1017fc94/0x1017fd1c. Results describe what these
functions return; they do not show which registers the sensor or ISP receive.
"""
import argparse
import json
from pathlib import Path
import struct

from recording_lab import Context, RAM, ROOT, load_image, sha

SELECTOR = 0x1010160a
SCALE_ROW = 0x101016a2
FULL_SIZE = 0x1017fc28
OFFSET = 0x1017fc94
IMAGE_SIZE = 0x1017fd1c
STATE_SIZE = 0x3000
TYPES = range(0x11)
AREAS = (0, 1, 2, 3, 4)


def selector_state(mode, f4=0, size=0, slow=2, still_flag=0, f10=0, f2b90=0, f1=0):
    """Synthetic state: only bytes read by 0x1010160a are set; others are zero."""
    s = bytearray(STATE_SIZE)
    s[0], s[1], s[0xc] = mode, f1, still_flag
    struct.pack_into('<I', s, 4, f4)
    struct.pack_into('<I', s, 0x10, f10)
    struct.pack_into('<I', s, 0x2b90, f2b90)
    s[0x491], s[0x492] = size, slow
    return bytes(s)


SELECTOR_CASES = [
    ('mode0', dict(mode=0)), ('mode2', dict(mode=2)), ('mode3', dict(mode=3)),
    ('mode4', dict(mode=4)), ('mode5', dict(mode=5)),
    ('mode1_rec_size2', dict(mode=1, size=2)), ('mode1_rec_size1', dict(mode=1, size=1)),
    ('mode1_rec_size0', dict(mode=1, size=0)), ('mode1_rec_slow0', dict(mode=1, size=1, slow=0)),
    ('mode1_rec_slow1', dict(mode=1, size=1, slow=1)),
    ('mode1_f4_size2', dict(mode=1, f4=1, size=2)), ('mode1_f4_size1', dict(mode=1, f4=1, size=1)),
    ('mode1_f4_size0', dict(mode=1, f4=1, size=0)), ('mode1_f4_slow0', dict(mode=1, f4=1, size=1, slow=0)),
    ('byte1_set', dict(mode=1, size=2, f1=1)), ('still_flag_c', dict(mode=1, size=2, still_flag=1)),
    ('f10_only', dict(mode=1, size=2, f10=1)), ('f10_and_2b90', dict(mode=1, size=2, f10=1, f2b90=1)),
]


def selector_cases(image):
    out = []
    for name, fields in SELECTOR_CASES:
        c = Context(image)
        c.write(RAM, selector_state(**fields))
        try:
            out.append({'case': name, 'fields': fields, 'readout_type': c.call(SELECTOR, (RAM,)),
                        'verdict': 'observed'})
        except Exception as exc:
            out.append({'case': name, 'fields': fields, 'verdict': 'emulation_error', 'error': repr(exc)})
    return out


def halves(c, address):
    return list(struct.unpack('<2H', c.u.mem_read(address, 4)))


def geometry_cases(image):
    out = []
    for kind in TYPES:
        for area in AREAS:
            for flag in (0, 1):
                c = Context(image)
                c.write(RAM, bytes([kind, area, flag, 0]))
                row = {'type': kind, 'area': area, 'flag2': flag}
                try:
                    pointer = c.call(SCALE_ROW, (kind, area))
                    words = list(struct.unpack('<8i', c.u.mem_read(pointer, 0x20)))
                    row['scale_row'] = words
                    row['scale_products'] = [words[i] * words[i + 4] for i in range(4)]
                    c.write(RAM + 0x10, bytes(8))
                    c.call(FULL_SIZE, (RAM, RAM + 0x10, RAM + 0x14))
                    row['full_size'], row['full_margin'] = halves(c, RAM + 0x10), halves(c, RAM + 0x14)
                    c.write(RAM + 0x20, bytes(4))
                    c.call(OFFSET, (RAM, RAM + 0x20))
                    row['offset'] = halves(c, RAM + 0x20)
                    c.write(RAM + 0x30, bytes(4))
                    c.call(IMAGE_SIZE, (RAM, RAM + 0x30))
                    row['image_size'] = halves(c, RAM + 0x30)
                    row['verdict'] = 'observed'
                except Exception as exc:
                    row['verdict'] = 'emulation_error'
                    row['error'] = repr(exc)
                out.append(row)
    return out


def run(path):
    image = load_image(path)
    return {'schema': 1, 'firmware': str(Path(path).resolve()), 'sha256': sha(image),
            'scope': 'native return values of selector/geometry helpers on synthetic inputs',
            'interpretation_warning': 'Scale rows are factors used by coordinate conversion; '
                                      'sensor decimation vs ISP resize split is a hypothesis.',
            'sensor_emulated': False, 'isp_emulated': False, 'movie_written': False,
            'selector': selector_cases(image), 'geometry': geometry_cases(image)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, default=ROOT / 'firmware/extracted/z50-eg-stock.bin')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new evidence file')
    report = run(args.firmware)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    errors = sum(r['verdict'] == 'emulation_error' for r in report['selector'] + report['geometry'])
    print('selector', [(r['case'], r.get('readout_type')) for r in report['selector']])
    print('emulation_errors', errors)
    return int(errors > 0)


if __name__ == '__main__':
    raise SystemExit(main())
