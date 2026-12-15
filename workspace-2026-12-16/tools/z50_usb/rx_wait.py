"""rx_wait.py — ждать нажатие кнопки (кадр семейства 2) в живом логе keymap_scan.

Использование: rx_wait.py LOG TIMEOUT_S
Берёт t0 = время последнего прохода, затем ждёт кадры fam=2, в которых
какой-либо байт тела (кроме служебных) стал ненулевым. Печатает смещения,
число кадров и время; выходит через 1.5 с после первого попадания или по таймауту.
"""
import json
import struct
import sys
import time

FRAME, N = 0xc1d6c9a4, 0x98
IGNORE = {0x0c, 0x17, 0x5f} | set(range(0x30, 0x3c))   # seq/служебные + блок датчика
log, timeout = sys.argv[1], float(sys.argv[2])


def frames(since):
    mem, out = {}, []
    for line in open(log, encoding="utf-8"):
        j = json.loads(line)
        if j["kind"] == "baseline":
            mem = {int(k, 16): int(v, 16) for k, v in j["words"].items()}
        elif j["kind"] == "change":
            mem[int(j["addr"], 16)] = int(j["new"], 16)
        elif j["kind"] == "pass" and j["t"] > since:
            base = FRAME & ~3
            raw = b"".join(struct.pack("<I", mem.get(a, 0)) for a in range(base, base + N + 8, 4))
            f = raw[FRAME - base:FRAME - base + N]
            if f[0] == 2 and f[8] == 1:
                out.append((j["t"], f))
    return out


def last_t():
    t = 0.0
    for line in open(log, encoding="utf-8"):
        if '"pass"' in line:
            t = json.loads(line)["t"]
    return t


t0 = last_t()
start = time.monotonic()
hit_at = None
while time.monotonic() - start < timeout:
    hits = {}
    for t, f in frames(t0):
        for i in range(0x0d, N):
            if i not in IGNORE and f[i]:
                hits.setdefault(i, []).append((t, f[i]))
    if hits and hit_at is None:
        hit_at = time.monotonic()
    if hit_at and time.monotonic() - hit_at > 1.5:
        break
    time.sleep(0.4)
if not hits:
    print("NO_PRESS")
else:
    for i, v in sorted(hits.items()):
        print(f"byte +{i:#04x}: frames={len(v)} values={sorted(set(x for _, x in v))} t={v[0][0]}..{v[-1][0]}")
