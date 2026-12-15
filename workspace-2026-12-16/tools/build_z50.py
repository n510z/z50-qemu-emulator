# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an experimental Z50 C2.60 EG module with fixed movie bitrates.

Strict source identity and per-edit checks; never connects to a camera.
This is an independently researched port, not an official WonderLantern build.
"""
import argparse
import binascii
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'python-libs'),
               str(ROOT/'upstream/wonder-lantern-z30/src'),
               str(ROOT/'upstream/nikon-fw-key-tool')]
from z30_extensions.patch import Edit, apply_patch

BASE = 0x10020000
PACKAGE_SHA = '69745c9e8f3156e936918e62a4a1fad18e7078e9ea3b95d8b8e08144b1542e49'
EG_SHA = '57e834fac8f921c18c99abe0b1469edbaca71cb1957794bb9f138bd223d30fc1'
TABLE = 0x106459CC
TABLE_SHA = 'ed7e316a1fc3861682f9452bda3fc883b76d5237bc4ddb6fe861dd3124414991'
INDEX = 0x103542DC
INDEX_SHA = 'fae2ff709a0bd4b9e923a414b3a2e08999438a1cc070460dcc0f0a4439663b65'
COPY = 0x103543C4
COPY_PREFIX = bytes.fromhex('38b50c466946fff787ff9df800001c220c49c0ebc00001eb800120461ef6e8ed38bd')
ROWS = ((6,'1080 60p HIGH',(56,48)), (8,'1080 50p HIGH',(56,48)),
        (10,'1080 30p HIGH',(28,24)), (12,'1080 25p HIGH',(28,24)),
        (14,'1080 24p HIGH',(28,24)))
PROFILES = {'balanced': ((84,70),(48,40)), 'high': ((108,90),(72,60))}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read_source(source, reference):
    # Package decryption only; EG-level builds must not need numpy.
    import numpy as np
    from z30_extensions.container import extract_eg, recover_mask
    from decrypt_firmware import decrypt, validate_firmware
    raw = Path(source).read_bytes()
    if len(raw) != 31972272 or sha(raw) != PACKAGE_SHA:
        raise ValueError('Requires unmodified Nikon Z_50_0260.bin (C 2.60)')
    ref = Path(reference).read_bytes()
    extract_eg(ref)  # Full Z30 identity guard before deriving the shared XOR mask.
    tables = [np.frombuffer(t,dtype=np.uint8) for t in recover_mask(ref[32:])]
    plain = decrypt(raw,*tables)
    mods = validate_firmware(plain[32:])
    selected = [m for m in mods if m[0]=='eg1630_026000.bi']
    if len(selected)!=1:
        raise ValueError('Unexpected Z50 module directory')
    name,start,length=selected[0]
    eg=plain[32+start:32+start+length]
    if len(eg)!=31404090 or sha(eg)!=EG_SHA:
        raise ValueError('Z50 EG identity mismatch')
    return raw,plain,mods,eg,tables

def build_module(source, profile):
    if profile not in PROFILES:
        raise ValueError('Unknown bitrate profile')
    if len(source)!=31404090 or sha(source)!=EG_SHA:
        raise ValueError('Requires the exact stock Z50 C2.60 EG')
    table=source[TABLE-BASE:TABLE-BASE+840]
    if sha(table)!=TABLE_SHA or sha(source[INDEX-BASE:INDEX-BASE+0xe8])!=INDEX_SHA:
        raise ValueError('Video mode table or selector does not match')
    if source[COPY-BASE:COPY-BASE+len(COPY_PREFIX)]!=COPY_PREFIX:
        raise ValueError('Unexpected native video record reader')
    if struct.unpack_from('<I',source,0x10354408-BASE)[0]!=TABLE:
        raise ValueError('Reader does not reference the validated table')
    edits=[]
    for i,mode,old in ROWS:
        new=PROFILES[profile][0 if i in (6,8) else 1]
        def rate(v): return struct.pack('<2I',*(n*1000000 for n in v))
        edits.append(Edit(TABLE-BASE+i*28+20,rate(old),rate(new),mode))
    output,report=apply_patch(source,edits,b'',expected_sha256=EG_SHA,
                             base=BASE,capacity=len(source)-2)
    # Verify the complete binary diff, not just selected words or checksums.
    allowed=set(range(len(source)-2,len(source)))
    for edit in edits:
        allowed.update(range(edit.offset,edit.offset+len(edit.expected)))
    changed={i for i,(a,b) in enumerate(zip(source,output)) if a!=b}
    if not changed or not changed <= allowed or len(source)!=len(output):
        raise ValueError('Unexpected bytes changed')
    restored=bytearray(output)
    for edit in edits:
        restored[edit.offset:edit.offset+len(edit.expected)]=edit.expected
    restored[-2:]=binascii.crc_hqx(restored[:-2],0).to_bytes(2,'big')
    if restored!=source:
        raise ValueError('Reverse patch failed to reproduce stock')
    report.update(model='Nikon Z50 first generation',firmware='C 2.60',profile=profile,
                  artifact_type='standalone decoded EG module',
                  source_package_sha256=PACKAGE_SHA,mode_table_address=hex(TABLE),
                  native_reader_address=hex(COPY),changed_byte_count=len(changed),
                  exact_reverse_patch_verified=True,camera_verified=False,
                  installability_verified=False,full_update_container=False,
                  caveat='Research artifact. No physical Z50 boot/recording/update test.',
                  changed_modes=[{'mode':m,'stock_max_average_mbps':old,
                                  'new_max_average_mbps':PROFILES[profile][0 if i in (6,8) else 1]}
                                 for i,m,old in ROWS],
                  preserved=['4K','1080p 100/120','slow motion','normal quality',
                             'resolution','frame rate','GOP','recording limits',
                             'exFAT/FAT32 rules','code','menus','other modules'])
    return output,report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=ROOT/'firmware/Z_50_0260.bin')
    parser.add_argument('--reference',type=Path,default=ROOT/'firmware/Z_30_0120.bin')
    parser.add_argument('--profile',choices=PROFILES,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    report_path=args.output.with_suffix('.json')
    for path in (args.output,report_path):
        if path.exists() or path.resolve() in (args.source.resolve(),args.reference.resolve()):
            raise ValueError(f'Refusing to overwrite: {path}')
    _,_,_,eg,_=read_source(args.source,args.reference)
    output,report=build_module(eg,args.profile)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('xb') as f: f.write(output)
    with report_path.open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
        f.write('\n')
    print(f'Built RESEARCH EG: {args.output}\nSHA256: {report["sha256"]}')

if __name__=='__main__':
    main()
