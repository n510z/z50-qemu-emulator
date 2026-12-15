# SPDX-License-Identifier: GPL-3.0-or-later
"""S37 in full QEMU: the RAW-window hook rewrites only the 4K mode-13 window.

Native call 0x101159d8(0, r1, r2) with debugger-supplied structs (explicit
fixtures in the S36-diag camera layout: r1 = x0 byte, y0, width, rows;
r2 halfword 1 = y0) on S35 (reference) and S37:
  * 4K window (56, 186, 5600, 3174): S35 writes 0x00ba0038 / 0x0c6615e0 /
    0x000000ba; S37 must write 0x00be0038 / 0x0e9015e0 / 0x000000be.
  * 1080p window (56, 110, 5600, 1058): S37 must equal S35.
RAW-block writes are taken from the device log (Z50_MMIO). No capture pipeline.
"""
import argparse
import json
from pathlib import Path
import re
import sys

from session_z50 import Session
import record_probe
from guest_evidence import guest_fault_evidence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b

HOOK = 0x101159d8
W = re.compile(r'Z50_(?:CAPTURE_TRACE W|MMIO W) 0x([0-9a-f]+) (?:size=\d+ )?value=0x([0-9a-f]+)')
CASES = {'4k_mode13': (56, 186, 5600, 3174), 'fhd_mode15': (56, 110, 5600, 1058)}


def blob(x0, y0, w, rows):
    a = bytearray(0x40)
    a[0] = x0
    a[2:8] = y0.to_bytes(2, 'little') + w.to_bytes(2, 'little') + rows.to_bytes(2, 'little')
    r2 = bytearray(0x40)
    r2[2:4] = y0.to_bytes(2, 'little')
    return bytes(a) + bytes(r2)


def run(firmware, prefix, case):
    s = Session(prefix, firmware=firmware, sd_image=ROOT/'emulator/.local/sd-lab.img',
                device_env={'Z50_CAPTURE_TRACE': '1'})
    try:
        s.run_to(0x100531bc)
        s.run_for(1)
        r0, _ = record_probe.call_on(s, '02', HOOK, [0, ('scratch', 0), ('scratch', 0x40)],
                                     payload=blob(*CASES[case]), seconds=20)
        out = dict(r0=hex(r0), outcome='completed')
    except Exception as e:
        out = dict(outcome='emulation_error', error=str(e)[:300])
    finally:
        s.close()
    log = (s.out/'devices.log').read_text(encoding='utf-8', errors='replace')
    out['writes'] = {m[1]: m[2] for m in W.finditer(log) if m[1].startswith('20068')}
    out['guest_faults'] = guest_fault_evidence(s.out)['exceptions']
    out['provenance'] = s.provenance
    out['directory'] = str(s.out)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--reference', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    res = {}
    for case in CASES:
        res[case] = dict(reference=run(a.reference, f'{a.output.stem}-{case}-ref', case),
                         hooked=run(a.firmware, f'{a.output.stem}-{case}-s37', case))
    ref4, s4 = res['4k_mode13']['reference']['writes'], res['4k_mode13']['hooked']['writes']
    expect4 = {'20068508': '00be0038', '2006850c': '0e9015e0', '20068814': '000000be'}
    ok4 = (ref4.get('20068508') == '00ba0038' and ref4.get('2006850c') == '0c6615e0'
           and all(s4.get(k) == v for k, v in expect4.items())
           and {k: v for k, v in s4.items() if k not in expect4} == {k: v for k, v in ref4.items() if k not in expect4})
    okf = res['fhd_mode15']['reference']['writes'] == res['fhd_mode15']['hooked']['writes'] != {}
    faults = [x for c in res.values() for r in c.values() for x in r['guest_faults']]
    errors = [r.get('error') for c in res.values() for r in c.values() if r.get('error')]
    report = dict(firmware=b.sha(a.firmware.read_bytes()), reference=b.sha(a.reference.read_bytes()), cases=res,
                  rewrite_4k_ok=ok4, passthrough_fhd_ok=okf, faults=faults, errors=errors,
                  passed=ok4 and okf and not faults and not errors,
                  fixtures='debugger-supplied r1/r2 structs; no sensor/ISP')
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps(dict(passed=report['passed'], rewrite_4k_ok=ok4, passthrough_fhd_ok=okf,
                          s37_4k=s4, ref_4k=ref4, errors=errors, faults=len(faults))))
    return 0 if report['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
