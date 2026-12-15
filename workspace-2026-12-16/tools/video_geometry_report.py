# SPDX-License-Identifier: GPL-3.0-or-later
"""Distinguish coded H.264 dimensions from MOV display geometry, read-only."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from inspect_movie import inspect,boxes,CONTAINERS
from h264_sps import parse


def sample_entries(f,start,end):
    for kind,body,stop in boxes(f,start,end):
        if stop>end:raise ValueError('Box extends beyond parent')
        if kind in CONTAINERS:
            yield from sample_entries(f,body,stop)
        elif kind==b'stsd':
            f.seek(body);header=f.read(8)
            if len(header)!=8:raise ValueError('Truncated stsd')
            for codec,entry_body,entry_stop in boxes(f,body+8,stop):
                if codec!=b'avc1':continue
                f.seek(entry_body);entry=f.read(78)
                if len(entry)!=78:raise ValueError('Truncated visual sample entry')
                result=dict(sample_entry_size=list(struct.unpack_from('>2H',entry,24)),container_sar=None)
                for tag,data_at,data_end in boxes(f,entry_body+78,entry_stop):
                    if data_end>entry_stop:raise ValueError('Invalid sample child size')
                    if tag==b'pasp':
                        if data_end-data_at!=8:raise ValueError('Invalid pasp length')
                        f.seek(data_at);result['container_sar']=list(struct.unpack('>2I',f.read(8)))
                yield result


def analyze(path):
    result=inspect(path)
    with path.open('rb') as f:entries=list(sample_entries(f,0,path.stat().st_size))
    with path.open('rb') as f:result['sha256']=hashlib.file_digest(f,'sha256').hexdigest()
    videos=[t for t in result['tracks'] if 'h264' in t]
    if len(entries)!=len(videos):raise ValueError('Track/sample-entry count differs')
    for track,entry in zip(videos,entries):
        s={k:v for k,v,_ in parse(bytes.fromhex(track['h264']['sps_hex']))[1]}
        w=(s['pic_width_in_mbs_minus1']+1)*16
        h=(s['pic_height_in_map_units_minus1']+1)*16*(2-s['frame_mbs_only'])
        cf=s.get('chroma_format_idc',1)
        cf=0 if s.get('separate_colour_plane',0) else cf
        cropx=2 if cf in (1,2) else 1
        cropy=(2 if cf==1 else 1)*(2-s['frame_mbs_only'])
        visible=[w-cropx*(s.get('crop_left',0)+s.get('crop_right',0)),
                 h-cropy*(s.get('crop_top',0)+s.get('crop_bottom',0))]
        track.update(entry,coded_macroblock_size=[w,h],sps_visible_size=visible,sps_fields=s)
        sar=entry['container_sar']
        track['display_width_after_pasp']=visible[0]*sar[0]/sar[1] if sar and sar[1] else visible[0]
        track['uses_non_square_container_pixels']=bool(sar and sar[0]!=sar[1])
    result['sensor_coverage_verified']=False
    result['scope']='Container/SPS metadata; no proof of physical sensor coverage or resolved detail'
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();paths=sorted(a.input.glob('*.MOV')) if a.input.is_dir() else [a.input]
    if not paths:raise ValueError('No MOV files')
    rows=[analyze(path) for path in paths];a.output.write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
    for row in rows:
        for t in row['tracks']:
            if 'sps_visible_size' in t:print(Path(row['file']).name,t['sps_visible_size'],t['container_sar'])


if __name__=='__main__':main()
