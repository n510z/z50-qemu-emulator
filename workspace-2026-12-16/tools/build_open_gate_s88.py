"""S88: S87 + the IMP output rectangle as a live USB parameter.

Camera 2026-11-04: IMP +0x40c = 0x0f8c000a (x 10, width 3980) stays stock at IMP input width 3968, so the output
is wider than the input. 0x10111910 writes +0x400 (y, height) and +0x40c from table 0x11369494 via buffer 0x1b.
S88 hooks the tail of 0x10111910 (0x1011192c): while P = 'PRM1' with flag 0x40, the stock 4K value 0x0f8c000a is
replaced by the word P+0x34 (hits P+0x38). Other values and the unarmed case write the stock word.
Unverified on hardware.
"""
import argparse, binascii, json, struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s84 as s84
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s87/EG1630UU.BIN'
EXPECTED = 'bfc9cb0943f24f74bd5e8514a538f49223b3a9ffeff2a553fdfc14c0e69c71f0'
FN, SITE, HELPER, REG = 0x10111910, 0x1011192c, 0x1020673c, 0x2038040c
STOCK_RECT, FLAG_RECT, OFF_RECT, OFF_HIT = 0x0f8c000a, 0x40, 0x34, 0x38


def tail_code(at):
    return assemble(f'''
        {constant('r12', HELPER | 1)}blx r12;
        {s84.armed_check(FLAG_RECT, 'out')}
        {constant('r3', STOCK_RECT)}cmp r0,r3;bne out;
        ldr r0,[r1,#{OFF_RECT}];{s84.bump(OFF_HIT)}
        out:{constant('r2', REG)}ldrb r1,[r4,#4];lsls r1,r1,#18;str r0,[r2,r1];pop {{r4,r5,r6,pc}};''', at)


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Require exact S87')
    if source[FN-b.BASE:FN-b.BASE+4].hex() != '70b50446':
        raise ValueError('Unexpected 0x10111910 prologue')
    if source[0x1011193a-b.BASE:0x1011193a-b.BASE+2].hex() != '70bd':
        raise ValueError('Unexpected 0x10111910 tail')
    previous = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    body = source[:-2]; at = (b.BASE+len(body)+3) & ~3
    append = bytes(at-b.BASE-len(body)) + dbg.pad4(tail_code(at))
    edits = [s84.hook_bytes(source, SITE, 8, at)]
    image, patch = b.apply_patch(source, edits, append, expected_sha256=EXPECTED, base=b.BASE,
                                 capacity=len(body)+len(append))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if body[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    report = dict(previous); report.update(patch)
    lp = dict(previous['live_params'])
    lp['flags'] = dict(lp['flags'], imp_rect=FLAG_RECT)
    lp['offsets'] = dict(lp['offsets'], imp_rect=hex(OFF_RECT), hit_imp_rect=hex(OFF_HIT))
    report.update(step='S88', base='S87 EG1630UU', source_path=str(SOURCE), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image), camera_verified=False,
                  open_gate_verified=False, live_params=lp,
                  debug_layout=dict(previous['debug_layout'], s88_tail=hex(at)),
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
