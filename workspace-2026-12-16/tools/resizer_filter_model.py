# SPDX-License-Identifier: GPL-3.0-or-later
"""Model of the EXPEED 6 vertical resizer polyphase filter (T2 record), fitted
to every Nikon record in Z50/Z30/Z6/Z7 (tools/dump_resizer_records.py).

Hypothesis (checked against all records by --check):
  r = num/den; output row j samples input position p_j = c0 + j*r;
  even j -> block 1, odd j -> block 2; phases per block P = den/gcd(den, 2);
  taps of a phase = consecutive input rows t with |t - p| < r; weights =
  triangle 1 - |t - p|/r, normalised to sum 128.
c0 is fitted per record (searched on a 1/96 grid). Nikon's rounding is not
exactly known; the report lists the error per coefficient.
"""
import argparse
from fractions import Fraction
import json
from math import gcd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def round128(w):
    s = sum(w)
    q = [round(128 * x / s) for x in w]
    # fix the sum to exactly 128 on the largest weight
    q[q.index(max(q))] += 128 - sum(q)
    return q


def phase(p, r):
    lo = int(p - r)
    taps = [t for t in range(lo - 1, int(p + r) + 2) if abs(t - p) < r - 1e-9]
    w = [1 - abs(t - p) / r for t in taps]
    return taps, w


def design(num, den, c0):
    r = num / den
    P = den // gcd(den, 2)
    blocks = []
    for parity in (0, 1):
        phases = []
        for k in range(P):
            j = 2 * k + parity
            taps, w = phase(c0 + j * r, r)
            phases.append(round128(w))
        blocks.append(phases)
    return P, blocks


def error(model, nikon):
    if [len(p) for p in model] != [len(p) for p in nikon]:
        return None
    return max(abs(a - b) for pm, pn in zip(model, nikon) for a, b in zip(pm, pn))


def check():
    recs = json.loads((ROOT/'reports/resizer-records.json').read_text(encoding='utf-8'))
    seen, rows = set(), []
    for x in recs:
        key = (x['num'], x['den'], json.dumps(x['block1']['phases']), json.dumps(x['block2']['phases']))
        if not x['block1']['phases'] or key in seen:
            continue
        seen.add(key)
        best = None
        for i in range(0, 96 * 4):
            c0 = i / 96
            P, (b1, b2) = design(x['num'], x['den'], c0)
            e1, e2 = error(b1, x['block1']['phases']), error(b2, x['block2']['phases'])
            if e1 is None or e2 is None:
                continue
            e = max(e1, e2)
            if best is None or e < best[0]:
                best = (e, c0, b1, b2)
        rows.append(dict(camera=x['camera'], step=f"{x['num']}/{x['den']}", a=x['a'], setup=x['setup'],
                         phases_nikon=[len(x['block1']['phases']), len(x['block2']['phases'])],
                         phases_model=den_phases(x['den']),
                         taps_match=best is not None, max_coef_error=best[0] if best else None,
                         c0=round(best[1], 4) if best else None,
                         nikon=[x['block1']['phases'], x['block2']['phases']],
                         model=[best[2], best[3]] if best else None))
    return rows


def den_phases(den):
    return den // gcd(den, 2)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check', action='store_true')
    p.add_argument('--design', help='num/den, e.g. 8/5')
    p.add_argument('--c0', type=float, default=None)
    a = p.parse_args()
    if a.check:
        rows = check()
        (ROOT/'reports/resizer-filter-model-check.json').write_text(json.dumps(rows, indent=1), encoding='utf-8')
        for r in rows:
            print(r['camera'], r['step'], 'a', r['a'], 'setup', r['setup'], 'phases', r['phases_nikon'], r['phases_model'],
                  'taps_match', r['taps_match'], 'max_err', r['max_coef_error'], 'c0', r['c0'])
            print('   nikon', r['nikon']); print('   model', r['model'])
    if a.design:
        n, d = (int(v) for v in a.design.split('/'))
        P, blocks = design(n, d, a.c0)
        print(json.dumps(dict(step=a.design, phases=P, block1=blocks[0], block2=blocks[1],
                              taps1=[len(x) for x in blocks[0]], taps2=[len(x) for x in blocks[1]])))


if __name__ == '__main__':
    main()
