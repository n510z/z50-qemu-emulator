"""Full-file decode and reproducible, unretouched frame exports for S125 research."""
import argparse
import hashlib
import json
import struct
from pathlib import Path

import av
import numpy as np
from PIL import Image
from h264_sps import parse

ROOT = Path(__file__).resolve().parents[1]

def audit(path, out):
    out.mkdir(parents=True, exist_ok=True)
    raw = path.read_bytes()
    r = {'file':str(path.resolve()), 'bytes':len(raw), 'sha256':hashlib.sha256(raw).hexdigest(),
         'decode_complete':False, 'motion_warning':'Frame differences alone do not prove live video of a static scene.'}
    atoms=[]
    off=0
    while off+8<=len(raw):
        size,typ=struct.unpack_from('>I4s',raw,off)
        if size==1: size=struct.unpack_from('>Q',raw,off+8)[0]
        if size==0: size=len(raw)-off
        atoms.append({'offset':off,'type':typ.decode('ascii','replace'),'size':size})
        if size<8 or off+size>len(raw): break
        off+=size
    r['top_level_atoms']=atoms
    r['atoms_cover_complete_file']=off==len(raw)
    with av.open(path) as c:
        v=c.streams.video[0]; cc=v.codec_context
        r.update(width=cc.width,height=cc.height,codec=cc.name,profile=cc.profile,
                 declared_frames=v.frames,fps=str(v.average_rate),duration_s=float(v.duration*v.time_base),
                 sample_aspect_ratio=str(v.sample_aspect_ratio),display_aspect_ratio=str(v.display_aspect_ratio),
                 streams=[{'type':s.type,'codec':s.codec_context.name} for s in c.streams])
        ext=cc.extradata
        if ext and ext[0]==1:
            n=ext[5]&31; pos=6; sps=[]
            for _ in range(n):
                length=int.from_bytes(ext[pos:pos+2],'big');pos+=2
                nal=ext[pos:pos+length];pos+=length
                sps.append({'nal_hex':nal.hex(),'fields':{k:val for k,val,_ in parse(nal)[1]}})
            r['sps']=sps
        count=0; sampled=[]; diffs=[]; timestamps=[]; previous=None
        for f in c.decode(v):
            gray=f.to_ndarray(format='gray')
            tiny=gray[::8,::8].astype(np.int16)
            if previous is not None: diffs.append(float(np.abs(tiny-previous).mean()))
            previous=tiny
            timestamps.append(float(f.time) if f.time is not None else None)
            if count in (0,30,60):
                rgb=f.to_ndarray(format='rgb24')
                img=Image.fromarray(rgb)
                img.save(out/f'{path.stem}-frame{count:04}.png')
                thumb=img.copy();thumb.thumbnail((1200,800));thumb.save(out/f'{path.stem}-frame{count:04}-preview.jpg',quality=95)
                x=max(0,(cc.width-768)//2);y=max(0,(cc.height-512)//2)
                img.crop((x,y,x+768,y+512)).save(out/f'{path.stem}-frame{count:04}-crop1to1.png')
            if count%10==0 and len(sampled)<30: sampled.append(gray.astype(np.float32))
            count+=1
        r.update(decoded_frames=count,decode_complete=True,first_timestamp=timestamps[0],last_timestamp=timestamps[-1],
                 timestamps_strictly_increasing=all(a is not None and b is not None and b>a for a,b in zip(timestamps,timestamps[1:])),
                 frame_difference_percentiles=np.percentile(diffs,[0,10,50,90,100]).tolist() if diffs else [],
                 exactly_identical_adjacent_thumbnails=sum(d==0 for d in diffs),sampled_frames=len(sampled))
        mean=np.mean(sampled,axis=0)
        np.save(out/f'{path.stem}-mean-gray.npy',mean)
    (out/f'{path.stem}-audit.json').write_text(json.dumps(r,indent=2),encoding='utf8')
    return r

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('files',nargs='+',type=Path)
    p.add_argument('--out',type=Path,default=ROOT/'reports/s125-research/clip-analysis')
    a=p.parse_args()
    for path in a.files:
        r=audit(path,a.out)
        print(json.dumps({k:r[k] for k in ('file','bytes','sha256','width','height','fps','declared_frames','decoded_frames','decode_complete','sample_aspect_ratio')}),flush=True)
