# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal H.264 SPS parser/writer (enough for Nikon Z50 movie SPS templates).

parse(nal) -> list of (name, value, bit_position) up to and including the VUI
aspect-ratio fields; used to locate where sample-aspect-ratio bits go.
"""
import sys


def unescape(b):
    out, zeros = bytearray(), 0
    for x in b:
        if zeros >= 2 and x == 3:
            zeros = 0
            continue
        out.append(x)
        zeros = zeros + 1 if x == 0 else 0
    return bytes(out)


def escape(b):
    out, zeros = bytearray(), 0
    for x in b:
        if zeros >= 2 and x <= 3:
            out.append(3)
            zeros = 0
        out.append(x)
        zeros = zeros + 1 if x == 0 else 0
    return bytes(out)


class Bits:
    def __init__(self, data):
        self.d, self.p = data, 0

    def u(self, n):
        v = 0
        for _ in range(n):
            v = (v << 1) | ((self.d[self.p >> 3] >> (7 - (self.p & 7))) & 1)
            self.p += 1
        return v

    def ue(self):
        z = 0
        while self.u(1) == 0:
            z += 1
        return (1 << z) - 1 + self.u(z)

    def se(self):
        k = self.ue()
        return (k + 1) // 2 if k & 1 else -(k // 2)


def parse(nal):
    rbsp = unescape(nal[1:])
    r, f = Bits(rbsp), []
    add = lambda n, v: f.append((n, v, r.p))  # noqa: E731
    profile = r.u(8); add('profile_idc', profile)
    add('constraints', r.u(8)); add('level_idc', r.u(8)); add('sps_id', r.ue())
    if profile in (100, 110, 122, 244, 44, 83, 86, 118, 128):
        cf = r.ue(); add('chroma_format_idc', cf)
        if cf == 3:
            add('separate_colour_plane', r.u(1))
        add('bit_depth_luma', r.ue()); add('bit_depth_chroma', r.ue()); add('qpprime_bypass', r.u(1))
        sm = r.u(1); add('seq_scaling_matrix_present', sm)
        if sm:
            for i in range(8 if cf != 3 else 12):
                present = r.u(1)
                if present:
                    last = nxt = 8
                    for _ in range(16 if i < 6 else 64):
                        if nxt:
                            nxt = (last + r.se() + 256) % 256
                        last = nxt or last
            add('scaling_lists_end', None)
    add('log2_max_frame_num', r.ue())
    poc = r.ue(); add('pic_order_cnt_type', poc)
    if poc == 0:
        add('log2_max_poc_lsb', r.ue())
    elif poc == 1:
        raise ValueError('poc type 1 not supported')
    add('max_num_ref_frames', r.ue()); add('gaps_allowed', r.u(1))
    add('pic_width_in_mbs_minus1', r.ue()); add('pic_height_in_map_units_minus1', r.ue())
    fmo = r.u(1); add('frame_mbs_only', fmo)
    if not fmo:
        add('mb_adaptive', r.u(1))
    add('direct_8x8', r.u(1))
    crop = r.u(1); add('frame_cropping', crop)
    if crop:
        for n in ('crop_left', 'crop_right', 'crop_top', 'crop_bottom'):
            add(n, r.ue())
    f.append(('vui_flag_at', None, r.p))
    vui = r.u(1); add('vui_parameters_present', vui)
    if vui:
        f.append(('aspect_flag_at', None, r.p))
        ar = r.u(1); add('aspect_ratio_info_present', ar)
        if ar:
            idc = r.u(8); add('aspect_ratio_idc', idc)
            if idc == 255:
                add('sar_width', r.u(16)); add('sar_height', r.u(16))
    return rbsp, f


if __name__ == '__main__':
    nal = bytes.fromhex(sys.argv[1])
    _, fields = parse(nal)
    for n, v, p in fields:
        print(f'{n:32} {v!s:8} bit {p}')
