# SPDX-License-Identifier: GPL-3.0-or-later
"""4K record pyramid (buffers 0x22 quarter / 0x24 eighth): producer vs consumer raster.

Producer: resizer second channel 0x20069300 writes both levels into pool 0x22 (slot 0 =
0x87cb1400, step 0x353a00). The block has no geometry register and stays identical for every
live width tried (AGENTS 2026-11-04), so its raster follows the T2 output width (+0x1a,
0x20069e7c), which must stay 4000 in 4K record (S93 law).
Consumer: FUN_10125aa4 / FUN_10125dda build the descriptors from tables 0x113690e8 /
0x11369160; unit 0x2020 reads with that pitch. Camera S89 (2026-11-04): table width 992 ->
command list 0xc920b200 header pitch 0x1170 (stock 0x11a0).

A declared width below the produced one makes every declared row start (Sr-Sd) bytes early;
one real row is skipped every Sr/(Sr-Sd) pyramid rows. Upscaled by the level factor and the
final 2236 -> 2160 scale this is a row grid in the file:
    period = level * Sr/(Sr-Sd) * 2160/2236
S94..S122 (861/430 at T2 4000): 27.940003 and 55.880006 coded rows; camera S122 27.9407.
Configuration contract only: no pixels, no unit 0x2020 command execution.
"""
QUARTER_BPP, EIGHTH_BPP = 36, 24
FINAL_SRC_ROWS, FINAL_OUT_ROWS = 2236, 2160
TABLE_22, TABLE_24 = 0x113690e8, 0x11369160


def stride(width, bpp):
    """Native line pitch of FUN_10125aa4 (36 bpp) and FUN_10125dda (24 bpp)."""
    return (((width*bpp + 7) >> 3) + 15) & ~15


def expected(t2_out_width):
    """Raster the producer writes for a given T2 output width."""
    q, e = t2_out_width//4, t2_out_width//8
    return dict(quarter=(q, stride(q, QUARTER_BPP)), eighth=(e, stride(e, EIGHTH_BPP)))


def beat_rows(real_stride, declared_stride, level, src_rows=FINAL_SRC_ROWS, out_rows=FINAL_OUT_ROWS):
    """Coded-row period of the stride beat, or None when the pitches agree."""
    d = real_stride - declared_stride
    if d == 0:
        return None
    return level*real_stride/abs(d)*out_rows/src_rows


def check(t2_out_width, quarter_width, eighth_width):
    """Hazards and predicted grid periods for the declared pyramid widths."""
    want = expected(t2_out_width)
    hazards, beats = [], {}
    for name, level, width, bpp in (('quarter', 4, quarter_width, QUARTER_BPP), ('eighth', 8, eighth_width, EIGHTH_BPP)):
        real_w, real_s = want[name]
        if width != real_w:
            hazards.append(f'pyramid_{name}_declared_{width}_produced_{real_w}')
            beats[name] = beat_rows(real_s, stride(width, bpp), level)
    return dict(produced={k: list(v) for k, v in want.items()}, hazards=hazards,
                beat_rows={k: round(v, 6) for k, v in beats.items() if v})


def table_widths(image, table, base=0x10020000, rows=5):
    return [int.from_bytes(image[table + 4*r - base:table + 4*r - base + 2], 'little') for r in range(rows)]
