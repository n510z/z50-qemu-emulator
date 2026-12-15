# SPDX-License-Identifier: GPL-3.0-or-later
"""S54: S51 + computed 13/8 vertical filter (4 phases, 98.9 % of sensor height).

Hardware S53 (2026-11-01): 23/14 filter (7 phases) -> blue artifacts, hang,
battery pull; only 1080p works. Nikon records use only 1, 3 or 5 phases per
block and the camera-proven computed 8/5 (S51) has 5, so the resizer most likely
accepts at most 5 phases. With output 2268 (stock, must not change - S52) and
<= 5 phases the largest step that still fits 3728 rows is 13/8 (4 phases):
2268 * 13/8 = 3686 rows (98.9 %). 4 phases never occur in Nikon tables, so this
is the remaining risk. setup 01 04 00 02, a 17, b 492. Unverified on hardware.
"""
import argparse
import json
from pathlib import Path

import build_z50 as b
import build_open_gate_s53 as s53


def build(source):
    s53.NUM, s53.DEN = 13, 8
    image, report = s53.build(source)
    report.update(step='S54', change='T2 type 8 vertical 13/8 computed filter (4 phases), output 2268 unchanged')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=s53.SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'rows': report['rows_consumed'],
                      'desqueeze': report['desqueeze_width_factor'], 'design': report['design']}))


if __name__ == '__main__':
    main()
