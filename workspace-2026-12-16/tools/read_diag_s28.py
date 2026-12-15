# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S28-diag WS<s>.BIN time series (layout in output/diag-s28/EG1630SX.json).

For each 32-byte fingerprint (0x1b/0x20, slot 0/1, three offsets) the sample
indices where its bytes changed give the real write cadence of that slot and
the time it stopped. Pool words 9/10/11 show in-use descriptors over time.
Windows (16 KiB, middle of both 0x1b slots, samples 30 and 90) get row-stride
candidates and PNG previews at 1392 and 1872.
"""
import argparse
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image

from read_diag_s26 import stride_of

MANIFEST = Path(__file__).resolve().parents[1]/'output/diag-s28/EG1630SX.json'


S28_KEYS = ('magic', 'stacd', 'samples', 'interval_ms', 'record_bytes', 'flags', 'base_1b', 'slot_1b',
            'base_20', 'slot_20', 'window_sample0', 'window_sample1', 'window_bytes', 'completed', 'total_bytes')


def header(raw, layout=None):
    # S28 manifests list human labels; S29 lists the keys themselves.
    keys = layout['header_words'] if layout and 'stacd_bits' in layout else S28_KEYS
    return dict(zip(keys, struct.unpack_from(f'<{len(keys)}I', raw)))


def runs(changes, interval):
    if len(changes) < 2:
        return None
    gaps = np.diff(changes)
    return dict(median_gap_samples=float(np.median(gaps)), median_gap_ms=float(np.median(gaps))*interval)


def decode(path, layout, out_dir=None):
    raw = path.read_bytes()
    if raw[:4] == b'WLSF':
        h = struct.unpack_from('<3I', raw)
        return dict(file=path.name, status='malloc_failed', stacd=h[1], requested=h[2])
    if raw[:4] != b'WLS3' or len(raw) < 0x40:
        return dict(file=path.name, status='invalid', bytes=len(raw))
    h = header(raw, layout)
    if len(raw) != layout['total_bytes'] or h['total_bytes'] != layout['total_bytes']:
        return dict(file=path.name, status='truncated', bytes=len(raw), expected=layout['total_bytes'])
    R, iv = layout['record_bytes'], h['interval_ms']
    at = layout['header_bytes']
    # The header word 'completed' is stored last; S28 hardware WSC files kept a
    # stale 0 there (cache line not written back before the card DMA) while all
    # records were present. Count records whose index field matches instead.
    present = 0
    while present < h['samples'] and struct.unpack_from('<I', raw, at+present*R)[0] == present:
        present += 1
    n = max(h['completed'], present) if h['completed'] <= h['samples'] else present
    recs = [raw[at+i*R:at+(i+1)*R] for i in range(n)]
    t0 = layout['first_delay_ms']
    result = dict(file=path.name, status='complete' if n == h['samples'] else 'stopped_early',
                  header={k: (hex(v) if k.startswith(('base', 'slot', 'magic')) else v) for k, v in h.items()},
                  completed_word_stale=h['completed'] != n,
                  time_ms='sample i ~ %d + i*(%d ms + sampling cost)' % (t0, iv))
    if 'stacd_bits' in layout:
        s = h['stacd']
        result['spawn_context'] = dict(slot=s & 0xf, branch='preview' if s & 0x100 else 'record',
                                       s19_condition=bool(s & 0x200), size_code=(s >> 16) & 0xff)
    bad = [i for i, r in enumerate(recs) if struct.unpack_from('<I', r)[0] != i]
    result['index_mismatch'] = bad[:10]
    result['delay_errors'] = sorted({hex(struct.unpack_from('<I', r, 4)[0]) for r in recs} - {'0x0'})
    pools = {}
    words = layout.get('pool_words', list(range(5, 13)))
    for j, bid in enumerate(layout['pool_ids']):
        series = [struct.unpack_from(f'<{len(words)}I', r, layout['pool_words_at']+j*4*len(words)) for r in recs]
        # word 9/10 in-use descriptor pointers, 11 in-use count
        inuse = [s[words.index(11)] for s in series]
        ptrs = [(s[words.index(9)], s[words.index(10)]) for s in series]
        changes = [i for i in range(1, n) if ptrs[i] != ptrs[i-1]]
        pools[bid] = dict(in_use_count_values=sorted(set(inuse)), in_use_first=inuse[:1], in_use_last=inuse[-1:],
                          pointer_changes=len(changes), first_pointer_changes=changes[:20],
                          last_pointer_change=changes[-1] if changes else None)
    result['pools'] = pools
    descs = []
    db = layout['descriptor_bytes']
    for k in (0, 1):
        rows = [r[layout['descriptors_at']+k*db:layout['descriptors_at']+(k+1)*db] for r in recs]
        uniq = []
        for i, d in enumerate(rows):
            if d != bytes(db) and (not uniq or uniq[-1]['raw'] != d.hex()):
                uniq.append(dict(first_sample=i, stride=struct.unpack_from('<H', d, 0x1a)[0],
                                 size=list(struct.unpack_from('<2H', d, 0x1e)),
                                 base=hex(struct.unpack_from('<I', d, 0x2c)[0]), raw=d.hex()))
        descs.append(dict(word=9+k, distinct=len(uniq), first=[{x: y for x, y in u.items() if x != 'raw'} for u in uniq[:12]]))
    result['descriptors_1b'] = descs
    fps = []
    for f, name in enumerate(layout['fingerprint_order']):
        at = layout['fingerprints_at']+f*layout['fingerprint_bytes']
        vals = [r[at:at+layout['fingerprint_bytes']] for r in recs]
        changes = [i for i in range(1, n) if vals[i] != vals[i-1]]
        fps.append(dict(name=name, zero=all(v == bytes(len(v)) for v in vals), changes=len(changes),
                        change_samples=changes[:64], last_change=changes[-1] if changes else None,
                        cadence=runs(changes, iv)))
    result['fingerprints'] = fps
    wins = []
    for w, sample in enumerate(layout['window_samples']):
        for k in (0, 1):
            at = layout['windows_at']+(w*2+k)*layout['window_bytes']
            buf = raw[at:at+layout['window_bytes']]
            a = np.frombuffer(buf, np.uint8)
            item = dict(sample=sample, slot=k, mean=round(float(a.mean()), 1), std=round(float(a.std()), 1),
                        zero=not a.any(), stride=stride_of(buf) if a.any() else None)
            if out_dir is not None and a.any():
                for st in (1392, 1872):
                    rows = len(a)//st
                    Image.fromarray(a[:rows*st].reshape(rows, st)).save(out_dir/f'{path.stem}_w{w}_slot{k}_s{st}.png')
            wins.append(item)
    wb = layout['window_bytes']
    for w in range(1, len(layout['window_samples'])):
        for k in (0, 1):
            a0 = raw[layout['windows_at']+((w-1)*2+k)*wb:][:wb]
            a1 = raw[layout['windows_at']+(w*2+k)*wb:][:wb]
            if a0.count(0) != wb:
                wins[w*2+k]['changed_since_sample%d' % layout['window_samples'][w-1]] = int(np.count_nonzero(
                    np.frombuffer(a0, np.uint8) != np.frombuffer(a1, np.uint8)))
    result['windows'] = wins
    result['interpretation'] = ('Fingerprint changes measure when bytes changed, sampled about every interval; '
                                'not synchronised with frame-done. No change after a sample = writes stopped there '
                                'or cached/unchanged scene; native clean+invalidate preceded every read.')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card', type=Path, required=True)
    p.add_argument('--manifest', type=Path, default=MANIFEST)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    layout = json.loads(a.manifest.read_text(encoding='utf-8'))['log_layout']
    a.output.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(a.card.glob('WS*.BIN'))
    report = dict(schema=1, status='logs_found' if files else 'no_ws_logs',
                  files=[decode(f, layout, a.output.parent) for f in files])
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    for f in report['files']:
        print(f['file'], f['status'])
        for fp in f.get('fingerprints', []):
            print('  %-24s changes %3d last %s cadence %s' % (fp['name'], fp['changes'], fp['last_change'], fp['cadence']))
        for bid, pl in f.get('pools', {}).items():
            print('  pool', bid, 'in-use', pl['in_use_count_values'], 'ptr changes', pl['pointer_changes'], 'last', pl['last_pointer_change'])
        for w in f.get('windows', []):
            print('  window', w)


if __name__ == '__main__':
    main()
