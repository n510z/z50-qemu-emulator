"""QEMU S159: power SM events after the lens acknowledgment (Z50_EXMCU_LENS_ACK=1).
boot_health: power 0 -> 1 -> 2 -> 3, then back to 1 near 70 s (camera: 4, previous 2).
Logs every event posted through 0x10099ec8(ctx, event, arg) with the state index (APPCTL+0x138)."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/emulator/firmware/extracted/z50-eg-stock.bin')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-s159-statbits.json')
POINTS = {0x100be310: 'status_bits'}
hits = []
s = Session('probe-s159-statbits', firmware=FW, device_env={**z50_input.camera_status_env(), 'Z50_ORIENTATION_VARIANT': '1',
                                                         'Z50_ORIENTATION_MODEL': '1', 'Z50_EXMCU_LENS_ACK': '1'})
r = s.remote
try:
    s.run_to(0x10035708, seconds=240)
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    counts = {p: 0 for p in POINTS}
    t0 = time.monotonic()
    deadline = t0 + 110
    while time.monotonic() < deadline and len(hits) < 400:
        r.send('c')
        r.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            packet = r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            break
        regs = r.registers()
        pc = int(regs['r15'], 16)
        if pc not in POINTS:
            continue
        counts[pc] += 1
        st = z50_input.power_state(s)
        rec = dict(t=round(time.monotonic() - t0, 1), name=POINTS[pc], lr=regs['r14'], r0=regs['r0'], r1=regs['r1'],
                   r2=regs['r2'], state=st[0], prev=st[1], obj=hex(st[2]))
        if pc == 0x100be310:
            try:
                rec['r4'] = regs['r4']; rec['r4m'] = r.memory(int(regs['r4'], 16) - 0x10, 0x30).hex(); rec['r5m'] = r.memory(int(regs['r5'], 16), 0x60).hex(); rec['db258'] = r.memory(0xc18db258, 0x40).hex(); rec['stack'] = r.memory(int(regs['r13'], 16), 0xc0).hex(); rec['r5'] = regs['r5']
            except Exception as exc:     # r1 may be a code, not a pointer
                rec['msg'] = repr(exc)
        hits.append(rec)
        print(rec, flush=True)
        r.command(f'z1,{pc:x},2')
        if counts[pc] < 150:
            r.send('s'); r.sock.settimeout(10); r.receive()
            r.command(f'Z1,{pc:x},2')
    hits.append(dict(final=dict(power=list(z50_input.power_state(s)), lcd=z50_input.lcd(s),
                                appctl=r.memory(z50_input.APPCTL, 0x400).hex()),
                     counts={POINTS[p]: c for p, c in counts.items()}, provenance=s.provenance))
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1, default=str) + '\n', encoding='utf-8')





