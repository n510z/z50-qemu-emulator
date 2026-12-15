# SPDX-License-Identifier: GPL-3.0-or-later
"""S127 = S126 with the coded width widened 3248 -> 3296: ~99.6 % of the photo width, same height.

Why (2026-11-09, S126 camera clip DSC_0151 + docs/research/S127-RU.md):
  - The final stage scales the IMP output isotropically by 3840/3976 and the encoder keeps the LEFT
    W columns (S60/S122 camera crops). Buffer columns that reach the file: 12 .. 12 + W*3976/3840.
    T1 writes 0..3445 (13/8 of 5600), so 3248 used 12..3375 = sensor columns 20..5484 of 5600:
    ~115 written sensor columns on the right were thrown away.
  - 3296 (= 16*206, the record gate needs a multiple of 16) uses 12..3425 = sensor 20..5565,
    21 buffer columns short of the unwritten band 3446..3999, so every quarter / eighth pyramid
    pixel next to the last coded column is still fully written (S126 pyramid 1000/500 reads the
    band at its true place: keep a whole eighth pixel of margin). 3312 would leave 4.7 columns.
  - Square pixels are unchanged (both steps 13/8 x 3976/3840); the aspect becomes 1.526.
Width sites = exactly what the S114-r1 recipe derives from the coded width (rebuild of
b107.build(real=True) at 3248 vs W differs only in 6 mode rows + 7 S105 width stubs) plus the
S119 playback class sites and the S120 UV-offset stub key. Central size table stays stock 3840.
Not camera-verified.
"""
import argparse
import binascii
import json
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import build_z50 as b  # noqa: E402
import build_open_gate_s119 as s119  # noqa: E402
import build_open_gate_s120 as s120  # noqa: E402
import build_open_gate_s122 as s122  # noqa: E402
import build_open_gate_s126 as s126  # noqa: E402
from video_profiles_lab import assemble  # noqa: E402

SOURCE = (b.ROOT/'output/open-gate-s126/EG1630VZ.BIN',
          'ac5ba1bb6cda119440c46f893ba6e7ad4def029bf90f5cd442d3a8430c774d05')
OUT_NAME = 'EG1630W0.BIN'
OLD_WIDTH, WIDTH, HEIGHT = 3248, 3296, 2160
UV_STUB = 0x11e15fd0                       # S122 appended stub (manifest p4_playback_fix.uv_hook_stub)
FINAL_SCALE = 3976/3840                    # ISP row 5 crop width / route width (final_scaler_model)
X0 = 12                                    # ISP row 5 crop offset x


def movw_imm(ins):
    return ((ins[0] & 0xf) << 12) | (((ins[1] >> 2) & 1) << 11) | (((ins[3] >> 4) & 7) << 8) | ins[2]


def movw_with(ins, imm):
    out = bytearray(ins)
    out[0] = (out[0] & 0xf0) | (imm >> 12)
    out[1] = (out[1] & ~0x04) | (((imm >> 11) & 1) << 2)
    out[3] = (out[3] & 0x8f) | (((imm >> 8) & 7) << 4)
    out[2] = imm & 0xff
    return bytes(out)


def last_buffer_column(width):
    return X0 + width*FINAL_SCALE


def width_edits(image, old, new):
    """Every site the 3:2 recipe keys on the coded width, retargeted old -> new."""
    if new % 16:
        raise ValueError('Coded width must be a multiple of 16 (record gate, S114)')
    edits = []
    for i in range(6):                                           # mode rows 0x106459cc
        at = b.TABLE + 28*i
        if struct.unpack_from('<H', image, at - b.BASE)[0] != old:
            raise ValueError(f'mode row {i} is not {old}')
        edits.append(b.Edit(at - b.BASE, struct.pack('<H', old), struct.pack('<H', new), f'mode row {i} width {new}'))
    for at in s122.WIDTH_STUBS:                                  # S105 width stub defaults
        ins = image[at - b.BASE:at - b.BASE + 4]
        if (ins[0] & 0xf0, ins[1] & 0xfb) != (0x40, 0xf2) or movw_imm(ins) != old:
            raise ValueError(f'width stub {at:#x} is not movw #{old}')
        edits.append(b.Edit(at - b.BASE, ins, movw_with(ins, new), f'width stub {at:#x} default {new}'))
    for at, _, asm, note in s119.PLAYBACK_EDITS:                 # S119 playback class sites
        have = image[at - b.BASE:at - b.BASE + 4]
        if have != assemble(asm.replace(f'#{s119.WIDTH:#x}', f'#{old:#x}'), at):
            raise ValueError(f'playback site {at:#x} is not keyed to {old}')
        edits.append(b.Edit(at - b.BASE, have, assemble(asm.replace(f'#{s119.WIDTH:#x}', f'#{new:#x}'), at),
                            note.replace(str(s119.WIDTH), str(new))))
    keep = s120.LEGACY_OG_WIDTH                                  # S120 UV-offset stub key
    try:
        s120.LEGACY_OG_WIDTH = old
        stub_old = s120.uv_offset_stub(UV_STUB)
        s120.LEGACY_OG_WIDTH = new
        stub_new = s120.uv_offset_stub(UV_STUB)
    finally:
        s120.LEGACY_OG_WIDTH = keep
    if image[UV_STUB - b.BASE:UV_STUB - b.BASE + len(stub_old)] != stub_old or len(stub_new) != len(stub_old):
        raise ValueError('UV-offset stub is not the S122 form')
    edits += [b.Edit(UV_STUB - b.BASE + i, stub_old[i:i + 1], stub_new[i:i + 1], f'UV stub width key {new}')
              for i in range(len(stub_old)) if stub_old[i] != stub_new[i]]
    return edits


def check_width(image, width):
    if any(struct.unpack_from('<H', image, b.TABLE + 28*i - b.BASE)[0] != width for i in range(6)):
        raise ValueError('mode rows')
    if any(movw_imm(image[at - b.BASE:at - b.BASE + 4]) != width for at in s122.WIDTH_STUBS):
        raise ValueError('width stubs')
    if struct.unpack_from('<6H', image, s122.SIZE_TABLE - b.BASE) != (1280, 720, 1920, 1080, 3840, 2160):
        raise ValueError('central size table must stay stock')


def apply(source, source_sha, edits, append=b''):
    body = source[:-2]
    image, patch = b.apply_patch(source, edits, append, expected_sha256=source_sha, base=b.BASE,
                                 capacity=len(body) + len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC')
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if source[i] != image[i]}
    if not changed or not changed <= allowed:
        raise ValueError('Unexpected change')
    return image, patch, changed


def build(width=WIDTH):
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S126 (EG1630VZ.BIN)')
    s122.WIDTH = OLD_WIDTH
    check_width(source, OLD_WIDTH)
    t1_out = struct.unpack_from('<H', source, s122.T1_TAIL - b.BASE)[0]
    if last_buffer_column(width) > t1_out - 16:
        raise ValueError(f'width {width} reaches buffer column {last_buffer_column(width):.1f}, '
                         f'written only to {t1_out - 1}: keep >= 16 columns of margin')
    edits = width_edits(source, OLD_WIDTH, width)
    image, patch, changed = apply(source, SOURCE[1], edits)
    check_width(image, width)
    for table, stock in s126.STOCK:
        if s126.table_widths(image, table) != [stock]*s126.ROWS:
            raise ValueError('pyramid tables must stay stock')
    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    last = last_buffer_column(width)
    report = dict(previous)
    report.update(patch)
    report.update(
        step='S127',
        base='S126 EG1630VZ (3248x2160, pyramid 1000/500, camera: no grid)',
        source_path=str(SOURCE[0].resolve()),
        source_sha256=SOURCE[1],
        base_sha256=SOURCE[1],
        sha256=b.sha(image),
        size=len(image),
        appended_bytes=0,
        width=width,
        height=HEIGHT,
        pasp=None,
        camera_verified=False,
        open_gate_verified=False,
        coverage=dict(buffer_columns=[X0, round(last, 1)], t1_written=t1_out,
                      sensor_columns=[round(X0*13/8, 1), round(last*13/8, 1)],
                      sensor_rows=round(2236*13/8, 1), of_sensor=[round((last - X0)*13/8/5600, 4), round(2236*13/8/3728, 4)]),
        p4_playback_fix=dict(previous.get('p4_playback_fix', {}), open_gate_width=width),
        open_items=[
            f'Camera: 4K30/4K24 button record -> {width}x2160 file closes (S126: 3248)',
            'Camera: right edge of the file (last ~30 coded columns) without colour tint',
            f'Camera: in-camera playback of {width}x2160 clips',
            'Camera: 1080p record and still photo unchanged',
        ],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(previous['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=b.ROOT/'output/open-gate-s127'/OUT_NAME)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          width=report['width'], height=HEIGHT, coverage=report['coverage'])))


if __name__ == '__main__':
    main()
