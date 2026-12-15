"""S80: control build = S79 diagnostics on the working 4K width 4000.

S79 on camera (2026-11-03 r2): before IMP activation both IMPs already have +0x218..+0x224 = 0 at
width 3446; the working 4K30 has nonzero values there during recording. S80 answers whether they are
nonzero BEFORE activation on the working chain. S80 = S79 with every S54->S67 run (width 3446 T1/T2/
row 5, T1 tail 13, buffer stride/size) and every S54->S61 run (width 3328) restored to the S54 bytes,
which equal S70R's. Kept: S70R debugger, S73 FEE3 + T2 override hook, S76 release snapshot, S77/S78
IRQ journal, S79 pre-activation snapshot. Arm with the record's native b (a no-op patch) so the
geometry stays the S57/S70R 4K; the hooks only need the armed gate. Unverified on hardware.
"""
import argparse, binascii, json
from pathlib import Path
import build_z50 as b
import build_open_gate_s71 as s71
import build_open_gate_s75 as s75

SOURCE = b.ROOT/'output/open-gate-s79/EG1630UL.BIN'
EXPECTED = 'ef0446e1198bedafa087f8ec4043c904719f88dbf6d108e254eb24e9ba32ec28'
S70R = s71.SOURCES['s70r']


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Require exact S79')
    s54, s67, s61 = s71.load('s54'), s71.load('s67'), s75.load('s61')
    s70r = s71.load('s70r')
    width_runs = s71.runs(s54, s67) + s75.runs(s54, s61)
    edits = []
    for lo, hi in width_runs:
        if s70r[lo:hi] != s54[lo:hi]:
            raise ValueError(f'S70R differs from S54 at {lo + b.BASE:#x}')
        if source[lo:hi] == s54[lo:hi]:
            continue
        if source[lo:hi] not in (s67[lo:hi], s61[lo:hi]):
            raise ValueError(f'S79 run {lo + b.BASE:#x} holds neither width value; unsafe')
        edits.append(b.Edit(lo, source[lo:hi], s54[lo:hi], f'restore width 4000 run {lo + b.BASE:#x}'))
    body = len(source) - 2
    image, patch = b.apply_patch(source, edits, b'', expected_sha256=EXPECTED, base=b.BASE, capacity=body)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(body) if source[i] != image[i]}
    if changed != allowed:
        raise ValueError('Unexpected binary difference')
    # Outside the appended diagnostics, S80 must equal S70R except the hook sites S73-S79 own.
    diff70 = [i for i in range(len(s70r) - 2) if image[i] != s70r[i]]
    previous = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous); report.update(patch)
    report.update(step='S80', base='S79 EG1630UL', source_path=str(SOURCE), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image), camera_verified=False,
                  open_gate_verified=False, restored_width_runs=len(edits),
                  bytes_differing_from_s70r_in_common_range=len(diff70),
                  purpose='Control: S79 pre-activation IMP snapshot on working width 4000',
                  arm='OVRT with one no-op patch b = native T2 type 8 b (492)',
                  changed_offsets=sorted(set(previous['changed_offsets']) | {hex(b.BASE + i) for i in changed}))
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()): p.error('Output outside workspace')
    if out.exists() or out.with_suffix('.json').exists(): p.error('Refusing overwrite')
    image, report = build(); out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f: f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f: json.dump(report, f, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          restored=report['restored_width_runs'], diff_s70r=report['bytes_differing_from_s70r_in_common_range'])))


if __name__ == '__main__': main()
