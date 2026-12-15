# SPDX-License-Identifier: GPL-3.0-or-later
"""Э1 (TZ-S109): rule of the sensor window start against the 4K readout chain.

Camera facts this lab encodes (EXPERIMENTS-S1-S108, sections 2 and S93-S97):
  [К] stock 4K: window start 308, RAW y 186, TG row 7  -> 308+186+7 = 501, clean.
  [К] S97/S107/S108 open gate: start 26, RAW y 190, TG row 285 -> 26+190+285 = 501,
      ~600 line artifacts drop to 0-3 (S96 USB window sweep).
  [К] S50-era default rewrite 32 with the same y/TG: 32+190+285 = 507; the
      12-line band pattern was present and only noticed later (S93/S96).
  [К] S97 conclusion: for the mode-21 chain the band pattern is suppressed when
      the window start is 2 modulo 12 (26 and 38 both qualify).
  [К] S96 window 38: 501 is violated (513) but the measured residual was 0-3
      lines -- recorded as a documented exception, not silently passed.

The lab classifies (start, raw_y, tg_row) triples:
  clean    - the 501 equation holds (no band mechanism predicted);
  residual - 501 violated but start % 12 == 2 (S96-observed near-clean class);
  lines    - 501 violated and start % 12 != 2 (12-line band pattern predicted).
This is a geometry rule, not pixel processing: it never claims a movie, and the
'lines' verdict names the observed artifact class, not an exact row count.
"""
from pathlib import Path
import argparse
import json

ROOT = Path(__file__).resolve().parents[1]

EQUATION_SUM = 501

# Camera-verified anchors: (start, raw_y, tg_row, verdict, evidence).
EVIDENCE = [
    (308, 186, 7, 'clean', 'stock 4K reference (mode table row 7, RAW y 186)'),
    (26, 190, 285, 'clean', 'S96 USB sweep / S97 baked: lines ~600 -> 0-3'),
    (38, 190, 285, 'residual', 'S96: 501 violated (513) but 0-3 lines measured; start % 12 == 2'),
    (32, 190, 285, 'lines', 'S50 default rewrite: 12-line bands (measured in S93/S96 era)'),
    (31, 190, 285, 'lines', 'S49: stripe gone but purple cast; 31 % 12 == 7'),
]


def classify(start, raw_y, tg_row):
    """Verdict for one window triple against the camera-derived rules."""
    total = start + raw_y + tg_row
    residue = start % 12
    if total == EQUATION_SUM:
        verdict, why = 'clean', f'{start}+{raw_y}+{tg_row} = {total} = 501'
    elif residue == 2:
        verdict = 'residual'
        why = (f'{start}+{raw_y}+{tg_row} = {total} != 501, but start % 12 == 2 '
               '(S96 window-38 class: measured 0-3 lines)')
    else:
        verdict = 'lines'
        why = (f'{start}+{raw_y}+{tg_row} = {total} != 501 and start % 12 = {residue} != 2 '
               '(12-line band pattern predicted, S93/S96)')
    return {'start': start, 'raw_y': raw_y, 'tg_row': tg_row,
            'sum': total, 'start_mod_12': residue, 'verdict': verdict, 'reason': why}


def report():
    cases = [classify(*t[:3]) for t in EVIDENCE]
    for case, anchor in zip(cases, EVIDENCE):
        case['camera_verdict'] = anchor[3]
        case['evidence'] = anchor[4]
        case['matches_camera'] = case['verdict'] == anchor[3]
    return {'schema': 1, 'rule': 'start + raw_y + tg_row == 501; fallback start % 12 == 2',
            'scope': 'geometry rule over camera-measured triples; no pixels, no movie',
            'cases': cases, 'all_anchors_match': all(c['matches_camera'] for c in cases)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=ROOT / 'reports/window-rule-lab.json')
    p.add_argument('--start', type=int, action='append', default=[],
                   help='classify extra window starts against y=190, tg=285')
    a = p.parse_args()
    data = report()
    for start in a.start:
        data['cases'].append(classify(start, 190, 285))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'all_anchors_match': data['all_anchors_match'],
                      'verdicts': {c.get('start'): c['verdict'] for c in data['cases']}}))


if __name__ == '__main__':
    raise SystemExit(main())
