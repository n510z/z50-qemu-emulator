# SPDX-License-Identifier: GPL-2.0-or-later
"""S111 П7: cross-mode fps analysis of the NEW S48 camera journal
(hardware-evidence/camera/s48-sensor-setup-frames-s111.json, WSN20 from
2026-11-06 user run [К]).

Modes by sensor window: 4K (308/3174), 1080p (308/1058), photo LV (106/1132).
All five 4K bursts (incl. separate 24p/30p menu switches) have IDENTICAL
timing registers -> the sensor readout rate for 4K does not depend on the
movie fps; the 24p cadence is downstream. The one clean mode-dependent field
is 0x0802 (inside the 0x0800 auto-increment frame): 315 (4K/photo) vs 603
(1080p).

This script tests register-pair products against candidate frame rates with
a CROSS-MODE constraint: the same pair must imply the SAME reference clock
for 4K and 1080p (each at any candidate rate, incl. 2x readout) within
0.1 %. Survivors are [ГИПОТЕЗА] candidates ranked by deviation.
"""
import itertools
import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'hardware-evidence/camera/s48-sensor-setup-frames-s111.json'
OUT = ROOT / 'docs/reports/fps-timing-cross-mode-s111.json'

MODE_BURSTS = {'4k': [4, 7, 10, 29, 30], '1080p': [16, 19, 22, 26],
               'photo': [2, 3, 6, 9]}
# recorded rate x, plus sensor-readout multiples (1080p often read at 2x)
RATES = {'4k': [29.97, 25.0, 23.976, 30.0, 24.0, 59.94, 50.0, 47.952, 60.0, 48.0],
         '1080p': [29.97, 25.0, 23.976, 30.0, 24.0, 59.94, 50.0, 47.952,
                   60.0, 48.0, 100.0, 119.88, 120.0],
         'photo': [29.97, 30.0, 59.94, 60.0]}
WINDOWS = {'4k': (308, 3174), '1080p': (308, 1058), 'photo': (106, 1132)}
REFS = [74.25e6, 72.0e6, 36.0e6, 33.333e6, 24.0e6, 315.0e6, 333.75e6,
        336.0e6, 360.0e6, 324.0e6, 312.5e6, 300.0e6, 648.0e6, 630.0e6,
        594.0e6, 600.0e6, 180.0e6, 166.67e6, 150.0e6]


def le16s(data):
    return [struct.unpack_from('<H', data, i)[0] for i in range(len(data) - 1)]


def be16s(data):
    return [struct.unpack_from('>H', data, i)[0] for i in range(len(data) - 1)]


def fields_of(reg_val):
    data = bytes.fromhex(reg_val)
    out = {}
    for fn in (le16s, be16s):
        for i, v in enumerate(fn(data)):
            if 8 <= v <= 0xffff:
                out[(fn.__name__, i)] = v
    return out


def first_value(vr, reg, bursts):
    for e in vr.get(reg, []):
        if e.get('burst') in bursts and isinstance(e['value'], str):
            return e['value']
    return None


def main():
    d = json.loads(SRC.read_text(encoding='utf8'))
    vr = d['varying_registers']
    regs = ['0x0800', '0x0802', '0x042a', '0x0024', '0x0251', '0x0594',
            '0x0887', '0x089d', '0x0054', '0x0056', '0x0057', '0x0a40',
            '0x0a2b', '0x0093']
    pools = {}
    for mode, bursts in MODE_BURSTS.items():
        pool = []
        for r in regs:
            v = first_value(vr, r, bursts)
            if v:
                for key, val in fields_of(v).items():
                    pool.append((r,) + key + (val,))
        pools[mode] = pool

    results = []
    p4, p10 = pools['4k'], pools['1080p']
    for (r1, e1, o1, a) in p4:
        for (r2, e2, o2, b) in itertools.chain(p4):
            if a < 16 or b < 16 or a * b < 5000:
                continue
            prod4 = a * b
            # window-based alternative: (rows + field) products
            for f10, rate10 in itertools.product(p10, RATES['1080p']):
                c, ec, oc, bb = f10
                if bb < 16 or a * bb < 5000:
                    continue
                prod10 = a * bb if (r1, e1, o1) == (c, ec, oc) else None
                if prod10 is None:
                    continue
                for rate4 in RATES['4k']:
                    clk4 = rate4 * prod4
                    clk10 = rate10 * prod10
                    if clk4 <= 0 or clk10 <= 0:
                        continue
                    for ref in REFS:
                        d4 = abs(clk4 - ref) / ref
                        d10 = abs(clk10 - ref) / ref
                        if d4 < 0.001 and d10 < 0.001:
                            results.append(dict(
                                reg=r1, enc=e1, off=o1, a=a,
                                reg_b=r2, enc_b=e2, off_b=o2, b4=b, b_1080=bb,
                                fps4=rate4, fps1080=rate10,
                                clk4=round(clk4), clk1080=round(clk10),
                                ref=ref, dev=max(d4, d10)))
    # window+blanking hypothesis: fps = clk / ((rows + blank) * B)
    blank = {}
    for mode in MODE_BURSTS:
        v = first_value(vr, '0x0800', MODE_BURSTS[mode])
        data = bytes.fromhex(v)
        blank[mode] = struct.unpack_from('<H', data, 2)[0] if v else None
    rows = {m: WINDOWS[m][1] for m in WINDOWS}
    results.sort(key=lambda x: x['dev'])
    # family 2: fps = clk / ((window_rows + 0x0802_field) * common_field)
    for (r1, e1, o1, a) in p4:
        if a < 64:
            continue
        for rate4 in RATES['4k']:
            for rate10 in RATES['1080p']:
                f4 = rows['4k'] + blank['4k']
                f10 = rows['1080p'] + blank['1080p']
                clk4 = rate4 * f4 * a
                clk10 = rate10 * f10 * a
                for ref in REFS:
                    d4 = abs(clk4 - ref) / ref
                    d10 = abs(clk10 - ref) / ref
                    if d4 < 0.001 and d10 < 0.001:
                        results.append(dict(
                            reg='(rows+0x0802)', enc='-', off=0, a=a,
                            reg_b=r1, enc_b=e1, off_b=o1, b4=f4, b_1080=f10,
                            fps4=rate4, fps1080=rate10,
                            clk4=round(clk4), clk1080=round(clk10),
                            ref=ref, dev=max(d4, d10)))
    results.sort(key=lambda x: x['dev'])
    seen, uniq = set(), []
    for r in results:
        k = (r['reg'], r['off'], r['reg_b'], r['off_b'], r['fps4'], r['fps1080'])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    report = dict(source=str(SRC), evidence='user camera run 2026-11-06 [К]',
                  blank_field_0x0802=blank, window_rows=rows,
                  finding_4k24_eq_4k30='all five 4K bursts have identical '
                                       'timing registers; movie fps is set '
                                       'downstream of the sensor',
                  candidates=uniq[:40],
                  honest_limits=[
                      'register semantics unnamed; matches are numeric '
                      'coincidences until a register write changes fps '
                      'measurably',
                      'the 1080p menu rate actually selected in this run is '
                      'not recorded; candidates list all rate pairings that '
                      'share one clock',
                  ])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1) + '\n', encoding='utf8')
    print('0x0802 field per mode:', blank)
    print('candidates:', len(uniq))
    for r in uniq[:12]:
        print('  %(reg)s+%(off)d[%(enc)s]=%(a)d x %(reg_b)s+%(off_b)d:'
              ' %(b4)d(4k)/%(b_1080)d(1080p) @ %(fps4)s/%(fps1080)s fps -> '
              'clk %(clk4)s/%(clk1080)s ~ %(ref)s (dev %(dev).5f)' % r)
    print('report:', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
