# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S47-diag WSN20.BIN: sensor serial (channel 8) command journal.

Header: magic 'WSN8', total commands seen, event index + 1 (0 = the S37 4K
RAW-window hook never fired), unused. Slots of 16 bytes: byte 0 = halfword
count of the transaction (cap 255), bytes 1..15 = the first low bytes.
Slots 0..127: ring of the latest commands before the event (or before the
dump if no event); slots 128..252: up to 125 commands after the event.
Frames look like 0x81, address hi, address lo, data... (hypothesis: register
write); values 3174/3728 etc. are flagged as 16-bit big/little endian pairs.
"""
import argparse
import json
from pathlib import Path
import struct

PRE, POST, SLOT, HEAD = 128, 125, 16, 16
KNOWN = {3174: '3174 rows', 3728: '3728 rows', 3176: '3176', 1058: '1058 rows', 1242: '1242 rows',
         186: 'y0 186', 190: 'y0 190', 5600: '5600 cols', 0xc66: '0xc66', 0xe90: '0xe90'}


def slot(d, i):
    s = d[HEAD + i*SLOT:HEAD + (i+1)*SLOT]
    n = s[0]
    data = s[1:1 + min(n, SLOT - 1)]
    hits = []
    for k in range(len(data) - 1):
        for order, v in (('be', data[k] << 8 | data[k+1]), ('le', data[k] | data[k+1] << 8)):
            if v in KNOWN:
                hits.append(f'+{k} {order} {KNOWN[v]}')
    frame = dict(count=n, bytes=data.hex(' '), truncated=n > SLOT - 1, hits=hits)
    if len(data) >= 3 and data[0] in (0x81, 0x82, 0x01, 0x02):
        frame.update(cmd=hex(data[0]), reg=hex(data[1] << 8 | data[2]), value=data[3:].hex())
    return frame


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('log', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    d = a.log.read_bytes()
    magic, total, event, _ = struct.unpack_from('<4s3I', d)
    if magic != b'WSN8':
        raise SystemExit(f'Not an S47 journal: {magic!r}')
    pre_count = min(total if not event else event - 1, PRE)
    first = (total if not event else event - 1) - pre_count
    pre = [dict(index=first + j, **slot(d, (first + j) % PRE)) for j in range(pre_count)]
    post_count = min(total - (event - 1), POST) if event else 0
    post = [dict(index=event - 1 + j, **slot(d, PRE + j)) for j in range(post_count)]
    report = dict(file=str(a.log), total=total, event_index=event - 1 if event else None,
                  before_event=pre, after_event=post,
                  registers={}, scope='journal of channel-8 transactions; register meaning is a hypothesis')
    for f in pre + post:
        if 'reg' in f:
            report['registers'].setdefault(f['reg'], []).append([f['index'], f['value']])
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps(dict(total=total, event_index=report['event_index'], before=len(pre), after=len(post),
                          registers=len(report['registers']),
                          hits=[(f['index'], f['bytes'], f['hits']) for f in pre + post if f['hits']][:30]), indent=1))


if __name__ == '__main__':
    main()
