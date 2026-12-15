"""Compare full IMP0/IMP1 register blocks: working S80 record vs S79 failure (S76 release copy).

Inputs are files only. S80 blocks are FEE2 word reads ~0.3-2.9 s after start (not atomic);
S79 blocks are copied by firmware at the dual-job release (error path). Different moments:
the table lists candidates, not causes.
"""
import argparse, json, struct
from pathlib import Path

SNAP_IMP0, SNAP_IMP1 = 0x1a0, 0x5a0   # build_open_gate_s76.py layout


def words(data):
    return struct.unpack('<256I', data[:0x400])


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--working', type=Path, required=True, help='S80 capture folder (early-diag-imp0/1.bin)')
    p.add_argument('--failing', type=Path, required=True, help='S79 capture folder (irq-before-stop-release_snapshot.bin)')
    p.add_argument('--historic', type=Path, help='optional s70r-4k30-record-full folder (rec0-2s-imp0/1.bin)')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    snap = (a.failing/'irq-before-stop-release_snapshot.bin').read_bytes()
    sources = {'s80': {u: words((a.working/f'early-diag-imp{u}.bin').read_bytes()) for u in (0, 1)},
               's79_release': {0: words(snap[SNAP_IMP0:SNAP_IMP0+0x400]), 1: words(snap[SNAP_IMP1:SNAP_IMP1+0x400])}}
    if a.historic:
        sources['s70r_4k30'] = {u: words((a.historic/f'rec0-2s-imp{u}.bin').read_bytes()) for u in (0, 1)}
    rows = []
    for unit in (0, 1):
        for i in range(256):
            vals = {k: v[unit][i] for k, v in sources.items()}
            if len(set(vals.values())) > 1:
                rows.append(dict(unit=unit, offset=hex(i*4), **{k: hex(v) for k, v in vals.items()}))
    summary = dict(kind='imp_block_comparison', atomic=False, causal=False,
                   working=str(a.working), failing=str(a.failing), historic=str(a.historic) if a.historic else None,
                   differing_words=len(rows), rows=rows)
    a.output.write_text(json.dumps(summary, indent=1), encoding='utf8')
    for r in rows:
        print(r)
    print('differing words', len(rows))


if __name__ == '__main__':
    main()
