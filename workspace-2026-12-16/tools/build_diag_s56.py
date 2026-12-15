# SPDX-License-Identifier: GPL-3.0-or-later
"""S56-diag: H.264 encoder register dump at 4K record stop (where does the SPS VUI come from?).

Goal: write the sample aspect ratio (SAR) into the 4K stream so players show the
open-gate frame with correct proportions. The camera's 4K SPS (avcC of DSC_0070)
has VUI present but aspect_ratio_info_present = 0 (tools/h264_sps.py, bit 83);
its bytes are not in EG, so the SPS is built at run time, probably by the
encoder from its registers. This build logs the encoder block 0x24070000..
0x240707ff (512 words) plus the TG/RAW words, at 4K record stop (S24 'record'
gate, file A:\\WD21B.BIN). 4K = stock (no open-gate edits). Search the dump for
1001/60000 (timing info), 3840/2160, profile 100/level 51 and VUI flags.
Reading many registers hung S21/S39 for ~10 s after stop. Unverified.
"""
import argparse
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20

SOURCE = b.ROOT/'output/open-gate-s24/EG1630SS.BIN'
RANGES = ((0x24070000, 0x200), (0x20061230, 24), (0x20068500, 8))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    source = a.source.read_bytes()
    if b.sha(source) != s20.S24_SHA:
        p.error('Requires exact saved S24 EG')
    image, report = s20.build(source, 'record', RANGES, False, False)
    report.update(step='S56-diag', sha256=b.sha(image), size=len(image), camera_verified=False,
                  register_ranges=[[hex(x), n] for x, n in RANGES], log_file='A:\\WD21B.BIN (4K record stop)',
                  question='encoder registers that define the SPS/VUI (sample aspect ratio)')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    (b.ROOT/'reports/diag-s56-register-ranges.json').write_text(
        json.dumps(dict(source='S56-diag: encoder 0x24070000 + TG + RAW', ranges=[[hex(x), n] for x, n in RANGES]), indent=1),
        encoding='utf-8')
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
