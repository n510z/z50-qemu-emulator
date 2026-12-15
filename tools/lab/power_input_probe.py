# SPDX-License-Identifier: GPL-2.0-or-later
"""Trace the connection flags and the state-2 power decision in stock C2.60."""
import argparse
import json
import socket
import time
from pathlib import Path

from boot_health import calibration_nor, nor_inputs, snapshot
from session_z50 import Session
import z50_input


# 101e3ed4 loads [literal at 101e3f0c]+20. 101e3f14 tests bit 4.
CONNECTION_FLAGS = 0xc18bfbf8
CODE = {0x101e0172: 'capture_notification', 0x101e3f1c: 'connection_test',
        0x1006bcd2: 'power_decision', 0x10109cf4: 'calibration_result',
        0x1010d57c: 'after_1011f914', 0x1010d586: 'after_1011fb9e',
        0x1010d592: 'after_10120152', 0x1010d5b0: 'after_1010a2aa',
        0x1010d2fa: 'frame_wait', 0x1010d2fe: 'frame_wait_result',
        0x1010d5b6: 'end_of_sensor_setup'}
# Return sites in 1010d21c whose result contributes to its status mask.
SETUP_RETURNS = (0x1010d256, 0x1010d262, 0x1010d26e, 0x1010d27e, 0x1010d28c,
                 0x1010d294, 0x1010d2a0, 0x1010d2b6, 0x1010d2c0, 0x1010d2cc,
                 0x1010d2d8, 0x1010d2e8, 0x1010d2ee, 0x1010d316, 0x1010d32a,
                 0x1010d338, 0x1010d346, 0x1010d352, 0x1010d360, 0x1010d366,
                 0x1010d374, 0x1010d37e, 0x1010d384)


def trace(session, seconds, hits, sensor_detail, follow_power=False):
    remote = session.remote
    code = dict(CODE)
    if follow_power:
        code.update({0x1005cf30: 'power_transition', 0x10099ec8: 'power_request'})
    if sensor_detail:
        code.update({pc: f'setup_return_{pc:x}' for pc in SETUP_RETURNS})
        code.update({0x1011b9fe: 'unsupported_sensor_column',
                     0x1011b5d4: 'correction_data_missing',
                     0x1011b5b4: 'correction_selector',
                     0x1011ba76: 'correction_return'})
    points = {name: f'1,{pc:x},2' for pc, name in code.items()}
    points['flags_write'] = f'2,{CONNECTION_FLAGS:x},4'

    def command(packet):
        result = remote.command(packet)
        if result != 'OK':
            raise RuntimeError(f'{packet}: {result}')

    for point in points.values():
        command('Z' + point)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        remote.send('c')
        remote.sock.settimeout(max(.1, deadline - time.monotonic()))
        try:
            stop = remote.receive()
        except socket.timeout:
            remote.sock.sendall(b'\x03')
            remote.sock.settimeout(10)
            remote.receive()
            break
        remote.sock.settimeout(10)
        thread = stop.split('thread:')[1].split(';')[0]
        command('Hg' + thread)
        regs = remote.registers()
        pc = int(regs['r15'], 16)
        kind = 'flags_write' if 'watch:' in stop else code[pc]
        hit = dict(kind=kind, elapsed=round(seconds - (deadline-time.monotonic()), 2),
                   thread=thread, registers=regs, power=z50_input.power_state(session),
                   flags=int.from_bytes(remote.memory(CONNECTION_FLAGS, 4), 'little'))
        if kind == 'power_decision':
            hit['message_word'] = int.from_bytes(remote.memory(int(regs['r5'], 16), 4), 'little')
        if kind == 'flags_write':
            hit['stack'] = remote.memory(int(regs['r13'], 16), 64).hex()
            hit['flag_request'] = remote.memory(int(regs['r4'], 16), 10).hex()
        if kind == 'capture_notification':
            hit['message_id'] = regs['r7']
            hit['table_index'] = remote.memory(int(regs['r4'], 16), 1)[0]
            hit['stack'] = remote.memory(int(regs['r13'], 16), 128).hex()
        if kind == 'correction_data_missing':
            hit['correction_pointer_address'] = hex(int(regs['r4'], 16) + 0x1c)
        hits.append(hit)
        command('z' + points[kind])
        command('Hc' + thread)
        remote.send('s')
        remote.receive()
        command('Hc-1')
        command('Z' + points[kind])
        if kind == 'power_decision' and not follow_power:
            break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=float, default=180)
    nor = parser.add_mutually_exclusive_group()
    nor.add_argument('--nor-partitions', type=Path)
    nor.add_argument('--calibration-nor', action='store_true')
    parser.add_argument('--sensor-detail', action='store_true',
                        help='Collect native sensor setup subcall return values')
    parser.add_argument('--follow-power', action='store_true',
                        help='Continue after the state-2 decision and trace power requests/transitions')
    parser.add_argument('--sensor-image', type=Path)
    parser.add_argument('--sd-image', type=Path)
    parser.add_argument('--paired-tg', action='store_true',
                        help='Exercise the existing experimental 0x80/0x10 timing source')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if not 0 < args.seconds <= 3600:
        parser.error('--seconds must be in (0, 3600]')
    env = z50_input.camera_status_env()
    env['Z50_EXMCU_LENS_ACK'] = '1'
    if args.paired_tg:
        env.update(Z50_TG_PERIODIC_TEST='1', Z50_TG_PAIRED_TEST='1')
    report = dict(hits=[], guest_writes=False)
    if args.nor_partitions or args.calibration_nor:
        options, report['nor'] = (calibration_nor() if args.calibration_nor
                                  else nor_inputs(args.nor_partitions))
        env.update(options)
    session = Session(args.output.stem, device_env=env, sensor_image=args.sensor_image,
                      sd_image=args.sd_image)
    report['provenance'] = session.provenance
    try:
        session.run_to(0x10035708, seconds=240)
        trace(session, args.seconds, report['hits'], args.sensor_detail, args.follow_power)
        report['final_state'] = snapshot(session)
    except Exception as exc:
        report['error'] = repr(exc)
    finally:
        session.close()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    return int('error' in report or not any(h['kind'] == 'power_decision' for h in report['hits']))


if __name__ == '__main__':
    raise SystemExit(main())
