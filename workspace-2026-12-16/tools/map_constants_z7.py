"""Map Z7 C3.80 setting/property immediates to Z50 C2.60 via homologous code sites.

For each movw/movs site of a constant in Z7, the surrounding code votes for the
same site in Z50 (unique 10-byte windows); the Z50 instruction at that site is
decoded. Agreement across several sites is evidence, not proof, that the ID is
renumbered or unchanged.
"""
from collections import Counter
from pathlib import Path
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x10020000
Z7 = (ROOT / 'firmware/extracted/z7-eg-stock.bin').read_bytes()
Z50 = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
END7 = 0x10540000


def movw(image, a):
    h1, h2 = struct.unpack_from('<HH', image, a - BASE)
    if (h1 & 0xfbf0) == 0xf240 and not (h2 & 0x8000):
        return ((h1 & 0xf) << 12) | (((h1 >> 10) & 1) << 11) | (((h2 >> 12) & 7) << 8) | (h2 & 0xff), (h2 >> 8) & 0xf
    return None


def sites(image, value):
    out = []
    for a in range(BASE, END7, 2):
        m = movw(image, a)
        if m and m[0] == value:
            out.append(a)
        if value < 256:
            h = struct.unpack_from('<H', image, a - BASE)[0]
            if (h & 0xf800) == 0x2000 and (h & 0xff) == value:
                out.append(a)
    return out


def homolog(a7, span=0x30, window=10):
    ballot = Counter()
    for j in range(-span, span, 2):
        needle = Z7[a7 + j - BASE:a7 + j + window - BASE]
        if len(needle) < window:
            continue
        first = Z50.find(needle)
        if first >= 0 and Z50.find(needle, first + 1) < 0:
            ballot[first + BASE - j] += 1
    return ballot.most_common(1)[0] if ballot else (None, 0)


def main():
    values = [int(v, 0) for v in sys.argv[1:]] or [0x180c, 0x3dc, 0x3dd, 0x29e, 0x1021]
    report = {}
    for value in values:
        rows, tally = [], Counter()
        for a7 in sites(Z7, value)[:40]:
            a50, votes = homolog(a7)
            decoded = None
            if a50 and votes >= 3:
                m = movw(Z50, a50)
                decoded = hex(m[0]) if m else None
                if decoded:
                    tally[decoded] += votes
            rows.append({'z7_site': hex(a7), 'z50_site': hex(a50) if a50 else None, 'votes': votes, 'z50_movw': decoded})
        report[hex(value)] = {'sites': rows, 'z50_value_votes': dict(tally.most_common())}
        print(hex(value), 'sites', len(rows), '->', dict(tally.most_common(4)))
    (ROOT / 'reports/z7-z50-constants.json').write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
