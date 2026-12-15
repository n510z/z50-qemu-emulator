"""QEMU hypothesis test (diagnostic input through the stock receiver, not a model): at power-on the MCU
pushes the settings backup on channel 0x10 (message type 3) -> receiver 0x1008e93a -> 0x03020001 ->
groups 0x32/0x33 restored + setting 0x3400 = 1 -> startup window handler 0x101fe95c stops polling.
Payload = {valid, off0, size0, off1, size1, data...} with the camera's group 0x32/0x33 values."""
import json, socket, struct, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import record_probe                  # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
STORE = Path(r'Z:/proshivka/mv10/evidence/camera/SAPP-RESUME-R13-2026-11-18/emu-inputs/cam-settings-c24df000.bin').read_bytes()
G32 = STORE[0xc24f5414 - 0xc24df000:][:0x34]
G33 = STORE[0xc24f5448 - 0xc24df000:][:0x18]
SCRATCH = 0xd039f000
key = 'nokey' not in sys.argv
OUT = Path(rf'Z:/proshivka/emulator/reports/probe-mcu10-{"key" if key else "nokey"}-s156.json')
POINTS = {0x1027a5ce: 'start_window_closed', 0x1027a604: 'set_setup_2', 0x1027abbc: 'event3_power_step',
          0x10289a54: 'send_05040016', 0x10165edc: 'set_pending_mask', 0x10169e16: 'init_1a0c',
          0x1005e48c: 'post_02000003', 0x1005d4e0: 'power_sm'}
rep = dict(key=key, hits=[])
s = Session('probe-mcu10', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
counts = {}


def watch(seconds):
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and len(rep['hits']) < 120:
        r.send('c')
        r.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            break
        regs = r.registers()
        pc = int(regs['r15'], 16)
        if pc not in POINTS:
            continue
        counts[POINTS[pc]] = counts.get(POINTS[pc], 0) + 1
        if counts[POINTS[pc]] <= 6:
            rec = dict(name=POINTS[pc], r0=regs['r0'], r1=regs['r1'], r2=regs['r2'], lr=regs['r14'],
                       s3400=r.memory(0xc24e0170, 4)[::-1].hex(), s1a0c=r.memory(0xc24dfbd8, 4)[::-1].hex())
            rep['hits'].append(rec)
            print(rec, flush=True)
        r.command(f'z1,{pc:x},2')
        r.send('s'); r.sock.settimeout(10); r.receive()
        r.command(f'Z1,{pc:x},2')
    for p in POINTS:
        r.command(f'z1,{p:x},2')


def state(tag):
    ctx = r.memory(0xc18bea74, 0x40)
    rec = dict(at=tag, power=list(z50_input.power_state(s)), ctx28=hex(struct.unpack_from('<I', ctx, 0x28)[0]),
               ctx08=hex(struct.unpack_from('<I', ctx, 8)[0]), s3400=r.memory(0xc24e0170, 4)[::-1].hex(),
               s1a0c=r.memory(0xc24dfbd8, 4)[::-1].hex(), setup=r.memory(0xc181d75c, 0x10).hex(),
               g32=r.memory(0xc24f5414, 0x34).hex(), frames=len(list(s.graphics.glob('*'))))
    rep.setdefault('states', []).append(rec)
    print(rec, flush=True)


try:
    s.run_to(0x10035708, seconds=240)
    s.run_for(15)
    state('before')
    payload = struct.pack('<5I', 1, 0, len(G32), len(G32), len(G33)) + G32 + G33
    msg = struct.pack('<II', 3, SCRATCH + 0x100)
    record_probe.write(s, SCRATCH + 0x100, payload)
    record_probe.write(s, SCRATCH, msg)
    rep['payload'] = payload.hex()
    rep['receiver_r0'] = z50_input._call(s, 0x1008e93a, [SCRATCH])
    state('after_mcu10')
    watch(30)
    if key:
        rep['key_frame'] = z50_input.release(s)
        watch(60)
    state('end')
    rep['counts'] = counts
finally:
    s.close()
OUT.write_text(json.dumps(rep, indent=1, default=str) + '\n', encoding='utf-8')
