"""S85: S84 + IMP tile count as a live USB parameter.

S82/S84 hardware: at widths 3446/3440 each IMP runs 2 tile columns, all end with 0x8 by resizer line ~2128,
then the frame sync gives 0x2000; in the working 4000 each IMP runs 3 columns and the last one ends exactly
at the sync (0xa). S72's 6-tile test was invalid (b = 492 stalled the resizer before the IMP ran), so 6 tiles
with a valid b were never tried. The tile split 0x100bc20a(desc{type,..,+4 W}, dual, out) has no PC-relative
loads; S85 re-implements it in appended code and, while P = 'PRM1' with flag 0x10 and the split width equals
P+0x2a, uses n = P+0x28 instead of the computed count (hits at P+0x2c). Other widths (preview, FHD) and the
unarmed case run the identical original arithmetic. Unverified on hardware.
"""
import argparse, binascii, json, struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s84 as s84
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s84/EG1630UR.BIN'
EXPECTED = '1e0517af28b19eb8be76aec1551fabe317fab191f1a052d58b46ebaca6bf35ab'
SPLIT = 0x100bc20a
SPLIT_LEN = 0xa4                     # 0x100bc20a..0x100bc2ad
FLAG_TILES = 0x10
OFF_TILES, OFF_TILE_W, OFF_HIT = 0x28, 0x2a, 0x2c


def sdiv(rd, rn, rm):
    """Thumb-2 SDIV T1 (keystone's default Thumb target lacks the divide extension)."""
    return f'.short {0xfb90 | rn:#x};.short {0xf0f0 | rd << 8 | rm:#x};'


def split_code(at):
    return assemble(f'''
        push {{r4,r5,r6,r7,lr}};
        ldrh r4,[r0,#4];
        movw r6,#0x400;
        cmp r4,r6;bhi w21a;
        movs r3,#1;b w23c;
        w21a:cmp.w r4,#0x7b0;mov.w r3,#2;ble w23c;
        subw r3,r4,#0x401;movw r5,#0x3b0;{sdiv(3, 3, 5)}add.w r3,r3,#2;
        cbz r1,w23c;
        adds r3,r3,#1;bic r3,r3,#1;
        w23c:
        {constant('r5', s84.P)}ldr r7,[r5];{constant('r12', s84.P_MAGIC)}cmp r7,r12;bne orig;
        ldr r7,[r5,#4];tst r7,#{FLAG_TILES};beq orig;
        ldrh r7,[r5,#{OFF_TILE_W}];cmp r7,r4;bne orig;
        ldrh r3,[r5,#{OFF_TILES}];ldr r7,[r5,#{OFF_HIT}];adds r7,#1;str r7,[r5,#{OFF_HIT}];
        orig:
        ldrb r0,[r0];cmp r0,#2;beq w27c;
        movs r1,#0x40;
        w244:add.w r5,r3,r3,lsl #2;movs r0,#0;add.w r5,r4,r5,lsl #4;sub.w r5,r5,#0x50;
        {sdiv(5, 5, 3)}cmp r3,#2;{sdiv(5, 5, 1)}mul r5,r5,r1;ble w26a;
        adds r0,r5,r1;cmp r0,r6;ble w26a;mov r0,r5;
        w26a:subs r6,r3,#2;rsb.w r7,r0,#0x50;cmp r3,#2;mla r6,r7,r6,r4;ble w280;
        adds r4,r5,r1;b w294;
        w27c:movs r1,#0x20;b w244;
        w280:add.w r4,r6,#0x50;add.w r4,r4,r4,lsr #31;add.w r4,r1,r4,asr #1;subs r4,r4,#1;
        {sdiv(4, 4, 1)}muls r4,r1,r4;
        w294:strh r4,[r2];subs r1,r6,r4;strh r0,[r2,#2];adds r1,#0x50;strh r1,[r2,#4];
        cmp r3,#1;beq w2aa;movs r0,#0x28;
        w2a4:strh r0,[r2,#6];strb r3,[r2,#8];pop {{r4,r5,r6,r7,pc}};
        w2aa:movs r0,#0;b w2a4;''', at)


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Require exact S84')
    if source[SPLIT-b.BASE:SPLIT-b.BASE+4].hex() != 'f0b58488':
        raise ValueError('Unexpected tile split prologue')
    previous = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    body = source[:-2]; at = (b.BASE+len(body)+3) & ~3
    code = dbg.pad4(split_code(at))
    append = bytes(at-b.BASE-len(body)) + code
    edits = [s84.hook_bytes(source, SPLIT, 10, at)]
    image, patch = b.apply_patch(source, edits, append, expected_sha256=EXPECTED, base=b.BASE,
                                 capacity=len(body)+len(append))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if body[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    report = dict(previous); report.update(patch)
    lp = dict(previous['live_params'])
    lp['flags'] = dict(lp['flags'], tiles=FLAG_TILES)
    lp['offsets'] = dict(lp['offsets'], tiles=hex(OFF_TILES), tile_width=hex(OFF_TILE_W), hit_tiles=hex(OFF_HIT))
    report.update(step='S85', base='S84 EG1630UR', source_path=str(SOURCE), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image), camera_verified=False,
                  open_gate_verified=False, live_params=lp,
                  debug_layout=dict(previous['debug_layout'], s85_split=hex(at)),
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
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image))))


if __name__ == '__main__': main()
