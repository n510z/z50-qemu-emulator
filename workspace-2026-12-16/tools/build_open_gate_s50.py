# SPDX-License-Identifier: GPL-3.0-or-later
"""S50: S49 with an even sensor window start (32 instead of 31) to keep the Bayer phase.

Hardware S49 (2026-11-01, reports/s49-camera): DSC_0063 4K24 201/201, DSC_0064
4K30 162/162 live; the pink band at the bottom is GONE and the picture shows
more scene at the top (vertical scale ~0.94), so the sensor window register
works. New artifacts: a magenta cast over the whole 4K frame and vertical
purple streaks on the left. Stock 4K starts at row 308 (even); S49 used 31
(odd), which swaps the Bayer row order (RG <-> GB) and applies the per-column
black-level tables (blob2 blocks: two rows of ~5656 columns = even/odd row
parity) to the wrong rows. S50 = S45 + the S49 hook with start 32 (even,
multiple of 4 like 308), rows 3728. Unverified on hardware.
"""
import argparse
import json
from pathlib import Path

import build_z50 as b
import build_open_gate_s49 as s49

NEW_START = 32


def build(source):
    s49.NEW_START = NEW_START
    image, report = s49.build(source)
    report.update(step='S50', rule=f'ch8 reg 0x0000 (24 hw) window ({s49.OLD_START},{s49.OLD_ROWS}) -> '
                                   f'({NEW_START},{s49.NEW_ROWS}) in a RAM copy (even start keeps Bayer phase)')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=s49.SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
