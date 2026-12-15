# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 45 (S113): capture the error-5 producer that aborts StartLV op-0.

Step-44 control evidence: abort handler 0x1006bc86(event) runs with
lr=0x1005cab1 inside the APPCTL async-completion dispatcher FUN_1005c8a8
(switch arm [message+0x10]==0x4000000 -> sink vtable+0x60 with r1=message+0x1c
event {byte0=op, byte1=driver error}). The killing message seen at runtime is
0xc1f99c88 (9th of a 0x44-stride pool), event 0xc1f99ca4 = {0, 5}.

Observation only:
  - dispatcher ENTRY 0x1005c8a8 as a point: every APPCTL message including the
    completion (storage_probe.capture hex-dumps r1);
  - Z2 write watchpoints on message words 0xc1f99c98 (+0x10 id/status) and
    0xc1f99ca4 (+0x1c event). The error is written while the StartLV CALL is
    running (inside guest_call.call), so display_session.call is wrapped for
    the StartLV function with a watch-aware copy; wait-phase observation uses
    record_probe.observe patched the same way.
"""
from pathlib import Path
import json
import socket
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_probe
import storage_probe
import display_session
import guest_call

WATCHES = tuple(int(w, 16) for w in
                (__import__('os').environ.get('Z45_WATCHES') or
                 '0xc1f99c98,0xc1f99ca4').split(','))
# message+0x10 id / message+0x1c event. The stack template the sender
# memcpy's from (0xc509b724, i.e. base 0xc509b714) is live kernel stack and
# cannot be watched directly (482 hits of churn in run 3); the sender is
# recovered instead by stepping out of the frame-less memcpy.
# Z45_WATCHES=0xc23877a4,0xc18c0e1c (S113 A1 "flag" mode): the op-completion
# event-flag word and the shared result byte FUN_101f5e78 checks - captures
# WHO sets bit 8 / writes the code after the seeded StartLV op-3.
WATCH_KIND = 4                        # bytes
MAX_WATCH_HITS = 16                   # per address, then disarm
STARTLV_FUNCTION = 0x10535f2c

_base_capture = storage_probe.capture
_watch_hits = []


def capture(remote, regs):
    item = _base_capture(remote, regs)
    pc = int(regs['r15'], 16)
    if pc == 0x1005e1ea:
        # notification forwarder entry: r1 = driver event id, r2 = record
        # {byte0 kind, byte1 error} - the source-side identity of the failure
        item['forward_event'] = regs['r1']
        try:
            item['forward_record'] = remote.memory(int(regs['r2'], 16), 0x20).hex()
        except (OSError, ValueError):
            pass
    if pc == 0x1006b17a:
        # AppcStateLv event handler entry: r1 = {byte0 kind, byte1 phase}
        try:
            item['appcstatelv_event'] = remote.memory(int(regs['r1'], 16), 2).hex()
            outer = int.from_bytes(remote.memory(int(regs['r0'], 16), 4), 'little')
            item['appcstatelv_outer'] = hex(outer)
            getter = int.from_bytes(remote.memory(outer + 0xc4, 4), 'little')
            item['appcstatelv_getter'] = hex(getter)
        except (OSError, ValueError):
            pass
    return item


def _record_watch(r, regs, packet):
    addr = None
    for part in packet.split(';'):
        if part.startswith('watch:'):
            addr = int(part.split(':', 1)[1].split(',')[0], 16)
    item = {'kind': 'watch', 'pc': regs['r15'], 'lr': regs['r14'],
            'watch': hex(addr) if addr is not None else None,
            'stop_packet': packet[:96], 'registers': dict(regs)}
    if addr is not None:
        try:
            item['memory'] = r.memory(max(0, addr - 8), 0x20).hex()
        except (OSError, ValueError):
            pass
    try:    # caller frames: the memcpy/memset delivery hides the sender in r13
        sp = int(regs['r13'], 16)
        if 0xc0000000 <= sp < 0xd0000000:
            item['stack'] = r.memory(sp, 0x40).hex()
    except (OSError, ValueError, KeyError):
        pass
    _watch_hits.append(item)
    return addr


COPY_RANGE = (0x10172f00, 0x10173100)   # memcpy 0x10172fb4 / memset 0x10173018


def _unwind_out_of_copy(r, thread, item, limit=400):
    """Single-step out of the frame-less memcpy/memset (they clobber lr) until
    pc leaves the copy helpers; the landing pc is the sender. Read-only."""
    steps = 0
    try:
        while steps < limit:
            r.send('s'); r.sock.settimeout(5)
            r.receive()
            steps += 1
            regs = r.registers()
            pc = int(regs['r15'], 16)
            if not (COPY_RANGE[0] <= pc < COPY_RANGE[1]):
                item['unwind_steps'] = steps
                item['caller_pc'] = regs['r15']
                item['caller_lr'] = regs['r14']
                item['caller_r0'] = regs['r0']
                item['caller_r1'] = regs['r1']
                sp = int(regs['r13'], 16)
                if 0xc0000000 <= sp < 0xd0000000:
                    item['caller_stack'] = r.memory(sp, 0x40).hex()
                rets = []
                for o in range(0, len(item.get('caller_stack') or ''), 8):
                    v = int(item['caller_stack'][o:o+8], 16)
                    if 0x10020000 <= v < 0x10600000:
                        rets.append(v)
                item['caller_stack_code'] = [hex(v | 1) for v in rets[:8]]
                return
    except (OSError, ValueError, socket.timeout):
        item['unwind_error'] = 'step failed after %d steps' % steps


def _step_past_watch(r, thread, addr):
    """Remove the watch, single-step the store, re-arm; no state is changed."""
    r.command(f'z2,{addr:x},{WATCH_KIND:x}')
    assert r.command('Hc' + thread) == 'OK'
    r.send('s'); r.sock.settimeout(5); r.receive()
    assert r.command('Hc-1') == 'OK'
    r.command(f'Z2,{addr:x},{WATCH_KIND:x}')


def observe(session, seconds):
    """record_probe.observe plus Z2 write watchpoints on the message words."""
    r = session.remote
    armed = set(record_probe.POINTS)
    hits = []
    watch_count = {w: 0 for w in WATCHES}
    for point in armed:
        assert r.command(f'Z1,{point:x},2') == 'OK'
    active = [w for w in WATCHES if r.command(f'Z2,{w:x},{WATCH_KIND:x}') == 'OK']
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
            if pc in armed:
                hits.append(_base_capture(r, regs))
                assert r.command(f'z1,{pc:x},2') == 'OK'
                assert r.command('Hc' + thread) == 'OK'
                r.send('s'); r.sock.settimeout(5); r.receive()
                assert r.command('Hc-1') == 'OK'
                assert r.command(f'Z1,{pc:x},2') == 'OK'
                continue
            if 'watch' not in packet:
                continue    # stop at an unlabelled pc: keep going
            addr = _record_watch(r, regs, packet)
            if addr in WATCHES:
                watch_count[addr] += 1
                if COPY_RANGE[0] <= pc < COPY_RANGE[1]:
                    _unwind_out_of_copy(r, thread, _watch_hits[-1])
                _step_past_watch(r, thread, addr)
                if watch_count[addr] >= MAX_WATCH_HITS and addr in active:
                    r.command(f'z2,{addr:x},{WATCH_KIND:x}')
                    active.remove(addr)
    finally:
        for point in armed:
            r.command(f'z1,{point:x},2')
        for w in list(active):
            r.command(f'z2,{w:x},{WATCH_KIND:x}')
    session.packet = 'T02'
    return hits


def call_with_watches(remote, packet, function, arguments, seconds=10, *,
                      observe=(), capture=None, stack_pointer=None):
    """guest_call.call plus Z2 write watchpoints (StartLV window only).

    Same protocol as the upstream helper: sentinel return address, observation
    breakpoints stepped through transparently, context restored on completion.
    A watchpoint stop records full registers and steps past the store.
    """
    if function & ~1 != STARTLV_FUNCTION:
        return guest_call.call(remote, packet, function, arguments, seconds=seconds,
                               observe=observe, capture=capture, stack_pointer=stack_pointer)
    thread = packet.split('thread:')[1].split(';')[0]
    assert remote.command('Hg' + thread) == 'OK'
    saved = remote.command('g')
    registers = bytearray.fromhex(saved)
    if len(registers) != 68:
        raise ValueError('Expected negotiated 68-byte ARM context')
    if len(arguments) > 4:
        raise ValueError('Only register arguments supported')
    for index, value in enumerate(arguments):
        struct.pack_into('<I', registers, index * 4, value)
    if stack_pointer is not None:
        struct.pack_into('<I', registers, 13 * 4, stack_pointer)
    sentinel = 0x100200ac
    struct.pack_into('<I', registers, 14 * 4, sentinel)
    struct.pack_into('<I', registers, 15 * 4, function & ~1)
    cpsr = struct.unpack_from('<I', registers, 64)[0]
    struct.pack_into('<I', registers, 64, cpsr | 0x20)
    assert remote.command(f'Z1,{sentinel:x},4') == 'OK'
    for address in observe:
        assert remote.command(f'Z1,{address:x},2') == 'OK'
    watch_count = {w: 0 for w in WATCHES}
    active = [w for w in WATCHES if remote.command(f'Z2,{w:x},{WATCH_KIND:x}') == 'OK']
    assert remote.command('G' + registers.hex()) == 'OK'
    deadline = time.monotonic() + seconds
    observations = []
    remote.send('c')
    while True:
        remote.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            returned = remote.receive()
        except socket.timeout:
            remote.sock.sendall(b'\x03')
            remote.sock.settimeout(5)
            returned = remote.receive()
        return_thread = returned.split('thread:')[1].split(';')[0]
        assert remote.command('Hg' + return_thread) == 'OK'
        after = remote.registers()
        pc = int(after['r15'], 16)
        if 'watch' in returned and pc not in observe:
            addr = _record_watch(remote, after, returned)
            if addr in WATCHES:
                watch_count[addr] += 1
                if COPY_RANGE[0] <= pc < COPY_RANGE[1]:
                    _unwind_out_of_copy(remote, return_thread, _watch_hits[-1])
                _step_past_watch(remote, return_thread, addr)
                if watch_count[addr] >= MAX_WATCH_HITS and addr in active:
                    remote.command(f'z2,{addr:x},{WATCH_KIND:x}')
                    active.remove(addr)
                remote.send('c')
                continue
            break
        if pc not in observe or len(observations) >= 256 or time.monotonic() >= deadline:
            break
        item = dict(pc=hex(pc), registers=after)
        if capture:
            item.update(capture(remote, after))
        observations.append(item)
        assert remote.command(f'z1,{pc:x},2') == 'OK'
        assert remote.command('Hc' + return_thread) == 'OK'
        remote.send('s'); remote.sock.settimeout(5); remote.receive()
        assert remote.command(f'Z1,{pc:x},2') == 'OK'
        assert remote.command('Hc-1') == 'OK'
        remote.send('c')
    for address in observe:
        remote.command(f'z1,{address:x},2')
    remote.command(f'z1,{sentinel:x},4')
    for w in list(active):
        remote.command(f'z2,{w:x},{WATCH_KIND:x}')
    completed = int(after['r15'], 16) == sentinel
    record = dict(function=hex(function), arguments=list(map(hex, arguments)),
                  stop=returned[:96], registers=after, completed=completed,
                  context_restored=False,
                  kind='explicit diagnostic input through stock firmware API; '
                       'Z2 write watchpoints on the APPCTL completion message')
    if observe:
        record['observations'] = observations
    if completed:
        assert remote.command('G' + saved) == 'OK'
        record['context_restored'] = True
    return record, returned


BOOT_FIELD = 0xc18c0e40    # op trampoline target: nonzero -> conv(0x60..) = fail-post


def install_boot_watch(max_hits=12):
    """Watch who writes the op-trampoline pointer during the BOOT checkpoint
    window (upstream Session.run_to with a Z2 on 0xc18c0e40). The value seen
    in S113 runs (0x10058e6b, conv veneer from the 0x11d287xx table) makes
    FUN_101f5e78 submit ops through the failure reporter; the writer decides
    whether that is our boot's mistake."""
    upstream = display_session.Session
    original = upstream.run_to

    def run_to(self, address, seconds=20, *, observe=(), capture=None):
        if address != 0x100531bc or self.remote.command('Z2,%x,4' % BOOT_FIELD) != 'OK':
            return original(self, address, seconds, observe=observe, capture=capture)
        r = self.remote
        armed = set(observe) | {address}
        observations = []
        deadline = time.monotonic() + seconds
        for point in armed:
            assert r.command('Z1,%x,2' % point) == 'OK'
        regs = None
        try:
            while True:
                r.send('c')
                r.sock.settimeout(max(.01, deadline - time.monotonic()))
                try:
                    packet = r.receive()
                except socket.timeout:
                    r.sock.sendall(b'\x03')
                    r.sock.settimeout(5)
                    packet = r.receive()
                thread = packet.split('thread:')[1].split(';')[0]
                assert r.command('Hg' + thread) == 'OK'
                regs = r.registers()
                self.packet = packet
                pc = int(regs['r15'], 16)
                if 'watch' in packet and pc != address:
                    _watch_hits.append({'kind': 'boot_watch', 'pc': regs['r15'],
                                        'lr': regs['r14'], 'registers': dict(regs),
                                        'stop_packet': packet[:80]})
                    r.command('z2,%x,4' % BOOT_FIELD)
                    assert r.command('Hc' + thread) == 'OK'
                    r.send('s'); r.sock.settimeout(5); r.receive()
                    assert r.command('Hc-1') == 'OK'
                    if len([h for h in _watch_hits if h.get('kind') == 'boot_watch']) < max_hits:
                        r.command('Z2,%x,4' % BOOT_FIELD)
                    continue
                if pc == address or pc not in armed or time.monotonic() >= deadline:
                    break
                item = dict(pc=hex(pc), registers=regs)
                if capture:
                    item.update(capture(r, regs))
                observations.append(item)
                assert r.command('z1,%x,2' % pc) == 'OK'
                assert r.command('Hc' + thread) == 'OK'
                r.send('s'); r.sock.settimeout(5); r.receive()
                assert r.command('Hc-1') == 'OK'
                if len(observations) >= 256:
                    for point in armed - {address, pc}:
                        r.command('z1,%x,2' % point)
                    armed = {address}
                else:
                    assert r.command('Z1,%x,2' % pc) == 'OK'
        finally:
            for point in armed:
                r.command('z1,%x,2' % point)
            r.command('z2,%x,4' % BOOT_FIELD)
        record = dict(checkpoint=hex(address), registers=regs,
                      boot_watch_field=hex(BOOT_FIELD))
        if observe:
            record['observations'] = observations
            record['observation_limit_reached'] = len(observations) >= 256
        self.audit.append(record)
        if int(regs['r15'], 16) != address:
            raise RuntimeError('Checkpoint not reached: ' + regs['r15'])

    upstream.run_to = run_to


def main():
    record_probe.observe = observe
    storage_probe.capture = capture
    record_probe.capture = capture
    display_session.call = call_with_watches
    install_boot_watch()
    code = storage_probe.main()
    # Post-edit the report with the watch configuration and raw watch hits.
    for arg_i, arg in enumerate(sys.argv):
        if arg == '--output' and arg_i + 1 < len(sys.argv):
            path = Path(sys.argv[arg_i + 1])
            try:
                report = json.loads(path.read_text(encoding='utf8'))
            except (OSError, ValueError):
                break
            report['step45'] = {'watches': [hex(w) for w in WATCHES],
                                'kind': 'Z2 write, 4 bytes',
                                'max_hits_each': MAX_WATCH_HITS,
                                'dispatcher_point': '0x1005c8a8',
                                'watch_hits': _watch_hits}
            path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
            print('step45 watch hits:', len(_watch_hits))
            break
    return code


if __name__ == '__main__':
    raise SystemExit(main())
