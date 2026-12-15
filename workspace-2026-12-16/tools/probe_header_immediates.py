"""Bounded Z50 seed search among nearby Thumb MOVW/MOVT constants.

This tests the upstream EXPEED 6 immediate-construction hypothesis. A result
is accepted only if it reproduces the official package's keyed SHA-1 exactly.
"""
import hashlib
import json
import struct
import time
import build_z50 as b
from probe_z50_header import transform_mask


def constants(data):
    pending = {}
    result = []
    for offset in range(0, len(data) - 3, 2):
        first, second = struct.unpack_from('<HH', data, offset)
        kind = first & 0xfbf0
        if kind not in (0xf240, 0xf2c0) or second & 0x8000:
            continue
        register = (second >> 8) & 15
        if register >= 13:
            continue
        immediate = ((first & 15) << 12) | ((first & 0x400) << 1) | ((second & 0x7000) >> 4) | (second & 255)
        if kind == 0xf240:
            pending[register] = (offset, immediate)
        elif register in pending:
            previous, low = pending[register]
            if offset - previous <= 128:
                result.append((previous, offset, (immediate << 16) | low))
    return sorted(result)


def arm_constants(data):
    pending = {}
    result = []
    for offset in range(0, len(data) - 3, 4):
        word = struct.unpack_from('<I', data, offset)[0]
        register = (word >> 12) & 15
        if register >= 13 or word >> 28 == 15:
            continue
        kind = word & 0x0ff00000
        if kind in (0x03000000, 0x03400000):
            immediate = ((word >> 4) & 0xf000) | (word & 0xfff)
            if kind == 0x03000000:
                pending[register] = (offset, immediate)
            elif register in pending:
                previous, low = pending[register]
                if offset - previous <= 128:
                    value = (immediate << 16) | (low & 0xffff)
                    pending[register] = (previous, value)
                    result.append((previous, offset, value))
            continue
        opcode = word & 0x0fe00000
        if opcode not in (0x03a00000, 0x03800000, 0x03e00000):
            continue
        rotation = ((word >> 8) & 15) * 2
        immediate = word & 255
        if rotation:
            immediate = ((immediate >> rotation) | (immediate << (32 - rotation))) & 0xffffffff
        if opcode in (0x03a00000, 0x03e00000):
            pending[register] = (offset, immediate if opcode == 0x03a00000 else immediate ^ 0xffffffff)
        else:
            source_register = (word >> 16) & 15
            if source_register in pending:
                previous, value = pending[source_register]
                if offset - previous <= 128:
                    value |= immediate
                    pending[register] = (previous, value)
                    result.append((previous, offset, value))
    return sorted(set(result))


def main():
    raw, plain, modules, eg, _ = b.read_source(b.ROOT / 'firmware/Z_50_0260.bin', b.ROOT / 'firmware/Z_30_0120.bin')
    context = hashlib.sha1(plain[32:])
    mask = int.from_bytes(transform_mask(eg), 'little')
    tested = 0
    matched = None
    started = time.monotonic()
    counts = {}
    for name, start, length in modules:
        module = plain[32 + start:32 + start + length]
        thumb, arm = constants(module), arm_constants(module)
        candidates = sorted(set(thumb + arm))
        counts[name] = dict(thumb=len(thumb), arm=len(arm), combined=len(candidates))
        for index, first in enumerate(candidates):
            for second in candidates[index + 1:]:
                if second[0] - first[0] > 1024:
                    break
                for order in ((first, second), (second, first)):
                    for endian in ('<', '>'):
                        seed = struct.pack(endian + 'II', order[0][2], order[1][2])
                        for transform in (False, True):
                            key = (int.from_bytes(seed, 'little') ^ (mask if transform else 0)).to_bytes(8, 'little')
                            digest = context.copy()
                            digest.update(key)
                            tested += 1
                            if digest.digest() == raw[:20]:
                                matched = dict(module=name, offsets=[hex(item[0]) for item in order],
                                               endian=endian, transformed=transform, K8=key.hex())
                                break
                        if matched: break
                    if matched: break
                if matched: break
            if matched: break
        if matched: break
    report = dict(matched=matched is not None, tested=tested, constants_by_module=counts,
                  elapsed_seconds=round(time.monotonic() - started, 3),
                  scope='Thumb/ARM MOVW/MOVT and ARM MOV/MVN/ORR construction candidates within 128 bytes; seed-word pairs within 1024 bytes; both word orders/endian; direct/transformed. Not a complete data-flow analysis.',
                  absence_does_not_prove_key_unrecoverable=True)
    if matched:
        target = b.ROOT / 'firmware/z50-header-key.local.json'
        target.write_text(json.dumps(matched, indent=2), encoding='utf-8')
        report['verified_key_file'] = str(target)
    (b.ROOT / 'reports/header-immediate-probe.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
