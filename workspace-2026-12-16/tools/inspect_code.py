from pathlib import Path
import sys, struct
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'python-libs'))
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_ARM
BASE=0x10020000

def disasm(blob, addr, size, mode=CS_MODE_THUMB):
    md=Cs(CS_ARCH_ARM,mode)
    for ins in md.disasm(blob[addr-BASE:addr-BASE+size],addr):
        print(f'{ins.address:08x}: {ins.bytes.hex():12} {ins.mnemonic:10} {ins.op_str}')

if __name__=='__main__':
    camera=sys.argv[1]
    data=(ROOT/f'firmware/extracted/{camera}-eg-stock.bin').read_bytes()
    if len(sys.argv)>2:
        disasm(data,int(sys.argv[2],0),int(sys.argv[3],0),CS_MODE_ARM if '--arm' in sys.argv else CS_MODE_THUMB)
    else:
        targets = [('mode_index',0x103542dc,0xe8),('mode_copy',0x103543c4,0x80),
                   ('property_getter',0x100c487c,0x80)] if camera=='z50' else [
                   ('mode_index',0x1035566c,0xe8),('mode_copy',0x10355754,0x80),
                   ('slow_length_getter',0x10290398,0xa0),('slow_file_count',0x10290226,0x68),
                   ('recorder_config',0x102a1f56,0x100),('property_getter',0x100f303c,0x80)]
        for label,addr,size in targets:
            print(f'\n{camera} {label}')
            disasm(data,addr,size)
