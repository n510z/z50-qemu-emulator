# SPDX-License-Identifier: GPL-3.0-or-later
"""Table of word registers across snapshots of one or more z50_record_capture reports.

Prints only addresses whose value differs between any two columns (or all with --all).
Usage: python tools/z50_usb/compare_record_capture.py reports/usb-captures/s70r-4k24-record [...]
"""
import argparse
import json
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folders', nargs='+', type=Path)
    p.add_argument('--all', action='store_true')
    a = p.parse_args()
    columns = []
    for folder in a.folders:
        report = json.loads((folder / 'report.json').read_text(encoding='utf-8'))
        for snap in report['snapshots']:
            words = {}
            for name, block in snap['blocks'].items():
                for address, value in block.get('words', {}).items():
                    words[int(address, 16)] = (name, int(value, 16))
            columns.append((f"{report['label']}:{snap['stage']}", words))
    addresses = sorted(set().union(*(c[1] for c in columns)))
    print('address    block            ' + ' '.join(f'{name[-22:]:>22}' for name, _ in columns))
    for address in addresses:
        values = [c[1].get(address, (None, None))[1] for c in columns]
        if not a.all and len(set(values)) == 1:
            continue
        block = next(c[1][address][0] for c in columns if address in c[1])
        print(f'0x{address:08x} {block:<16} ' + ' '.join(
            f'{"-" if v is None else hex(v):>22}' for v in values))


if __name__ == '__main__':
    main()
