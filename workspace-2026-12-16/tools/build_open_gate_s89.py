"""S89: S88 + the quarter/eighth-scale 4K record buffers as a live USB parameter.

Camera 2026-11-04: command list 0xc920b200 of unit 0x20203000 keeps level 0 = 1000x567 at resizer width 3968. It is
built from buffers 0x22 / 0x24, whose sizes come from EG tables 0x113690e8 (1000x567) and 0x11369160 (500x284) in
FUN_10125aa4 / FUN_10125dda. While P = 'PRM1' with flag 0x80, width 1000 from those tables is replaced by P+0x3c low
halfword and, in FUN_10125dda, width 500 by its high halfword (hits P+0x40). Heights stay. Line pitch is computed by
the builders from the width. Other table values and the unarmed case are stock. Unverified on hardware.
"""
import argparse, binascii, json, struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s84 as s84
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s88/EG1630UV.BIN'
EXPECTED = 'ac528ea409740648b3a8b2862d16f103dece866c8b21202c06f5f1fc4cabab93'
SITE_22, BACK_22, SITE_24, BACK_24 = 0x10125b0c, 0x10125b14, 0x10125e9e, 0x10125ea8
TABLE_22, TABLE_24 = 0x113690e8, 0x11369160
STOCK_W, FLAG_QUARTER, OFF_WIDTHS, OFF_HIT = 1000, 0x80, 0x3c, 0x40


def code_22(at):
    return assemble(f'''
        push {{r2}};
        {s84.armed_check(FLAG_QUARTER, 'stock')}
        ldr r2,[sp];ldrh r2,[r2];movw r3,#{STOCK_W};cmp r2,r3;bne stock;
        ldrh r3,[r1,#{OFF_WIDTHS}];{s84.bump(OFF_HIT)}
        strh r3,[r0,#2];b done;
        stock:ldr r2,[sp];ldrh r1,[r2];strh r1,[r0,#2];
        done:pop {{r2}};ldrh r1,[r2,#2];movs r7,#2;
        {constant('r12', BACK_22 | 1)}bx r12;''', at)


def code_24(at):
    return assemble(f'''
        {s84.armed_check(FLAG_QUARTER, 'stock')}
        ldrh r2,[r7];movw r3,#{STOCK_W};cmp r2,r3;bne stock;
        {s84.bump(OFF_HIT)}
        ldrh r2,[r1,#{OFF_WIDTHS}];ldrh r3,[r1,#{OFF_WIDTHS+2}];
        strh r2,[r4,#0x1e];ldrh r1,[r7,#2];strh r1,[r4,#0x20];mov r1,r3;b back;
        stock:ldrh r1,[r7];strh r1,[r4,#0x1e];ldrh r1,[r7,#2];strh r1,[r4,#0x20];ldrh r1,[r6];
        back:{constant('r12', BACK_24 | 1)}bx r12;''', at)


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Require exact S88')
    if source[SITE_22-b.BASE:SITE_22-b.BASE+8].hex() != '1188418051880227':
        raise ValueError('Unexpected 0x10125b0c bytes')
    if source[SITE_24-b.BASE:SITE_24-b.BASE+10].hex() != '3988e183798821843188':
        raise ValueError('Unexpected 0x10125e9e bytes')
    if struct.unpack_from('<4H', source, TABLE_22-b.BASE) != (1000, 567, 1000, 567) or \
            struct.unpack_from('<4H', source, TABLE_24-b.BASE) != (500, 284, 500, 284):
        raise ValueError('Unexpected tables')
    previous = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    body = source[:-2]; at = (b.BASE+len(body)+3) & ~3
    first = dbg.pad4(code_22(at)); second_at = at+len(first)
    append = bytes(at-b.BASE-len(body)) + first + dbg.pad4(code_24(second_at))
    edits = [s84.hook_bytes(source, SITE_22, 8, at), s84.hook_bytes(source, SITE_24, 10, second_at)]
    image, patch = b.apply_patch(source, edits, append, expected_sha256=EXPECTED, base=b.BASE,
                                 capacity=len(body)+len(append))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if body[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    report = dict(previous); report.update(patch)
    lp = dict(previous['live_params'])
    lp['flags'] = dict(lp['flags'], quarter_buffers=FLAG_QUARTER)
    lp['offsets'] = dict(lp['offsets'], quarter_widths=hex(OFF_WIDTHS), hit_quarter=hex(OFF_HIT))
    report.update(step='S89', base='S88 EG1630UV', source_path=str(SOURCE), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image), camera_verified=False,
                  open_gate_verified=False, live_params=lp,
                  debug_layout=dict(previous['debug_layout'], s89_22=hex(at), s89_24=hex(second_at)),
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
