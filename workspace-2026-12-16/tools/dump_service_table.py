"""Dump the EG service-name table: 0x18-byte rows, 16-byte truncated name + two words.

The second word is the service id; message ids observed in code are id | code
(for example APPCTL request 0x04100060 belongs to PtpCommandService 0x04100000).
Names are the ROM's own, truncated to 16 bytes.
"""
import argparse, hashlib, json, pathlib, struct

BASE = 0x10020000
TABLE = 0x11e0a688
ROOT = pathlib.Path(__file__).resolve().parents[1]


def dump(data):
    rows = []
    address = TABLE
    while True:
        offset = address - BASE
        name = data[offset:offset + 0x10].split(b'\0')[0].decode('latin1')
        first, service = struct.unpack_from('<2I', data, offset + 0x10)
        if not name or not name.isprintable():
            break
        rows.append({'row': hex(address), 'name': name, 'id': f'0x{service:08x}', 'word0': hex(first)})
        if service == 0xffffffff:
            break
        address += 0x18
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--firmware', default='firmware/extracted/z50-eg-stock.bin')
    parser.add_argument('--output', default='reports/service-ids.json')
    args = parser.parse_args()
    path = (ROOT / args.firmware).resolve()
    data = path.read_bytes()
    rows = dump(data)
    report = {
        'firmware': str(path.relative_to(ROOT)).replace('\\', '/'),
        'sha256': hashlib.sha256(data).hexdigest(),
        'table': hex(TABLE),
        'row_size': 0x18,
        'note': 'Names truncated to 16 bytes in ROM. Id ownership of a message is inferred from the high half only.',
        'services': rows,
    }
    out = ROOT / args.output
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(len(rows), 'services ->', out.relative_to(ROOT))


if __name__ == '__main__':
    main()
