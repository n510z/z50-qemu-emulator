# SPDX-License-Identifier: GPL-3.0-or-later
"""S63: bisect of S62 — S54 + only the S62 resizer/ISP width edits (encoder stays 3840).

Hardware S62 (2026-11-01, test/s62): 1080p records (DSC_0006); 4K24 record freezes on a
static frame, 4K30 black screen, both need a battery pull. S62 = S61 (central size
table + all 3328 widths, never camera-tested alone) + horizontal 13/8 with resizer/ISP
width 3446. S63 isolates the second part: T1 type 8 = 13/8, T1/T2 out W 3446, ISP row 5
(3446,2268,0,8,3446,2236,3446,2236) on top of camera-verified S54; encoder, size table,
descriptors stay 3840x2160. Expected if the resizer path accepts the width: live 4K
3840x2160 with an undistorted picture in the left ~3329 columns and stale/garbage on
the right. If S63 hangs like S62, the cause is the width change (a consumer still
sized for 4000 columns); if it works, the cause is in S61. Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_open_gate_s62 as s62

SOURCE = b.ROOT/'output/open-gate-s54/EG1630TR.BIN'
SOURCE_SHA = '94465eae2da600b552236786bc3db934721fe7b702d6d0752af9c71df04631cc'


def build(source):
    s62.SOURCE_SHA = SOURCE_SHA      # same T1/T2/row-5 bytes in S54 and S61; checks still run
    image, report = s62.build(source)
    report.update(step='S63', source='S54', source_sha256=SOURCE_SHA,
                  change='S62 resizer/ISP width edits only (T1 13/8, width 3446); encoder 3840x2160',
                  frame=[3840, 2160], bisect_of='S62')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image)}))


if __name__ == '__main__':
    main()
