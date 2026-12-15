# SPDX-License-Identifier: GPL-3.0-or-later
"""S114 = S108 geometry with coded width 3240 (exact 3:2 with 2160).

Camera evidence (S113/S114 sessions, reports/usb-captures/s114-p1-scan):
the encoder block reads 0x24070e00 = 0x8000|W and the final scale is the
IMP1 cascade whose output width FOLLOWS the width stubs S108 patches
(IMP1 out stride 3296 = 3280+16 with stock-input chain unchanged). The
S108 edit set with WIDTH=3240 therefore retargets the coded size to
3240x2160 = exactly 3:2, square pixels, no pasp. T1 (13/8, out 3446),
quarter widths and pasp-off stay as in S108.

Known-open items NOT addressed here (documented, one-build budget):
P2 grid source (measure on S114 output; period should shift if it is the
T1/encoder beat), P3 residual, P4 playback (needs its own verified fix).
"""
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_open_gate_s94 as s94
import build_open_gate_s107 as b107

WIDTH = 3248   # S114-r1: 3240 is not a multiple of 16 - the camera record gate refuses (button dead, D0A4 never leaves 0x4000)
OUT = b.ROOT / 'output/open-gate-s114'


def build():
    s94.WIDTH = WIDTH
    image, report = b107.build(real=True)
    report.update(step='S114-r1', base='S106 EG1630VE (S108 edit set, width 3248)',
                  width=WIDTH, height=2160, pasp=None,
                  camera_verified=False, open_gate_verified=False,
                  open_items=['P2 grid source measured on S114 output',
                              'P3 residual 7.14/8.27', 'P4 playback preview-path stall'])
    OUT.mkdir(parents=True, exist_ok=True)
    name = 'EG1630VL.BIN'
    (OUT / name).write_bytes(image)
    (OUT / (name[:-4] + '.json')).write_text(json.dumps(report, indent=1) + '\n',
                                             encoding='utf8')
    return image, report


if __name__ == '__main__':
    img, rep = build()
    print('S114', hex(len(img)), rep['sha256'][:16], 'width', rep['width'])
