# SPDX-License-Identifier: GPL-2.0-or-later
"""Waiting RTOS tasks after boot: saved SP and code-looking words on each stack.

Task table pointer 0xc18fff98 (Z30 0xc18eb03c homolog), 256 cells of 0xd8:
+8 id, +0x2b state, +0xbc saved SP, +0xcc name. Stack words inside EG code are
return-address candidates, not an unwound call chain.
"""
from pathlib import Path
import argparse
import json
import struct
from session_z50 import Session

TABLE_POINTER = 0xc18fff98
CODE = (0x10020000, 0x12020000)


def tasks(remote, depth):
    table = struct.unpack('<I', remote.memory(TABLE_POINTER, 4))[0]
    raw = remote.memory(table, 256 * 0xd8)
    out = []
    for i in range(256):
        cell = raw[i * 0xd8:(i + 1) * 0xd8]
        tid = struct.unpack_from('<I', cell, 8)[0]
        if not tid:
            continue
        sp = struct.unpack_from('<I', cell, 0xbc)[0]
        item = {'id': hex(tid), 'name': cell[0xcc:0xd4].split(b'\0')[0].decode('ascii', 'replace'),
                'state': cell[0x2b], 'sp': hex(sp), 'wait': cell[0x30:0x38].hex()}
        if sp:
            words = struct.unpack(f'<{depth // 4}I', remote.memory(sp, depth))
            item['code_words'] = [(hex(sp + 4 * k), hex(w)) for k, w in enumerate(words)
                                  if CODE[0] <= w < CODE[1] and w & 1]
        out.append(item)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seconds', type=float, default=5, help='host seconds to run after the init checkpoint')
    p.add_argument('--depth', type=lambda v: int(v, 0), default=0x300)
    p.add_argument('--find', type=lambda v: int(v, 0), action='append', default=[], help='print tasks holding this word')
    p.add_argument('--device-env', action='append', default=[])
    p.add_argument('--prefix', default='task-stacks')
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    env = dict(v.split('=', 1) for v in args.device_env)
    s = Session(args.prefix, device_env=env)
    report = {'firmware_sha256': s.audit[0]['firmware_sha256'], 'device_env': env}
    try:
        s.run_to(0x100531bc)
        s.run_for(args.seconds)
        report['tasks'] = tasks(s.remote, args.depth)
    except Exception as exc:
        report['emulation_error'] = repr(exc)
    finally:
        s.close()
    output = args.output or s.out / 'tasks.json'
    output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    for t in report.get('tasks', []):
        words = [w for _, w in t.get('code_words', [])]
        if any(int(w, 16) in args.find for w in words):
            print(t['name'], t['id'], t['sp'], t['wait'], words[:24])
    if 'emulation_error' in report:
        print('error', report['emulation_error'])
    return int('emulation_error' in report)


if __name__ == '__main__':
    raise SystemExit(main())
