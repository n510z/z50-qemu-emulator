"""Read-only RTOS task/stack snapshot through S70R+ FEE2.

Offsets follow emulator/task_stacks.py. Stack words are return-address candidates,
not an unwind; two TCB reads disclose scheduler races. No calls or RAM writes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

TABLE_POINTER = 0xc18fff98
CELL_SIZE = 0xd8
RAM_LO, RAM_HI = 0xc0000000, 0xd1000000


def checked_ram(address, length):
    if address & 3 or not RAM_LO <= address < address + length <= RAM_HI:
        raise ValueError(f'Invalid task RAM range {address:#x}+{length:#x}')


def decode_cell(cell, address):
    if len(cell) != CELL_SIZE:
        raise ValueError('Short TCB')
    return dict(address=hex(address), id=hex(struct.unpack_from('<I', cell, 8)[0]),
                name=cell[0xcc:0xd4].split(b'\0')[0].decode('ascii', 'replace'),
                state=cell[0x2b], sp=hex(struct.unpack_from('<I', cell, 0xbc)[0]),
                wait_hex=cell[0x30:0x38].hex(), tcb_hex=cell.hex())


def capture(client, folder, names, depth=0x400):
    from z50_debug import save_report
    folder.mkdir(parents=True, exist_ok=False)
    r = dict(kind='hardware_task_snapshot', read_only=True, atomic=False,
             scope='TCB fields and stack candidates; not an unwound call chain', tasks=[])
    def save():
        r['transactions'] = client.audit
        save_report(folder/'report.json', r)
    try:
        r['probe'] = client.probe()
        table = struct.unpack('<I', client.ram(TABLE_POINTER, 4))[0]
        checked_ram(table, 256*CELL_SIZE)
        r['table'] = hex(table)
        save()
        for index in range(256):
            address = table + index*CELL_SIZE
            # Names first: avoid reading 55 KiB of unrelated TCBs over USB.
            name = client.ram(address+0xcc, 8).split(b'\0')[0].decode('ascii', 'replace')
            if not name or (names and not any(n.lower() in name.lower() for n in names)):
                continue
            before = client.ram(address, CELL_SIZE)
            item = decode_cell(before, address)
            r['tasks'].append(item)
            sp = int(item['sp'], 16)
            if sp:
                checked_ram(sp, depth)
                data = client.ram(sp, depth)
                path = folder/f'task-{index:03d}-stack.bin'
                path.write_bytes(data)
                item['stack'] = dict(path=str(path), sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
                item['code_candidates'] = [[hex(sp+4*i), hex(v[0])] for i,v in
                    enumerate(struct.iter_unpack('<I', data)) if 0x10020000 <= v[0] < 0x12000000 and v[0]&1]
            after = client.ram(address, CELL_SIZE)
            item['tcb_unchanged'] = before == after
            item['sp_after'] = hex(struct.unpack_from('<I', after, 0xbc)[0])
            save()
        r['outcome'] = 'captured'
    except Exception as exc:
        r.update(outcome='error', error=repr(exc))
        raise
    finally:
        save()
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--name',action='append',default=[])
    p.add_argument('--depth',type=lambda x:int(x,0),default=0x400)
    a=p.parse_args()
    if a.depth <= 0 or a.depth > 0x2000 or a.depth%4:
        p.error('Depth must be a multiple of four in 4..8192')
    from z50_ptp import WpdCamera
    from z50_debug import DebugClient
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam:
        client=DebugClient(cam);client.ram_via_words=True
        r=capture(client,a.out,a.name,a.depth)
    print(json.dumps([{k:t[k] for k in ('name','id','state','sp','code_candidates') if k in t} for t in r['tasks']]))


if __name__=='__main__':main()
