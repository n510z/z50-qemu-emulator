# SPDX-License-Identifier: GPL-3.0-or-later
"""S14A/S14B: bisect the hardware-failed S14 into its two selector immediates.

S14 and S16-r1 both blink in 1080p on hardware (user report 2026-10-31). S14
changes two movs immediates in the readout-type selector 0x1010160a at once:
field [4] != 0 (5 -> 3) and recording (9 -> 3). Each variant here applies only
one of them on the exact hardware-tested S13 EG, to locate which branch breaks
the 1080p preview. Neither variant is open gate.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_safe as safe

SOURCE = b.ROOT / 'output/install-safe/EG1630SD.BIN'
SOURCE_SHA = 'b3cb6829f6d1b2f3236670922fffa1247a903ead44d0ce08c89856dc6cdeb894'
VARIANTS = {'S14A': 0x10101672, 'S14B': 0x10101694}


def build(source, step):
    if b.sha(source) != SOURCE_SHA:
        raise ValueError('Requires exact saved S13 decoded EG, not S14 or a container')
    if binascii.crc_hqx(source, 0):
        raise ValueError('Source EG CRC mismatch')
    edits = [e for e in safe.readout_type_edits(source) if e.offset == VARIANTS[step] - b.BASE]
    if len(edits) != 1:
        raise ValueError('Selector immediate not found')
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA,
                                 base=b.BASE, capacity=len(source)-2)
    restored = bytearray(image)
    for e in edits:
        restored[e.offset:e.offset+len(e.expected)] = e.expected
    restored[-2:] = binascii.crc_hqx(restored[:-2], 0).to_bytes(2, 'big')
    if bytes(restored) != source or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Reverse patch, length or CRC verification failed')
    changed = [i for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y]
    if changed != [edits[0].offset]:
        raise ValueError(f'Unexpected changed bytes: {[hex(i + b.BASE) for i in changed]}')
    report.update(step=step, artifact_type='standalone decoded EG module',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  source='S13: hardware-tested menu/rates', edit=edits[0].name,
                  purpose='bisect S14 1080p blinking on hardware',
                  reverse_patch_verified=True, camera_verified=False, open_gate_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--step', choices=sorted(VARIANTS), required=True)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(args.source.read_bytes(), args.step)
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
