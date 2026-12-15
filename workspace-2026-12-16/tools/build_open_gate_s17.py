# SPDX-License-Identifier: GPL-3.0-or-later
"""S17: S16-r1 with the stock 1080p preview readout type restored.

Hardware 2026-10-31: S14A (only 5 -> 3) blinks and hangs in 1080p preview;
S14B (only 9 -> 3) shows normal preview, starts recording, then the picture
turns green/purple and shrinks. S16-r1 carried both selector edits, so its
packet/ISP alignment never reached the recording branch on hardware. S17 keeps
S16-r1's packet and ISP hooks and the record branch 9 -> 3, and restores the
preview branch 0x10101672 to stock type 5. Still not open-gate video: statistics
stay 5600x1058 and the encoder stays 1920x1080.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_safe as safe

SOURCE = b.ROOT/'output/open-gate-s16-r1/EG1630SG.BIN'
SOURCE_SHA = 'aeb9739c8e54e5fe7f90cfbc412ac7b9e0a5d221d336edf72193f9dd8cb9e70a'
S13_SHA = 'b3cb6829f6d1b2f3236670922fffa1247a903ead44d0ce08c89856dc6cdeb894'
PREVIEW_IMMEDIATE = 0x10101672


def build(source, s13):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S16-r1 decoded EG')
    if b.sha(s13) != S13_SHA:
        raise ValueError('Requires exact saved S13 decoded EG for the diff check')
    edits = [b.Edit(PREVIEW_IMMEDIATE-b.BASE, bytes.fromhex('0320'), bytes.fromhex('0520'),
                    'Readout type 1080p, field [4] != 0: restore stock 5 (S14A blinks)')]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA,
                                 base=b.BASE, capacity=len(source)-2)
    restored = bytearray(image)
    restored[edits[0].offset:edits[0].offset+2] = edits[0].expected
    restored[-2:] = binascii.crc_hqx(restored[:-2], 0).to_bytes(2, 'big')
    if bytes(restored) != source or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Reverse patch, size or CRC failed')
    if [i for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y] != [edits[0].offset]:
        raise ValueError('Unexpected binary difference against S16-r1')
    # Against S13 the selector must differ only in the record-branch immediate.
    selector = range(0x1010160a-b.BASE, 0x101016a0-b.BASE)
    if [i+b.BASE for i in selector if image[i] != s13[i]] != [0x10101694]:
        raise ValueError('Selector differs from S13 outside the record-branch immediate')
    report.update(step='S17', artifact_type='standalone decoded EG module',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  inherited='S16-r1: S13 menu/rates + six full-area packets + ISP row 0',
                  selector='1080p record 9 -> 3 (as S14B); preview field [4] != 0 stock 5',
                  hardware_basis='S14A preview blinks/hangs; S14B records with green/purple shrinking picture',
                  reverse_patch_verified=True, camera_verified=False, open_gate_verified=False,
                  remaining_unmodeled=['sensor timing/readout and IRQ',
                                       'movie statistics still select 5600x1058',
                                       'encoder/MOV still 1920x1080; final scaling unverified',
                                       'RAW/pixel delivery and actual recording'])
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--s13', type=Path, default=safe.b.ROOT/'output/install-safe/EG1630SD.BIN')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(args.source.read_bytes(), args.s13.read_bytes())
    report['source_path'] = str(args.source.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
