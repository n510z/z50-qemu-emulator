"""Bounded recovery attempt using observed Z50 header-key transform.

Scans candidate seed bytes present in the supplied official package. A match
must reproduce the vendor SHA1 exactly; absence is not proof of impossibility.
"""
import argparse
import hashlib
import json
import struct
import time
import build_z50 as b


def transform_mask(eg):
    # 101b9244: salt 0x444; 101c1960/1964: rev(~salt).
    salt=struct.pack('>I',(~0x444)&0xffffffff)
    folded=0
    for byte in salt: folded^=byte
    # Native decimal-like model-name accumulator in 101b599c.
    model=b'Z_50'
    accumulator=0
    for byte in model:
        accumulator=accumulator*10+(byte-48 if 48<=byte<=57 else byte%10)
    a=eg[0x119ae050-b.BASE+(accumulator&255)]
    initial=eg[0x119adf50-b.BASE+folded]
    return bytes((initial+a*((i+1)*0x260+i*(i+1)//2))&255 for i in range(8))


def verify_native_transform(eg):
    from z50_native import Context,RAM
    c=Context(eg)
    # The absent C locale state is an explicit fixture. Only the digit bit
    # used by the model-name parser matters; no crypto helper is substituted.
    c.map(0xc2991554,8);c.word(0xc2991558,RAM+0x200)
    classification=bytearray(256)
    for n in range(ord('0'),ord('9')+1): classification[n]=0x20
    c.write(RAM+0x200,classification);c.write(RAM+0x100,b'Z_50\0')
    mask=transform_mask(eg)
    salt=int.from_bytes(struct.pack('>I',(~0x444)&0xffffffff),'little')
    for seed in (bytes(8),b'\xff'*8,b'12345678',bytes(range(8))):
        c.write(RAM,seed)
        c.call(0x101b599c,(RAM,8,salt,RAM+0x100))
        assert bytes(c.u.mem_read(RAM,8))==bytes(a^z for a,z in zip(seed,mask))
    return {'cases':4,'passed':True,'native_function':'0x101b599c',
            'locale_digit_classification_fixture':True,'crypto_helpers_mocked':False}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--all-offsets',action='store_true')
    args=p.parse_args()
    raw,plain,mods,eg,tables=b.read_source(b.ROOT/'firmware/Z_50_0260.bin',b.ROOT/'firmware/Z_30_0120.bin')
    mask=transform_mask(eg)
    native_check=verify_native_transform(eg)
    h=hashlib.sha1(plain[32:]); target=raw[:20]
    xor=int.from_bytes(mask,'little')
    started=time.monotonic(); tested=0; match=None
    # Includes EX, touch and EG modules, not just EG constants.
    for offset in range(32,len(plain)-7,1 if args.all_offsets else 4):
        candidate=(struct.unpack_from('<Q',plain,offset)[0]^xor).to_bytes(8,'little')
        digest=h.copy();digest.update(candidate)
        tested+=1
        if digest.digest()==target:
            match={'plain_package_offset':hex(offset),'K8':candidate.hex()}
            break
        if tested%2000000==0: print('Candidates checked:',tested,flush=True)
    report={'matched':match is not None,'candidate_count':tested,'stride':1 if args.all_offsets else 4,
            'elapsed_seconds':round(time.monotonic()-started,2),
            'seed_source_required_by_native_code':'0x10000088 outside supplied EG',
            'native_transform':'0x101b599c','native_transform_check':native_check,
            'scope':'consecutive 8-byte seeds in official package only'}
    if match:
        report['plain_package_offset']=match['plain_package_offset']
        keyfile=b.ROOT/'firmware/z50-header-key.local.json'
        keyfile.write_text(json.dumps(match,indent=2),encoding='utf-8')
        report['verified_key_file']=str(keyfile)
    (b.ROOT/'reports/header-key-probe.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)

if __name__=='__main__':main()
