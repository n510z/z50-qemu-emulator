# SPDX-License-Identifier: GPL-3.0-or-later
"""Native check of the S57 'pasp' sample-entry patch (no RTOS, no card, no encoder).

Runs, in Unicorn, the real EG code of the MOV caller chain:
  getters 0x102ce68a ('colr' data) / 0x102ce68e (second box) -> setter
  0x102c237c -> avc1 entry writers 0x102c23c4 and 0x102c2506
with SPS/PPS taken from a camera MOV, for the stock (S54) and patched image.
Acceptance: some stock writer output equals the camera's avc1 entry byte for
byte; the patched output is the same entry plus one 16-byte 'pasp' box with the
expected spacing, all box sizes consistent. Proves the box bytes only: whether
the camera finalises such a file, and whether players accept it, is hardware.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from z50_native import Context, RAM  # noqa: E402

COLR_GET, BOX2_GET, SETTER = 0x102ce68a, 0x102ce68e, 0x102c237c
WRITERS = (0x102c23c4, 0x102c2506)


def boxes(data, start, end):
    out, at = [], start
    while at + 8 <= end:
        size = struct.unpack_from('>I', data, at)[0]
        if size < 8 or at + size > end:
            raise ValueError(f'bad box at {at:#x}')
        out.append((data[at+4:at+8].decode('latin1'), data[at:at+size])); at += size
    if at != end:
        raise ValueError('trailing bytes')
    return out


def camera_entry(mov):
    data = mov.read_bytes()[:4 << 20]
    i = data.find(b'avc1') - 4
    entry = data[i:i+struct.unpack_from('>I', data, i)[0]]
    avcc = entry[entry.find(b'avcC')-4:]
    n = struct.unpack_from('>H', avcc, 14)[0]; sps = avcc[16:16+n]
    m = struct.unpack_from('>H', avcc, 17+n)[0]; pps = avcc[19+n:19+n+m]
    return entry, sps, pps


RAW_SIZE_REG = 0x2006850c
RAW_4K, RAW_FHD = 0x0e9015e0, 0x042215e0       # 5600x3728 open-gate 4K, 5600x1058 1080p


def run(image, sps, pps, raw):
    c = Context(image)
    c.map(RAW_SIZE_REG & ~0xfff, 0x1000); c.word(RAW_SIZE_REG, raw)
    out = {}
    c.call(COLR_GET, (RAM+0x100, RAM+0x104)); c.call(BOX2_GET, (RAM+0x108, RAM+0x10c))
    colr, colr_n, box2, box2_n = (c.read_word(RAM+0x100+4*k) for k in range(4))
    out['getters'] = dict(colr=hex(colr), colr_len=colr_n, box2=hex(box2), box2_len=box2_n,
                          box2_bytes=bytes(c.u.mem_read(box2, box2_n)).hex() if box2_n else '')
    for w in WRITERS:
        ctx = RAM+0x1000
        c.write(ctx, bytes(0x800))
        c.word(ctx+0x1f0, RAM+0x10000); c.write(RAM+0x10000, bytes(0x2800))
        c.word(ctx+0x430, 3840); c.word(ctx+0x434, 2160)
        c.word(ctx+0x4a0, RAM+0x3000); c.word(ctx+0x4a8, RAM+0x3100)
        if c.call(SETTER, (ctx, colr, colr_n, box2, box2_n)) != 0:
            raise ValueError('setter rejected the boxes')
        c.write(RAM+0x4000, sps); c.write(RAM+0x5000, pps)
        rc = c.call(w, (ctx, RAM+0x4000, len(sps), RAM+0x5000, len(pps), RAM+0x6000))
        size = c.read_word(RAM+0x6000)
        out[hex(w)] = dict(rc=rc, size=size, entry=bytes(c.u.mem_read(RAM+0x10000, size)) if rc == 0 else b'')
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stock', type=Path, default=ROOT/'output/open-gate-s54/EG1630TR.BIN')
    p.add_argument('--patched', type=Path, default=ROOT/'output/open-gate-s57/EG1630TU.BIN')
    p.add_argument('--mov', type=Path, default=ROOT/'reports/s54-camera/DSC_0073.MOV')
    p.add_argument('--pasp', type=int, nargs=2, default=(56, 65))
    p.add_argument('--output', type=Path, default=ROOT/'reports/s57-pasp-probe.json')
    a = p.parse_args()
    cam, sps, pps = camera_entry(a.mov)
    stock, patched = run(a.stock.read_bytes(), sps, pps, RAW_4K), run(a.patched.read_bytes(), sps, pps, RAW_4K)
    fhd = run(a.patched.read_bytes(), sps, pps, RAW_FHD)
    report = dict(camera_entry_len=len(cam), sps_len=len(sps), pps_len=len(pps),
                  stock_getters=stock['getters'], patched_getters=patched['getters'],
                  patched_fhd_getters=fhd['getters'], writers={})
    fhd_ok = all(fhd[w]['entry'] == stock[w]['entry'] for w in map(hex, WRITERS))
    report['fhd_entry_equals_stock'] = fhd_ok
    ok = False
    for w in map(hex, WRITERS):
        s, t = stock[w]['entry'], patched[w]['entry']
        r = dict(stock_rc=stock[w]['rc'], patched_rc=patched[w]['rc'], stock_len=len(s), patched_len=len(t),
                 stock_equals_camera=s == cam)
        if s and t:
            sb, tb = boxes(s, 0x56, len(s)), boxes(t, 0x56, len(t))
            r['stock_boxes'] = [k for k, _ in sb]; r['patched_boxes'] = [k for k, _ in tb]
            pasp = [v for k, v in tb if k == 'pasp']
            r['pasp_box'] = pasp[0].hex() if pasp else None
            want = struct.pack('>I4sII', 16, b'pasp', *a.pasp)
            same_rest = [x for x in tb if x[0] != 'pasp'] == sb and t[8:0x56] == s[8:0x56]
            r['patched_ok'] = (pasp == [want] and same_rest and len(t) == len(s)+16
                               and struct.unpack_from('>I', t, 0)[0] == len(t))
            ok |= r['stock_equals_camera'] and r['patched_ok']
        report['writers'][w] = r
    ok &= fhd_ok
    report['passed'] = ok
    a.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
