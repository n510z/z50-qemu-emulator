"""S86: S85 + FEE2 word reads allowed in the image-pipeline MMIO blocks the firmware itself programs.

Purpose: find, by data, the register block that still expects width 4000 when the IMP runs at 3440 (S85: IMP
config/timing equal to the working 4K, yet frame-done becomes 0x2000). FEE2 checks its address against a
range table whose address is built by `movw r2,#0x3a30; movt r2,#0x11e1` at 0x11e13b42 (only reference).
S86 appends a larger table and re-points those two instructions. Added ranges are whole 64 KiB blocks that
contain constant-address firmware stores (reports/server-research/mmio_flow.jsonl): ISP/IPP 0x2001..0x202c,
codec 0x2402/0x2406/0x2407, 0x250c/0x2528, 0x2a10/0x2a20/0x2aa0..0x2aa3, 0x2b00..0x2b20. Serial/sensor
(0x2c0x), GPIO/timer (0x04xx) and unknown blocks stay excluded. The client reads only addresses the
firmware writes (tools/z50_usb/z50_mmio_scan.py), block by block. FEE0 RAM ranges are unchanged.
Reading a register can have side effects in principle; config registers written by firmware are the
lowest-risk subset. Unverified on hardware.
"""
import argparse, binascii, json, struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from video_profiles_lab import assemble

SOURCE = b.ROOT/'output/open-gate-s85/EG1630US.BIN'
EXPECTED = 'd36de78bf9d7f2df1414e5413174b08bacaebdc98b1f55794afb0273be1503c6'
OLD_TABLE, REF = 0x11e13a30, 0x11e13b42
OLD_RANGES = ((0x10020000, 0x12000000), (0x20060000, 0x20070000), (0x20380000, 0x20400000),
              (0x80000000, 0xc0000000), (0xc0000000, 0xd1000000))
BLOCKS = (0x2001, 0x2002, 0x2004, 0x2007, 0x2010, 0x2014, 0x2016, 0x2017, 0x2019, 0x201a, 0x201d, 0x2020,
          0x202c, 0x2402, 0x2406, 0x2407, 0x250c, 0x2528, 0x2a10, 0x2a20, 0x2aa0, 0x2aa2, 0x2aa3,
          0x2b00, 0x2b10, 0x2b20)
NEW_RANGES = OLD_RANGES + tuple((blk << 16, (blk + 1) << 16) for blk in BLOCKS)


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Require exact S85')
    old = dbg.ranges_bytes(OLD_RANGES)
    if source[OLD_TABLE-b.BASE:OLD_TABLE-b.BASE+len(old)] != old:
        raise ValueError('Unexpected FEE2 range table')
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    ins = list(cs.disasm(source[REF-b.BASE:REF-b.BASE+8], REF))
    if [(i.mnemonic, i.op_str) for i in ins] != [('movw', 'r2, #0x3a30'), ('movt', 'r2, #0x11e1')]:
        raise ValueError(f'Unexpected table reference: {[(i.mnemonic, i.op_str) for i in ins]}')
    body = source[:-2]; at = (b.BASE+len(body)+3) & ~3
    table = dbg.ranges_bytes(NEW_RANGES)
    append = bytes(at-b.BASE-len(body)) + dbg.pad4(table)
    new_ref = assemble(f'movw r2,#{at & 0xffff};movt r2,#{at >> 16}', REF)
    if len(new_ref) != 8:
        raise ValueError('Reference must stay 8 bytes')
    edits = [b.Edit(REF-b.BASE, source[REF-b.BASE:REF-b.BASE+8], new_ref, 'FEE2 range table -> extended')]
    image, patch = b.apply_patch(source, edits, append, expected_sha256=EXPECTED, base=b.BASE,
                                 capacity=len(body)+len(append))
    allowed = {e.offset+i for e in edits for i in range(8)}
    changed = {i for i in range(len(body)) if body[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    previous = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous); report.update(patch)
    report.update(step='S86', base='S85 EG1630US', source_path=str(SOURCE), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image), camera_verified=False,
                  open_gate_verified=False, word_ranges=[[hex(lo), hex(hi)] for lo, hi in NEW_RANGES],
                  debug_layout=dict(previous['debug_layout'], s86_word_ranges=hex(at)),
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
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image), ranges=len(NEW_RANGES))))


if __name__ == '__main__': main()
