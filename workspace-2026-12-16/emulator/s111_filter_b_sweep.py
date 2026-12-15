# SPDX-License-Identifier: GPL-2.0-or-later
"""S111 Ф6a: native-pipeline b-sweep on S77 (the S73-compatible OVR hook),
first SAVED reports of native_pipeline_probe --filter-b.

Camera evidence [К] (S93 live sweep at width 3446): accepted b window
738..1392; 492 and 2708 stall the resizer at ~8 lines (S63..S72 signature).
The model's acceptance table refuses (3446,492) and accepts (3446,738)
[К]. This driver runs the native QEMU pipeline for the camera-proven
points and writes one JSON per run under reports/:

  b=492  -> expect stall            (camera S63..S72)
  b=738  -> expect frames           (camera S73..S76)
  b=1392 -> upper accepted edge     (camera S93)
  b=2708 -> expect stall            (camera S93)

Emulator results are MODEL evidence, never a camera prediction; the sweep
documents that the override mechanics + engine reproduce the camera-shaped
behaviour at each point.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FW = ROOT / 'output/open-gate-s77/EG1630UJ.BIN'
POINTS = [492, 738, 1392, 2708]


def main():
    results = {}
    for b in POINTS:
        out = ROOT / ('reports/s111-native-pipeline-s77-b%d.json' % b)
        if out.exists():
            print('exists, skip:', out.name)
        else:
            code = subprocess.call(
                [sys.executable, str(ROOT / 'emulator/native_pipeline_probe.py'),
                 '--firmware', str(FW), '--output', str(out), '--filter-b', str(b)])
            print('b=%d exit=%d -> %s' % (b, code, out.name))
        try:
            results[b] = json.loads(out.read_text(encoding='utf8'))
        except Exception as e:
            results[b] = {'error': str(e)}
    summary = {}
    for b, rep in results.items():
        summary[b] = {k: rep.get(k) for k in
                      ('frames_transferred', 'line_count', 'isp_failure',
                       'prediction', 'producer', 'consumer') if k in rep}
        # tolerate nested shapes
        if 'frames' in rep and 'frames_transferred' not in rep:
            summary[b]['frames'] = rep['frames']
    out = ROOT / 'reports/s111-filter-b-sweep.json'
    out.write_text(json.dumps(dict(source=str(FW), points=POINTS,
                                   summary=summary,
                                   camera_evidence='S93 window 738..1392; '
                                                   '492/2708 stall [K]'),
                              indent=1, default=str) + '\n', encoding='utf8')
    print(json.dumps(summary, indent=1, default=str)[:800])
    print('sweep report:', out)


if __name__ == '__main__':
    main()
