# SPDX-License-Identifier: GPL-3.0-or-later
"""Final post-IMP scaler (FUN_10127c8e coefficients, job FUN_1012a2d6; RAM copy 0xc18b6630).

Derived from the native Unicorn runs of the actual S122 bytes (reports/s125-research/
scaler-native.json, 4 cases): the 8 coefficient words are
    w2 = (src_w << 16) // dst_w          horizontal step, Q16, floor
    w5 = (src_h << 16) // dst_h          vertical step,   Q16, floor  (preserve_aspect 0)
    w6 = dst_h << 16 | dst_w             extent
    w0 / w1                              origin x / y, Q16 (native only: formula not derived)
    w3 = w4 = w7 = 0
preserve_aspect 1 reuses the horizontal step vertically and overflows origin y whenever
dst_h * hstep > src_h (native: 0x7f439dd6 at 3976x2236 -> 3248x2160). Any fix through this
stage must use aspect 0.

Camera [K]: the record route still scales to 3840 (S60/S122 right edge is real picture) and the
encoder takes the LEFT coded columns, so the file shows buffer columns x0 .. x0 + W*src/3840.
Configuration model only: no pixels, no job routing.
"""
ISP_ROW5 = dict(src=(3976, 2236), origin=(12, 16))
ROUTE_DST = (3840, 2160)


def words(src, dst):
    (sw, sh), (dw, dh) = src, dst
    return dict(hstep_q16=(sw << 16)//dw, vstep_q16=(sh << 16)//dh, extent=dh << 16 | dw)


def aspect_overflow(src, dst, y0=ISP_ROW5['origin'][1]):
    """preserve_aspect=1 hazard: the centred origin goes above row 0 (native: wraps to 0x7f......).

    3840: reach 2236.5 rows of 2236, origin stays ~16 (native 0x1005e9); 3248: reach 2644 -> overflow."""
    hstep = (src[0] << 16)//dst[0]/65536
    return y0 + (src[1] - dst[1]*hstep)/2 < 0


def visible_buffer_columns(coded_width, route_dst=ROUTE_DST, src=ISP_ROW5['src'], x0=ISP_ROW5['origin'][0]):
    """Buffer columns that reach the file when the encoder crops the left coded_width columns."""
    step = (src[0] << 16)//route_dst[0]/65536
    return x0, x0 + coded_width*step


def edge_clean(coded_width, t1_out_width, **kw):
    """True when every coded column comes from written buffer columns (< T1 output width)."""
    return visible_buffer_columns(coded_width, **kw)[1] <= t1_out_width
