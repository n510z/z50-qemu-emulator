"""S87: S86 + the 0x2020 unit's width record as a live USB parameter.

S86 on camera: unit 0x2020 reads the resizer frames; its stride (0x20202044) follows the frame descriptor but
its width 0x20202048 stays 4000 at resizer width 3440, because FUN_100bb0cc takes it from FUN_100bb344 =
table 0x11304ec8 + index*0x1c, field +0x18; FUN_100baed4 selects index 2 for 4K record. That EG table was
never edited in S63-S86. S87 hooks 0x100bb344: the function is re-implemented in appended code and, while
P = 'PRM1' with flag 0x20, record 2 (0x11304f00) is replaced by the RAM copy at P+0x420 (hits P+0x30).
Other records and the unarmed case return the stock pointer. Unverified on hardware.
"""
import argparse, binascii, json, struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s84 as s84
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s86/EG1630UT.BIN'
EXPECTED = 'e4644e7ddcb05be9d1f9d3f9f8dc0b4276ed05ba845aff5dac644eb5339c9918'
FN, SELECT, TABLE, STOCK_REC = 0x100bb344, 0x100baed4, 0x11304ec8, 0x11304f00
REC_LEN, FLAG_UNIT, OFF_REC, OFF_HIT = 0x1c, 0x20, 0x420, 0x30


def fn_code(at):
    return assemble(f'''
        push {{r3,r12,lr}};
        ldrd r1,r0,[r0,#0x28];
        {constant('r12', SELECT | 1)}blx r12;
        {constant('r1', TABLE)}rsb r0,r0,r0,lsl #3;add.w r0,r1,r0,lsl #2;
        {s84.armed_check(FLAG_UNIT, 'out')}
        {constant('r3', STOCK_REC)}cmp r0,r3;bne out;
        addw r0,r1,#{OFF_REC};{s84.bump(OFF_HIT)}
        out:pop {{r3,r12,pc}};''', at)


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Require exact S86')
    if source[FN-b.BASE:FN-b.BASE+6].hex() != '00b5d0e90a10':
        raise ValueError('Unexpected 0x100bb344 prologue')
    if struct.unpack_from('<I', source, 0x100bb360-b.BASE)[0] != TABLE and \
            TABLE.to_bytes(4, 'little') not in source[0x100bb35c-b.BASE:0x100bb364-b.BASE]:
        raise ValueError('Table literal not found')
    previous = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    body = source[:-2]; at = (b.BASE+len(body)+3) & ~3
    append = bytes(at-b.BASE-len(body)) + dbg.pad4(fn_code(at))
    edits = [s84.hook_bytes(source, FN, 8, at)]
    image, patch = b.apply_patch(source, edits, append, expected_sha256=EXPECTED, base=b.BASE,
                                 capacity=len(body)+len(append))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if body[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    report = dict(previous); report.update(patch)
    lp = dict(previous['live_params'])
    lp['flags'] = dict(lp['flags'], unit_2020=FLAG_UNIT)
    lp['offsets'] = dict(lp['offsets'], unit_record=hex(OFF_REC), hit_unit=hex(OFF_HIT))
    report.update(step='S87', base='S86 EG1630UT', source_path=str(SOURCE), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image), camera_verified=False,
                  open_gate_verified=False, live_params=lp,
                  debug_layout=dict(previous['debug_layout'], s87_fn=hex(at)),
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
