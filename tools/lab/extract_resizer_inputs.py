# SPDX-License-Identifier: GPL-2.0-or-later
"""Refresh explicit T2 input bytes from real EG images; never read camera outcomes."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    target = ROOT / 'emulator/hardware-inputs/sensor-reg-window-s48.json'
    doc = json.loads(target.read_text(encoding='utf-8'))
    resizer = doc['isp_vertical_resizer']
    resizer.pop('supported_steps', None)  # observed tuples are not a hardware whitelist
    sources = (
        ('z50_type8_7_5_record', 'output/install-safe/EG1630SD.BIN'),
        ('z6_4k_fx_3_2_record', 'output/open-gate-s45/EG1630TI.BIN'),
    )
    for key, relative in sources:
        image = (ROOT / relative).read_bytes()
        address = 0x1136e0c8
        offset = address - 0x10020000
        rec = image[offset:offset + 0x94]
        if len(rec) != 0x94:
            raise ValueError('Truncated T2 record')
        resizer[key] = dict(address=hex(address), firmware=relative,
            firmware_sha256=hashlib.sha256(image).hexdigest(),
            phase_setup_04_08_hex=rec[4:8].hex(),
            filter_1c_6c_hex=rec[0x1c:0x6c].hex(),
            step_78_80_hex=rec[0x78:0x80].hex(),
            scope='exact input bytes; not evidence of camera or QEMU recording')
    doc['schema'] = 2
    doc['provenance']['isp_resizer_t1_t2'] = (
        'Extracted by emulator/extract_resizer_inputs.py from the real S13 and S45 EG '
        'images, at 0x1136e0c8. S45 contains the transplanted Z6 filter. '
        'The v8 fixture had incorrect phase/tap bytes and is superseded.')
    target.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
