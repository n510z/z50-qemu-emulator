# SPDX-License-Identifier: GPL-2.0-or-later
"""Execute native TG/RAW writers and CPU reads in full QEMU.

Synthetic structures are debugger input on a saved task stack. No camera logs,
firmware patches, host MMIO writes or synthesized completion events are used.
This verifies register transport only, not frame timing or a running sensor.
"""
import argparse
import json
from pathlib import Path
import struct

from session_z50 import Session
from record_probe import call_on
from guest_evidence import guest_fault_evidence
from mmio_evidence import summarize_observations


def native_read(session, address, length):
    # The call transport enters Thumb state. 0x10172fb0 is the native
    # BX PC veneer into the ARM memcpy body at 0x10172fb4.
    call_on(session, '02', 0x10172fb0,
            [('scratch', 0), address, length], payload=bytes(length), seconds=20)
    return bytes.fromhex(session.audit[-1]['scratch']['result'])


def run(firmware, prefix, enabled):
    env = {'Z50_CAPTURE_OBSERVE': '1'}
    if enabled:
        env['Z50_TG_MODEL'] = '1'
    session = Session(prefix, firmware=firmware, device_env=env)
    report = dict(provenance=session.provenance, directory=str(session.out), model=enabled,
                  fixtures='saved stack structures and native calls; no sensor or frame generator', cases=[])
    try:
        session.run_to(0x100531bc)
        session.run_for(1)
        # Unwritten register: read by the guest CPU, not the debugger.
        report['reset_read'] = native_read(session, 0x2006123c, 4).hex()
        if report['reset_read'] != '00000000':
            raise AssertionError('Unexpected TG retained-register reset')
        for seed, rows in ((0x10203040, 0x345), (0x50607080, 0x789)):
            tg = bytearray(0x28)
            struct.pack_into('<IIH', tg, 0, seed, seed ^ 0x11111111, rows)
            call_on(session, '02', 0x100d97bc, [0, ('scratch', 0)], payload=bytes(tg), seconds=20)
            values = struct.unpack('<3I', native_read(session, 0x20061234, 12))
            expected = (seed, seed ^ 0x11111111, rows)
            # RAW geometry comes from its own native driver structure, not TG.
            raw = bytearray(0x80)
            raw[0] = 12
            struct.pack_into('<HHH', raw, 2, 34, 640, 480)
            struct.pack_into('<H', raw, 0x42, 34)
            call_on(session, '02', 0x101159d8,
                    [0, ('scratch', 0), ('scratch', 0x40)], payload=bytes(raw), seconds=20)
            raw_values = struct.unpack('<2I', native_read(session, 0x20068508, 8))
            case = dict(input=tg.hex(), tg=list(values), expected_tg=list(expected),
                        raw=list(raw_values), expected_raw=[0x0022000c, 0x01e00280])
            case['passed'] = values == expected and raw_values == (0x0022000c, 0x01e00280)
            report['cases'].append(case)
        report['outcome'] = 'completed'
    except Exception as exc:
        report.update(outcome='emulation_error', error=repr(exc))
    finally:
        session.close()
    report['guest_faults'] = guest_fault_evidence(session.out)
    report['observations'] = summarize_observations(session.out/'devices.log')
    log = (session.out/'devices.log').read_text(encoding='utf-8', errors='replace')
    report['unmodeled'] = [line for line in log.splitlines() if 'UNMODELED' in line]
    report['passed'] = (report['outcome'] == 'completed'
                        and len(report['cases']) == 2 and all(c['passed'] for c in report['cases'])
                        and not report['guest_faults']['exceptions'])
    # Retaining native configuration registers is unconditional. The legacy
    # flag must not change this contract or fabricate frame completion.
    report['register_retention_requires_model_flag'] = False
    report.update(frame_timing_validated=False, capture_pipeline_validated=False)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    rows = [run(args.firmware, args.output.stem + suffix, enabled)
            for suffix, enabled in (('-off', False), ('-on', True))]
    report = dict(cases=rows, passed=all(r['passed'] for r in rows))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': report['passed'], 'outcomes': [r['outcome'] for r in rows]}))
    return int(not report['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
