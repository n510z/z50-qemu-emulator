# SPDX-License-Identifier: GPL-3.0-or-later
"""S49 in full QEMU: the sensor-window rewrite on the channel-8 FIFO filler.

Native call 0x1006990c(ctx) on S45 (reference) and S49 with a debugger-supplied
transaction context on a saved task stack (explicit fixture): [ctx+0x1c] =
0x2c0a0800 (channel 8 data register), [ctx+0x20] = FIFO room, [ctx+0x28] =
buffer, [ctx+0x2c] = 24 halfwords, [ctx+0x30] = 0. Buffers are the camera's
register-0x0000 frames from S48-diag: 4K (308/3174) and photo LV (106/1132).
Checks: S49 replaces [ctx+0x28] by the scratch copy with (31, 3728) only for
the 4K frame, leaves the original buffer bytes unchanged, and the data bytes
written to 0x2c0a0800 (Z50_CAPTURE_OBSERVE) differ from S45 only in the four
window bytes; the photo-LV frame is byte-identical to S45. No sensor model.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

from session_z50 import Session
import record_probe
from guest_evidence import guest_fault_evidence
from mmio_evidence import observations

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b

FILLER, SCRATCH = 0x1006990c, 0xd0395e00
CTX = 0xd0390000                                   # unused pool 0x1f RAM (debugger fixture)
FRAMES = {
    '4k': '81 00 00 0c 21 00 00 00 00 00 02 00 00 34 01 66 0c 04 00 00 a0 00 00 00',
    'photo_lv': '81 00 00 1c 20 00 00 00 00 00 02 00 00 6a 00 6c 04 04 00 00 50 00 00 00',
}


def payload(frame):
    data = bytes.fromhex(frame)
    ctx = bytearray(0x40)
    struct.pack_into('<I', ctx, 0x1c, 0x2c0a0800)
    struct.pack_into('<I', ctx, 0x20, 32)          # FIFO room
    struct.pack_into('<I', ctx, 0x28, CTX + 0x40)
    struct.pack_into('<I', ctx, 0x2c, len(data))
    struct.pack_into('<I', ctx, 0x30, 0)
    buf = b''.join(struct.pack('<H', x) for x in data)
    return bytes(ctx) + buf, len(data)


def run(firmware, prefix, case):
    blob, n = payload(FRAMES[case])
    s = Session(prefix, firmware=firmware, device_env={'Z50_CAPTURE_OBSERVE': '1'})
    out = dict(case=case)
    try:
        s.run_to(0x100531bc)
        s.run_for(1)
        record_probe.write(s, CTX, blob)            # explicit fixture: ctx + buffer
        try:
            record_probe.call_on(s, '02', FILLER, [CTX], seconds=20)
            out['call'] = 'returned'
        except RuntimeError as exc:
            # The FIFO loop stalls after the first byte in QEMU (no FIFO-drain model)
            # for the reference too; the hook acts before the first byte.
            out['call'] = 'stalled_after_first_byte' if "'r4': '0x2c0a0800'" in str(exc) else repr(exc)[:200]
        after = s.remote.memory(CTX, len(blob))
        out['ctx_buffer_pointer'] = hex(struct.unpack_from('<I', after, 0x28)[0])
        out['original_buffer_after'] = bytes(after[0x40 + 2*i] for i in range(n)).hex(' ')
        copy = s.remote.memory(SCRATCH, 2*n)
        out['scratch_copy'] = bytes(copy[2*i] for i in range(n)).hex(' ')
        out['outcome'] = 'completed'
    except Exception as exc:
        out.update(outcome='emulation_error', error=repr(exc)[:300])
    finally:
        s.close()
    out['ch8_data_bytes'] = ' '.join(f"{r['value'] & 0xff:02x}" for r in observations(s.out/'devices.log')
                                     if r['addr'] == 0x2c0a0800 and r['op'] == 'W')
    out['guest_faults'] = guest_fault_evidence(s.out)['exceptions']
    out['provenance'] = s.provenance
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--reference', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--new-start', type=int, default=31, help='expected rewritten first row (S49 31, S50 32)')
    a = p.parse_args()
    res = {case: dict(reference=run(a.reference, f'{a.output.stem}-{case}-ref', case),
                      hooked=run(a.firmware, f'{a.output.stem}-{case}-s49', case)) for case in FRAMES}
    k, ph = res['4k'], res['photo_lv']
    want4k = FRAMES['4k'].replace('34 01 66 0c', f'{a.new_start & 0xff:02x} {a.new_start >> 8:02x} 90 0e')
    ok4k = (k['hooked'].get('scratch_copy') == want4k and k['hooked'].get('ctx_buffer_pointer') == hex(SCRATCH)
            and k['hooked'].get('original_buffer_after') == FRAMES['4k']
            and k['reference'].get('ctx_buffer_pointer') != hex(SCRATCH))
    okph = (ph['hooked'].get('ctx_buffer_pointer') == ph['reference'].get('ctx_buffer_pointer') == hex(CTX + 0x40)
            and ph['hooked'].get('original_buffer_after') == FRAMES['photo_lv']
            and ph['hooked'].get('ch8_data_bytes') == ph['reference'].get('ch8_data_bytes'))
    same_call = all(c['hooked'].get('call') == c['reference'].get('call') for c in res.values())
    wire4k = dict(reference=k['reference'].get('ch8_data_bytes'), hooked=k['hooked'].get('ch8_data_bytes'))
    faults = [x for c in res.values() for r in c.values() for x in r['guest_faults']]
    errors = [r.get('error') for c in res.values() for r in c.values() if r.get('error')]
    report = dict(firmware=b.sha(a.firmware.read_bytes()), reference=b.sha(a.reference.read_bytes()), cases=res,
                  rewrite_4k_ok=ok4k, passthrough_photo_ok=okph, wire_4k=wire4k, faults=faults, errors=errors,
                  same_call_behaviour_as_reference=same_call,
                  passed=ok4k and okph and same_call and not faults and not errors,
                  fixtures='debugger-supplied ctx/buffer from S48 camera frames; no sensor model')
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps(dict(passed=report['passed'], rewrite_4k_ok=ok4k, passthrough_photo_ok=okph, wire_4k=wire4k,
                          errors=errors, faults=len(faults)), indent=1))
    return 0 if report['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
