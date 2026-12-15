# SPDX-License-Identifier: GPL-3.0-or-later
"""QEMU experiment, not for the camera: the S138 loader test image with SUSTEST.NKA instead of HELLO.NKA.

Proves tk_sus_tsk / tk_rsm_tsk (function codes 0x18 / 0x19, no stock wrapper) and the task table walk of
tools/nka/exclusive.h on the real kernel: emulator/diag_task_probe.py --mounted-sd, file A:\\WDHELLO.BIN.
"""
import argparse
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import build_z50 as b  # noqa: E402
import build_nka as nka  # noqa: E402
import build_open_gate_s138 as s138  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    out = (a.output or b.ROOT/'output/diag-s139-sus'/s138.OUT_NAME).resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    real = nka.build_app
    nka.build_app = lambda name: real('sustest')
    try:
        image, report = s138.build(qemu_test=True)
    finally:
        nka.build_app = real
    report.update(step='S139-sus-qemu-test', artifact_type='QEMU experiment, not for the camera', embedded_app='SUSTEST.NKA')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image))))


if __name__ == '__main__':
    main()