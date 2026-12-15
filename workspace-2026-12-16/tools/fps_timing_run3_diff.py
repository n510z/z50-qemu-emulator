# SPDX-License-Identifier: GPL-3.0-or-later
"""S111 П7 run 3: frame-rate diff of the run-3 S48 camera journal
(hardware-evidence/camera/s48-sensor-setup-frames-s111-run3.json, user run
2026-11-06 [К]).

Run-3 request was: switch ONLY the 1080p «Кадровая частота» submenu
30 -> 60 -> 120, one explicit 4K30 -> 4K24, then a failed 4K record.

Bursts are grouped by sensor window from the register 0x0000 frame
(LE16 +10 = first row, +12 = rows; 11-frame bursts starting with a 1-byte
0x0000=0x04 write are sensor standby/reset transitions, not modes).
Within every window group the timing registers are compared burst-by-burst:
any register that differs inside one window is an fps-field candidate;
if all identical, the sensor rate is fixed per window (П7 closed per band).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'hardware-evidence/camera/s48-sensor-setup-frames-s111-run3.json'
OUT = ROOT / 'docs/reports/fps-timing-run3-s111.json'

TIMING_REGS = ['0x0800', '0x0802', '0x081d', '0x042a', '0x0251', '0x04dc',
               '0x0594', '0x0569', '0x0883', '0x0887', '0x089d', '0x0a2b',
               '0x0a40', '0x0093', '0x0024', '0x0054', '0x0057']


def window_of(frames, burst):
    """(first_row, rows) from the last full 0x0000 frame of the burst."""
    for f in reversed(frames[burst['first']:burst['last'] + 1]):
        if f.get('reg') == '0x0000' and not f.get('truncated'):
            p = bytes.fromhex(f['value'])
            return int.from_bytes(p[10:12], 'little'), \
                int.from_bytes(p[12:14], 'little')
    return None


def burst_values(vr, reg, burst):
    out = []
    for e in vr.get(reg, []):
        if e['burst'] == burst:
            out.append(e['value'])
    return out


def main():
    d = json.loads(SRC.read_text(encoding='utf8'))
    frames, bursts, vr = d['frames'], d['bursts'], d['varying_registers']
    meta = []
    for bi, b in enumerate(bursts):
        w = window_of(frames, b)
        if w is None:
            kind = 'standby/reset'  # 1-byte 0x0000=0x04 prologue burst
        else:
            kind = {106: 'photo-LV', 308: 'movie'}.get(w[0], '?') + \
                f' {w[0]}/{w[1]}'
        meta.append(dict(burst=bi, first=b['first'], last=b['last'],
                         frames=b['frames'], window=w, kind=kind))

    groups = {}
    for m in meta:
        if m['window']:
            groups.setdefault(tuple(m['window']), []).append(m['burst'])

    diffs = {}
    table = {}
    for win, bs in sorted(groups.items()):
        rows = {}
        for reg in TIMING_REGS:
            vals = {b: burst_values(vr, reg, b) or None for b in bs}
            flat = {tuple(v) for v in vals.values() if v}
            rows[reg] = vals
            if len(flat) > 1:
                diffs.setdefault(f'{win[0]}/{win[1]}', {})[reg] = \
                    {f'b{b}': v for b, v in vals.items()}
        table[f'{win[0]}/{win[1]}'] = dict(bursts=bs, registers=rows)

    print('=== run-3 burst map ===')
    for m in meta:
        print(f"b{m['burst']:>2} frames {m['first']}-{m['last']}"
              f" ({m['frames']:>2})  {m['kind']}")
    print()
    print('=== timing-register diffs inside a window ===')
    for win, regs in diffs.items():
        print(f'window {win}:')
        for reg, vals in regs.items():
            print(f'  {reg}: ' + ', '.join(f'{k}={v}' for k, v in vals.items()))
    if not diffs:
        print('(none — all bursts sharing a window are identical)')

    report = dict(
        source=str(SRC), evidence='user camera run 2026-11-06 [К]',
        event_index=d['event_index'], skipped=d['skipped'],
        burst_map=meta, diffs_inside_window=diffs,
        timing_table=table,
        structural_facts=[
            'the only register varying inside the 4K window (308/3174) is '
            '0x0a2b (0x18x4 vs 0x30x4, burst 20); every other setup register '
            'is byte-identical across the four 4K bursts',
            '0x0a2b is NOT an fps field: run 1 (s48-sensor-setup-frames-'
            's111.json) also contains BOTH 0x18 and 0x30 across its five 4K '
            'bursts, and photo-LV bursts flip 0x18/0x30 at a constant frame '
            'rate — the earlier run-1 claim "all five 4K bursts identical" '
            'was imprecise for this one register (AE/exposure-like)',
            'cross-run stability: 4K vs 1080p differences reproduce byte for '
            'byte between run 1 and run 3 (0x0800 02 00 3b 01/03 01 5b 02, '
            '0x0887 56 a5/54 a5 family, 0x089d, 0x042a 50/4d, 0x0251 75/a7), '
            'so the mode map by window is stable hardware behaviour [К]',
            'photo-LV appears as alternating pairs of two sub-variants '
            '(0x0887 54 a5/56 a5, 0x0800 03 01/02 00, 0x0251 a7/c5, '
            '0x0594 35/15) — photo LV modes 0..4 of the request table',
            'the requested 1080p 30->60->120 submenu switch was NOT captured '
            '(only one 308/1058 burst); per S22 the 120/100p request type 7 '
            'selects its own sensor mode/window anyway',
        ],
        verdict_4k='П7 closed for 4K: no per-fps sensor register exists; the '
                   'sensor readout setup for 308/3174 is invariant across '
                   '24p/30p/preview; movie fps is set downstream of the '
                   'sensor [К]',
        scope='register semantics unnamed; a differing register is an fps '
              'candidate only until a write changes fps measurably')
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1) + '\n', encoding='utf8')
    print('report:', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())
