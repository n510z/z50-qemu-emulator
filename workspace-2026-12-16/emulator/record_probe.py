# SPDX-License-Identifier: GPL-2.0-or-later
"""Fire the native movie-record request in full QEMU and trace the record path.

The recorder module task (object 0xc18169e4, handler 0x10255f4a) builds the
record request on event 0x10 (0x10255b2c -> 0x1026e104 -> record control
0x1026cf3e). This probe sets the recorder snapshot 0xc288fe10 and property
0x151c as explicit fixtures, raises that event through the native event API
0x10172e60, and records hardware-breakpoint hits on the record path.

A trace is evidence of which native stages ran. It is not a movie: the sensor,
encoder hardware and file writes are reported separately and never stubbed.
"""
from pathlib import Path
import argparse
import json
import socket
import time
from session_z50 import Session, sd_copy, discard_sd_copy
import fat_list
from boot_z50 import IMAGES
import z50_addresses as a

RECORDER_TASK = 0xc18169e4      # 0x10172e60(obj, bits) sets obj+0x20 flags
SET_EVENT = 0x10172e60
RECORD_EVENT = 0x10
SNAPSHOT = 0xc288fe10           # property snapshot read by 0x10255532
PROPERTY_151C = 0xc24df40c      # storage behind property_get(0x151c)
MENU_QUALITY_B04 = 0xc24e9708   # storage behind property_get(0xb04), the menu value (S11 hook)
CONTROL_STATE = 0xc1f76ec0      # request buffer copied by 0x1026cf3e (+0 file count)
CONTROL_STAGE = 0xc1816a40      # stage byte and +4 result word

POINTS = {
    0x10255b2c: 'recorder: build record request',
    0x10255532: 'recorder: config from snapshot',
    0x1026e104: 'recorder: submit request',
    0x1026cf3e: 'control: prepare(request)',
    0x1026cb6e: 'control: start gate',
    0x1026cc4a: 'control: start gate accepted',
    0x1026cc36: 'control: start gate rejected',
    0x1026cfc0: 'control: start',
    0x1026cf94: 'control: start event',
    0x1026cf9e: 'control: stop event',
    0x1026cfb6: 'control: finalize event',
    0x1026caac: 'control: reset state',
    0x10276caa: 'encoder: setup',
    0x10276b42: 'encoder: buffer layout',
    0x10276bec: 'encoder: parameters',
    0x10276cbc: 'encoder: parameters built',
    0x10277d18: 'mux: setup',
    0x10292d32: 'encoder: service submit',
    0x1048d092: 'notify(kind, id, status)',
    0x103543c4: 'mode row read',
    0x1026cc98: 'control: start gate returned',
    0x1026cc50: 'control: prepare encoder/mux',
    0x102781da: 'mux: prepare event',
    0x1027723a: 'encoder: prepare A',
    0x10277240: 'encoder: prepare B',
    0x102761dc: 'capture: prepare A',
    0x102761e2: 'capture: prepare B',
    0x1028948a: 'mux: open container',
    0x10277ecc: 'mux: setup finished',
    0x102764aa: 'buffer: allocate(kind)',
    0x10276e4c: 'encoder task: events',
    0x10277ef0: 'mux task: events',
    0x10277276: 'start: encoder start',
    0x1026cfc6: 'start: encoder start returned',
    0x10276218: 'start: capture start',
    0x1027820c: 'start: mux start',
    0x1026ccb8: 'control: start returned (stage 2)',
    0x1048ce3c: 'frame timer: register encoder callback',
    0x1048cd9a: 'frame timer: arm(mode, multiple)',
    0x100de914: 'hw timer: configure(id, cfg, callback)',
    0x100deac8: 'hw timer: start(id)',
    0x1048cd8a: 'frame timer: FIRED -> callback(1)',
    0x10276b32: 'encoder: ready callback',
    0x10294bfe: 'MOVFS: open precheck returned',
    0x10294c04: 'MOVFS: precheck ok, read result',
    0x10294c0c: 'MOVFS: lock request queue',
    0x10294c10: 'MOVFS: queue locked',
    0x10294c20: 'MOVFS: queue busy/failed',
    0x10294c2a: 'MOVFS: open returns',
    0x10277e80: 'mux: open container returned',
    0x10294c72: 'MOVFS: post request event',
    0x10294c76: 'MOVFS: post request event returned',
    0x10294806: 'MOVFS_R task: events',
    0x1029457a: 'MOVFS_R: open (first request)',
    0x10295072: 'MOVFS_R: take request',
    0x10293d1e: 'MOVFS_R: execute request',
    0x10294882: 'MOVFS_R: reply callback',
}


_encoder_out = [0]


def capture(remote, regs):
    item = {'stage': POINTS.get(int(regs['r15'], 16), '?'),
            'lr': regs['r14'], 'r0': regs['r0'], 'r1': regs['r1'], 'r2': regs['r2']}
    pc = int(regs['r15'], 16)
    if pc == 0x101454c2:
        item['capture_state'] = int(regs['r0'], 16)
        item['frame_code'] = int(regs['r10'], 16)
    if pc == 0x10145500:
        item['image_info_pointer'] = regs['r0']
    if pc == 0x103543c4:
        item['native_mode'] = remote.memory(int(regs['r0'], 16), 3).hex()
    if pc == 0x100de914:
        item['timer_cfg'] = remote.memory(int(regs['r1'], 16), 0x1c).hex()
    if pc == 0x10255b62:
        # 0x102552cc(mode, 1, state, out): out+0 allowed byte, out+4 refusal bitmask.
        out = remote.memory(int(regs['r4'], 16), 8)
        item['record_allowed'] = out[0]
        item['refusal_mask'] = hex(int.from_bytes(out[4:8], 'little'))
        item['recorder_state'] = remote.memory(int(regs['r7'], 16), 0xc0).hex()
    if pc == 0x10292d32:
        # Encoder service request as submitted (r0/r1 blocks), for HIGH/NORMAL diff.
        item['r0_block'] = remote.memory(int(regs['r0'], 16), 0x40).hex()
        item['r1_block'] = remote.memory(int(regs['r1'], 16), 0x40).hex()
    if pc == 0x10276bec:
        _encoder_out[0] = int(regs['r1'], 16)
    if pc == 0x10276cbc and _encoder_out[0]:
        # Same 0x14-byte block recording_lab reads: +8 max bps, +0xc average bps.
        block = remote.memory(_encoder_out[0], 0x14)
        item['encoder_parameters_hex'] = block.hex()
        item['encoder_max_average_mbps'] = [int.from_bytes(block[o:o+4], 'little') / 1e6 for o in (8, 12)]
    if pc == 0x10255532:
        item['snapshot'] = remote.memory(SNAPSHOT, 0x10).hex()
    return item


def observe(session, seconds, points=None):
    """Like upstream run_to, but a timeout ends the window instead of failing."""
    r = session.remote
    armed = set(POINTS if points is None else points)
    hits = []
    for point in armed:
        assert r.command(f'Z1,{point:x},2') == 'OK'
    deadline = time.monotonic() + seconds
    try:
        while time.monotonic() < deadline and len(hits) < 400:
            r.send('c')
            r.sock.settimeout(max(.01, deadline - time.monotonic()))
            try:
                packet = r.receive()
            except socket.timeout:
                r.sock.sendall(b'\x03')
                r.sock.settimeout(5)
                packet = r.receive()
                break
            if 'thread:' not in packet:
                continue
            thread = packet.split('thread:')[1].split(';')[0]
            assert r.command('Hg' + thread) == 'OK'
            regs = r.registers()
            pc = int(regs['r15'], 16)
            if pc not in armed:
                continue
            hit = capture(r, regs)
            if points is not None:
                hit['stage'] = points[pc]
            hits.append(hit)
            assert r.command(f'z1,{pc:x},2') == 'OK'
            assert r.command('Hc' + thread) == 'OK'
            r.send('s'); r.sock.settimeout(5); r.receive()
            assert r.command('Hc-1') == 'OK'
            assert r.command(f'Z1,{pc:x},2') == 'OK'
    finally:
        for point in armed:
            r.command(f'z1,{point:x},2')
    session.packet = 'T02'
    return hits


E_ID = 0xffee0000              # invalid/unavailable ID; does not prove IDs are per CPU


# Task-context call sites observed per QEMU CPU thread: thread 01 passes the
# init checkpoint; thread 02 only regularly enters the delay service 0x10172d3e.
CALL_SITES = {'01': 0x100531bc, '02': 0x10172d3e}


def call_on(session, thread, function, args, **options):
    """Guest call from a task-context site on a chosen QEMU CPU thread ('01'/'02').

    MOVS_RM's flag previously returned E_ID from the other call context.
    SMP object IDs are not generally per CPU: domain, lifetime and calling
    context must be checked before attributing that observation to affinity.
    Returns the callee's r0.
    """
    original = session.run_to
    def run_to(address, seconds=20, **kw):
        for _ in range(30):
            for _ in range(16):
                original(CALL_SITES[thread], seconds, **kw)
                if f'thread:{thread};' in session.packet:
                    return
            # Advance virtual time briefly without breakpoint spam on the other core
            # so thread 02 can exit AF/LV/SD loops and reach 0x10172d3e.
            session.run_for(0.15)
        raise RuntimeError(f'Checkpoint never reached on thread {thread}')
    session.run_to = run_to
    try:
        result = session.input(function, args, **options)
    finally:
        del session.run_to
    return int(result['registers']['r0'], 16), result.get('observations', [])


def traced_call(session, thread, function, args, **options):
    """Arm the record-path points during the call: the other core may run the
    woken task before the call returns."""
    r0, seen = call_on(session, thread, function, args, observe=tuple(POINTS),
                       capture=lambda r, regs: capture(r, regs), **options)
    return r0, [{k: v for k, v in o.items() if k != 'registers'} for o in seen]


def write(session, address, data):
    assert session.remote.command(f'M{address:x},{len(data):x}:' + data.hex()) == 'OK'


# The request's file-path pointers are read later and asynchronously (MOVS_RM
# copies them, the mux copies the whole request to ctx+0x7c and opens
# ctx+0x98 = request+0x1c), so the string must outlive the guest call. It lives
# in a native heap allocation kept alive until the disposable QEMU session ends.
# EG flash must never be used for mutable request storage.
MALLOC = 0x10172348
MOVIE_PATH = b'A:\\DCIM\\100NZ_50\\DSC_0001.MOV\0'


def control_request(native, milliseconds, path=None):
    """0x70-byte request copied by 0x1026cf3e into CONTROL_STATE.

    +0 file count (<=10), +0x1c.. file-path pointers, +0x5c recordable ms,
    +0x66 native mode. A NULL path makes MOVFS strncpy from address 0.
    """
    request = bytearray(0x70)
    if path is not None:
        request[0:4] = (1).to_bytes(4, 'little')
        request[0x1c:0x20] = path.to_bytes(4, 'little')
    request[0x5c:0x60] = milliseconds.to_bytes(4, 'little')
    request[0x66:0x69] = bytes(native)
    return bytes(request)


MOVIE_CREATE = 0x1052fa42      # creates MOVS_RM 0x1026ce08, encoder, mux ... tasks
MOVIE_START = 0x1052fa6c       # resets their state (0x1026ce26 ...)


MOVFS_START = 0x1052f6de


def run(image, quality, seconds, prefix, firmware=None, sd_image=None, bring_up=False, start_movfs=False, milliseconds=1500000,
        timer_hz=0, h264_trace=False, extra_env=None):
    device_env = dict(extra_env or {})
    if timer_hz:
        device_env['Z50_TIMER_CLOCK0_HZ'] = timer_hz
    if h264_trace:
        device_env['Z50_H264_TRACE'] = 1   # discovery register file, encodes nothing
    session = Session(prefix, image, firmware, sd_image, device_env=device_env or None)
    result = {'image': image, 'menu_quality_151c': quality, 'fixtures': [], 'movie_written': False,
              'sensor_emulated': False, 'timer_clock0_hz_hypothesis': timer_hz or None}
    result['provenance'] = session.provenance
    try:
        session.run_to(a.INIT_CHECKPOINT, seconds=240)
        result['recorder_module_task_created'] = any(session.remote.memory(RECORDER_TASK, 0x40))
        result['record_control_task'] = session.remote.memory(CONTROL_STATE - 0x38 + 0x18, 8).decode('ascii', 'replace')
        if start_movfs:
            # Optional re-start of the movie file-system module (0x1052f6de ->
            # 0x10294b66 starts task MOVFS_R). Boot already runs it in QEMU.
            call_on(session, '01', MOVFS_START, [], seconds=20)
            result['fixtures'].append(f'native module start {MOVFS_START:#x}() (MOVFS_R task)')
            session.run_for(1)
        if bring_up:
            # Native movie-pipeline task creation and start (normally on entering movie mode).
            for function in (MOVIE_CREATE, MOVIE_START):
                session.input(function, [], seconds=20)
                result['fixtures'].append(f'native movie bring-up {function:#x}()')
            session.run_for(2)
        write(session, PROPERTY_151C, quality.to_bytes(4, 'little'))
        write(session, MENU_QUALITY_B04, quality.to_bytes(4, 'little'))
        result['fixtures'].append(f'menu property 0xb04 storage {MENU_QUALITY_B04:#x} := {quality}')
        # S8 keeps the stock 4K force-high, so the recorder hands native quality 0 for both menu values.
        path_buffer, _ = call_on(session, '02', MALLOC, [len(MOVIE_PATH), 0], seconds=20)
        if not 0xc0000000 <= path_buffer < 0x100000000 - len(MOVIE_PATH):
            raise RuntimeError(f'Native allocation did not return guest heap RAM: {path_buffer:#x}')
        # Native memcpy writes the allocated RAM; RSP supplies only stack input.
        # Thumb BX PC veneer; the memcpy body at +4 is ARM code.
        call_on(session, '02', 0x10172fb0,
                [path_buffer, ('scratch', 0), len(MOVIE_PATH)], payload=MOVIE_PATH, seconds=20)
        if session.remote.memory(path_buffer, len(MOVIE_PATH)) != MOVIE_PATH:
            raise RuntimeError(f'Native path copy failed at {path_buffer:#x}')
        request = control_request((0, 2, 0), milliseconds, path_buffer)
        result['fixtures'] += [f'property 0x151c storage {PROPERTY_151C:#x} := {quality}',
                               f'request: native 4K 30p quality 0 (as recorder 0x10255532 emits on S8), {milliseconds} ms',
                               f'native malloc/memcpy path {MOVIE_PATH[:-1].decode()} at {path_buffer:#x}; retained until session ends']
        # Find the core whose kernel owns MOVS_RM's flag: setting a harmless 0 bit
        # still validates the ID (0x10172e60 -> set_flg).
        result['core_check'] = {t: call_on(session, t, SET_EVENT, [CONTROL_STATE - 0x38, 0])[0] for t in ('01', '02')}
        cores = [t for t, r0 in result['core_check'].items() if r0 != E_ID]
        if not cores:
            raise RuntimeError('MOVS_RM flag ID rejected on both cores')
        result['control_core_thread'] = core = cores[0]
        r0, during = traced_call(session, core, 0x1026cf3e, [('scratch', 0)], payload=request, seconds=10)
        result['prepare_set_flag_r0'] = hex(r0)
        result['trace'] = [dict(h, phase='prepare-call') for h in during]
        result['trace'] += [dict(h, phase='prepare') for h in observe(session, seconds)]
        result['stage_after_prepare'] = session.remote.memory(0xc1816a40, 1)[0]
        r0, during = traced_call(session, core, 0x1026cf94, [], seconds=10)
        result['start_set_flag_r0'] = hex(r0)
        result['trace'] += [dict(h, phase='start-call') for h in during]
        result['trace'] += [dict(h, phase='start') for h in observe(session, seconds)]
        result['control_state'] = session.remote.memory(CONTROL_STATE, 0x70).hex()
        # 0x1026cc80 keeps its stage in 0xc1816a40: 0 idle, 1 prepared, 2 recording.
        stage = session.remote.memory(0xc1816a40, 8)
        result['control_stage'] = stage[0]
        result['control_result'] = int.from_bytes(stage[4:8], 'little')
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        session.close()
    stages = [h['stage'] for h in result.get('trace', [])]
    result['stages_reached'] = sorted(set(stages), key=stages.index)
    result['notifications'] = [(h['r1'], h['r2']) for h in result.get('trace', []) if h['stage'].startswith('notify')]
    return result


# Recorder-module path (what the record button drives): task handler 0x10255f4a,
# event 0x10 -> 0x10255b2c builds the request from snapshot SNAPSHOT and calls
# 0x1026e104 -> MOVS_RM. Object from the handler's own self-event at 0x10255fb0:
# [0x10256000] - 0x34.
RECORDER_OBJ = 0xc288fbd0
RECORDER_POINTS = {
    0x10255f4a: 'recorder task: events',
    0x10255b2c: 'recorder: build record request',
    0x10255756: 'recorder: helper 0x10255756',
    0x102552cc: 'recorder: helper 0x102552cc',
    0x1026dbd6: 'recorder: precheck A 0x1026dbd6',
    0x1026dd08: 'recorder: precheck B 0x1026dd08',
    0x10255c96: 'recorder: precheck A returned',
    0x10255c9e: 'recorder: precheck B returned',
    0x10255b62: 'recorder: permission check returned',
    0x10255bda: 'recorder: request abandoned',
    0x10255f84: 'recorder: build returned',
}


CARD_PERMIT = (0x1005eb10, 0x12, 1)   # post(event, arg): CARD 0x1023fb2a start permission


def run_via_recorder(image, quality, seconds, prefix, firmware=None, sd_image=None, card_permit=False, sd_writable=False,
                     keep_sd_copy=False):
    """Drive the record request through the recorder module with 0x151c fixture."""
    POINTS.update(RECORDER_POINTS)
    if sd_writable:
        sd_image = sd_copy(sd_image, prefix)
        before = fat_list.entries(sd_image)
    session = Session(prefix, image, firmware, sd_image, sd_writable=sd_writable)
    result = {'image': image, 'path': 'recorder module', 'menu_quality_151c': quality,
              'fixtures': [], 'movie_written': False, 'sensor_emulated': False}
    try:
        session.run_to(a.INIT_CHECKPOINT, seconds=240)
        if card_permit:
            # The EX MCU power path (0x1005d4e0 -> 0x05020101 -> 0x10241768) that
            # normally sends this is not modeled; the debugger supplies the event.
            function, event, argument = CARD_PERMIT
            call_on(session, '02', function, [event, argument], seconds=20)
            result['fixtures'].append(f'debugger {function:#x}({event:#x}, {argument}) CARD start permission')
            for _ in range(20):    # SD init + FAT mount take a few emulated seconds
                session.run_for(1)
                result['card_slot_state'] = session.remote.memory(0xc18e70ec, 1)[0]
                if result['card_slot_state'] == 1:
                    break
        result['recorder_task_name'] = session.remote.memory(RECORDER_OBJ + 0x18, 8).decode('ascii', 'replace')
        snap = bytearray(session.remote.memory(SNAPSHOT, 0x54))
        result['snapshot_at_boot'] = snap.hex()
        # Property namespace (0x10255d.. builder): +0 0x151f size (2 = 4K), +1 0x1521
        # rate (4 = 30p), +2 0x1573, +5 0x151c quality (1 high, 0 normal).
        # +0x50 must be 1 or 0x10255532 leaves the config invalid ([state+0] = 0)
        # and the permission check refuses with mask 0x800 (as recording_lab sets).
        snap[0], snap[1], snap[2], snap[5], snap[0x50] = 2, 4, 4, quality, 1
        write(session, SNAPSHOT, bytes(snap))
        write(session, PROPERTY_151C, quality.to_bytes(4, 'little'))
        result['fixtures'] += [f'snapshot {SNAPSHOT:#x} := 4K 30p, quality {quality}',
                               f'property 0x151c storage {PROPERTY_151C:#x} := {quality}']
        r0, during = traced_call(session, '01', SET_EVENT, [RECORDER_OBJ, RECORD_EVENT], seconds=10)
        result['event_r0'] = hex(r0)
        result['trace'] = [dict(h, phase='record-call') for h in during]
        result['trace'] += [dict(h, phase='record') for h in observe(session, seconds)]
        result['snapshot_after'] = session.remote.memory(SNAPSHOT, 0x54).hex()
        result['control_stage'] = session.remote.memory(0xc1816a40, 1)[0]
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        session.close()
    if sd_writable:
        result['card_files_created'] = [e for e in fat_list.entries(sd_image) if e not in before]
        result['movie_written'] = any(e['path'].upper().endswith(('.MOV', '.MP4')) and e['size']
                                      for e in result['card_files_created'])
        result['sd_copy'] = discard_sd_copy(sd_image, keep_sd_copy)
    stages = [h['stage'] for h in result.get('trace', [])]
    result['stages_reached'] = sorted(set(stages), key=stages.index)
    result['notifications'] = [(h['r1'], h['r2']) for h in result.get('trace', []) if h['stage'].startswith('notify')]
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--via', choices=('control', 'recorder'), default='control',
                   help='control: request straight to MOVS_RM; recorder: record event to the recorder module')
    p.add_argument('--image', choices=IMAGES, default='s8')
    p.add_argument('--firmware', type=Path)
    p.add_argument('--sd-image', type=Path)
    p.add_argument('--seconds', type=float, default=20)
    p.add_argument('--recordable-ms', type=int, default=1500000, help='below both stock and S5+ start limits')
    p.add_argument('--timer-hz', type=int, default=0,
                   help='clock counter channels with config byte 0 (hypothesis 50000000 from the frame timer)')
    p.add_argument('--device-env', action='append', default=[], metavar='Z50_KEY=VALUE',
                   help='extra explicit device option, recorded in the audit')
    p.add_argument('--h264-trace', action='store_true',
                   help='log-only register file at 0x24070000 for H.264 protocol discovery (encodes nothing)')
    p.add_argument('--card-permit', action='store_true',
                   help='recorder path: debugger posts CARD start event 0x12 (EX MCU power path unmodeled)')
    p.add_argument('--sd-writable-copy', action='store_true',
                   help='recorder path: run on a disposable copy of --sd-image and list files the guest created')
    p.add_argument('--keep-sd-copy', action='store_true', help='keep the disposable copy (deleted after the run by default)')
    p.add_argument('--output', type=Path, default=Path('reports/record-probe.json'))
    args = p.parse_args()
    if args.via == 'recorder':
        report = [run_via_recorder(args.image, q, args.seconds, f'record-rec-{args.image}-q{q}', args.firmware, args.sd_image,
                                   card_permit=args.card_permit, sd_writable=args.sd_writable_copy, keep_sd_copy=args.keep_sd_copy)
                  for q in (1, 0)]
        args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        for r in report:
            print(json.dumps({k: r.get(k) for k in ('menu_quality_151c', 'stages_reached', 'notifications', 'error')}), flush=True)
        return
    report = [run(args.image, q, args.seconds, f'record-probe-{args.image}-q{q}', args.firmware, args.sd_image, milliseconds=args.recordable_ms,
                  timer_hz=args.timer_hz, h264_trace=args.h264_trace,
                  extra_env=dict(item.split('=', 1) for item in args.device_env))
              for q in (1, 0)]
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    for r in report:
        print(json.dumps({k: r.get(k) for k in ('menu_quality_151c', 'stages_reached', 'notifications', 'error')}), flush=True)


if __name__ == '__main__':
    main()
