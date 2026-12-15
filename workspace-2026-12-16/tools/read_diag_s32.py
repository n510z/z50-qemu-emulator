# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S32-diag WR<k><z>.BIN: per-pool write rate, 33 ms samples (~8-9 s).

For every pool and slot start: samples where the 16 bytes changed. Per pool:
number of distinct writes, median interval between writes (any slot) in
samples and as an estimated rate (writes/s at the nominal interval), first
and last write, and the longest silent run. Comparing 4K and 1080p shows at
which stage the rate falls from ~30/s to ~5/s and where everything stops.
Timing is nominal: real sample spacing = 33 ms + sampling cost.
"""
import argparse
import json
from pathlib import Path
import struct

MANIFEST = Path(__file__).resolve().parents[1]/'output/diag-s32/EG1630T1.json'


def decode(path, layout):
    raw = path.read_bytes()
    if raw[:4] == b'WLSF':
        return dict(file=path.name, status='malloc_failed', stacd=hex(struct.unpack_from('<I', raw, 4)[0]))
    if raw[:4] != b'WLS6' or len(raw) != layout['total_bytes']:
        return dict(file=path.name, status='invalid_or_truncated', bytes=len(raw))
    h = dict(zip(layout['header_words'], struct.unpack_from('<8I', raw)))
    R = layout['record_bytes']
    n = 0
    while n < h['samples'] and struct.unpack_from('<I', raw, 0x40+n*R)[0] == n:
        n += 1
    recs = [raw[0x40+i*R:0x40+(i+1)*R] for i in range(n)]
    s = h['stacd']
    out = dict(file=path.name, status='complete' if n == h['samples'] else 'stopped_early', samples=n,
               interval_ms=h['interval_ms'],
               spawn_context=dict(slot=s & 0xf, branch='preview' if s & 0x100 else 'record',
                                  s19_condition=bool(s & 0x200), state_491=(s >> 16) & 0xff),
               delay_errors=sorted({hex(struct.unpack_from('<I', x, 4)[0]) for x in recs} - {'0x0'}))
    pools = []
    fb, sl = layout['fingerprint_bytes'], layout['slots']
    for j, pid in enumerate(layout['pools']):
        inuse = [struct.unpack_from('<I', x, layout['inuse_at']+4*j)[0] for x in recs]
        writes = set()
        per_slot = []
        for k in range(sl):
            at = layout['fingerprints_at'] + (j*sl+k)*fb
            vals = [x[at:at+fb] for x in recs]
            if not any(any(v) for v in vals):
                continue
            ch = [i for i in range(1, n) if vals[i] != vals[i-1]]
            writes.update(ch)
            per_slot.append(dict(slot=k, writes=len(ch)))
        w = sorted(writes)
        gaps = [b - a for a, b in zip(w, w[1:])]
        med = sorted(gaps)[len(gaps)//2] if gaps else None
        silent = max([b - a for a, b in zip([0]+w, w+[n-1])] or [n])
        pools.append(dict(id=pid, read=bool(per_slot), write_samples=len(w), first=w[0] if w else None,
                          last=w[-1] if w else None, median_gap_samples=med,
                          rate_per_s=round(1000/(med*h['interval_ms']), 1) if med else None,
                          longest_silence_samples=silent, in_use_values=sorted(set(inuse)), slots=per_slot,
                          write_list=w))
    out['pools'] = pools
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card', type=Path, required=True)
    p.add_argument('--manifest', type=Path, default=MANIFEST)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    layout = json.loads(a.manifest.read_text(encoding='utf-8'))['log_layout']
    files = sorted(a.card.glob('WR*.BIN'))
    report = dict(schema=1, status='logs_found' if files else 'no_wr_logs', files=[decode(f, layout) for f in files])
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    for f in report['files']:
        print(f['file'], f['status'], f.get('spawn_context'), 'samples', f.get('samples'))
        for pl in f.get('pools', []):
            print('  %-5s read %-5s writes %3s first %-4s last %-4s gap %-4s rate/s %-5s silence %s' % (
                pl['id'], pl['read'], pl['write_samples'], pl['first'], pl['last'], pl['median_gap_samples'],
                pl['rate_per_s'], pl['longest_silence_samples']))


if __name__ == '__main__':
    main()
