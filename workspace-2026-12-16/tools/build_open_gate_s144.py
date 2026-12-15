# SPDX-License-Identifier: GPL-3.0-or-later
"""S144 = exact S139 + the S143 clip-still stub without the x = 0 condition.

Camera, S143 (owner 2026-11-13): the Open Gate clip still still has the band (DSC_0200.MOV, NCVW and
NCTH as in S131). USB, S143 in camera memory verified (reports/s143/usb-stock4k-1, stock 4K30 clip
DSC_0201): during the first picture job the resizer register image 0xc18b6630 holds x start 128.0,
step 1, output 3840x2160, and 0xc18b6622 (source width + x) = 3968: the record frame descriptor is
3840 wide at x 128, not at x 0. S143 passed only x 0, so it never acted.

S144: same stub, x kept (0..624): Open Gate first job = 3216 columns from x 128, fit -> start
128 - 312 = -184, 1:1, 312 black columns each side. Gate otherwise as S143 (ACT 'OGT1', 3840x2160).
Not camera-verified.
"""
import argparse
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import build_z50 as b  # noqa: E402
import build_open_gate_s143 as s143  # noqa: E402

OUT_NAME = 'EG1630WE.BIN'
SOURCE = s143.SOURCE


def build():
    image, report = s143.build(any_x=True)
    report.update(
        step='S144', base='S139 EG1630WC + clip pictures from the coded 3216 columns at the frame x, centred (fit)',
        camera_evidence=['reports/s143/usb-stock4k-1: first picture job x start 128, source width + x 3968',
                         'reports/s143/card/DSC_0200.MOV.head: S143 Open Gate clip still with the band'],
    )
    report['clip_still'].update(gate=f'ACT {s143.s135.ACT:#x} == OGT1, frame 3840x2160, x <= {3840 - s143.s128.WIDTH}')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    out = (a.output or b.ROOT/'output/open-gate-s144'/OUT_NAME).resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image), camera_verified=False)))


if __name__ == '__main__':
    main()
