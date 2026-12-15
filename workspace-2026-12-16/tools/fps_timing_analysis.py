# SPDX-License-Identifier: GPL-2.0-or-later
"""S111 Ф6c (П7 fps): sensor-timing register analysis from the S47/S48
CAMERA ch8 journals -- no new camera work, pure analysis of existing
evidence [К].

The real frame rate is set by the sensor serial setup (ch8). The S48 journal
(hardware-evidence/camera/s48-sensor-setup-frames.json) holds the per-mode
setup bursts: photo-LV (window 106/1132) and 4K (window 308/3174). This
script:

  1. groups the varying registers per mode class (photo vs 4K);
  2. tests candidate frame-time formulas  fps = clk / (A * B)  against the
     known rates (29.97/25 4K30, 23.976 4K24, ~30 photo LV) over the LE16/BE16
     fields of the timing registers (0x0800/0x0802/0x042a/0x0024/0x0887/
     0x089d/0x0251/0x0594);
  3. reports matches within 0.5 % as [ГИПОТЕЗА] candidates -- nothing is
     claimed as the sensor's real formula without a second frame-rate data
     point (1080p/120p setups), which only a camera journal can give.

Output: docs/reports/fps-timing-analysis-s111.json
"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'hardware-evidence/camera/s48-sensor-setup-frames.json'
OUT = ROOT / 'docs/reports/fps-timing-analysis-s111.json'

KNOWN_RATES = {'photo_lv': [30.0, 60.0, 29.97], '4k': [29.97, 25.0, 23.976]}


def le16s(data):
    return [struct.unpack_from('<H', data, i)[0] for i in range(len(data) - 1)]


def be16s(data):
    return [struct.unpack_from('>H', data, i)[0] for i in range(len(data) - 1)]


def fields(reg_frame):
    """All plausible integer fields of one register frame (LE/BE 16-bit)."""
    data = bytes.fromhex(reg_frame['value'])
    out = []
    for fn in (le16s, be16s):
        out += [(fn.__name__, v) for v in fn(data) if 8 <= v <= 0xffff]
    return out


def main():
    d = json.loads(SRC.read_text(encoding='utf8'))
    varying = d['varying_registers']

    # mode class from the window register 0x0000 (+10 LE16 = start row):
    # photo 106 / 4K 308 (S48 journal [К])
    win_bursts = {}
    for entry in varying.get('0x0000', []):
        data = bytes.fromhex(entry['value'])
        if len(data) >= 12:
            win_bursts[entry['burst']] = struct.unpack_from('<H', data, 10)[0]
    mode_of = {b: ('photo_lv' if w == 106 else '4k' if w == 308 else '?')
               for b, w in win_bursts.items()}

    regs = {}
    for reg, entries in varying.items():
        for e in entries:
            regs.setdefault(reg, {}).setdefault(mode_of.get(e['burst'], '?'), []).append(e['value'])

    # candidate pairs from timing registers of the 4K class
    timing_regs = ['0x0800', '0x0802', '0x042a', '0x0024', '0x0887',
                   '0x089d', '0x0251', '0x0594', '0x0054']
    cands = []
    fourk = {r: v['4k'][0] for r, v in regs.items() if v.get('4k')}
    photo = {r: v['photo_lv'][0] for r, v in regs.items() if v.get('photo_lv')}
    for mode, base in (('4k', fourk), ('photo_lv', photo)):
        pool = []
        for r in timing_regs:
            if r in base:
                pool += [(r,) + f for f in fields({'value': base[r]})]
        for i, (r1, e1, a) in enumerate(pool):
            for (r2, e2, b) in pool[i:]:
                if a < 16 or b < 16 or a * b < 1000:
                    continue
                for rate in KNOWN_RATES[mode]:
                    clk = rate * a * b
                    # plausible sensor master clocks (MHz)
                    for ref in (74.25e6, 72.0e6, 36.0e6, 33.333e6, 24.0e6,
                                350.0e6, 333.75e6, 336.0e6, 360.0e6, 315.0e6,
                                324.0e6, 312.5e6, 300.0e6, 648.0e6, 630.0e6):
                        if abs(clk - ref) / ref < 0.005:
                            dev = abs(clk - ref) / ref
                            cands.append(dict(mode=mode, fps=rate, reg_a=r1,
                                              enc_a=e1, a=a, reg_b=r2, enc_b=e2,
                                              b=b, implied_clk_hz=round(clk),
                                              ref_clk_hz=ref,
                                              deviation=round(dev * 100, 3),
                                              strength='strong' if dev < 0.001 else 'weak',
                                              note='[ГИПОТЕЗА] numeric match only'))

    report = dict(source=str(SRC), evidence='S48 camera ch8 journal [К]',
                  mode_windows=win_bursts,
                  modes={r: v for r, v in sorted(regs.items())
                         if r in timing_regs},
                  candidates=cands,
                  honest_limits=[
                      'single 4K frame rate in this journal (no 1080p/120p '
                      'setups): a per-fps register table and a verified '
                      'formula need another camera capture',
                      'register semantics are unnamed; matches are 0.5% '
                      'numeric coincidences until cross-checked',
                      '0x0800 first bytes differ 03 01 (burst2 photo) vs '
                      '02 00 (4K/burst3+): candidate stream-mode field',
                  ])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1) + '\n', encoding='utf8')
    print('modes:', mode_of)
    print('candidates:', len(cands), '(strong:',
          sum(1 for c in cands if c['strength'] == 'strong'), ')')
    cands.sort(key=lambda c: c['deviation'])
    for c in cands[:12]:
        print('  [%(strength)s %(deviation)s%%] %(mode)s %(fps)s fps: %(reg_a)s'
              '[%(enc_a)s]=%(a)d x %(reg_b)s[%(enc_b)s]=%(b)d -> clk '
              '%(implied_clk_hz)s ~ %(ref_clk_hz)s' % c)
    print('report:', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
