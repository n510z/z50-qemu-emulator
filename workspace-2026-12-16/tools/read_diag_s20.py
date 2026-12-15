# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S20-diag WD*.BIN files from a card and evaluate the S15-S19 guards.

Each file holds the real capture state after the frame-buffer builder ran.
Read-only; prints JSON lines and optionally saves a report.
"""
import argparse
import json
from pathlib import Path
import struct

S15_S19_GUARD = {'state[0]==1': lambda s: s[0] == 1, 'state[0x491]==1': lambda s: s[0x491] == 1,
                 'state[0x492]>1': lambda s: s[0x492] > 1, 'state[0x490]==2': lambda s: s[0x490] == 2,
                 'state[0x1402]==3': lambda s: s[0x1402] == 3}
S19_EXTRA = {'state[1]==0': lambda s: s[1] == 0}


RECORD = 0x20 + 0x4a0 + 0x10 + 0x20 + 0x80
RANGES = Path(__file__).resolve().parents[1]/'reports/diag-s21-register-ranges.json'


def register_addresses(path=RANGES):
    ranges = [(int(a, 16), n) for a, n in json.loads(Path(path).read_text())['ranges']]
    return [a + 4 * i for a, n in ranges for i in range(n)]


def registers(raw, path=RANGES):
    """S21/S23-diag files: register words after the state record, in range order."""
    addresses = register_addresses(path)
    data = raw[RECORD:RECORD + 4 * len(addresses)]
    if len(data) != 4 * len(addresses) or len(raw) - RECORD not in (len(data), len(data) + SENSOR_BLOCK):
        return None
    return dict(zip(addresses, struct.unpack(f'<{len(addresses)}I', data)))


SENSOR_BLOCK = 0x100 + 0x100 + 24 * 0x50
KNOWN = {1058, 3174, 3728, 3712, 1242, 932, 926, 5600, 5568, 1864, 1866, 3918, 5656, 2236, 1044}


def sensor(raw):
    """S22 files: request global, sensor cfg struct, 24 sensor-mode records."""
    data = raw[RECORD:]
    request, cfg, records = data[:0x100], data[0x100:0x200], data[0x200:]
    modes = []
    for i in range(24):
        words = list(struct.unpack_from('<40H', records, i * 0x50))
        modes.append(dict(mode=i, halfwords=words, known=[(j, w) for j, w in enumerate(words) if w in KNOWN]))
    return dict(request_head=request[:0x70].hex(), request_type=request[0], cfg_hex=cfg.hex(), modes=modes)


def decode(path, ranges=RANGES):
    raw = path.read_bytes()
    if len(raw) < RECORD or raw[:4] != b'WLD1':
        return dict(file=path.name, error=f'unexpected size/magic: {len(raw)} bytes')
    n = 4 * len(register_addresses(ranges))
    if len(raw) in (RECORD + SENSOR_BLOCK, RECORD + n + SENSOR_BLOCK):
        regs = registers(raw, ranges) if len(raw) > RECORD + SENSOR_BLOCK else None
        row = decode_state(path, raw[:RECORD])
        row['registers'] = {hex(a): hex(v) for a, v in regs.items()} if regs else None
        row['sensor'] = sensor(raw[:RECORD] + raw[len(raw) - SENSOR_BLOCK:])
        row['driver_blob'] = hex(struct.unpack_from('<I', raw, 0x14)[0])
        return row
    return decode_state(path, raw, ranges)


def decode_state(path, raw, ranges=RANGES):
    _, buffer_id, cond, state_ptr, desc_ptr = struct.unpack_from('<4s4I', raw)
    head = raw[0x20:0x4c0]
    mid, tail, desc = raw[0x4c0:0x4d0], raw[0x4d0:0x4f0], raw[0x4f0:0x570]
    state = bytearray(0x2a20)
    state[:0x4a0], state[0x1400:0x1410], state[0x2a00:0x2a20] = head, mid, tail
    guards = {k: f(state) for k, f in {**S15_S19_GUARD, **S19_EXTRA}.items()}
    regs = registers(raw, ranges) if len(raw) > RECORD else None
    if len(raw) > RECORD and regs is None:
        return dict(file=path.name, error=f'register block size {len(raw) - RECORD} does not match ranges')
    return dict(file=path.name, registers={hex(a): hex(v) for a, v in regs.items()} if regs else None, buffer_id=hex(buffer_id), s19_condition_on_camera=bool(cond),
                state_ptr=hex(state_ptr), desc_ptr=hex(desc_ptr),
                fields={'mode[0]': state[0], 'byte[1]': state[1], 'f4': struct.unpack_from('<I', state, 4)[0],
                        'f10': struct.unpack_from('<I', state, 0x10)[0], 'area[0x490]': state[0x490],
                        'size[0x491]': state[0x491], 'slow[0x492]': state[0x492],
                        'packet_area[0x1401]': state[0x1401], 'readout_type[0x1402]': state[0x1402],
                        '[0x2a16]': state[0x2a16]},
                guards=guards, failed_guards=[k for k, v in guards.items() if not v],
                descriptor=dict(kind=desc[0x18:0x1a].hex(), stride=struct.unpack_from('<H', desc, 0x1a)[0],
                                size=list(struct.unpack_from('<2H', desc, 0x1e)),
                                offset=list(struct.unpack_from('<2h', desc, 0x26)),
                                base=hex(struct.unpack_from('<I', desc, 0x2c)[0]),
                                end=hex(struct.unpack_from('<I', desc, 0x30)[0])))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card', type=Path, default=Path('E:/'))
    p.add_argument('--output', type=Path)
    p.add_argument('--registers', type=Path, default=RANGES, help='register range JSON of the logging build')
    args = p.parse_args()
    rows = [decode(f, args.registers) for f in sorted(args.card.glob('WD*.BIN'))]
    for r in rows:
        print(json.dumps({k: v for k, v in r.items() if k not in ('registers', 'sensor')}, ensure_ascii=False))
        if r.get('sensor'):
            s = r['sensor']
            print(f"  driver blob {r['driver_blob']}, request type byte {s['request_type']}")
            for m in s['modes']:
                print(f"  mode {m['mode']:2}: {' '.join(f'{w:5}' for w in m['halfwords'][:20])}")
                print(f"           {' '.join(f'{w:5}' for w in m['halfwords'][20:])}")
    if not rows:
        print('no WD*.BIN files found in', args.card)
    by_name = {r['file']: r for r in rows if r.get('registers')}
    diff = None
    if 'WD21B.BIN' in by_name and 'WD11B.BIN' in by_name:
        a, b = by_name['WD21B.BIN']['registers'], by_name['WD11B.BIN']['registers']
        diff = [dict(address=k, reg_4k=a[k], reg_1080p_type3=b[k]) for k in a if a[k] != b[k]]
        print(f'4K vs 1080p type 3: {len(diff)} of {len(a)} registers differ')
        for d in diff:
            print(f"  {d['address']}  4K {d['reg_4k']:>10}  1080p {d['reg_1080p_type3']:>10}")
    if args.output:
        if args.output.exists():
            p.error('Output exists; choose a new evidence file')
        args.output.write_text(json.dumps(dict(schema=1, files=rows, register_diff_4k_vs_1080p=diff),
                                          ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
