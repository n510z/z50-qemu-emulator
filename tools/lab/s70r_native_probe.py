# SPDX-License-Identifier: GPL-3.0-or-later
"""S70R in QEMU: unchanged native table, operation pointers, movie getter and
appended range checker. No USB senders, no camera transport or rollback claim.
Calls use a saved task frame after boot; gate value is emulated state only.
"""
import argparse
import json
import struct
from pathlib import Path
import sys

from session_z50 import Session
import record_probe
from guest_evidence import guest_fault_evidence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b  # noqa: E402
import build_usb_debug_s69 as s69  # noqa: E402
import build_usb_debug_s70r as s70  # noqa: E402

GETTER, LOOKUP = 0x10328534, 0x10328538


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, default=ROOT/'output/usb-debug-s70r/EG1630UC.BIN')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    raw = a.firmware.read_bytes()
    layout = {k: int(v, 16) for k, v in
              json.loads(a.firmware.with_suffix('.json').read_text(encoding='utf-8'))['debug_layout'].items()}
    table = layout['table']
    report = dict(firmware=str(a.firmware), firmware_sha256=b.sha(raw), layout={k: hex(v) for k, v in layout.items()})
    s = Session(a.output.stem, firmware=a.firmware, sd_image=ROOT/'emulator/.local/sd-lab.img')
    report['directory'] = str(s.out)
    report['provenance'] = s.provenance
    report['usb_round_trip_verified'] = False
    try:
        s.run_to(0x100531bc, seconds=240)
        s.run_for(1)
        call = lambda fn, args: record_probe.call_on(s, '02', fn, args, seconds=20)[0]
        report['getter'] = hex(call(GETTER, []))
        report['getter_ok'] = int(report['getter'], 16) == table
        expect = {code: table + i*s69.REC for i, code in enumerate(
            struct.unpack_from('<H', raw, table - b.BASE + i*s69.REC)[0] for i in range(161))}
        report['lookup'] = {}
        for code in (0xF001, 0xF02D, 0xC001, s69.CODE_READ, s69.CODE_PROBE, s69.CODE_WORDS, 0xFD01):
            got = call(LOOKUP, [table, code])
            report['lookup'][hex(code)] = dict(got=hex(got), want=hex(expect.get(code, 0)),
                                               ok=got == expect.get(code, 0))
        report['gate_value_qemu'] = call(s69.SETTING_GET, [s70.GATE_SETTING, 0, 0, 0])
        report['operation_pointers'] = {}
        for at,name in zip(s70.PATCH_POINTS,('dispatch_fd','dispatch_ff_begin','dispatch_ff_data')):
            got = int.from_bytes(s.remote.memory(at,4),'little')
            report['operation_pointers'][hex(at)] = dict(got=hex(got),ok=got==layout[name]|1)
        report['chk'] = {}
        for addr, n, ranges, want in ((0xc0001000, 0x10, 'word_ranges', 1), (0x20069e70, 4, 'word_ranges', 1),
                                      (0x24070000, 4, 'word_ranges', 0), (0x20069e70, 4, 'ram_ranges', 0)):
            got = call(layout['chk'], [addr, n, layout[ranges]])
            report['chk'][f'{addr:#x}+{n:#x} {ranges}'] = dict(got=got, ok=got == want)
        report['outcome'] = 'completed'
    except Exception as e:
        report['outcome'], report['error'] = 'emulation_error', str(e)[:400]
    finally:
        s.close()
    report['guest_faults'] = guest_fault_evidence(s.out)
    report['passed'] = (report['outcome'] == 'completed' and report.get('getter_ok')
                        and all(v['ok'] for v in report.get('lookup', {}).values())
                        and all(v['ok'] for v in report.get('chk', {}).values())
                        and all(v['ok'] for v in report.get('operation_pointers', {}).values())
                        and s.provenance.get('source_matches_build_manifest')
                        and s.provenance.get('binary_matches_build_manifest')
                        and not report['guest_faults'].get('exceptions'))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps(report, indent=1))
    return 0 if report['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
