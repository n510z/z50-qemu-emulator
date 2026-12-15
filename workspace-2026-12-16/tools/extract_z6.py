"""Decrypt official Nikon Z6 C3.80 locally and extract its modules (reference only).

Same input-derived decoder as tools/extract_z7.py (mask from Z30 C1.20).
Container SHA-256 is the one listed in nikon-fw-key-tool/extract_key.py; the
main payload is checked against WonderLantern z6-qemu's documented input:
33,502,842 bytes, SHA-256 1e6348d5... Never writes an installable update.
Purpose: EXPEED 6 resizer records (4K FX 6048 -> 3840, step ~1.575) for Z50.
"""
from pathlib import Path
import binascii
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'python-libs'),
               str(ROOT / 'upstream/wonder-lantern-z30/src'),
               str(ROOT / 'upstream/nikon-fw-key-tool')]
import numpy as np
from z30_extensions.container import extract_eg, recover_mask
from decrypt_firmware import decrypt, validate_firmware
from inspect_firmware import save_once, sha

Z6_SHA = 'ff978ffdf77c58c0b861a06e16d432d5886969f3cdd05d62f6c8e82e8a4cea54'
Z6_MAIN_SHA = '1e6348d58750e67372d0a8e363932c57ee9c04d0eb8f62803bcd19812df0d25c'
Z6_MAIN_SIZE = 33502842
SOURCE = ROOT / 'firmware/z6-download/Z_6_0380.bin'
OUT = ROOT / 'firmware/extracted/z6'


def main():
    z30_raw = (ROOT / 'firmware/Z_30_0120.bin').read_bytes()
    extract_eg(z30_raw)  # full Z30 identity guard before deriving the mask
    tables = [np.frombuffer(t, dtype=np.uint8) for t in recover_mask(z30_raw[32:])]
    raw = SOURCE.read_bytes()
    if sha(raw) != Z6_SHA:
        raise ValueError('Unrecognized Z6 source; stopped')
    plain = decrypt(raw, *tables)
    modules = validate_firmware(plain[32:])
    info = {'model': 'Nikon Z6', 'version': 'C 3.80', 'source_sha256': Z6_SHA, 'modules': [],
            'purpose': 'local EXPEED 6 reference for Z50 resizer research; not redistributed'}
    main_module = None
    for name, start, length in modules:
        module = plain[32 + start:32 + start + length]
        save_once(OUT / name, module)
        info['modules'].append({'name': name, 'size': length, 'sha256': sha(module),
                                'crc16': hex(binascii.crc_hqx(module, 0))})
        if name.startswith('eg'):
            main_module = module
    if main_module is None:
        raise ValueError('No engine module')
    for payload in (main_module, main_module[:Z6_MAIN_SIZE]):
        if len(payload) == Z6_MAIN_SIZE and sha(payload) == Z6_MAIN_SHA:
            info['main_payload_matches_z6_qemu'] = True
            save_once(ROOT / 'firmware/extracted/z6-eg-stock.bin', payload)
            break
    else:
        info['main_payload_matches_z6_qemu'] = False
        info['main_module_size'] = len(main_module)
    print(json.dumps(info, indent=1))


if __name__ == '__main__':
    main()
