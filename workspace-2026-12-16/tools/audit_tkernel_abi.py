# SPDX-License-Identifier: GPL-3.0-or-later
"""Check known Z50 ARM SVC wrappers in the selected decoded EG, not by filename.

Names are research bindings supported by stock callers, SMP spec and native
traces. This validates the bytes, not runtime success or hardware operation.
"""
import argparse
import json
import struct
from pathlib import Path
import sys
import build_z50 as b
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
sys.path.insert(0,str(b.ROOT/'emulator'))
from recording_lab import load_image

BINDINGS={
    'tk_cre_tsk':(0x10035fdc,0x80010100),
    'tk_del_tsk':(0x10036048,0x80020100),
    'tk_sta_tsk':(0x10036444,0x80030200),
    'tk_ext_tsk':(0x100360e4,0x80040000),
    'tk_exd_tsk':(0x1005223c,0x80050000),
    'tk_chg_slt':(0x10035e70,0x800a0200),
    'tk_dly_tsk':(0x10036094,0x80520100),
}


def audit(path):
    data=load_image(path);rows=[]
    for name,(addr,code) in BINDINGS.items():
        raw=data[addr-b.BASE:addr-b.BASE+0x24]
        asm=[dict(address=hex(i.address),mnemonic=i.mnemonic,operands=i.op_str)
             for i in Cs(CS_ARCH_ARM,CS_MODE_ARM).disasm(raw[:0x20],addr)]
        literal=struct.unpack_from('<I',raw,0x20)[0]
        valid=(literal==code and struct.unpack_from('<I',raw,0xc)[0]==0xe59fc00c
               and struct.unpack_from('<I',raw,0x10)[0]==0xef000006)
        rows.append(dict(name=name,address=hex(addr),literal_address=hex(addr+0x20),
                         expected_code=hex(code),actual_code=hex(literal),valid=valid,disassembly=asm))
    callers=[]
    for addr in (0x10172c64,0x10172d14,0x10172d3e):
        callers.append(dict(address=hex(addr),instructions=[f'{i.address:#x} {i.mnemonic} {i.op_str}'
                       for i in Cs(CS_ARCH_ARM,CS_MODE_THUMB).disasm(data[addr-b.BASE:addr-b.BASE+6],addr)]))
    return dict(firmware=str(path.resolve()),sha256=b.sha(data),offset_space='decoded_eg',
                wrappers=rows,stock_callers=callers,valid=all(r['valid'] for r in rows),
                scope='Static ABI check; use diag_task_probe.py for native scheduler and SD evidence')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=audit(a.firmware)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(valid=r['valid'],sha256=r['sha256'])))
    return 0 if r['valid'] else 1


if __name__=='__main__':raise SystemExit(main())
