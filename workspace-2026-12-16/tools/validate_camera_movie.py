"""Decode every video frame of a saved camera object; no camera access."""
import argparse
import hashlib
import json
from pathlib import Path
import av

ROOT = Path(__file__).resolve().parents[1]


def validate(path):
    report = dict(file=str(path.resolve()), bytes=path.stat().st_size,
                  sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  decoder=f'PyAV {av.__version__}', complete_decode=False,
                  proves_open_gate=False, streams=[])
    with av.open(str(path)) as container:
        for stream in container.streams:
            context=stream.codec_context
            entry=dict(index=stream.index,type=stream.type,codec=context.name,
                       time_base=str(stream.time_base),duration=stream.duration,
                       declared_frames=stream.frames)
            if stream.type=='video':
                entry.update(width=context.width,height=context.height,
                             average_rate=str(stream.average_rate),
                             sample_aspect_ratio=str(stream.sample_aspect_ratio))
            report['streams'].append(entry)
    for entry in report['streams']:
        if entry['type'] not in ('video','audio'):continue
        count=0; previous=None; increasing=True; first=None; last=None
        corrupt=0; samples=0; hashes=set(); missing_pts=0
        with av.open(str(path)) as container:
            stream=container.streams[entry['index']]
            for frame in container.decode(stream):
                count+=1
                if frame.pts is None:missing_pts+=1
                else:
                    if previous is not None and frame.pts<=previous:increasing=False
                    previous=frame.pts
                    if first is None:first=frame.pts
                    last=frame.pts
                corrupt+=int(bool(getattr(frame,'is_corrupt',False)))
                if entry['type']=='video':
                    # Hash decoded planes (including padding); not a scene-motion test.
                    h=hashlib.sha256()
                    for plane in frame.planes:h.update(bytes(plane))
                    hashes.add(h.hexdigest())
                else:samples+=frame.samples
        entry.update(decoded_frames=count,first_pts=first,last_pts=last,
                     strictly_increasing_pts=increasing,missing_pts=missing_pts,
                     corrupt_frames=corrupt)
        if entry['type']=='video':entry['distinct_decoded_plane_hashes']=len(hashes)
        else:entry['decoded_samples_per_channel']=samples
    report['complete_decode']=True
    report['passed']=any(s['type']=='video' and s['decoded_frames']>0 for s in report['streams']) and all(
        s.get('corrupt_frames',0)==0 and s.get('strictly_increasing_pts',True) and s.get('missing_pts',0)==0
        for s in report['streams'])
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('movie',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if not a.output.resolve().is_relative_to(ROOT):p.error('Output must stay in workspace')
    try:report=validate(a.movie)
    except Exception as exc:report=dict(file=str(a.movie),passed=False,complete_decode=False,error=repr(exc))
    a.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
