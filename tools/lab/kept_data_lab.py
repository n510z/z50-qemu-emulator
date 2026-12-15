# SPDX-License-Identifier: GPL-3.0-or-later
"""Native KeptData decoder/callback contracts, not an MCU or capture model.

The notification sink only observes calls and returns zero (ignored by the
dispatcher). The separate notification experiment STOPS at the property/RTOS
boundary: no successful property write or live-view startup is invented.
"""
import argparse
import json
from pathlib import Path
import struct

from recording_lab import Context, RAM, ROOT, load_image, sha
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_LR

DECODE = 0x102425d4
DISPATCH = 0x1008e93a
NOTIFY = 0x101e500e
READY_EVENT = 0x03020008
FAILURE_EVENT = 0x03020007
PROPERTY_SET = 0x10172710
FLAG_SET = 0x10173180


def initial_packet(status):
    """Synthetic id=1 body; zero-length kept-data sections, NOT camera data."""
    body = bytearray(0xf0)
    body[0], body[4] = 1, status
    return bytes(body)


def decode_and_dispatch(image, status, declared_length=0xf0):
    c = Context(image)
    # Decoder scratch BSS, intentionally initialized; no peripheral registers.
    c.map(0xc2553f00, 0x1000)
    c.write(RAM, initial_packet(status))
    c.word(RAM + 0x200, 0)
    # Execute the real service binding, startup registration and client binding.
    c.call(0x10068964)
    c.call(0x100689c8, (2,))
    c.call(0x10068a6c, (NOTIFY | 1,))
    notifications = []

    def observe_notification(u, address, size, data):
        event, ptr = u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)
        notifications.append({'event': hex(event), 'payload_pointer': hex(ptr),
                              'words': list(struct.unpack('<4I', u.mem_read(ptr, 16))) if ptr else None})
        # Observation boundary, not DataService completion. Caller ignores r0.
        u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    hook = c.u.hook_add(UC_HOOK_CODE, observe_notification, begin=NOTIFY, end=NOTIFY)
    try:
        accepted = c.call(DECODE, (RAM, declared_length, RAM + 0x200))
        message = c.read_word(RAM + 0x200)
        result = {'wire_id': 1, 'wire_status': status, 'declared_length': declared_length,
                  'decoder_return': accepted, 'notifications': notifications,
                  'fixture': 'synthetic KeptData body, zero section lengths; callback observation sink returns 0'}
        if accepted and message:
            result['decoded_type'] = c.u.mem_read(message, 1)[0]
            c.call(DISPATCH, (message,))
        result['verdict'] = 'decoded_to_observation_boundary' if accepted else 'native_decoder_rejected'
        return result
    finally:
        c.u.hook_del(hook)


def notification_boundary(image, event):
    c = Context(image)
    reached = []

    def stop(u, address, size, data):
        reached.append({'pc': hex(address), 'args': [hex(u.reg_read(reg)) for reg in
                        (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]})
        u.emu_stop()

    hooks = [c.u.hook_add(UC_HOOK_CODE, stop, begin=a, end=a) for a in (PROPERTY_SET, FLAG_SET)]
    try:
        try:
            c.call(NOTIFY, (event, 0))
        except AssertionError:
            # Context requires a full return; this experiment intentionally stops.
            if not reached or c.u.reg_read(UC_ARM_REG_PC) != int(reached[-1]['pc'], 16):
                raise
        return {'event': hex(event), 'boundaries': reached,
                'verdict': 'unknown_after_service_boundary' if reached else 'returned_without_service',
                'property_write_executed': False, 'recording_started': None, 'movie_written': False}
    finally:
        for hook in hooks:
            c.u.hook_del(hook)


def run(path):
    image = load_image(path)
    report = {'schema': 1, 'firmware': str(Path(path).resolve()), 'sha256': sha(image),
              'scope': 'native decoder, callback binding and branching with explicit observation boundaries',
              'sensor_emulated': False, 'movie_written': False, 'cases': []}
    for status, length in [(0, 240), (1, 240), (2, 240), (1, 241)]:
        try:
            report['cases'].append(decode_and_dispatch(image, status, length))
        except Exception as exc:
            report['cases'].append({'wire_status': status, 'declared_length': length,
                                    'verdict': 'emulation_error', 'error': repr(exc)})
    for event in (READY_EVENT, FAILURE_EVENT, 0x03020009):
        try:
            report['cases'].append(notification_boundary(image, event))
        except Exception as exc:
            report['cases'].append({'event': hex(event), 'verdict': 'emulation_error', 'error': repr(exc)})
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, default=ROOT / 'firmware/extracted/z50-eg-stock.bin')
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new evidence file')
    report = run(args.firmware)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return int(any(c['verdict'] == 'emulation_error' for c in report['cases']))


if __name__ == '__main__':
    raise SystemExit(main())
