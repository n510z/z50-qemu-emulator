# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S31-diag WH<k><z>.BIN: per-slot memory fingerprints of every pool over ~20 s.

For each pool id and slot (0..3) x offset (start, middle): snapshots in which
the 16 bytes changed ('writes'), the first/last such snapshot, and whether the
content is the 0xAA/0x55 fill pattern (never written). A slot that changes in
many snapshots is written continuously, i.e. a live frame buffer.
"""
import argparse
import json
from pathlib import Path
import struct

MANIFEST = Path(__file__).resolve().parents[1]/'output/diag-s31/EG1630T0.json'
FILL = {0xaa, 0x55, 0x8a, 0xa8, 0x5d, 0x45, 0xea, 0xae, 0xd5, 0x2a, 0xa2}


def decode(path, layout):
    raw = path.read_bytes()
    if raw[:4] == b'WLSF':
        return dict(file=path.name, status='malloc_failed', stacd=hex(struct.unpack_from('<I', raw, 4)[0]))
    if raw[:4] != b'WLS5' or len(raw) != layout['total_bytes']:
        return dict(file=path.name, status='invalid_or_truncated', bytes=len(raw))
    h = dict(zip(layout['header_words'], struct.unpack_from('<8I', raw)))
    S = layout['snap_bytes']
    n = 0
    while n < h['snaps'] and struct.unpack_from('<I', raw, 0x40+n*S)[0] == n:
        n += 1
    snaps = [raw[0x40+i*S:0x40+(i+1)*S] for i in range(n)]
    s = h['stacd']
    out = dict(file=path.name, status='complete' if n == h['snaps'] else 'stopped_early', snapshots=n,
               interval_ms=h['interval_ms'],
               spawn_context=dict(slot=s & 0xf, branch='preview' if s & 0x100 else 'record',
                                  s19_condition=bool(s & 0x200), state_491=(s >> 16) & 0xff),
               delay_errors=sorted({hex(struct.unpack_from('<I', x, 4)[0]) for x in snaps} - {'0x0'}))
    ew, sl, of, fb = layout['entry_words'], layout['slots'], len(layout['offsets']), layout['fingerprint_bytes']
    pools = []
    for bid in range(layout['ids']):
        ent = [struct.unpack_from(f'<{ew}I', x, layout['entries_at']+bid*ew*4) for x in snaps]
        if not any(any(e) for e in ent):
            continue
        slots = []
        for k in range(sl):
            for o in range(of):
                at = layout['fingerprints_at'] + ((bid*sl + k)*of + o)*fb
                vals = [x[at:at+fb] for x in snaps]
                if not any(any(v) for v in vals):
                    continue
                ch = [i for i in range(1, n) if vals[i] != vals[i-1]]
                slots.append(dict(slot=k, where=layout['offsets'][o], writes=len(ch), first=ch[0] if ch else None,
                                  last=ch[-1] if ch else None, change_snapshots=ch,
                                  fill_pattern=all(set(v) <= FILL for v in vals if any(v))))
        e0 = ent[0]
        pools.append(dict(id=hex(bid), base=hex(e0[1]), pool_bytes=hex(e0[2]), slot_bytes=hex(e0[3]), count=e0[5],
                          in_use_snapshots=[i for i, e in enumerate(ent) if e[11]],
                          read=bool(slots), live=any(x['writes'] for x in slots), slots=slots))
    out['pools'] = pools
    out['live_ids'] = [p['id'] for p in pools if p['live']]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card', type=Path, required=True)
    p.add_argument('--manifest', type=Path, default=MANIFEST)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    layout = json.loads(a.manifest.read_text(encoding='utf-8'))['log_layout']
    files = sorted(a.card.glob('WH*.BIN'))
    report = dict(schema=1, status='logs_found' if files else 'no_wh_logs', files=[decode(f, layout) for f in files])
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    for f in report['files']:
        print(f['file'], f['status'], f.get('spawn_context'), 'snapshots', f.get('snapshots'), 'live', f.get('live_ids'))
        for pl in f.get('pools', []):
            if pl['read']:
                w = ['s%d/%s:%d' % (x['slot'], x['where'][5:10], x['writes']) + ('F' if x['fill_pattern'] else '')
                     for x in pl['slots']]
                print('  %-5s base %-11s slot %-9s n %-2d in-use %2d  %s' % (
                    pl['id'], pl['base'], pl['slot_bytes'], pl['count'], len(pl['in_use_snapshots']), ' '.join(w)))


if __name__ == '__main__':
    main()
