# SPDX-License-Identifier: GPL-2.0-or-later
"""Boot one firmware N times and compare MULTISETS of capture-block MMIO writes.

The default-trace write ORDER varies run to run on the same binary (AGENTS,
e66b0740/d70c603f notes), so order-insensitive comparison is the point:
per-run we collect (address, final value, pc, lr) tuples from
Z50_CAPTURE_TRACE and compare their occurrence counts across runs. A boot whose write set
differs from another run is reported as flaky evidence, not noise.

Requires a built QEMU binary (emulator/build-windows.sh). This is a soak of
boot determinism only: no StartLV, no recording, no MOV is claimed.
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

from session_z50 import Session
from run_evidence import ROOT, qemu_binary
from guest_evidence import guest_fault_evidence

WRITE = re.compile(r'Z50_CAPTURE_TRACE W 0x([0-9a-f]+) value=0x([0-9a-f]+)'
                   r'(?: pc=0x([0-9a-f]+))?(?: lr=0x([0-9a-f]+))?')


def run_once(firmware, index, seconds, prefix='soak'):
    s = Session(f'{prefix}-{index:02d}', firmware=firmware,
                sd_image=ROOT/'emulator/.local/sd-lab.img',
                device_env={'Z50_CAPTURE_TRACE': '1'})
    error = None
    reached = False
    try:
        s.run_to(0x100531bc, seconds=seconds)
        reached = True
        s.run_for(1)
    except Exception as exc:
        error = repr(exc)
    finally:
        s.close()
    log = (s.out/'devices.log').read_text(errors='replace')
    writes = Counter((int(a, 16), int(v, 16), int(p, 16) if p else 0, int(l, 16) if l else 0)
                     for a, v, p, l in WRITE.findall(log))
    faults = guest_fault_evidence(s.out)
    return dict(directory=str(s.out), writes=writes, provenance=s.provenance,
                checkpoint_reached=reached, error=error,
                exceptions=faults.get('exceptions', []))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, default=ROOT/'output/usb-debug-s70r/EG1630UC.BIN')
    p.add_argument('--runs', type=int, default=5)
    p.add_argument('--seconds', type=int, default=240)
    p.add_argument('--output', type=Path, default=ROOT/'reports/soak-boot.json')
    a = p.parse_args()
    if a.runs < 2 or a.seconds < 1:
        p.error('Use at least two runs and a positive timeout')
    report = dict(firmware=str(a.firmware), runs=a.runs, qemu=str(qemu_binary()),
                  order_sensitive=False, scope='boot write-multiset soak; no LV/recording claim',
                  live_view_verified=False, recording_verified=False, cases=[])
    sets = []
    for index in range(a.runs):
        case = run_once(a.firmware, index, a.seconds, a.output.stem)
        sets.append(case.pop('writes'))
        report['cases'].append(case)
        print(f"run {index}: writes={len(sets[-1])} exceptions={case['exceptions']}", flush=True)
    reference = sets[0]
    report['write_set_sizes'] = sorted(len(s) for s in sets)
    report['write_counts'] = [sum(s.values()) for s in sets]
    report['symmetric_difference_vs_run0'] = [len(set(s) ^ set(reference)) for s in sets]
    report['sample_differences'] = [[list(map(hex,x)) for x in sorted(set(s) ^ set(reference))[:16]] for s in sets]
    report['write_sets_identical'] = all(set(s) == set(reference) for s in sets)
    report['write_multisets_identical'] = all(s == reference for s in sets)
    report['all_runs_reached_checkpoint'] = all(c['checkpoint_reached'] and not c['error'] and not c['exceptions']
                                               for c in report['cases'])
    report['passed'] = bool(reference and report['write_multisets_identical']
                           and report['all_runs_reached_checkpoint']
                           and all(c['provenance'].get('source_matches_build_manifest')
                                   and c['provenance'].get('binary_matches_build_manifest') for c in report['cases']))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('write_set_sizes', 'write_sets_identical', 'passed')}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
