"""Local, read-only firmware analysis. Never writes an installable update.

Uses WonderLantern's input-derived decoder and validated container parser.
Outputs extracted modules and findings under this research directory only.
"""
from pathlib import Path
import binascii
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'python-libs'),
               str(ROOT / 'upstream/wonder-lantern-z30/src'),
               str(ROOT / 'upstream/nikon-fw-key-tool')]
import numpy as np
from z30_extensions.container import extract_eg, recover_mask
from z30_extensions.features.bitrate_slowmo_uncap import MODE_TABLE, RECORD, STOCK_MBPS, RECORDS
from decrypt_firmware import decrypt, validate_firmware

BASE = 0x10020000
Z50_SHA = '69745c9e8f3156e936918e62a4a1fad18e7078e9ea3b95d8b8e08144b1542e49'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def hits(data, needle):
    found = []
    pos = data.find(needle)
    while pos >= 0:
        found.append(pos)
        pos = data.find(needle, pos + 1)
    return found

def save_once(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f'Refusing to overwrite different data: {path}')
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as output:
        output.write(data)

def main():
    z30_raw = (ROOT / 'firmware/Z_30_0120.bin').read_bytes()
    z30 = extract_eg(z30_raw)  # Strict full-package AND module identity checks.
    tables = [np.frombuffer(t, dtype=np.uint8) for t in recover_mask(z30_raw[32:])]
    save_once(ROOT / 'firmware/extracted/z30-eg-stock.bin', z30)
    z50_raw = (ROOT / 'firmware/Z_50_0260.bin').read_bytes()
    if sha(z50_raw) != Z50_SHA:
        raise ValueError('Unrecognized Z50 source; analysis stopped')
    plain = decrypt(z50_raw, *tables)
    modules = validate_firmware(plain[32:])
    info = {'model': 'Nikon Z50 first generation', 'version': 'C 2.60',
            'source_sha256': sha(z50_raw), 'source_size': len(z50_raw),
            'package_crc_verified': True, 'header_digest_verified': False,
            'modules': [], 'camera_tested': False}
    z50 = None
    for name, start, length in modules:
        module = plain[32 + start:32 + start + length]
        save_once(ROOT / 'firmware/extracted' / name, module)
        info['modules'].append({'name': name, 'body_offset': hex(start),
                                'size': length, 'sha256': sha(module),
                                'crc16': hex(binascii.crc_hqx(module, 0))})
        if name.startswith('eg'):
            if z50 is not None:
                raise ValueError('Ambiguous main module')
            z50 = module
            save_once(ROOT / 'firmware/extracted/z50-eg-stock.bin', module)
    if z50 is None:
        raise ValueError('No engine module')
    save_once(ROOT / 'firmware/extracted/Z_50_0260.decrypted', plain)
    stock_table = z30[MODE_TABLE-BASE:MODE_TABLE-BASE + 30*RECORD]
    exact = hits(z50, stock_table)
    info['bitrate_table'] = {'z30_address': hex(MODE_TABLE),
                             'full_840_byte_matches': [hex(x + BASE) for x in exact]}
    candidates = hits(z50, stock_table[:RECORD*2])
    info['bitrate_table']['first_two_rows_matches'] = [hex(x+BASE) for x in candidates]
    info['bitrate_table']['candidate_rows'] = []
    for pos in candidates:
        rows = []
        for i in range(30):
            raw = z50[pos+i*RECORD:pos+(i+1)*RECORD]
            rows.append({'index':i, 'hex':raw.hex(), 'words':struct.unpack('<7I',raw)})
        info['bitrate_table']['candidate_rows'].append({'address':hex(pos+BASE), 'rows':rows})
    info['pattern_matches'] = {}
    windows = {
        'm900_getter_prefix': bytes.fromhex('38b50c4600212160'),
        'wifi_profile_7': struct.pack('<4sII', b'AA\0\0',7,7),
    }
    for name, needle in windows.items():
        info['pattern_matches'][name] = [hex(x+BASE) for x in hits(z50,needle)]
    # No auto-patching from these heuristic matches.
    for name, address in [('slow_length_getter',0x10290398),
                          ('slow_file_count_getter',0x10290226),
                          ('recorder_config',0x102A1F56),
                          ('mode_index',0x1035566C),('mode_copy',0x10355754),
                          ('long_exposure_getter',0x100F303C)]:
        needles = {}
        for length in (16,24,32,48,64):
            needle = z30[address-BASE:address-BASE+length]
            matches = hits(z50,needle)
            needles[str(length)] = [hex(x+BASE) for x in matches[:30]]
        info['pattern_matches'][name] = needles
    (ROOT/'reports/firmware-analysis.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in info.items() if k!='bitrate_table'},indent=2))
    print('Bitrate table exact matches:', info['bitrate_table']['full_840_byte_matches'])
    print('Bitrate table prefix matches:', info['bitrate_table']['first_two_rows_matches'])

if __name__ == '__main__':
    main()
