# SPDX-License-Identifier: GPL-3.0-or-later
"""S137 = exact S136 + icons in the two Open Gate rows of the frame size page.

Camera, S136 (owner 2026-11-11): the size page, both modes and the immediate switch work. The Open
Gate rows have no icon in front of the text, unlike the stock rows.

Stock rows of the page: flags 0x1001, icon id in word 5 (0x818 = 2160 30p, 0x817 = 2160 25p).
Our rows were 0x1200 (8-bit text slot, S13) with icon 0xffff. In the stock row tables bit 0 is set
in exactly the rows that carry an icon id (185 of 185 rows with flags 0x1001; 118 rows with 0x1000
have icon 0xffff). S137 sets bit 0 and the icon of the 2160 row of the same frame rate.
The combination 0x200 | 1 does not occur in stock: not camera-verified.

Not changed: preview after a record stop (needs a USB capture, tools/z50_usb/s137_timeline.py),
the size indicator of the shooting screen, the thumbnail.
"""
import argparse
import binascii
import json
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import build_z50 as b  # noqa: E402
import build_open_gate_s127 as s127  # noqa: E402
import build_open_gate_s136 as s136  # noqa: E402

OUT_NAME = 'EG1630WA.BIN'
SOURCE = (b.ROOT/'output/open-gate-s136/EG1630W9.BIN',
          '9d609a31dcc178d224dc042c45aa217a557c2f081312770407f85e3bd852a89f')
ICON_FLAG = 1
ROW_FLAGS, ROW_ICON = 16, 20                                 # byte offsets in a 28-byte row


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S136 (EG1630W9.BIN)')
    word = lambda at: struct.unpack_from('<I', source, at - b.BASE)[0]  # noqa: E731
    meta = struct.unpack_from('<6I', source, s136.SIZE_META - b.BASE)
    rows, count = meta[3], meta[5] & 0xffff
    if count != s136.SIZE_ROWS + len(s136.GATE_ROWS):
        raise ValueError('frame size page is not the S136 one')
    edits = []
    menu = []
    for i, (label, slot, row, stock_row) in enumerate(s136.GATE_ROWS):
        at = rows + 28*(s136.INSERT_AT + i)
        stock_at = rows + 28*stock_row
        if struct.unpack_from('<7I', source, at - b.BASE) != (slot, 0xffff, 0xffff, 1, 0x1200, 0xffff, row):
            raise ValueError(f'Open Gate row {i} changed')
        if word(stock_at + 24) != s136.STOCK_4K[stock_row][0] or word(stock_at + ROW_FLAGS) != 0x1001:
            raise ValueError(f'stock row {stock_row} changed')
        icon = word(stock_at + ROW_ICON)
        new = struct.pack('<2I', 0x1200 | ICON_FLAG, icon)
        edits.append(b.Edit(at + ROW_FLAGS - b.BASE, source[at + ROW_FLAGS - b.BASE:at + ROW_FLAGS - b.BASE + 8], new,
                            f'Open Gate row {i}: icon flag, icon {icon:#x} of the stock 2160 row'))
        menu.append(dict(label=label, row=hex(at), flags=hex(0x1200 | ICON_FLAG), icon=hex(icon)))
    image, patch, changed = s127.apply(source, SOURCE[1], edits)
    report = dict(json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')))
    report.update(patch)
    report.update(
        step='S137', base='S136 EG1630W9 + icons in the Open Gate rows',
        source_path=str(SOURCE[0].resolve()), source_sha256=SOURCE[1], base_sha256=SOURCE[1],
        sha256=b.sha(image), size=len(image), camera_verified=False, open_gate_verified=False,
        menu_icons=menu,
        open_items=['Camera: the two Open Gate rows show the 2160 icon and keep their text',
                    'Preview after a record stop: USB timeline needed (s137_timeline.py)'],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(report['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    out = (a.output or b.ROOT/'output/open-gate-s137'/OUT_NAME).resolve()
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
