"""S103: journal of FUN_101681f4 in live view, and live replacement of one result rectangle, for the display window work.

  read              arm, restart live view, print the journal and save a live view frame
  set l t r b  L T R B   replace result (l,t,r,b) by (L,T,R,B), restart live view, print hits
Volatile RAM only; a power cycle clears everything. Movie mode with the camera on.
"""
import argparse
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from z50_debug import DebugClient
from z50_firmware_identity import identify
from z50_ptp import WpdCamera
import z50_params

P=z50_params.P
COUNT,MATCH_TL,MATCH_BR,NEW_TL,NEW_BR,HITS,LOG=P+0xbe8,P+0xbec,P+0xbf0,P+0xbf4,P+0xbf8,P+0xbfc,P+0xc00
ZERO=(P+0x4,P+0xbe0,P+0xbe4,P+0xa00,P+0xa04,P+0xa10,P+0x900,COUNT,MATCH_TL,MATCH_BR,NEW_TL,NEW_BR,HITS)


def rect_word(l,t):return (l&0xffff)|(t&0xffff)<<16


def restart(camera):
    # The rectangles are computed on a movie size change, not on live view start: go through 1080p and back to 4K, then hand the
    # screen back to the camera.
    camera.send(0x9202);time.sleep(1)
    camera.write(0x1016,(0xd1f0,),bytes([1]));time.sleep(.5)
    camera.write(0x1016,(0xd0a0,),bytes([7]));time.sleep(1)
    camera.write(0x1016,(0xd0a0,),bytes([2]));time.sleep(1)
    response=camera.send(0x9201);time.sleep(3);camera.send(0x9202);time.sleep(.5)
    camera.write(0x1016,(0xd1f0,),bytes([0]));return response


def show(client):
    n=min(struct.unpack('<I',client.ram(COUNT,16)[:4])[0],64)
    print('entries',n,'hits',struct.unpack('<I',client.ram(HITS,16)[:4])[0])
    seen={}
    for i in range(n):
        e=struct.unpack('<8I',client.ram(LOG+32*i,32))
        s16=lambda w:(struct.unpack('<2h',struct.pack('<I',w)))
        key=(e[0],e[1],e[2],e[3],e[4],e[5],e[6])
        seen[key]=seen.get(key,0)+1
    for k,c in seen.items():
        print(f'x{c} kind {k[0]} view {s16(k[1])} source {s16(k[2])}{s16(k[3])} result {s16(k[4])}{s16(k[5])} caller {k[6]:#x}')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('read','set','show','preview'));p.add_argument('values',nargs='*',type=int);a=p.parse_args()
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client=DebugClient(camera);client.ram_via_words=True;client.probe()
        identity=identify(client)
        if identity['matches'] not in (['S103'],['S104'],['S105'],['S106']):raise SystemExit(f'S103 or S104 required: {identity["matches"]}')
        if a.action=='show':
            show(client);return
        for at in ZERO:z50_params.fee5(client,at,0)
        if a.action=='preview':
            # preview NUM DEN [A B]: T2 type 4 copy for the 4K preview, S106 only.
            import build_open_gate_s106 as s106
            num,den=a.values[:2];aa,bb=(a.values[2:4]+[2,1195][len(a.values)-2:])
            old=Path(s106.SOURCE).read_bytes()[s106.T2_PREVIEW-s106.b.BASE:s106.T2_PREVIEW-s106.b.BASE+0x94]
            record=s106.preview_record(old,num,den,a=aa,b_value=bb)
            for i in range(0,0x94,4):z50_params.fee5(client,P+s106.COPY+i,struct.unpack_from('<I',record.ljust(0x94,b'\0'),i)[0])
            z50_params.fee5(client,P+s106.HITS,0);z50_params.fee5(client,P+s106.ENABLE,1)
        if a.action=='set':
            if len(a.values)!=8:p.error('set needs 8 numbers')
            v=a.values
            for at,word in ((NEW_TL,rect_word(v[4],v[5])),(NEW_BR,rect_word(v[6],v[7])),(MATCH_BR,rect_word(v[2],v[3])),(MATCH_TL,rect_word(v[0],v[1]))):z50_params.fee5(client,at,word)
        z50_params.fee5(client,P,z50_params.P_MAGIC)
        print('restart',restart(camera))
        show(client)


if __name__=='__main__':main()
