# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare register snapshots of several decoded stop-logger reports (read_diag_s20.py output).

Prints every register whose value differs between the given reports, with the 16-bit
halves in decimal (geometry fields are usually packed halfwords), and marks halves equal
to watched sizes (4000, 3446, 5600, 2268, 3728, 3174, 2236, 3976, 6000, 5169).
Usage: python tools/compare_diag_registers.py name=report.json [name=report.json ...]
"""
import json
import sys

WATCH = {4000, 3446, 5600, 2268, 3728, 3174, 2236, 3976, 3422, 6000, 5169, 5170, 2160, 3840}


def load(path):
    rep = json.load(open(path, encoding='utf-8'))
    return {int(k, 16): int(v, 16) for k, v in rep['files'][0]['registers'].items()}


def halves(v):
    lo, hi = v & 0xffff, v >> 16
    mark = '*' if lo in WATCH or hi in WATCH else ' '
    return f'{v:08x} ({hi:5d},{lo:5d}){mark}'


def main():
    named = [a.split('=', 1) for a in sys.argv[1:]]
    regs = {n: load(p) for n, p in named}
    names = [n for n, _ in named]
    addrs = sorted(set().union(*regs.values()))
    print('addr       ' + ''.join(f'{n:>26}' for n in names))
    for a in addrs:
        vals = [regs[n].get(a) for n in names]
        if len(set(vals)) > 1:
            print(f'{a:08x}  ' + ''.join(f'{halves(v) if v is not None else "-":>26}' for v in vals))


if __name__ == '__main__':
    main()
