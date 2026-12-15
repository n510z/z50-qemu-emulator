# SPDX-License-Identifier: GPL-3.0-or-later
"""Evidence for an actual selected EG: inherited UI + recording + capture/ISP.

Passing this audit never means pixels, H.264 or a MOV were produced.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

import build_z50 as b
sys.path.insert(0, str(b.ROOT/'emulator'))
from recording_lab import MODES, RecordingLab, load_image, sha
from capture_packet_lab import CapturePacketLab
from isp_selection_lab import IspSelectionLab
import build_safe as safe
import verify_video_v5 as menu5
import verify_video_v7 as menu7
import build_video_v5 as v5


def verify(path):
    image = load_image(path)
    baseline = load_image(b.ROOT/'output/install-safe/EG1630SD.BIN')
    stock = load_image(b.ROOT/'firmware/extracted/z50-eg-stock.bin')
    report = dict(schema=1, path=str(path.resolve()), sha256=sha(image),
                  scope='native helpers with declared service/state fixtures',
                  camera_verified=False, open_gate_verified=False, movie_written=False,
                  sources={p: sha(load_image(b.ROOT/p)) for p in (
                      'firmware/extracted/z50-eg-stock.bin', 'output/install-safe/EG1630SD.BIN',
                      'output/install-safe/EG1630SE.BIN', 'output/open-gate-s15/EG1630SF.BIN')})
    lab, reference = RecordingLab(image), RecordingLab(baseline)
    report['recording'] = []
    for mode in MODES:
        for quality in (1, 0, 2):
            result = lab.run(mode, quality, free_bytes=256*1024**3)
            expected = reference.run(mode, quality, free_bytes=256*1024**3)
            if result != expected or result['verdict'] != 'unknown_after_start_gate':
                raise ValueError(f'Recording helper regression: {mode}, quality {quality}')
            result['table_dimensions'] = list(struct.unpack_from('<2H', bytes.fromhex(result['mode_record_hex'])))
            report['recording'].append(result)
    report['negative_controls'] = [lab.run('1080p30', 2, card_present=False),
                                   lab.run('1080p30', 2, free_bytes=0)]
    if any(r['verdict'] != 'native_start_rejected' for r in report['negative_controls']):
        raise ValueError('No-card/full-card rejection changed')
    report['outcomes'] = {status: sum(r['verdict'] == status for r in report['recording']+report['negative_controls'])
                          for status in ('native_start_rejected', 'unknown_after_start_gate', 'emulation_error')}
    report['menu'] = dict(availability=menu7.menu_rules(stock, image),
                          static=menu5.static_contracts(stock, image, v5.ASCII_FLAG),
                          row_types=menu5.row_types(image, stock, 2),
                          setters=menu5.setters(stock, image),
                          page_init=menu5.page_init(stock, image, safe.S12_LABELS, ascii_text=True),
                          glyph_rendering_verified=False)
    capture, isp = CapturePacketLab(image), IspSelectionLab(image)
    report['capture'], report['isp_selection'] = [], []
    for fields in (dict(mode=1, size=1), dict(mode=1, size=1, f4=1),
                   dict(mode=1, size=2), dict(mode=0)):
        p, i = capture.run(fields, trace=True), isp.run(fields)
        if p['verdict'] == 'emulation_error' or i['verdict'] == 'emulation_error':
            raise ValueError('Capture/ISP helper emulation error')
        report['capture'].append(p)
        report['isp_selection'].append(i)
    report['unresolved'] = [
        'Sensor command window, cadence, DMA, IRQ and pixel output unverified',
        'FHD type-3 packets and ISP row are full-height, but statistics remain 5600x1058',
        'FHD mode-table/encoder path remains 1920x1080, not a 3:2 recording',
        'Codec completion, SPS, MOV/MP4, real frame rate and image proportions unverified']
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new evidence file')
    report = verify(args.firmware)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str)+'\n', encoding='utf-8')
    print(json.dumps(dict(sha256=report['sha256'], outcomes=report['outcomes'],
                         menu_helpers='passed', open_gate_verified=False)))


if __name__ == '__main__':
    main()
