"""Read-only list of T-Kernel tasks (name, id, first 0x40 TCB bytes, +0xb0..0xd8) through FEE2."""
import argparse, json, struct
from pathlib import Path
from z50_debug import DebugClient
from z50_ptp import WpdCamera

TABLE_POINTER, CELL = 0xc18fff98, 0xd8
ROOT = Path(__file__).resolve().parents[2]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    out = a.out.resolve()
    if not out.is_relative_to(ROOT) or out.exists():
        p.error('A new workspace output file is required')
    out.parent.mkdir(parents=True, exist_ok=True)
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam, out.open('x', encoding='utf8') as log:
        c = DebugClient(cam)
        c.probe()
        table = struct.unpack('<4I', c.words(TABLE_POINTER & ~0xf))[(TABLE_POINTER & 0xf)//4]
        print(hex(table), flush=True)
        for i in range(256):
            at = table + i*CELL
            tail = c.words((at + 0xc8) & ~3) + c.words(((at + 0xc8) & ~3) + 16)
            name = tail[4:12].split(b'\0')[0]
            if not name or not all(32 <= ch < 127 for ch in name):
                continue
            body = b''.join(c.words(at + o) for o in range(0, 0xd0, 16))
            row = dict(index=i, address=hex(at), name=name.decode(), tcb=body.hex())
            log.write(json.dumps(row) + '\n'); log.flush()
            print(i, name.decode(), body[:0x40].hex(), flush=True)


if __name__ == '__main__':
    raise SystemExit(main())