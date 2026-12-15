# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S30-diag WG<k><z>.BIN: frame-buffer pool table over ~20 s.

Per id: snapshots with in-use descriptors (word 11), distinct in-use
descriptor pointers and bases/stride/size, and whether the fingerprinted
memory (desc base +0, +0x10000) changed between consecutive snapshots.
'live' = memory changed between snapshots, i.e. something wrote there.
Fill pattern 0xAA/0x55 (seen in S29 0x1b) is reported as 'fill'.
"""
import argparse
import json
from pathlib import Path
import struct

MANIFEST = Path(__file__).resolve().parents[1]/'output/diag-s30/EG1630SZ.json'


def fill(b):
    return bool(b) and set(b) <= {0xaa, 0x55, 0x8a, 0xa8, 0x5d, 0x45, 0xea, 0xae, 0xd5}


def decode(path, layout):
    raw = path.read_bytes()
    if raw[:4] == b'WLSF':
        return dict(file=path.name, status='malloc_failed', stacd=hex(struct.unpack_from('<I', raw, 4)[0]))
    if raw[:4] != b'WLS4' or len(raw) != layout['total_bytes']:
        return dict(file=path.name, status='invalid_or_truncated', bytes=len(raw))
    h = dict(zip(layout['header_words'], struct.unpack_from('<8I', raw)))
    S, ids = layout['snap_bytes'], layout['ids']
    present = 0
    while present < h['snaps'] and struct.unpack_from('<I', raw, 0x40+present*S)[0] == present:
        present += 1
    snaps = [raw[0x40+i*S:0x40+(i+1)*S] for i in range(present)]
    s = h['stacd']
    out = dict(file=path.name, status='complete' if present == h['snaps'] else 'stopped_early', snapshots=present,
               spawn_context=dict(slot=s & 0xf, branch='preview' if s & 0x100 else 'record',
                                  s19_condition=bool(s & 0x200), size_code=(s >> 16) & 0xff,
                                  size='1080p' if (s >> 16) & 0xff == 1 else '4K' if (s >> 16) & 0xff == 2 else '?'),
               delay_errors=sorted({hex(struct.unpack_from('<I', x, 4)[0]) for x in snaps} - {'0x0'}))
    ew, db, fb, nfo = layout['entry_words'], layout['descriptor_bytes'], layout['fingerprint_bytes'], len(layout['fingerprint_offsets'])
    rows, timeline = [], []
    for i in range(present):
        timeline.append(dict(snapshot=i, in_use=[], live=[]))
    for bid in range(ids):
        ent = [struct.unpack_from(f'<{ew}I', x, layout['entries_at']+bid*ew*4) for x in snaps]
        if not any(any(e) for e in ent):
            continue
        inuse = [e[11] for e in ent]
        ptrs = [(e[9], e[10]) for e in ent]
        descs, fps = [], []
        for x in snaps:
            d = [x[layout['descriptors_at']+(bid*2+k)*db:][:db] for k in (0, 1)]
            descs.append([(hex(struct.unpack_from('<I', q, 0x2c)[0]), struct.unpack_from('<H', q, 0x1a)[0],
                           struct.unpack_from('<2H', q, 0x1e)) if any(q) else None for q in d])
            fps.append(x[layout['fingerprints_at']+bid*2*nfo*fb:][:2*nfo*fb])
        live = [i for i in range(1, present) if fps[i] != fps[i-1] and any(fps[i]) and any(fps[i-1])]
        for i in range(present):
            if inuse[i]:
                timeline[i]['in_use'].append(hex(bid))
            if i in live:
                timeline[i]['live'].append(hex(bid))
        bases = sorted({d[0] for ds in descs for d in ds if d})
        rows.append(dict(id=hex(bid), pool_base=hex(ent[0][1]), pool_bytes=hex(ent[0][2]), slot_bytes=hex(ent[0][3]),
                         slots=ent[0][5], in_use_snapshots=[i for i, v in enumerate(inuse) if v],
                         in_use_values=sorted(set(inuse)), pointer_changes=sum(ptrs[i] != ptrs[i-1] for i in range(1, present)),
                         descriptor_bases=bases[:12],
                         descriptor_shapes=sorted({(d[1], d[2]) for ds in descs for d in ds if d}),
                         fingerprinted=any(any(f) for f in fps), fill_pattern=any(fill(f) for f in fps),
                         live_snapshots=live))
    out['ids'] = rows
    out['timeline'] = timeline
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card', type=Path, required=True)
    p.add_argument('--manifest', type=Path, default=MANIFEST)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    layout = json.loads(a.manifest.read_text(encoding='utf-8'))['log_layout']
    files = sorted(a.card.glob('WG*.BIN'))
    report = dict(schema=1, status='logs_found' if files else 'no_wg_logs', files=[decode(f, layout) for f in files])
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
    for f in report['files']:
        print(f['file'], f['status'], f.get('spawn_context'), 'snapshots', f.get('snapshots'))
        for r in f.get('ids', []):
            if r['in_use_snapshots'] or r['live_snapshots']:
                print('  id %-5s base %-11s in-use %s live %s shapes %s' % (
                    r['id'], r['pool_base'], r['in_use_snapshots'], r['live_snapshots'], r['descriptor_shapes'][:3]))


if __name__ == '__main__':
    main()
