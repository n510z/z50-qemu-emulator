# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute bounded S70R service helpers in QEMU.

Checks the unchanged stock sub-command table, three operation-table wrappers,
and a short-container response helper. Explicit debugger calls and synthetic
contexts do not verify USB transport, a live PTP session, or the S76 hang.
The real service entry requires a valid live session and is left untested.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

from session_z50 import Session
import record_probe
from guest_evidence import guest_fault_evidence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b            # noqa: E402
import build_usb_debug_s69 as s69  # noqa: E402
import build_usb_debug_s70r as s70  # noqa: E402

PTP_ENTRY = 0x1053d676           # TZ v10 "dispatcher 0x1053d677" (Thumb)
LOOKUP = 0x10328538
GETTER = 0x10328534
RESPONSE_SEND = 0x1041998a
SHORT_CONTAINER_FN = 0x1053d6ae  # rejects containers with length < 2: 0x201D


def call(s, fn, args, seconds=20):
    return record_probe.call_on(s, '02', fn, args, seconds=seconds)[0]
SETTING_GET = s69.SETTING_GET


def ptp_container(opcode, params, trans_id=1):
    body = struct.pack('<HHI', 1, opcode, trans_id) + b''.join(struct.pack('<I', p) for p in params)
    return struct.pack('<I', len(body) + 4) + body


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, default=ROOT/'output/usb-debug-s70r/EG1630UC.BIN')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    raw = a.firmware.read_bytes()
    layout = {k: int(v, 16) for k, v in
              json.loads(a.firmware.with_suffix('.json').read_text(encoding='utf-8'))['debug_layout'].items()}
    report = dict(firmware=str(a.firmware), usb_transport_modeled=False,
                  provenance={}, passed=False, ptp_transport_verified=False,
                  s76_hang_reproduced=False, dispatcher_session_verified=False)
    s = Session(a.output.stem, firmware=a.firmware, sd_image=ROOT/'emulator/.local/sd-lab.img')
    report['directory'] = str(s.out)
    try:
        s.run_to(0x100531bc, seconds=240)
        s.run_for(1)
        report['provenance'] = s.provenance

        # 1. Live table identity: the boot registrar must have built the
        #    unchanged stock sub-command table where the manifest says.
        table = layout['table']
        report['getter_table'] = dict(got=hex(call(s, GETTER, [])), want=hex(table),
                                      ok=call(s, GETTER, []) == table)

        # 2. Native sub-command lookup through the real ordered-search util.
        # Stock sub-command records stay resolvable in the (unrelocated)
        # S70R table; the FEE0/FEE1/FEE2 wrappers live in the OPERATION table
        # (0x11387fe0 +0x10/+0x14 patch points), not among sub-commands.
        # F02D must resolve; the unknown FD01 must NOT (camera rejects it
        # cleanly with 0x2006/0x201D); F001 availability depends on the
        # service-session precondition, so its result is recorded, not gated.
        report['lookup'] = {}
        for code in (0xF02D, 0xFD01, 0xF001):
            got = call(s, LOOKUP, [table, code])
            report['lookup'][hex(code)] = dict(got=hex(got),
                                               found=bool(got) and got != table)
        report['operation_pointers'] = {}
        for at, name in zip(s70.PATCH_POINTS, ('dispatch_fd', 'dispatch_ff_begin', 'dispatch_ff_data')):
            got = int.from_bytes(s.remote.memory(at, 4), 'little')
            report['operation_pointers'][hex(at)] = dict(got=hex(got),
                                                         ok=got == layout[name] | 1)

        # 3. Movie-mode gate through the measured setting (0x158e == 1 in movie).
        gate = call(s, SETTING_GET, [s70.GATE_SETTING, 0, 0, 0])
        report['movie_gate_setting'] = dict(value=gate, movie_when=1)

        # 4. Short-container rejection through the real response sender:
        #    the function at 0x1053d6ae answers 0x2001/0x201D for length < 2
        #    exactly as the camera did for unknown sub-commands.
        ctx = 0xd0395000
        record_probe.write(s, ctx, struct.pack('<I', 0) * 8)  # length word stays 0
        rejected = call(s, SHORT_CONTAINER_FN, [0, ctx])
        report['short_container'] = dict(returned=rejected,
                                         expected=1,  # 1 = rejected via 0x201D path
                                         ok=rejected == 1)

        report['dispatcher_entry'] = dict(tested=False, reason='Requires a valid live service context')

        report['outcome'] = 'completed'
    except Exception as e:
        report['outcome'], report['error'] = 'emulation_error', str(e)[:400]
    finally:
        s.close()
    report['guest_faults'] = guest_fault_evidence(s.out)
    report['passed'] = (report.get('outcome') == 'completed'
                        and report.get('getter_table', {}).get('ok')
                        and report.get('lookup', {}).get('0xf02d', {}).get('found')
                        and not report.get('lookup', {}).get('0xfd01', {}).get('found')
                        and all(v.get('ok') for v in report.get('operation_pointers', {}).values())
                        and report.get('short_container', {}).get('ok')
                        and not report['guest_faults'].get('exceptions')
                        and s.provenance.get('source_matches_build_manifest')
                        and s.provenance.get('binary_matches_build_manifest'))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1)+'\n', encoding='utf-8')
    print(json.dumps({k: report.get(k) for k in ('passed', 'outcome', 'error',
                                                 'movie_gate_setting', 'short_container')}))
    return 0 if report['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
