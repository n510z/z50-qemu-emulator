# SPDX-License-Identifier: GPL-3.0-or-later
"""Test stock Z50 digest verification with explicitly synthetic seed/payloads.

These cases verify the algorithm, NOT a Nikon update signature or boot seed.
The native SHA1, seed transform, compare and memcpy all run in Unicorn.
"""
import hashlib
import json
import build_z50 as b
from probe_z50_header import transform_mask
from z50_native import Context,RAM


def check(image):
    c=Context(image)
    c.map(0xc2975328,0x100);c.map(0xc2991554,8)
    c.word(0xc2991558,RAM+0x200)
    classification=bytearray(256)
    for n in range(48,58):classification[n]=0x20
    c.write(RAM+0x200,classification)
    seed=b'LABKEY01'
    key=bytes(a^z for a,z in zip(seed,transform_mask(image)))
    cases=[]
    for size in (0,1,55,56,63,64,65,1024):
        body=bytes((n*37+11)&255 for n in range(size))
        expected=hashlib.sha1(body+key).digest()
        for mutation in ('none','header','body'):
            if mutation=='body' and not body:continue
            supplied=bytes([body[0]^1])+body[1:] if mutation=='body' else body
            header=bytes([expected[0]^1])+expected[1:] if mutation=='header' else expected
            c.write(RAM+0x1000,b'\xa5'*16+supplied+bytes(8)+b'\xa5'*16)
            c.write(RAM,seed);c.write(RAM+0x100,b'Z_50\0');c.write(RAM+0x300,header)
            c.call(0x101c07e4)
            c.call(0x101c07ec,(0x101b91eb,))
            c.call(0x101c07f2,(RAM+0x1010,len(body)))
            c.call(0x101c07fa,(RAM+0x300,))
            c.call(0x101c0806,(RAM,0x444,RAM+0x100))
            actual=c.call(0x101c194a)
            assert actual==int(mutation=='none'),(size,mutation,actual)
            assert bytes(c.u.mem_read(RAM+0x1000,16))==b'\xa5'*16
            assert bytes(c.u.mem_read(RAM+0x1010+size+8,16))==b'\xa5'*16
            cases.append(dict(payload_bytes=size,mutation=mutation,accepted=bool(actual)))
    return dict(passed=True,cases=cases,crypto_helpers_mocked=False,
                seed='synthetic LABKEY01, not the Nikon boot seed',
                locale_digit_classification_fixture=True)


def main():
    report={'official_update_signature_verified':False,'full_camera_emulator':False,'images':{}}
    for name,path in (('stock','firmware/extracted/z50-eg-stock.bin'),
                      ('video-v3','output/video-v3/z50-c260-video-v3.experimental.eg.bin')):
        image=(b.ROOT/path).read_bytes()
        report['images'][name]={'sha256':b.sha(image),**check(image)}
        print('PASS native digest logic with synthetic fixtures:',name,flush=True)
    (b.ROOT/'reports/header-logic-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

if __name__=='__main__':main()
