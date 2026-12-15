# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S48-diag WSN20.BIN (64 KiB): linear journal of sensor setup frames.

Header (slot 0): 'WSN9', stored, event index + 1 (S37 4K RAW-window hook),
skipped per-frame exposure frames. Slots 1..1023: byte 0 = halfword count,
bytes 1..63 = low bytes. Frames: 0x81, register hi, register lo, data.
Groups frames into setup bursts (separated by repeats of register 0x0000) and
lists, per register, every value seen, plus BE/LE 16-bit pairs that equal
known geometry numbers (3174, 3728, 1587, 1864, 1058, 1242, ...).
"""
import argparse
import json
from pathlib import Path
import struct

SLOT = 64
KNOWN = {3174, 3728, 1587, 1864, 3176, 1588, 1058, 1242, 621, 529, 5600, 2800, 5656, 3712, 186, 190, 93, 95,
         3174 // 3, 3728 // 3, 3174 * 2, 3728 * 2}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('log', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    d = a.log.read_bytes()
    magic, stored, event, skipped = struct.unpack_from('<4s3I', d)
    if magic != b'WSN9':
        raise SystemExit(f'Not an S48 journal: {magic!r}')
    frames = []
    for i in range(min(stored, 1023)):
        s = d[SLOT*(i+1):SLOT*(i+2)]
        n = s[0]
        data = s[1:1+min(n, SLOT-1)]
        f = dict(index=i, count=n, truncated=n > SLOT-1, bytes=data.hex(' '))
        if len(data) >= 3:
            f.update(cmd=hex(data[0]), reg=f'{data[1] << 8 | data[2]:#06x}', value=data[3:].hex(' '))
            payload = data[3:]
            f['geometry_hits'] = [f'+{k} {o} {v}' for k in range(len(payload)-1)
                                  for o, v in (('be', payload[k] << 8 | payload[k+1]), ('le', payload[k] | payload[k+1] << 8))
                                  if v in KNOWN]
        if event and i == event - 1:
            f['event'] = 'S37 4K RAW-window hook fired before this frame'
        frames.append(f)
    bursts, cur = [], []
    for f in frames:
        if f.get('reg') == '0x0000' and cur:
            bursts.append(cur)
            cur = []
        cur.append(f)
    if cur:
        bursts.append(cur)
    registers = {}
    for bi, burst in enumerate(bursts):
        for f in burst:
            if 'reg' in f:
                registers.setdefault(f['reg'], []).append(dict(burst=bi, index=f['index'], value=f['value']))
    varying = {r: v for r, v in registers.items() if len({x['value'] for x in v}) > 1}
    report = dict(file=str(a.log), stored=stored, event_index=event-1 if event else None, skipped=skipped,
                  bursts=[dict(first=b_[0]['index'], last=b_[-1]['index'], frames=len(b_)) for b_ in bursts],
                  varying_registers=varying, geometry_hits=[f for f in frames if f.get('geometry_hits')],
                  frames=frames, scope='frame meaning (register write) is a hypothesis')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps(dict(stored=stored, event_index=report['event_index'], skipped=skipped,
                          bursts=report['bursts'], varying=len(varying),
                          geometry_hits=[(f['index'], f['reg'], f['geometry_hits']) for f in report['geometry_hits']][:40]), indent=1))


if __name__ == '__main__':
    main()
