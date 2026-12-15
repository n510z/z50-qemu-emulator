"""Candidate direct Thumb/ARM branches and literal pointers; not a reachability proof."""
from pathlib import Path
import sys
import struct
import numpy as np

BASE=0x10020000

def references(blob,target):
    h=np.frombuffer(blob[:len(blob)//2*2],dtype='<u2').astype(np.int64)
    addresses=BASE+np.arange(len(h))*2
    for mask,tag,bits,kind in [(0xf800,0xe000,11,'Thumb B'),(0xf000,0xd000,8,'Thumb conditional candidate')]:
        imm=((h&((1<<bits)-1))^(1<<(bits-1)))-(1<<(bits-1))
        for a in addresses[((h&mask)==tag)&(addresses+4+imm*2==target)]:yield int(a),kind
    a,b=h[:-1],h[1:]
    for tag,kind in [(0x9000,'Thumb B.W'),(0xd000,'Thumb BL')]:
        i=np.flatnonzero(((a&0xf800)==0xf000)&((b&0xd000)==tag))
        x,y=a[i],b[i];s=(x>>10)&1
        imm=(s<<24)|(((~((y>>13)^s))&1)<<23)|(((~((y>>11)^s))&1)<<22)|((x&0x3ff)<<12)|((y&0x7ff)<<1)
        imm=(imm^(1<<24))-(1<<24)
        for off in i[BASE+i*2+4+imm==target]:yield BASE+int(off)*2,kind
    w=np.frombuffer(blob[:len(blob)//4*4],dtype='<u4').astype(np.int64)
    addresses=BASE+np.arange(len(w))*4
    imm=((w&0xffffff)^0x800000)-0x800000
    dest=addresses+8+imm*4+np.where((w>>28)==15,((w>>24)&1)*2,0)
    for a in addresses[((w&0x0e000000)==0x0a000000)&(dest==target)]:yield int(a),'ARM B/BL/BLX candidate'
    for value in [target,target|1]:
        needle=struct.pack('<I',value);off=0
        while (off:=blob.find(needle,off))>=0:
            yield BASE+off,'literal '+hex(value)
            off+=1

if __name__=='__main__':
    blob=Path(sys.argv[1]).read_bytes()
    for text in sys.argv[2:]:
        target=int(text,0)&~1
        print(hex(target),[(hex(a),kind) for a,kind in references(blob,target)])
