"""S83: S82 with the 4K resizer output width 3440 (16 x 215) instead of 3446.

S82 on camera: at width 3446 every IMP tile column ends with the normal 0x8, but at the frame sync the
frame-done 0x2 is replaced by 0x2000 (+0xa4 = 2). Hypothesis under test: a width that is not a multiple
of 16 (3446; net output columns 888/848/848/862) leaves the IMP frame incomplete. 3440 keeps the S54 13/8
horizontal filter (3440 * 13/8 = 5590 <= 5600 input columns). Every 3446-derived value S67 introduced is
re-derived for 3440: buffer stride (W*3/2+15)&~15 = 5168, frame size 5168*2268 = 0xb2d940, T1 out W (+0x170),
T2 out W (+0x1a), ISP row 5 widths. Dual IMP tiles are computed natively from the width (0x100bc20a).
The vertical b is NOT changed in EG: the live FEE3 override sets it (3446 needed 738; estimate ~741).
Everything else (S82 wide journal, S81 single flag, S79/S76 snapshots, S61 width 3328 downstream) as S82.
Unverified on hardware.
"""
import argparse, binascii, json, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
import build_z50 as b
from video_profiles_lab import assemble

SOURCE = b.ROOT/'output/open-gate-s82/EG1630UO.BIN'
EXPECTED = '570566eaee26a4e86bfefd6bb2dfdefb6e44704b17863ef34b02f4f01d25ee9d'
WIDTH, OLD_WIDTH = 3440, 3446
STRIDE, OLD_STRIDE = (WIDTH*3//2+15) & ~15, 5184
FRAME, OLD_FRAME = STRIDE*2268, 0xb36700
MOVW = {0x101245da: ('r2', OLD_STRIDE, STRIDE), 0x101245de: ('r1', OLD_WIDTH, WIDTH)}
LITERAL = 0x101247ac
HALFWORDS = {0x1136d2bc: 'T1 +0x170 out W', 0x1136e0e2: 'T2 +0x1a out W',
             0x11e07e64: 'ISP row 5 W', 0x11e07e74: 'ISP row 5 crop W', 0x11e07e7c: 'ISP row 5 out W'}


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Require exact S82')
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    edits = []
    for at, (reg, old, new) in MOVW.items():
        ins = next(cs.disasm(source[at-b.BASE:at-b.BASE+4], at))
        if ins.mnemonic != 'movw' or ins.op_str != f'{reg}, #{old:#x}':
            raise ValueError(f'Unexpected instruction at {at:#x}: {ins.mnemonic} {ins.op_str}')
        code = assemble(f'movw {reg},#{new}', at)
        if len(code) != 4:
            raise ValueError('movw must stay 4 bytes')
        edits.append(b.Edit(at-b.BASE, source[at-b.BASE:at-b.BASE+4], code, f'{reg} {old} -> {new}'))
    if struct.unpack_from('<I', source, LITERAL-b.BASE)[0] != OLD_FRAME:
        raise ValueError('Unexpected frame-size literal')
    edits.append(b.Edit(LITERAL-b.BASE, struct.pack('<I', OLD_FRAME), struct.pack('<I', FRAME), 'frame size'))
    for at, what in HALFWORDS.items():
        if struct.unpack_from('<H', source, at-b.BASE)[0] != OLD_WIDTH:
            raise ValueError(f'{what} at {at:#x} is not {OLD_WIDTH}')
        edits.append(b.Edit(at-b.BASE, struct.pack('<H', OLD_WIDTH), struct.pack('<H', WIDTH), what))
    body = len(source)-2
    image, patch = b.apply_patch(source, edits, b'', expected_sha256=EXPECTED, base=b.BASE, capacity=body)
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(body) if source[i] != image[i]}
    if not changed <= allowed or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    previous = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous); report.update(patch)
    report.update(step='S83', base='S82 EG1630UO', source_path=str(SOURCE), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image), camera_verified=False,
                  open_gate_verified=False, width=WIDTH, stride=STRIDE, frame_size=hex(FRAME),
                  vertical_b='live FEE3 override (estimate 741)',
                  changed_offsets=sorted(set(previous['changed_offsets']) | {hex(b.BASE+i) for i in changed}))
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()): p.error('Output outside workspace')
    if out.exists() or out.with_suffix('.json').exists(): p.error('Refusing overwrite')
    image, report = build(); out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f: f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f: json.dump(report, f, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image), stride=STRIDE, frame=hex(FRAME))))


if __name__ == '__main__': main()
