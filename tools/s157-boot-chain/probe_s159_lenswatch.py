"""QEMU S159: why the lens command 0x38 (LENSCMDS service 0xc285d440, state 0xc18dd8f8) keeps retrying.
Readiness bit 2 (ctx 0xc18bea74+0x28) is cleared only after command 0x39/0x37/0x3d, which the 0x38 callback
0x1006547a posts when the result word != 1. Camera: state byte 0xc18dd8f8[1] = 0x13, pending mask 0."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-s159-lenswatch.json')
POINTS = {0x1015dbfe: 'status_set_by_id'}
hits = []
s = Session('probe-s159-lenswatch', firmware=FW, device_env={**z50_input.camera_status_env(), 'Z50_ORIENTATION_VARIANT': '1', 'Z50_ORIENTATION_MODEL': '1'})
r = s.remote
try:
    s.run_to(0x10035708, seconds=240)
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    r.command('Z2,c18dd5c0,4')
    counts = {p: 0 for p in POINTS}
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline and len(hits) < 160:
        r.send('c')
        r.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            packet = r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            break
        regs = r.registers()
        pc = int(regs['r15'], 16)
        if 'watch' in packet:
            hits.append(dict(name='watch', pc=regs['r15'], lr=regs['r14'], r0=regs['r0'], r1=regs['r1'], val=r.memory(0xc18dd5c0, 8).hex())); print(hits[-1], flush=True)
            r.command('z2,c18dd5c0,4'); r.send('s'); r.sock.settimeout(10); r.receive(); r.command('Z2,c18dd5c0,4')
            continue
        if pc not in POINTS:
            continue
        counts[pc] += 1
        hits.append(dict(t=round(40 - (deadline - time.monotonic()), 1), name=POINTS[pc], lr=regs['r14'],
                         r0=regs['r0'], r1=regs['r1'], r2=regs['r2'], r4=regs['r4'],
                         state=r.memory(0xc18dd8f8, 0x10).hex(), flags=r.memory(0xc286ab6c, 0xc).hex(),
                         ctx28=r.memory(0xc18bea74 + 0x28, 4)[::-1].hex()))
        print(hits[-1], flush=True)
        r.command(f'z1,{pc:x},2')
        if counts[pc] < 12:      # step off the breakpoint, then re-arm it
            r.send('s'); r.sock.settimeout(10); r.receive()
            r.command(f'Z1,{pc:x},2')
    hits.append(dict(final=dict(state=r.memory(0xc18dd8f8, 0x100).hex(), service=r.memory(0xc285d440, 0x140).hex(),
                                flags=r.memory(0xc286ab6c, 0x20).hex(), lens_aafc=r.memory(0xc286aafc, 0x80).hex(),
                                d598=r.memory(0xc18dd598, 0x40).hex(), ctx=r.memory(0xc18bea74, 0x40).hex()),
                     counts={POINTS[p]: c for p, c in counts.items()}, provenance=s.provenance))
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1, default=str) + '\n', encoding='utf-8')

