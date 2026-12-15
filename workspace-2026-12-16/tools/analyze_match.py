# SPDX-License-Identifier: GPL-3.0-or-later
"""Look up Z50 geometry/ISP functions in the Z30/Z6/Z7 match results of the server run.

Input: reports/server-research/b/work_match/z50-<cam>.jsonl (match.py) and each camera's
functions.jsonl. Prints match statistics and, for every Z50 address of interest, the
counterpart in each camera with its size and the literal data words (table pointers) the
counterpart loads, so tables such as the resizer records can be located in the other images.
Matches are candidates: verify by disassembly before porting anything.
Usage: python tools/analyze_match.py [addr ...]
"""
import json
import os
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, 'reports', 'server-research', 'b')
BASE = 0x10020000
IMAGES = {'z50': 'firmware/extracted/z50-eg-stock.bin', 'z30': 'firmware/extracted/z30-eg-stock.bin',
          'z6': 'firmware/extracted/z6-eg-stock.bin', 'z7': 'firmware/extracted/z7-eg-stock.bin'}
INTEREST = {
    0x10100efa: 'T1 builder (table 0x1136e4dc)', 0x10100f24: 'T2 builder (table 0x1136e564)',
    0x10115636: 'T1 register writer', 0x10115704: 'T2 resizer register writer',
    0x100c9254: 'resizer setup msg', 0x101159d8: 'RAW size writer', 0x1017fc28: 'capture full size',
    0x100abcd8: '4K ISP desc', 0x100abef8: 'code-2 reader (ISP 4K block)', 0x101230e4: 'ISP width site',
    0x10125248: 'post-ISP crop reader', 0x10126074: 'frame buffer builder', 0x101271c4: 'encoder input desc',
    0x101e6118: 'size table accessor', 0x101e6122: 'size table accessor 2', 0x100e5344: 'msg dispatcher',
    0x10293602: 'H.264 ctor caller', 0x1011b69a: 'sensor block selector', 0x1006990c: 'ch8 FIFO filler',
}


def load_funcs(cam):
    path = os.path.join(ROOT, 'reports', 'ghidra-full', 'export', 'functions.jsonl') if cam == 'z50' else \
        os.path.join(B, f'work_{cam}', 'export', 'functions.jsonl')
    F = {}
    for line in open(path, encoding='utf-8'):
        f = json.loads(line); F[f['entry']] = f
    return F


def containing(F, starts, addr):
    import bisect
    i = bisect.bisect_right(starts, addr) - 1
    if i >= 0 and starts[i] <= addr < starts[i] + max(F[starts[i]]['size'], 2):
        return starts[i]
    return None


def literals(img, entry, size):
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB); md.detail = False
    out = []
    for i in md.disasm(img[entry - BASE:entry - BASE + size], entry):
        if '[pc' in i.op_str and i.mnemonic.startswith('ldr'):
            try:
                off = int(i.op_str.split('#')[-1].rstrip(']'), 0)
            except ValueError:
                off = 0
            a = ((i.address + 4) & ~3) + off
            if BASE <= a < BASE + len(img) - 4:
                out.append(struct.unpack_from('<I', img, a - BASE)[0])
    return out


def main():
    targets = [int(a, 16) for a in sys.argv[1:]] or list(INTEREST)
    imgs = {c: open(os.path.join(ROOT, p), 'rb').read() for c, p in IMAGES.items()}
    F = {c: load_funcs(c) for c in IMAGES}
    S50 = sorted(F['z50'])
    for cam in ('z30', 'z6', 'z7'):
        rows = [json.loads(l) for l in open(os.path.join(B, 'work_match', f'z50-{cam}.jsonl'))]
        M = {int(r['a'], 16): (int(r['b'], 16), r['method']) for r in rows}
        same = sum(1 for a, (b, _) in M.items() if a == b)
        print(f'== {cam}: {len(M)} matched of {len(F["z50"])}, same address {same}')
        for t in targets:
            e = containing(F['z50'], S50, t)
            if e is None:
                print(f'  {t:08x} {INTEREST.get(t, "")}: no Z50 function'); continue
            if e not in M:
                print(f'  {t:08x} (fn {e:08x}) {INTEREST.get(t, "")}: unmatched'); continue
            b, how = M[e]
            fb = F[cam].get(b, {})
            la = [x for x in literals(imgs['z50'], e, F['z50'][e]['size']) if 0x10000000 <= x < 0x12000000]
            lb = [x for x in literals(imgs[cam], b, fb.get('size', 0)) if 0x10000000 <= x < 0x12000000]
            print(f'  {t:08x} (fn {e:08x}) -> {b:08x} [{how}] {INTEREST.get(t, "")}')
            if la or lb:
                print('     z50 lits', ' '.join(f'{x:08x}' for x in la[:8]))
                print(f'     {cam:>3} lits', ' '.join(f'{x:08x}' for x in lb[:8]))


if __name__ == '__main__':
    main()
