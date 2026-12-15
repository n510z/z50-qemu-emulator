from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'python-libs'))
from inspect_code import disasm
BASE=0x10020000

def calls(blob,target):
    halves=np.frombuffer(blob[:len(blob)//2*2],dtype='<u2').astype(np.int64)
    a,b=halves[:-1],halves[1:]
    candidates=np.flatnonzero(((a&0xf800)==0xf000)&((b&0xd000)==0xd000))
    a,b=a[candidates],b[candidates]
    sign=(a>>10)&1
    immediate=(sign<<24)|(((~((b>>13)^sign))&1)<<23)|(((~((b>>11)^sign))&1)<<22)|((a&0x3ff)<<12)|((b&0x7ff)<<1)
    immediate=(immediate^(1<<24))-(1<<24)
    addresses=BASE+candidates*2
    return addresses[(addresses+4+immediate)==target].tolist()

if __name__=='__main__':
    data=(ROOT/f'firmware/extracted/{sys.argv[1]}-eg-stock.bin').read_bytes()
    target=int(sys.argv[2],0)
    found=calls(data,target)
    print('Thumb BL candidates to',hex(target),[hex(x) for x in found])
    for a in found:
        disasm(data,a-64,80)
