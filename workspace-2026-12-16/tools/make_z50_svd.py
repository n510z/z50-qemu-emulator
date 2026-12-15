# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a research CMSIS-SVD for the Nikon Z50 (EXPEED 6, EG C2.60).

Every register below comes from a measured source: live USB dumps (S70R/S71/
S76), on-camera diagnostic register logs (reports/diag-*-register-ranges.json),
native firmware writers executed in Unicorn/QEMU, or the emulator models.
Nothing is invented; unknown fields stay undescribed. Writer attribution has
two tiers and is emitted into reports/z50-reg-writers.json as well:
  writers    - firmware functions whose register effect was executed and
               observed (native run or camera log);
  candidates - functions containing a matching movw/movt or literal constant
               (atlas index; candidates, not proofs).
Output: reports/z50.svd, reports/z50-reg-writers.json, reports/z50-svd-meta.json.
"""
import argparse
import json
import sqlite3
import tempfile
from pathlib import Path

import eg_atlas

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x10020000
SCALED_BASES = (0x20380000, 0x203c0000)


def R(name, offset, desc, access='read-write'):
    return dict(name=name, offset=offset, description=desc, access=access)


# Curated peripherals. Provenance cited per register in the description text.
PERIPHERALS = [
    dict(name='TG', base=0x20061200, size=0x90, desc='Sensor timing generator (S21/S33-diag camera dumps).',
         registers=[
             R('WINDOW_XY', 0x38, 'Frame window pack; 4K mode 21: 0x00be0038 (AGENTS S33-diag).'),
             R('WINDOW_ROWS', 0x3c, 'Readout rows: 0xe90=3728 (mode 21/S34-diag), 0x422=1058 FHD.'),
             R('LINE_TIME', 0x44, 'Mode-dependent line timing (4K mode 21: 0xc).'),
             R('RASTER_BASE', 0x64, 'RAW line buffer base (0x8055f780 FHD / 0x80541bb0 4K).'),
             R('COUNTER', 0x7c, 'Free-running counter; S34-diag shows 0x11d for mode 21.'),
         ]),
    dict(name='RAW', base=0x20068500, size=0x1400, desc='RAW DMA channel (writers 0x101159d8 via runtime dispatch, S36 hook evidence).',
         registers=[
             R('WIN_XY', 0x08, '(y0<<16)|x0; stock 4K 0x00be0038 -> S37 hook rewrites y=190/rows 3728.'),
             R('WIN_WH', 0x0c, '(rows<<16)|width; 0x0e9015e0 = 5600x3728 after the S37/S49 chain.'),
             R('Y0_DUP', 0x314, 'Second y0 copy (0xbe stock 4K).'),
             R('STRIDE', 0x1308, 'Bytes per RAW line (0x20069808).'),
             R('BANK', 0x133c, 'Active ring bank selector (0x2006983c).'),
             R('SLOTS', 0x1350, 'Two banks x four slot addresses, 0x20069850..0x2006986c (array 8).'),
         ]),
    dict(name='ISP_STATUS', base=0x20068200, size=0x100, desc='ISP interrupt/status block (S43/S66/S71 dumps).',
         registers=[
             R('STATUS_210', 0x10, 'Group status; stall signatures set bit 0x100 (wrong b: 0x06000100; S71: 0x6000000/0x60044000).'),
             R('STATUS_270', 0x70, 'Stall bit 0x10 alongside 0x100.'),
             R('STATUS_2F4', 0xf4, 'Stall bit 0x200 alongside 0x100.'),
             R('IRQ_MASK0', 0x00, 'Probe-observable mask word (0x20068200).'),
         ]),
    dict(name='RESIZER', base=0x20069000, size=0xf00, desc='ISP polyphase resizer: input crop, horizontal (T1) and vertical (T2) filters, output channel.',
         registers=[
             R('IN_SIZE_H', 0xd00, 'in_h<<16 (S39/S41: 0x0e900000; whole block reads this when stalled).'),
             R('IN_SIZE_W', 0xd04, 'in_w<<16.'),
             R('T2_TAPS0', 0xe84, 'Vertical filter Bayer-parity-0 tap counts (writer 0x10115704).'),
             R('T2_COEF0', 0xe94, 'Vertical filter parity-0 coefficients /128, 24 bytes.'),
             R('T2_TAPS1', 0xeac, 'Vertical filter parity-1 tap counts.'),
             R('T2_COEF1', 0xebc, 'Vertical filter parity-1 coefficients /128.'),
             R('OUT_H', 0xed4, 'Vertical output height: 2268 4K record, 794 preview, 1058 FHD.'),
             R('T2_STEP_A_NUM', 0xee8, '(filter_a<<16)|step_num; 0x11000d = a 17, step 13/8.'),
             R('T2_B_DEN', 0xeec, '(filter_b<<16)|(den<<1)|flag; b=492 stock 7/5, camera-verified 738 @3446.'),
             R('T1_MASKS', 0xdd0, 'Horizontal filter phase masks (writer 0x10115578, 7 words per block).'),
             R('T1_COEF', 0xe08, 'Horizontal parity-0 coefficients /128, 24 bytes; native 0x10115578.'),
             R('T1_TAIL', 0xe74, '(a<<16)|(8<<8)|span from native 0x10115578; span counts occupied coefficient slots.'),
             R('H_OUT_IN', 0xe70, '(out_w<<16)|in_w; 0x0fa015e0 = 5600->4000.'),
             R('V_IN_H', 0xe78, 'in_h<<16 again (0x0e900000).'),
             R('H_OUT_W', 0xe7c, 'out_w<<16.'),
             R('OUT_W_H', 0x208, 'Resizer output geometry (0x20069208): 4000/2268 stock, 3446 S67+.'),
             R('FRAME_BYTES', 0x53c, 'out W*H*1.5 bytes; 0 when the b-pair stalls (S71).'),
             R('LINE_COUNT', 0x548, 'Output line counter: 8 when the (width,b) pair stalls (S66/S71/S72).'),
             R('OUT_STRIDE', 0xa08, 'Output channel stride: 6000 stock 4K, 5184 at 3446, 0x840 preview.'),
             R('OUT_SLOTS', 0xa50, 'Output slot addresses 0x20069a50..6c (two banks of four).'),
             R('OUT_BANK', 0xa3c, 'Bank selector.'),
             R('OUT_BASE', 0xa78, 'Current frame base address.'),
             R('OUT_WRITE_PTR', 0xa7c, 'Bytes written this frame (36096 in the S71 stall).'),
             R('CH2_SLOTS', 0x370, 'Second channel DMA progress (0x20069370..37c, 4K only).'),
         ]),
    dict(name='IMP0', base=0x20380000, size=0x400, desc='Image processor 0 (S70R/S71/S76 USB dumps; TZ v10 model).'),
    dict(name='IMP1', base=0x203c0000, size=0x400, desc='Image processor 1, dual 4K record only (S70R 4K dump).'),
    dict(name='SENSOR_CH8', base=0x2c0a0800, size=0x100, desc='Sensor serial channel 8 (S47/S48-diag camera journals).',
         registers=[
             R('DATA', 0x04, 'TX/RX shift data; frames 0x81,reg_hi,reg_lo,data... and 0x82 reads.'),
             R('STATUS', 0x14, 'FIFO status word.'),
             R('CS_GPIO', 0x00, 'Chip-select via GPIO 0x04282004 bit 11 (mask bit 27).'),
         ]),
    dict(name='H264', base=0x24070000, size=0x10000, desc='H.264 encoder register file (driver 0x102bed04; H264EV1 string 0x102bee20).',
         registers=[
             R('STATUS', 0x4f0, 'Codec status (modeled as 0 = idle in the discovery file).'),
             R('WIDTH', 0xe00, '0x8000 | coded width (static accessor sites, S58/S60 research).'),
             R('MB_COUNT', 0xc80, 'Macroblocks: 240*135 stock 4K, 208*135 for coded 3328 (S60).'),
         ]),
    dict(name='SDES', base=0x20065000, size=0x600, desc='SDES receive channel (z6-qemu port; Z50 writes verified in traces).',
         registers=[
             R('INPUT_CFG0', 0x000, 'RMW input configuration (writer 0x100d99a6).'),
             R('INPUT_CFG1', 0x400, 'RMW input configuration, second word.'),
             R('MODE_REQ0', 0x104, 'Mode request bank 0.'),
             R('MODE_REQ1', 0x504, 'Mode request bank 1; bits 14..15 (0x8000 = mode 2, writer 0x100d99e2); acked on IRQ87.'),
             R('SEQ_STATUS', 0x508, 'Sequence status, W1C; bit 1 end -> IRQ92 after first RAW batch.'),
             R('SEQ_ENABLE', 0x50c, 'Sequence enable mask (0xf3, writer 0x100d9d52).'),
         ]),
    dict(name='GPIO_EXMCU', base=0x0426f000, size=0x20, desc='EX MCU GPIO interrupt controller (index N -> IRQ 65+N).',
         registers=[
             R('MASK', 0x00, 'Interrupt mask.'),
             R('PENDING', 0x08, 'Pending bits.'),
             R('W1C', 0x10, 'Write-1-to-clear.'),
             R('POLARITY', 0x14, 'Polarity.'),
             R('MODE', 0x18, 'Level/edge mode.'),
         ]),
    dict(name='PIN_CONFIG', base=0x04282000, size=0x20, desc='Pin configuration words (0x04282004 CS bit 11, 0x04282014 card-detect bit 14 active low).'),
    dict(name='FILL2D', base=0x20070000, size=0x40, desc='2D fill engine (bounded DMA + IRQ103 in the emulator).'),
]

IMP_REGISTERS = [
    R('ENABLE_08', 0x08, 'Enable word 1 (cleared on IMP release, S71 failed state).'),
    R('ENABLE_0C', 0x0c, 'Enable word 2.'),
    R('ENABLE_10', 0x10, 'Enable word 3 (writer 0x1011102e path).'),
    R('FRAME_COUNT', 0x18, 'Completed-frame counter (7 during S70R 4K record; 1 in the S76 error snapshot).'),
    R('DUAL_MASK', 0x20, 'Written 0x3fffbfff by dual setup 0x1011102e (S72/S76).'),
    R('DUAL_WORD', 0xd0, 'Dual-mode word, 1 in dual 4K record (S67/S76).'),
    R('SIZE', 0x48, '(W<<16)|H via 0x10111050: 0xfa008dc 4000x2268, 0xd7608dc 3446, 0x74a0422 FHD.'),
    R('SIZE_LOW', 0x44, 'Companion word written before SIZE (0 in observed configurations).'),
    R('FLAGS_B4', 0xb4, 'Mode flags: 0x1d1f 4K, 0x553f/0x55ff FHD (writer 0x10111126 byte[0xa]).'),
    R('FLAG_B8', 0xb8, 'Tile flag byte (writer 0x10111126 record byte[0]; 1 when configured).'),
    R('TILE_COUNT', 0xbc, 'Tile columns: 6 (4000 dual), 4 (3446), 2 (FHD); native split 0x100bc20a.'),
    R('TILE_OVERLAP', 0xc0, 'Overlap 0x28; W = first + mid*(n-2) + last - 2*overlap*(n-1).'),
    R('TILE_FIRST', 0xc4, 'First tile width (736/928/992/768 by mode).'),
    R('TILE_MID', 0xc8, 'Middle tile width (0 for two tiles).'),
    R('TILE_LAST', 0xcc, 'Last tile width (720/902/954/712 by mode).'),
    R('IN_STRIDE', 0x30c, 'Input stride: 6000 4K, 5184 at 3446, 0x840 preview.'),
    R('SLOTS_A', 0x218, 'Slot address group A, 8 words (0x84b50000/0x85cf8000/0x82800000/0x839a8000 x2).'),
    R('SLOTS_B', 0x320, 'Slot address group B, 4 words.'),
    R('READ_ADDR', 0x350, 'Current read address (engine-updated).'),
    R('READ_ADDR2', 0x354, 'Current read address, second word.'),
    R('PROGRESS', 0x360, 'lines<<16 | current tile width (S76: 0x08dc03a0 after first tile column).'),
    R('OUT_RING', 0x368, 'Output ring addresses / write cursors to +0x3e0 (rotated by the engine).'),
]


def load_diag_ranges():
    covered = []
    for path in sorted((ROOT/'reports').glob('diag-*-register-ranges.json')):
        doc = json.loads(path.read_text(encoding='utf-8'))
        for base, count in doc.get('ranges', []):
            covered.append((int(base, 16), int(base, 16) + 4*count, path.name))
    return covered


def writer_candidates(atlas_db):
    """reg block -> candidate writer functions (imm/literal constants)."""
    if not atlas_db or not Path(atlas_db).exists():
        return {}
    db = sqlite3.connect(atlas_db)
    out = {}
    for per in PERIPHERALS:
        base, end = per['base'], per['base'] + per['size']
        funcs = set()
        for table in ('imm', 'literals'):
            rows = db.execute(
                f'select distinct func from {table} where value between ? and ?', (base, end)).fetchall()
            funcs.update(f for (f,) in rows if f)
        out[per['name']] = sorted(funcs)
    db.close()
    return out


def build_svd(reg_writers, diag_covered, firmware_name):
    def esc(t):
        return (t.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<device schemaVersion="1.1" xmlns:xs="http://www.w3.org/2001/XMLSchema-instance" '
             'xs:noNamespaceSchemaLocation="CMSIS-SVD.xsd" >',
             '  <vendor>Nikon research (community)</vendor>',
             '  <vendorID>NR</vendorID>',
             f'  <name>Z50_EXPEED6_C260</name>',
             '  <series>EXPEED6</series>',
             '  <version>0.1</version>',
             '  <description>Research SVD assembled from camera USB dumps, diagnostic register logs, '
             'executed native firmware writers and emulator models. Unknown fields are omitted, '
             'never guessed. Writer attribution: writers=executed/observed, '
             f'candidates=constant-index candidates from atlas of {esc(firmware_name)}.</description>',
             # CPU section omitted: EXPEED 6 firmware is not Cortex-M7/NVIC.
             # SVD describes measured registers; it must not invent CPU metadata.
             '  <addressUnitBits>8</addressUnitBits><width>32</width>',
             '  <peripherals>']
    for per in PERIPHERALS:
        regs = IMP_REGISTERS if per['name'] in ('IMP0', 'IMP1') else per.get('registers', [])
        cover = [c for c in diag_covered if c[0] < per['base']+per['size'] and c[1] > per['base']]
        wr = reg_writers.get(per['name'], {}).get('candidates', [])
        desc = per['desc']
        if cover:
            desc += f' Camera-dump coverage: {cover[0][2]}.'
        if wr:
            desc += ' Writer candidates (atlas, not proofs): ' + ', '.join(f'0x{f:x}' for f in wr[:12]) + '.'
        lines.append(f'    <peripheral>')
        lines.append(f'      <name>{per["name"]}</name>')
        lines.append(f'      <description>{esc(desc)}</description>')
        lines.append(f'      <baseAddress>0x{per["base"]:08X}</baseAddress>')
        lines.append(f'      <addressBlock><offset>0</offset><size>0x{per["size"]:X}</size><usage>registers</usage></addressBlock>')
        lines.append(f'      <registers>')
        for r in regs:
            lines.append(f'        <register>')
            lines.append(f'          <name>{r["name"]}</name>')
            lines.append(f'          <description>{esc(r["description"])}</description>')
            lines.append(f'          <addressOffset>0x{r["offset"]:X}</addressOffset>')
            lines.append(f'          <size>32</size><access>{r["access"]}</access>')
            lines.append(f'        </register>')
        lines.append(f'      </registers>')
        lines.append(f'    </peripheral>')
    lines += ['  </peripherals>', '</device>', '']
    return '\n'.join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--atlas-firmware', type=Path,
                   default=ROOT/'output/install-safe/EG1630SD.BIN',
                   help='EG image for the writer-candidate atlas (closest available to stock).')
    p.add_argument('--output', type=Path, default=ROOT/'reports/z50.svd')
    a = p.parse_args()

    atlas_db = None
    if a.atlas_firmware.exists():
        with tempfile.TemporaryDirectory() as tmp:
            atlas_db = Path(tmp)/'atlas.sqlite'
            eg_atlas.build(a.atlas_firmware.read_bytes(), atlas_db)
            candidates = writer_candidates(atlas_db)
    else:
        candidates = {}

    writers = {
        'TG': [0x100d97bc], 'RAW': [0x101159d8],
        'RESIZER': [0x10115578, 0x10115636, 0x10115704],
        'IMP0': [0x1011102e, 0x10111050, 0x10111126, 0x100e281a],
        'IMP1': [0x1011102e, 0x10111050, 0x10111126],
        'SENSOR_CH8': [0x1006990c],
    }
    reg_writers = {name: dict(writers=writers.get(name, []),
                              candidates=candidates.get(name, []),
                              candidates_note='imm/literal constant matches; candidates, not proofs')
                   for name in [p['name'] for p in PERIPHERALS]}

    diag = load_diag_ranges()
    svd = build_svd(reg_writers, diag, a.atlas_firmware.name)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(svd, encoding='utf-8')
    (ROOT/'reports/z50-reg-writers.json').write_text(
        json.dumps(dict(peripherals=reg_writers, diag_ranges=[[hex(b), hex(e), n] for b, e, n in diag]),
                   indent=1), encoding='utf-8')
    (ROOT/'reports/z50-svd-meta.json').write_text(
        json.dumps(dict(svd=str(a.output), registers=sum(
            len(IMP_REGISTERS if p['name'] in ('IMP0', 'IMP1') else p.get('registers', []))
            for p in PERIPHERALS),
            peripherals=len(PERIPHERALS), atlas_firmware=str(a.atlas_firmware),
            diag_range_files=sorted({n for _, _, n in diag}),
            scope='curated measured registers only; candidates are not proofs'), indent=1),
        encoding='utf-8')
    print(json.dumps(dict(svd=str(a.output), peripherals=len(PERIPHERALS))))


if __name__ == '__main__':
    main()
