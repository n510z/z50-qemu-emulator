# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 46: drive the mode-transition completion producer -> honest StartLV.

RUNBOOK: docs/A2-LV-RUNBOOK.md (repo firewere). Recipe = step 45 mode2ack
(registrar 0x1005cfa4(ctx,2) + real StartLV 0x10535f2c), with the EXMCU ack
that hardware delivers through bridge 0x101b4038 replaced by a guest call to
the firmware's own step setter FUN_10193966 (entry 0x101938fc):
  msg[0]=0x0a  ->  set_flg(0xc2188840, 5)  # bits 0|4: dequeue+start, next
repeated between dispatcher arrivals (point 0x1005c8a8), then StartLV.
PASS = StartLV completed AND no {op=0, err=5} event at 0xc1f99ca4 AND the
waiter task 0x101935d0 advanced >=2 steps (transition points observed).

The message buffer lives in the call's own stack scratch (Session.input
payload), not the MALLOC the RUNBOOK sketched: the 0x0a arm only sets the
flag synchronously, and mode2ack proved this delivery path with 0x10193908.
"""
from pathlib import Path
import argparse
import json
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_z50 import Session       # first: adds upstream/z30-qemu/tools to path
import display_session
import record_probe
import storage_probe                  # call_argument
from guest_evidence import guest_fault_evidence
import lv_step45_probe as s45         # capture/observe/call_with_watches
import lv_step45_runner as r45        # FIXTURES, LABELS (module import is safe)

SETTER = 0x10193966                   # FUN_10193966 entry (0x101938fc is a
                                       # different tiny setter for [c188f328]:
                                       # run 1 proved it never reaches this
                                       # switch). Disassembly evidence:
                                       # 0x10193964 = "bx lr" (predecessor's
                                       # tail), 0x10193966 = push {r4,r5,r6,lr},
                                       # TBB switch on msg[0]; case 0x0a ->
                                       # r4=4 -> shared tail memcpy(100) ->
                                       # enqueue(queue 0xc2188874) ->
                                       # set_flg wrapper 0x10172e60 which
                                       # internally does adds r0,#0x20, so
                                       # lit 0xc2188840 -> flag ID 0xc2188860,
                                       # pattern 4|1 = 5: bits 0|2 (start+next).
MSG_COMPLETION = b'\x0a' + b'\x00' * 99
REGISTRAR = 0x1005cfa4                # movie-mode session registration
APPCTX = 0xc181b090
STARTLV = 0x10535f2c
KILLER_MSG = 0xc1f99c88               # completion request; event at +0x1c
FLAG_ID_CELL = 0xc2188860             # waiter waits on *(0xc2188860)
QUEUE_HEAD = 0xc2188874               # ctx+0x34: step message queue
TRANSITION_POINTS = (0x101935d0, 0x10193712, 0x10193908,
                     0x10193966, 0x10193600)


def run_fixture(s, text, payload_hex, call_wait, out):
    """storage_probe fixture semantics, driven interactively."""
    r = s.remote
    call, _, _thread = text.partition('@')
    if call.startswith('wait:'):
        out.append({'call': call, 'hits_after':
                    record_probe.observe(s, float(call.split(':')[1]))})
        return
    if call.startswith('dump:'):
        _, addr_s, len_s = call.split(':')
        out.append({'call': call, 'readback':
                    r.memory(int(addr_s, 0), int(len_s, 0)).hex()})
        return
    if call.startswith('ramwrite:'):
        parts = call.split(':')
        if len(parts) == 4:
            addr = struct.unpack('<I', r.memory(int(parts[1], 0), 4))[0] \
                + int(parts[2], 0)
        else:
            addr = int(parts[1], 0)
        data = bytes.fromhex(parts[-1])
        out.append({'call': call, 'address': hex(addr), 'ack':
                    r.command(f'M{addr:x},{len(data):x}:{data.hex()}')})
        return
    function, _, values = call.partition(':')
    args = [storage_probe.call_argument(v) for v in values.split(',') if v]
    payload = bytes.fromhex(payload_hex) if payload_hex else None
    options = {'payload': payload} if payload is not None else {}
    result, hits = record_probe.call_on(s, '01', int(function, 0), args,
                                        seconds=20,
                                        observe=tuple(record_probe.POINTS),
                                        capture=record_probe.capture,
                                        **options)
    out.append({'call': call, 'result': hex(result), 'hits': hits,
                'hits_after': record_probe.observe(s, call_wait)})


def post_from_wai_entry(s, function, args, payload, post_points):
    """Guest call inserted at a live context reached after StartLV parks.

    Run 6: every task sleeps in wai_flg -> the wai-wrapper entry 0x101731ca
    still catches tasks going to sleep. Run 7: the whole world sleeps and the
    CPU spins in the stock-kernel idle region (0x1003414c / 0x10035048 - no
    Ghidra functions there, NOP slide); those stops give the idle context,
    which is valid for the synchronous setter (memcpy+enqueue+set_flg never
    sleeps). Session.input saves/restores the stopped context, so the
    insertion is invisible to the donor. Returns (r0, observations).
    """
    original = s.run_to
    sites = []

    def run_to(_address, seconds=20, **kw):
        for site in (0x101731ca, 0x1003414c, 0x10035048):
            try:
                original(site, min(seconds, 12), **kw)
                sites.append(site)
                return
            except RuntimeError:
                continue
        raise RuntimeError('no live context: idle sites unreachable')

    s.run_to = run_to
    try:
        record = s.input(function, args, payload=payload, seconds=20,
                         observe=tuple(post_points), capture=s45.capture)
    finally:
        del s.run_to
    return int(record['registers']['r0'], 16), record.get('observations', [])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path)
    p.add_argument('--prefix', default='lv-step46')
    p.add_argument('--output', type=Path)
    p.add_argument('--rounds', type=int, default=6,
                   help='producer posts before StartLV')
    p.add_argument('--producer-wait', type=float, default=2.5,
                   help='observe seconds after each producer post')
    p.add_argument('--startlv-seconds', type=float, default=20)
    p.add_argument('--device-env', action='append', default=[])
    args = p.parse_args()

    env = dict(kv.split('=', 1) for kv in args.device_env)
    points = {**dict(record_probe.POINTS),
              **{int(k, 16): v for k, v in r45.LABELS.items()}}
    record_probe.POINTS = points
    record_probe.capture = s45.capture
    display_session.call = s45.call_with_watches   # watches on StartLV only

    s = Session(args.prefix, firmware=args.firmware, device_env=env or None)
    report = {'kind': 'lv-step46 producer: guest posts msg[0]=0x0a to the '
                      'firmware step setter between registrar and StartLV',
              'firmware': str(args.firmware), 'rounds': args.rounds,
              'producer_wait': args.producer_wait, 'fixtures': [],
              'producer_posts': [], 'all_hits': [], 'watch_hits': None}
    try:
        s.run_to(0x100531bc, seconds=240,
                 observe=tuple(points), capture=s45.capture)
        base = [f for f in r45.FIXTURES
                if not f[0].startswith('0x10535f2c')]
        for call, payload in base:
            run_fixture(s, call, payload, 1.0, report['fixtures'])
        report['boot_fixtures'] = len(base)

        result, hits = record_probe.call_on(
            s, '01', REGISTRAR, [APPCTX, 2], seconds=20,
            observe=tuple(points), capture=s45.capture)
        report['registrar'] = {'call': '0x1005cfa4(ctx,2)', 'result': hex(result)}
        report['all_hits'] += hits
        report['registrar']['hits_after'] = record_probe.observe(s, 2.0)

        # v3 order (run 5 evidence): the transition machinery is STARTED by
        # StartLV itself - the call parks the task in wai_flg(0xc2188860, 7)
        # and only then needs completions. So StartLV goes FIRST; posts are
        # driven while it waits, from any task context that reaches the
        # delay/wai service entries (thread-specific checkpoints stop being
        # reachable once the calling task sleeps).
        try:
            record = s.input(STARTLV, [('scratch', 0), 3, ('scratch', 0x10)],
                             payload=bytes(32),
                             seconds=args.startlv_seconds,
                             observe=tuple(points), capture=s45.capture)
            report['startlv'] = {'completed': True,
                                 'r0': record['registers']['r0'],
                                 'scratch_result': record.get('scratch', {}).get('result')}
            record_observations = record.get('observations', [])
        except RuntimeError as exc:
            record_observations = []
            report['startlv'] = {'completed': False, 'parked': True,
                                 'error': str(exc)[:120],
                                 'stop_pc': s.audit[-1]['registers']['r15']}
        report['all_hits'] += record_observations

        # Producer posts while StartLV is parked. The sentinel 0x100200ac is
        # armed as an observe point: a hit there means the StartLV call
        # RETURNED (the address never executes in stock firmware) - its
        # registers carry the return code.
        post_points = {**points, 0x100200ac: 'startlv-sentinel'}
        record_probe.POINTS = post_points
        startlv_returned = None
        for index in range(args.rounds):
            post = {'round': index}
            for thread in ('01', '02', 'wai'):
                try:
                    if thread == 'wai':
                        result, hits = post_from_wai_entry(
                            s, SETTER, [('scratch', 0), 0],
                            MSG_COMPLETION, post_points)
                    else:
                        result, hits = record_probe.call_on(
                            s, thread, SETTER, [('scratch', 0), 0],
                            payload=MSG_COMPLETION, seconds=30,
                            observe=tuple(post_points), capture=s45.capture)
                    post.update(thread=thread, setter_r0=hex(result),
                                hits=hits)
                    break
                except RuntimeError as exc:
                    post.setdefault('stalls', []).append(
                        '%s: %s' % (thread, str(exc)[:60]))
            else:
                post['error'] = 'no callable thread this round'
            after = record_probe.observe(s, args.producer_wait)
            post['hits_after'] = after
            report['producer_posts'].append(post)
            report['all_hits'] += post.get('hits', []) + after
            for hit in post.get('hits', []) + after:
                if int(str(hit.get('pc', '0')), 16) == 0x100200ac:
                    startlv_returned = hit
                    break
            try:
                post['flag_id_cell_hex'] = \
                    s.remote.memory(FLAG_ID_CELL, 4).hex()
                post['queue_head_hex'] = \
                    s.remote.memory(QUEUE_HEAD, 0x20).hex()
            except (OSError, ValueError):
                pass
            if startlv_returned is not None:
                break
        if startlv_returned is not None and not report['startlv']['completed']:
            report['startlv'].update(
                completed=True, returned_via='sentinel hit during posts',
                r0_at_sentinel=startlv_returned.get('r0'),
                registers_at_sentinel=startlv_returned.get('registers'))
        report['startlv']['hits_after'] = record_probe.observe(s, 3.0)
        record_probe.POINTS = points

        block = s.remote.memory(KILLER_MSG, 0x60)
        event = block[0x1c:0x1e]
        report['killer_event'] = {'op': event[0], 'err': event[1],
                                  'is_error5': bool(event[0] == 0 and event[1] == 5),
                                  'block_hex': block.hex()}
        report['transition_work_hex'] = s.remote.memory(0xc2188bd4, 0x40).hex()
        report['transition_globals_hex'] = s.remote.memory(0xc188f320, 0x20).hex()
        by_point = {}
        for hit in report['all_hits']:
            pc = int(hit.get('pc', '0'), 16) if isinstance(hit.get('pc'), str) \
                else hit.get('pc')
            if pc:
                by_point[pc] = by_point.get(pc, 0) + 1
        report['transition_point_hits'] = {
            hex(point): by_point.get(point, 0) for point in TRANSITION_POINTS}
        waiter_steps = sum(by_point.get(point, 0)
                           for point in (0x10193712, 0x10193908, 0x10193966))
        dispatcher_hits = by_point.get(0x1005c8a8, 0)
        report['verdict'] = {
            'startlv_completed': report['startlv']['completed'],
            'no_error5_event': not report['killer_event']['is_error5'],
            'waiter_steps': waiter_steps, 'dispatcher_hits': dispatcher_hits,
            'pass': bool(report['startlv']['completed']
                         and not report['killer_event']['is_error5']
                         and waiter_steps >= 2)}
        report['watch_hits'] = s45._watch_hits
        report['dumps'] = {
            '0xc181b1c4': s.remote.memory(0xc181b1c4, 8).hex(),
            '0xc181b96c': s.remote.memory(0xc181b96c, 0x70).hex(),
            '0xc2011c40': s.remote.memory(0xc2011c40, 0x10).hex()}
    except Exception as exc:
        report['emulation_error'] = repr(exc)
    finally:
        s.close()
    report['guest_faults'] = guest_fault_evidence(s.out)
    if report['guest_faults'].get('exceptions'):
        report.setdefault('emulation_error',
                          'Guest firmware exception; see guest_faults')
    output = args.output or s.out / 'lv-step46.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    print(json.dumps({k: report.get(k) for k in
                      ('verdict', 'killer_event', 'transition_point_hits',
                       'startlv', 'registrar', 'emulation_error')}, indent=2))
    return int('emulation_error' in report) or \
        (0 if report.get('verdict', {}).get('pass') else 1)


if __name__ == '__main__':
    raise SystemExit(main())
