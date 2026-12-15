"""Decode the S91 frame journal from a z50_sequence_capture report. Order is logged order across two cores."""
import argparse
import json
from collections import Counter
from pathlib import Path

TAGS={1:'msg',2:'set',3:'clear',4:'dec',5:'isr'}


def entries(snapshot):
    block=snapshot['blocks']['frame_journal'];w={int(k,16):int(v,16) for k,v in block['words'].items()}
    head=snapshot['blocks'].get('frame_journal_head')
    count=int(next(iter(head['words'].values())),16) if head else len(w)//4
    out=[]
    for a in sorted(w)[::4][:count]:
        e=[w[a+i] for i in (0,4,8,12)]
        if e[0]==0:break
        out.append(dict(tag=TAGS.get(e[0]>>28,e[0]>>28),lr=hex(0x10000000|(e[0]&0x0fffffff)),a=hex(e[1]),b=hex(e[2]),
                        frame=e[3]&0xffffff,mask=e[3]>>24))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('-n',type=int,default=70);a=p.parse_args()
    r=json.loads(a.report.read_text(encoding='utf8'))
    s=next(x for x in r['snapshots'] if x['stage']=='journal')
    e=entries(s);print('entries',len(e))
    print('counts',Counter((x['tag'],x['a'] if x['tag']=='msg' else x['b']) for x in e).most_common(24))
    print('isr status',Counter(x['a'] for x in e if x['tag']=='isr').most_common(12))
    print('isr busy',Counter(x['b'] for x in e if x['tag']=='isr').most_common(8))
    print('dec lr',Counter(x['lr'] for x in e if x['tag']=='dec').most_common(8))
    for x in e[-a.n:]:print(x)


if __name__=='__main__':main()
