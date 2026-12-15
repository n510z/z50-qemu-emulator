"""Decrypt official Nikon Z7 C3.80 locally and extract its modules (reference only).

Same input-derived decoder as tools/inspect_firmware.py (mask from Z30 C1.20).
The main payload is checked against WonderLantern z7-qemu's documented input:
33,052,088 bytes, SHA-256 e6df1764... Never writes an installable update.
"""
from pathlib import Path
import binascii
import hashlib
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

Z7_SHA = '07cf19513ada5b770caec4cfc3531a6734c48aede28dcec037f0f8374ef441a2'
Z7_MAIN_SHA = 'e6df1764323fb1c287159dd3ce1c84ac93c72b96ba6eb09c070295c093fecbff'
Z7_MAIN_SIZE = 33052088
SOURCE = ROOT / 'firmware/z7-download/Z_7_0380.bin'
OUT = ROOT / 'firmware/extracted/z7'


def main():
    z30_raw = (ROOT / 'firmware/Z_30_0120.bin').read_bytes()
    extract_eg(z30_raw)  # full Z30 identity guard before deriving the mask
    tables = [np.frombuffer(t, dtype=np.uint8) for t in recover_mask(z30_raw[32:])]
    raw = SOURCE.read_bytes()
    if sha(raw) != Z7_SHA:
        raise ValueError('Unrecognized Z7 source; stopped')
    plain = decrypt(raw, *tables)
    modules = validate_firmware(plain[32:])
    info = {'model': 'Nikon Z7', 'version': 'C 3.80', 'source_sha256': Z7_SHA, 'modules': [],
            'purpose': 'local homolog reference for Z50 research; not redistributed'}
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
    # z7-qemu documents the main payload without the trailing 2-byte CRC.
    payload = main_module[:Z7_MAIN_SIZE]
    info['main_payload_sha256'] = sha(payload)
    info['main_payload_matches_z7_qemu'] = sha(payload) == Z7_MAIN_SHA and len(main_module) - 2 == Z7_MAIN_SIZE
    if not info['main_payload_matches_z7_qemu']:
        info['main_module_size'] = len(main_module)
    else:
        save_once(ROOT / 'firmware/extracted/z7-eg-stock.bin', payload)
    print(json.dumps(info, indent=1))


if __name__ == '__main__':
    main()
