# SPDX-License-Identifier: GPL-3.0-or-later
"""S124 = S122 + 4K-record IMP window 3980 -> 3424 (no garbage band on the LCD while recording).

S123 (window 3426) on camera 2026-11-08: both IMP windows 0x0d62000a, full 2268-line frames, but the
LCD showed a slideshow and the camera stopped answering USB ~2 s into recording. 3426 is not a
multiple of 4 while the IMP also produces W/4 and W/8 copies for LV/LCD (3980 = 4*995, S118 3228 = 4*807,
S88 3948 = 4*987 all worked). S124 uses 3424 = 16*214.

Camera facts (2026-11-08):
  - S122 USB record (DSC_0131/0133): file 3248x2160 closes, right edge real picture
    (neighbour-column correlation 0.97-0.98); the LV frame during recording shows the
    pink band in the right ~14 %: IMP window +0x40c = (x 10, w 3980) reads buffer
    columns 3446..3989 that T1 (13/8, out 3446) never writes.
  - Table 0x11369494 (5 rows {w, h}, 4K record, index state[0x490]) drives the window of
    BOTH IMPs: the S118 ROM had w 3228 and its live-fix clip DSC_0114 (3248x2160, closed,
    ObjectAdded) is real picture up to column 3115 = (3228 - 2) * 3840/3976 and an exact
    edge replicate after it (correlation 1.0), no garbage.
  - Changing only IMP0 at run time breaks the dual-IMP job (S121); the table edit keeps
    both units identical, as in S118.
With w = 3426 = T1 out - 20 (the S88 rule rect <= input - 20 holds against the 4000 input,
and x 10 + 3426 = 3436 < 3446 stays inside written columns) the final stage has
(3426 - 2) * 3840/3976 = 3307 real columns >= the coded 3248, so the file is unchanged
while the LCD/LV window holds only written columns.
"""
import argparse
import binascii
import json
import struct
import sys
from pathlib import Path

TOOLS = Path(r'Z:\proshivka\emulator\tools')
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import build_z50 as b  # noqa: E402
import build_open_gate_s122 as s122  # noqa: E402

SOURCE = (b.ROOT/'output/open-gate-s122/EG1630VW.BIN',
          '0965c8fb51582e23751b6f3c5189348825a9bdc136aba55253a03d244e386d52')
OUT_NAME = 'EG1630VY.BIN'
IMP_RECT, ROWS = 0x11369494, 5
RECT_W = 3424


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S122 (EG1630VW.BIN)')
    s122.check_recipe(source)
    t1_out = struct.unpack_from('<H', source, s122.T1_TAIL - b.BASE)[0]
    if RECT_W > t1_out - 20 or RECT_W % 16 or (RECT_W - 2) * 3840 / 3976 < s122.WIDTH:
        raise ValueError('Window must equal T1 out - 20 and still cover the coded width')
    edits = []
    for i in range(ROWS):
        at = IMP_RECT + 4 * i
        w, h = struct.unpack_from('<2H', source, at - b.BASE)
        x, y = struct.unpack_from('<2H', source, at + 4 * ROWS - b.BASE)
        if (w, h, x, y) != (3980, 2240, 10, 14):
            raise ValueError(f'Unexpected IMP rect row {i}: {(w, h, x, y)}')
        edits.append(b.Edit(at - b.BASE, source[at - b.BASE:at - b.BASE + 2], struct.pack('<H', RECT_W),
                            f'4K record IMP window row {i}: w 3980 -> {RECT_W}'))
    image, patch = b.apply_patch(source, edits, b'', expected_sha256=SOURCE[1],
                                 base=b.BASE, capacity=len(source) - 2)
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(source) - 2) if source[i] != image[i]}
    if not changed <= allowed or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    s122.check_recipe(image)

    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous)
    report.update(patch)
    report.update(
        step='S124',
        base='S122 EG1630VW (3248x2160 square pixel, S120 UV playback hook)',
        source_path=str(SOURCE[0].resolve()),
        source_sha256=SOURCE[1],
        base_sha256=SOURCE[1],
        sha256=b.sha(image),
        size=len(image),
        imp_window=dict(table=hex(IMP_RECT), rows=ROWS, width=RECT_W, x=10, height=2240, y=14,
                        file_real_columns=round((RECT_W - 2) * 3840 / 3976)),
        camera_verified=False,
        open_gate_verified=False,
        known_residuals=['period-28 row ripple p28 ~1.2-1.3 (S122 USB DSC_0131/0133), mechanism unproven'],
        open_items=['Camera: LCD/LV during 4K record without right band',
                    'Camera: 3248x2160 file closes, right edge real picture',
                    'Camera: p28 vs S122 (does excluding the garbage columns change it)'],
        changed_offsets=sorted(set(previous['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=b.ROOT/'output/open-gate-s124'/OUT_NAME)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image), imp_window=RECT_W)))


if __name__ == '__main__':
    main()

