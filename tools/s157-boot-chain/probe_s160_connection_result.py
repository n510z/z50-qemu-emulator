"""QEMU S159: power SM events after the lens acknowledgment (Z50_EXMCU_LENS_ACK=1).
boot_health: power 0 -> 1 -> 2 -> 3, then back to 1 near 70 s (camera: 4, previous 2).
Logs every event posted through 0x10099ec8(ctx, event, arg) with the state index (APPCTL+0x138)."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/emulator/firmware/extracted/z50-eg-stock.bin')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-s160-connection-result.json')
POINTS = {0x101dfec2: 'connection_result', 0x10078632: 'connection_notification', 0x10140e18: 'consumer', 0x10140e94: 'source_request'}
hits = []
s = Session('probe-s160-connection-result', firmware=FW, device_env={**z50_input.camera_status_env(), 'Z50_ORIENTATION_VARIANT': '1',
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
                   r2=regs['r2'], r3=regs['r3'], r4=regs['r4'], r10=regs['r10'], r5=regs['r5'], r6=regs['r6'], r7=regs['r7'], r9=regs['r9'], conn=r.memory(0xc18bfbd8,0x30).hex(), payload=r.memory(int(regs['r4'],16),16).hex() if int(regs['r4'],16)>0xc0000000 else None, state=st[0], prev=st[1], obj=hex(st[2]))
        if pc in (0x1005e13c, 0x101fb53c):
            try:
                rec['data'] = (r.memory(int(regs['r2'], 16), 0x8).hex() if int(regs['r2'], 16) > 0x1000 else None); rec['psrc'] = r.memory(0xc23879b0, 8).hex()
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






