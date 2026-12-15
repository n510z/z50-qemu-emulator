"""rx_body.py — тела кадров семейства 2 (кнопки) из лога keymap_scan.

Печатает каждое новое состояние кадра fam=2 с полным телом (0x90 байт от
0xc1d6c9a4) и байты, отличающиеся от первого увиденного кадра fam=2.
"""
import json
import struct
import sys

FRAME = 0xc1d6c9a4
N = 0x98
path, since = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
fam_filter = int(sys.argv[3]) if len(sys.argv) > 3 else 2
mem, last, ref = {}, None, None
for line in open(path, encoding="utf-8"):
    j = json.loads(line)
    if j["kind"] == "baseline":
        mem = {int(k, 16): int(v, 16) for k, v in j["words"].items()}
    elif j["kind"] == "change":
        mem[int(j["addr"], 16)] = int(j["new"], 16)
    elif j["kind"] == "pass":
        base = FRAME & ~3
        raw = b"".join(struct.pack("<I", mem.get(a, 0)) for a in range(base, base + N + 8, 4))
        f = raw[FRAME - base:FRAME - base + N]
        if f[0] != fam_filter or f == last:
            last = f if f[0] == fam_filter else last
            continue
        last = f
        if ref is None:
            ref = f
        if j["t"] < since:
            continue
        diff = [f"+{i:#04x}:{ref[i]:02x}->{f[i]:02x}" for i in range(N) if f[i] != ref[i]]
        print(f"{j['t']:8.2f} id={f[8]} len={struct.unpack_from('<H', f, 2)[0]}  diff_vs_first: {' '.join(diff) or '-'}")
        print("          " + f[12:12 + 0x80].hex(" "))
