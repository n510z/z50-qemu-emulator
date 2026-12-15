# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate an S58 log, export its resource image, and describe geometry inputs."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
import build_diag_s58 as d


def decode(raw):
    if len(raw)<d.FIXED+8:
        raise ValueError('Incomplete S58 header/snapshot/footer')
    h=struct.unpack_from('<16I',raw)
    if h[:3]!=(d.MAGIC,2,d.FIXED):
        raise ValueError('Unsupported S58 layout')
    n=h[8]
    if len(raw)!=d.FIXED+n+8 or struct.unpack_from('<2I',raw,len(raw)-8)!=(d.FOOTER,n):
        raise ValueError('Truncated write, missing footer or inconsistent resource length')
    resource=raw[d.FIXED:-8]
    state=raw[d.STATE_AT:d.DESC_AT]
    desc=raw[d.DESC_AT:d.DESC_AT+d.DESC_SIZE]
    regions={};offset=d.DESC_AT+d.DESC_SIZE
    for name,address,length in d.REGIONS:
        regions[name]=dict(address=hex(address),offset=offset,bytes=length,hex=raw[offset:offset+length].hex())
        offset+=length
    pools=bytes.fromhex(regions['pools']['hex'])
    return dict(complete=True,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
        mode=state[0],size_code=h[5],branch='preview' if h[6] else 'record_configuration',
        state_pointer=hex(h[3]),descriptor_pointer=hex(h[4]),
        frame_descriptor=dict(stride=struct.unpack_from('<H',desc,0x1a)[0],
            size=list(struct.unpack_from('<2H',desc,0x1e)),hex=desc.hex()),
        state_hex=state.hex(),regions=regions,
        encoder_parameters=dict(pointer=hex(h[10]),copied=bool(h[11]),
            hex=raw[d.PARAM_AT:d.PARAM_AT+d.PARAM_BYTES].hex(),
            allocation_liveness='not established by a pointer-range check'),
        pools=[dict(id=hex(i),words=list(struct.unpack_from('<26I',pools,i*0x68))) for i in range(0x32)],
        resource=dict(pointer=hex(h[7]),bytes=n,status='descriptor_rejected' if h[9] else 'loaded_image',
            sha256=hashlib.sha256(resource).hexdigest(),zero_bytes=resource.count(0),ff_bytes=resource.count(255)),
        scope='RAM snapshots and loaded resource; not a physical NOR or encoded-frame dump')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('file',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();raw=a.file.read_bytes();r=decode(raw)
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/(a.file.stem+'.json')).write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
    if r['resource']['bytes']:
        (a.output/(a.file.stem+'-resource-3b.bin')).write_bytes(raw[d.FIXED:-8])
    print(json.dumps({k:r[k] for k in ('complete','bytes','mode','size_code','resource')}))


if __name__=='__main__':main()
