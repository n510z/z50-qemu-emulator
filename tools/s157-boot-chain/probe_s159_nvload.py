"""QEMU S159: NVRAM item loads with the NOR partitions preloaded (Z50_NOR_IMAGE). Which item loaders run, which
storage copy is chosen (0x1009b02e) and what the record walk (0x1009acfc) and the loader (0x1009b5d8) return."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/emulator/firmware/extracted/z50-eg-stock.bin')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-s159-nvload.json')
NOR = r'\\vmware-host\Shared Folders\proshivka\emulator\emulator\hardware-inputs\nor-s159'
POINTS = {0x101db5e2: 'load_item_a', 0x101db4e4: 'load_item_b', 0x101db74c: 'load_item_c', 0x101db632: 'load_item_d',
          0x1009b5d8: 'storage_read', 0x1009b608: 'after_select_call', 0x1009b60c: 'copy_index',
          0x1009b622: 'endm_pos', 0x1009b62e: 'index_done', 0x1009b63a: 'read_result'}
hits = []
env = {**z50_input.camera_status_env(), 'Z50_ORIENTATION_VARIANT': '1', 'Z50_ORIENTATION_MODEL': '1', 'Z50_EXMCU_LENS_ACK': '1',
       'Z50_NOR_FLASH': '1', 'Z50_NOR_IMAGE': f'13420000:{NOR}\\nor-13420000.bin;13e80000:{NOR}\\nor-13e80000.bin'}
s = Session('probe-s159-nvload', firmware=FW, device_env=env)
r = s.remote
try:
    for p in POINTS:
        assert r.command(f'Z1,{p:x},2') == 'OK'
    counts = {p: 0 for p in POINTS}
    t0 = time.monotonic()
    deadline = t0 + 200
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
        rec = dict(t=round(time.monotonic() - t0, 1), name=POINTS[pc], lr=regs['r14'], r0=regs['r0'], r1=regs['r1'],
                   r2=regs['r2'], r3=regs['r3'], r4=regs['r4'], r6=regs['r6'])
        if pc == 0x1009b5d8:
            rec['req'] = r.memory(int(regs['r0'], 16), 0x34).hex()
            rec['items'] = r.memory(int(regs['r1'], 16), 0x10).hex()
        hits.append(rec)
        print(rec, flush=True)
        r.command(f'z1,{pc:x},2')
        if counts[pc] < 80:
            r.send('s'); r.sock.settimeout(10); r.receive()
            r.command(f'Z1,{pc:x},2')
    hits.append(dict(final=dict(item3b=r.memory(0xc97e0000, 0x20).hex(), item38=r.memory(0xc9868000, 0x10).hex(),
                                nor=r.memory(0x13e80000, 0x10).hex()),
                     counts={POINTS[p]: c for p, c in counts.items()}, provenance=s.provenance))
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1, default=str) + '\n', encoding='utf-8')
