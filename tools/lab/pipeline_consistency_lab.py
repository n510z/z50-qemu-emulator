# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry agreement between capture packets, ISP row and 3A statistics.

Runs the native capture packet builder (capture_packet_lab) and the native ISP
row choice plus statistics selector (isp_selection_lab) for the same synthetic
capture state, then compares what each stage was configured for:

  packet image_size (0x1017fd1c on packet type/area)  ==  ISP row output
  packet full_size  (0x1017fc28 on packet type/area)  ==  statistics dimensions

Stock 1080p/4K/photo-LV satisfy both. A mismatch is a configuration conflict
between stages, the kind that preceded the green/purple and blinking picture
on hardware (S14, S14A, S14B). Agreement is not proof of pixel delivery: sensor,
ISP, DMA, IRQ and encoder are not emulated here.
"""
import argparse
import json
from pathlib import Path
import struct

from recording_lab import RAM, ROOT, STACK, load_image, sha  # puts the bundled unicorn on sys.path
from capture_packet_lab import CapturePacketLab
from isp_selection_lab import STATE, IspSelectionLab
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_SP)

# The only native caller of the statistics selector 0x10174ebc: r8 = capture
# state, r7/r9 = [0x491]/[0x492] as stack args, index byte written to [sp+0x14].
# Executing this window (not the selector alone) includes any patch at the site.
STATS_SITE, STATS_RESUME = 0x10175074, 0x1017507c
STATS_FPS_FIXTURE = 2
# Post-ISP frame-buffer descriptor builder (buffer ids 0x1b/0x20/0x2c via
# 0x100e4dcc). It selects rows of the halfword table 0x113691e0.. by state
# [0]/[1]/[4]/[0x10]/[0x490..0x492], never by readout type [0x1402].
BUFFER_BUILDER, BUFFER_ID = 0x10126074, 0x1b
BUFFER_OBJECT, BUFFER_BASE_POINTER, BUFFER_BASE = 0x8000, 0x7000, 0x40000000


# Sensor stage. Native: request type 0x1011e0cc(msg0, msg1, msg5, msg3, msg2, 0),
# column 0x1011b8e6(request struct), mode byte at table 0x119a9f2e + 0x18 + column.
# Mode output size comes from the 24 records dumped on the camera by S22
# (halfword 28 = width, 12 = rows); the driver blob is not part of EG.
REQUEST_TYPE, COLUMN, MODE_TABLE = 0x1011e0cc, 0x1011b8e6, 0x119a9f2e
# Explicit measured device configuration input, packaged separately from
# camera outcomes. Missing input is an error, never silently reduced coverage.
SENSOR_TABLE = ROOT/'emulator/hardware-inputs/sensor-modes-s22.json'
# Column -> native request from the tbb at 0x1011b8f8 (request: columns, [0x8c] selects):
# 0: 4/5 or 0/1, 1: 6/7 or 2/3, 2: 0/1, 3: 8/9, 4: 10/11, 5: 12/13, 6: 14/15,
# 7: 16/17, 8: 18/19, 9: 20/21, 10: 22, 11: 23.
NATIVE_REQUEST = {0: 0, 1: 0, 4: 0, 5: 0, 2: 1, 3: 1, 6: 1, 7: 1, 8: 3, 9: 3, 10: 4, 11: 4, 12: 5, 13: 5,
                  14: 6, 15: 6, 16: 7, 17: 7, 18: 8, 19: 8, 20: 9, 21: 9, 22: 10, 23: 11}
# 0x1011b69a: movw r3,#0x5860 for request types 0-7 and 9, 0x1d80 for type 8.
CORRECTION_GROUP = {**{r: 0x5860 for r in (0, 1, 2, 3, 4, 5, 6, 7, 9)}, 8: 0x1d80}
MOVIE_MSG, PHOTO_LV_MSG, FPS_30P_CODE = 5, 1, 4


def sensor_table():
    modes = sensor_records()
    return {m['mode']: [m['halfwords'][28], m['halfwords'][12]] for m in modes}


def sensor_records():
    table = json.loads(SENSOR_TABLE.read_text(encoding='utf-8'))
    if table.get('kind') != 'hardware_input_table' or table.get('schema') != 1:
        raise ValueError('Expected an explicitly identified sensor configuration input')
    modes = table['modes']
    if [m['mode'] for m in modes] != list(range(24)) or any(
            len(m['halfwords']) != 40 or any(type(v) is not int or not 0 <= v <= 65535
                                           for v in m['halfwords']) for m in modes):
        raise ValueError('Expected 24 sensor records of 40 unsigned halfwords')
    return modes


def sensor_mode(c, fields):
    msg0 = MOVIE_MSG if fields['mode'] == 1 else PHOTO_LV_MSG
    request = c.call(REQUEST_TYPE, (msg0, 0, fields.get('size', 0), 0, FPS_30P_CODE, 0)) & 0xff
    req = RAM + 0xa000
    c.write(req, bytes([request]) + bytes(0xff))
    column = c.call(COLUMN, (req,)) & 0xffff
    if column == 0xffff:
        return request, column, None
    return request, column, c.u.mem_read(MODE_TABLE + 0x18 + column, 1)[0]


QUARTER_BUILDER, QUARTER_ID = 0x10125b50, 0x22


def quarter_buffer(c):
    """Buffer 0x22: quarter-scale image (stock: ~ISP output / 4 in every mode)."""
    obj, holder = RAM + BUFFER_OBJECT, RAM + BUFFER_BASE_POINTER
    c.write(obj, bytes(0x80))
    c.write(holder, struct.pack('<I', BUFFER_BASE))
    c.word(obj + 4, holder)
    c.call(QUARTER_BUILDER, (obj, STATE, QUARTER_ID))
    return list(struct.unpack('<2H', c.u.mem_read(obj + 0x1a, 4)))


def frame_buffer(c, fields):
    """Descriptor of buffer 0x1b for the state left at STATE (base address fixture)."""
    obj, holder = RAM + BUFFER_OBJECT, RAM + BUFFER_BASE_POINTER
    c.write(obj, bytes(0x80))
    c.write(holder, struct.pack('<I', BUFFER_BASE))
    c.word(obj + 4, holder)
    c.call(BUFFER_BUILDER, (obj, STATE, BUFFER_ID))
    m = bytes(c.u.mem_read(obj, 0x48))
    return dict(stride=struct.unpack_from('<H', m, 0x1a)[0], size=list(struct.unpack_from('<2H', m, 0x1e)),
                offset=list(struct.unpack_from('<2h', m, 0x26)),
                bytes=struct.unpack_from('<I', m, 0x30)[0] - BUFFER_BASE)


def statistics_at_call_site(c, fields):
    """Run the call-site window on the state left at STATE by IspSelectionLab."""
    u, sp = c.u, STACK + 0xf0000
    c.write(sp, bytes(0x60))
    for reg, value in ((UC_ARM_REG_R0, fields['mode']), (UC_ARM_REG_R1, sp+0x14),
                       (UC_ARM_REG_R2, sp+0x50), (UC_ARM_REG_R3, STATS_FPS_FIXTURE),
                       (UC_ARM_REG_R7, fields.get('size', 0)), (UC_ARM_REG_R9, fields.get('slow', 2)),
                       (UC_ARM_REG_R8, STATE), (UC_ARM_REG_SP, sp)):
        u.reg_write(reg, value)
    u.emu_start(STATS_SITE | 1, STATS_RESUME, count=200, timeout=1000000)
    index = u.mem_read(sp+0x14, 1)[0]
    pointer = c.call(0x101cedd8, (index,))
    return index, list(struct.unpack('<2I', u.mem_read(pointer, 8)))

CASES = [
    ('fhd_record', dict(mode=1, size=1)),
    ('fhd_field4', dict(mode=1, size=1, f4=1)),
    ('4k_record', dict(mode=1, size=2)),
    ('4k_field4', dict(mode=1, size=2, f4=1)),
    ('photo_lv', dict(mode=0)),
]


def check(capture, isp, name, fields):
    p, i = capture.run(fields), isp.run(fields)
    row = dict(case=name, fields=fields, sensor_emulated=False, isp_emulated=False,
               movie_written=False)
    if p['verdict'] == 'emulation_error' or i['verdict'] == 'emulation_error':
        row.update(verdict='emulation_error', error=p.get('error') or i.get('error'))
        return row
    try:
        stats_index, stats_size = statistics_at_call_site(isp.c, fields)
        buffer = frame_buffer(isp.c, fields)
        request, column, mode = sensor_mode(isp.c, fields)
        quarter = quarter_buffer(isp.c)
    except Exception as exc:
        row.update(verdict='emulation_error', error=f'statistics/buffer: {exc!r}')
        return row
    packets = p['packets']
    first = packets[0]
    row.update(readout_type=p['readout_type'],
               packet_types_areas=sorted({(x['readout_type'], x['area']) for x in packets}),
               packet_image_size=first['image_size'], packet_full_size=first['full_size'],
               isp_row=i['row_index'], isp_output=i['isp_output'],
               statistics_index=stats_index, statistics_dimensions=stats_size,
               statistics_fps_fixture=STATS_FPS_FIXTURE,
               direct_selector_statistics=i['statistics_dimensions'],
               isp_input=i['isp_input'], frame_buffer_0x1b=buffer,
               sensor_request=request, sensor_column=column, sensor_mode=mode, quarter_buffer_0x22=quarter)
    i = dict(i, statistics_dimensions=stats_size)
    conflicts = []
    if len({tuple(x['image_size']) for x in packets}) != 1:
        conflicts.append('packets disagree with each other')
    if first['image_size'] != i['isp_output']:
        conflicts.append(f"packet image {first['image_size']} != ISP row {i['row_index']} output {i['isp_output']}")
    if first['full_size'] != i['statistics_dimensions']:
        conflicts.append(f"packet full size {first['full_size']} != statistics {i['statistics_dimensions']}")
    # Correction tables after the record copy are keyed by request type
    # (0x1011b69a: 0x5860 bytes for types 0-7/9, 0x1d80 for type 8; 0x1011b55a),
    # not by mode. S23 ran mode 19 (native request 8, 0x1d80) under request 6
    # (0x5860) and the camera raised a capture error before buffer setup. A mode
    # outside its request's column is a conflict only when its native request
    # (column map 0x1011b8e6) belongs to a different correction group; requests
    # 10/11 have no established group and are reported as unknown.
    if mode is not None and mode != column:
        native = NATIVE_REQUEST.get(mode)
        group, own = CORRECTION_GROUP.get(native), CORRECTION_GROUP.get(request)
        row['sensor_mode_native_request'] = native
        if group is None or own is None:
            conflicts.append(f'sensor mode {mode} (native request {native}) under request {request}: '
                             'correction group unknown')
        elif group != own:
            conflicts.append(f'sensor mode {mode} (native request {native}, correction {group:#x}) under '
                             f'request {request} (correction {own:#x}): correction tables do not match the mode')
    sizes = sensor_table()
    if sizes is not None:
        output = sizes.get(mode)
        row['sensor_output'] = output
        if output != first['full_size']:
            conflicts.append(f"sensor mode {mode} output {output} != packet full size {first['full_size']}")
    # Stock: buffer 0x22 is ISP output / 4 within 2% (FHD 467x265, photo
    # 350x233, 4K 1000x567). S24 1080p type 3 kept 467x265 for a 1388x926
    # frame; on hardware every other frame was mis-laid-out. Movie states only:
    # in photo mode 0x22 is 350x233 for every area, the synthetic photo case
    # here uses area 2.
    if fields['mode'] == 1 and not all(0.98 <= q * 4 / o <= 1.03 for q, o in zip(row['quarter_buffer_0x22'], i['isp_output'])):
        conflicts.append(f"quarter buffer 0x22 {row['quarter_buffer_0x22']} != ISP output {i['isp_output']} / 4")
    # Stock pairs: buffer size lies between ISP row output and input
    # (FHD 1856..1862..1866, photo 1388..1390..1398, 4K 3976..3980..4000).
    if not all(o <= s <= n for o, s, n in zip(i['isp_output'], buffer['size'], i['isp_input'])):
        conflicts.append(f"frame buffer 0x1b {buffer['size']} (stride {buffer['stride']}) outside ISP row "
                         f"{i['row_index']} {i['isp_output']}..{i['isp_input']}")
    row.update(conflicts=conflicts, verdict='consistent' if not conflicts else 'conflict')
    return row


def run(path):
    image = load_image(path)
    capture, isp = CapturePacketLab(image), IspSelectionLab(image)
    return dict(schema=1, firmware=str(Path(path).resolve()), sha256=sha(image),
                scope='native configuration agreement only; no pixels, DMA, IRQ or codec',
                cases=[check(capture, isp, name, fields) for name, fields in CASES])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new evidence file')
    report = dict(schema=1, images=[run(f) for f in args.firmware])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for im in report['images']:
        print(im['sha256'][:8], Path(im['firmware']).name)
        for c in im['cases']:
            print(f"  {c['case']:<11} {c['verdict']:<16} type={c.get('readout_type')} "
                  f"isp={c.get('isp_row')} {'; '.join(c.get('conflicts', [])) or c.get('error', '')}")
    errors = sum(c['verdict'] == 'emulation_error' for im in report['images'] for c in im['cases'])
    return int(errors > 0)


if __name__ == '__main__':
    raise SystemExit(main())
