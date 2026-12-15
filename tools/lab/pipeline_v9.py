# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute native writers and check producer/consumer raster extents.

This is a partial-execution diagnostic, not an autonomous boot or MOV recorder.
Camera evidence and historical reports are never opened by this module.
"""
import argparse
import json
from pathlib import Path

from blind_check_lab import evaluate_firmware
from recording_lab import load_image
from run_evidence import ROOT, fingerprint, qemu_binary


def raster_contracts(producer, consumer, crop_origin, visible):
    """Compare extents only; no calibrated scale constants or build IDs."""
    hazards = []
    if any(v <= 0 for v in (*producer, *consumer, *visible)):
        return [dict(code='incomplete_geometry', stage='descriptor', severity='unknown')]
    for axis, produced, required, origin, used in zip('xy', producer, consumer, crop_origin, visible):
        if required > produced:
            hazards.append(dict(code='consumer_exceeds_producer', stage='post_resizer',
                                axis=axis, produced=produced, required=required,
                                severity='stall_risk', hypothesis=True))
        if origin < 0 or origin + used > produced:
            hazards.append(dict(code='crop_exceeds_producer', stage='post_resizer',
                                axis=axis, produced=produced, start=origin, extent=used,
                                severity='stall_risk', hypothesis=True))
    return hazards


T2_AREA8_RECORD = 0x1136e0c8            # stage out W at +0x1a (IMP input)
RECT_ROWS = (0x11369494, 0x11369498, 0x1136949c, 0x113694a0, 0x113694a4)
RECT_X = 0x113694a8                      # {x=10, y=14} rows
UNIT_RECORD, UNIT_W_OFF = 0x11304f00, 0x18
UNIT_SCALE_OFFS = (8, 0xc, 0x10)


def imp_coupling_hazards(image):
    """IMP-side width couplings as a static image contract.

    Camera-proven class (S75/S117, live dumps): the dual-IMP job configures
    IMP0 but never IMP1 when the output rectangle (geometry rows 0x11369494)
    or the unit 0x2020 width record (0x11304f00) still carry the stock 4000
    values against a narrower stage; the descriptor builder then retries
    forever. The base width is the T2 stage output (the IMP input frame);
    S118 is the bake that aligns both couplings (rect 3228, unit 3248).
    Builds whose chain deliberately stays 4000 with a coded-size crop
    (S13/S50..S61/S70R..S114 lineage, armed at runtime) stay coherent here.
    """
    import struct
    base = 0x10020000
    t2_out = struct.unpack_from('<H', image, T2_AREA8_RECORD+0x1a-base)[0]
    x = struct.unpack_from('<H', image, RECT_X-base)[0]
    rows = [struct.unpack_from('<H', image, at-base)[0] for at in RECT_ROWS]
    unit_w = struct.unpack_from('<H', image, UNIT_RECORD+UNIT_W_OFF-base)[0]
    scales = [struct.unpack_from('<I', image, UNIT_RECORD+off-base)[0]
              for off in UNIT_SCALE_OFFS]
    hazards = []
    for row, w in zip(RECT_ROWS, rows):
        if x + w > t2_out:
            hazards.append(dict(code='imp_rect_exceeds_frame', stage='imp_couplings',
                                rect_row=hex(row), x=x, rect_w=w, stage_w=t2_out,
                                severity='stall_risk', hypothesis=False,
                                evidence='S75/S117 live: IMP1 never configured, '
                                         'descriptor builder retries ~1.6 Hz'))
    if unit_w != t2_out:
        hazards.append(dict(code='unit_width_mismatch', stage='imp_couplings',
                            unit_w=unit_w, stage_w=t2_out,
                            severity='stall_risk', hypothesis=False,
                            evidence='S86 live: unit 0x2020 width reg stays stock'))
    want_scale = round(0x3000*t2_out/5600)
    if any(s != want_scale for s in scales):
        hazards.append(dict(code='unit_scale_off_line', stage='imp_couplings',
                            scales=[hex(s) for s in scales], expected=want_scale,
                            severity='unknown', hypothesis=True))
    return dict(stage_w=t2_out, rect_x=x, rect_rows=rows, unit_w=unit_w,
                unit_scales=[hex(s) for s in scales], hazards=hazards)


def inspect_firmware(image, mode='4k_record', resizer_b_predicted=False):
    result = evaluate_firmware(image, mode, resizer_b_predicted=resizer_b_predicted)
    # Use the final native writer value, not readback after the error latch.
    regs = {int(w['address'], 16): int(w['value'], 16)
            for w in result['native_mmio_writes'] if w['size'] == 4}
    producer = [regs.get(0x20069e70, 0) >> 16, regs.get(0x20069ed4, 0) & 65535]
    stage_producer = [(regs.get(0x20069e7c, 0) >> 16) or producer[0], producer[1]]
    hazards = list(imp_coupling_hazards(image)['hazards']) if mode == '4k_record' else []
    if mode == '4k_record' and stage_producer[0] and stage_producer[0] != 4000:
        hazards.append(dict(code='isp_bit6_lost_finalize_hang', stage='isp_status',
                            t2_out_w=stage_producer[0], required=4000,
                            severity='stall_risk', hypothesis=False,
                            evidence='S89..S93, S93 split-t2 (3968), S115..S118 (3248): '
                                     '0x20069e7c != 0x0fa00000 suppresses ISP frame-end '
                                     'bit 6 (0x40), unbounded frames_in_flight, record/stop hang'))
    descriptor = result['frame_buffer_0x1b']['size']
    if descriptor:
        hazards += raster_contracts(stage_producer, descriptor, result['crop_offset'], result['image_size'])
    else:
        hazards.append(dict(code='missing_consumer_descriptor', stage='descriptor', severity='unknown'))
    dma = result['resizer_buffer']
    if dma and all(dma['size']) and all(stage_producer):
        if dma['size'] != stage_producer:
            hazards.append(dict(code='resizer_descriptor_mismatch', stage='resizer_dma',
                                produced=stage_producer, descriptor=dma['size'],
                                severity='stall_risk', hypothesis=True))
        if dma['stride'] < (stage_producer[0]*12+7)//8 or dma['frame_bytes'] < dma['stride']*stage_producer[1]:
            hazards.append(dict(code='resizer_allocation_too_small', stage='resizer_dma',
                                severity='stall_risk', hypothesis=True))
    reason = result['isp_failure']
    if reason:
        hazards.append(dict(code={1:'unconfigured_or_invalid_capacity', 2:'capacity',
                                  3:'filter_inconsistent', 4:'input_extent_exceeded',
                                  5:'width_b_pair_refused', 6:'width_b_pair_unknown'}.get(reason,'unknown'),
                            stage='resizer', severity='stall_risk' if reason in (3,4,5) else 'unknown',
                            hypothesis=True))
    result['producer_size'] = producer
    result['stage_producer_size'] = stage_producer
    result['imp_couplings'] = imp_coupling_hazards(image)
    result['contracts'] = hazards
    result['prediction'] = ('emulation_error' if result['stage_errors'] else
                            'stall_risk' if any(h['severity']=='stall_risk' for h in hazards) else
                            'unknown' if any(h['severity']=='unknown' for h in hazards) else
                            'no_stall_in_executed_stages')
    result['recording_outcome'] = 'unknown'
    result['unexecuted_stages'] = ['autonomous StartLV', 'calibrated final ISP scaler',
                                   'encoder DMA and completion', 'MOVS_RM/MOVFS recording',
                                   'CP15 cache and SD DMA coherence']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, action='append')
    parser.add_argument('--suite', action='store_true', help='Run all section-6 EG inputs, without expected results')
    parser.add_argument('--mode', choices=['4k_record', 'fhd_record', 'photo_lv'], action='append')
    parser.add_argument('--predicted-b', dest='predicted_b', action='store_true',
                        help='S115 П2 hypothesis: accept resizer b values on the camera-fit 4/9 line')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    paths = args.firmware or []
    if args.suite:
        paths.append(ROOT/'output/install-safe/EG1630SD.BIN')
        for number in (24,33,34,35,40,42,44,45,49,50,51,52,53,54,55,57,60,61,62,66,67,68):
            matches = sorted((ROOT/f'output/open-gate-s{number}').glob('*.BIN'))
            if len(matches) != 1:
                parser.error(f'Exactly one saved EG required for open-gate-s{number}')
            paths.extend(matches)
        paths.extend((ROOT/'output/diag-s43').glob('*.BIN'))
    if not paths:
        parser.error('--firmware or --suite is required')
    report = dict(schema=1, acceptance_complete=False, recording_verified=False,
                  qemu=fingerprint(qemu_binary()),
                  model=fingerprint(ROOT/'emulator/models/nikon-z50-v6-models.h'),
                  resizer_b_predicted=bool(args.predicted_b), cases=[])
    errors = False
    for path in paths:
        try:
            image = load_image(path)
        except Exception as exc:
            report['cases'].append(dict(path=str(path), outcome='emulation_error', error=repr(exc)))
            errors = True
            continue
        for mode in args.mode or ['4k_record', 'fhd_record']:
            try:
                result = inspect_firmware(image, mode, resizer_b_predicted=args.predicted_b)
                result['path'] = str(path.resolve())
                errors |= result['outcome'] == 'emulation_error'
            except Exception as exc:
                errors = True
                result = dict(path=str(path), mode=mode, outcome='emulation_error', error=repr(exc))
            report['cases'].append(result)
            print(path.name, mode, result.get('prediction', 'emulation_error'),
                  'recording=unknown', flush=True)
    report['execution_errors'] = errors
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    # Successful diagnostic execution is distinct from TZ acceptance, which is
    # explicitly false in the report. Do not equate this exit code with MOV.
    return int(errors)


if __name__ == '__main__':
    raise SystemExit(main())
