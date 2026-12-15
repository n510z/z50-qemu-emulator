# SPDX-License-Identifier: GPL-2.0-or-later
"""Parse passive QEMU observations and compare actual ordered transactions."""
import hashlib
import json
import re
from collections import Counter
from itertools import zip_longest
from pathlib import Path

OBSERVE = re.compile(
    r'Z50_CAPTURE_OBSERVE ([RW]) 0x([0-9a-f]+) size=(\d+) value=0x([0-9a-f]+) '
    r'pc=0x([0-9a-f]+) lr=0x([0-9a-f]+) cpu=(-?\d+) seq=(\d+)(?: ns=(\d+))? rejected=(\d+)')


def observations(path):
    with Path(path).open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            m = OBSERVE.fullmatch(line.strip())
            if m:
                yield dict(op=m[1], addr=int(m[2], 16), size=int(m[3]), value=int(m[4], 16),
                           pc=int(m[5], 16), lr=int(m[6], 16), cpu=int(m[7]), seq=int(m[8]),
                           ns=int(m[9]) if m[9] else None, rejected=bool(int(m[10])))


def semantic(row):
    # Time and sequence are diagnostic metadata, not register behavior.
    return {k: v for k, v in row.items() if k not in ('seq', 'ns')}


def summarize_observations(path):
    counts, sites = Counter(), Counter()
    digest = hashlib.sha256()
    total = rejected = 0
    serial = Counter()
    for row in observations(path):
        total += 1
        rejected += row['rejected']
        counts[row['op']] += 1
        sites[(row['op'], row['addr'], row['pc'], row['lr'])] += 1
        digest.update(json.dumps(semantic(row), sort_keys=True, separators=(',', ':')).encode() + b'\n')
        if 0x2c0a0600 <= row['addr'] < 0x2c0a0700 or 0x2c0a0800 <= row['addr'] < 0x2c0a0900:
            serial[f"{row['addr']:#x}:{row['op']}"] += 1
    with Path(path).open(encoding='utf-8', errors='replace') as stream:
        truncated = any(line.startswith('Z50_CAPTURE_OBSERVER_TRUNCATED') for line in stream)
    return dict(count=total, counts=dict(counts), rejected=rejected, truncated=truncated,
                semantic_sha256=digest.hexdigest(), sensor_serial_accesses=dict(serial),
                scope='MMIO transactions; serial initialization alone does not prove sensor commands or frames',
                top_sites=[dict(op=op, addr=hex(addr), pc=hex(pc), lr=hex(lr), count=n)
                           for (op, addr, pc, lr), n in sites.most_common(30)])


def compare_observations(left, right):
    count = 0
    for count, (a, b) in enumerate(zip_longest(observations(left), observations(right)), 1):
        if a is None or b is None or semantic(a) != semantic(b):
            return dict(equal=False, first_difference=count, left=a, right=b)
    summaries = [summarize_observations(p) for p in (left, right)]
    complete = count > 0 and not any(s['truncated'] for s in summaries)
    return dict(equal=complete, transactions=count,
                reason=None if complete else 'Missing or truncated observations cannot establish equality')
