"""Offline display-path byte evidence. Does not touch the camera or build images."""
import argparse, hashlib, json, struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x10020000

def rect_fixture(blob):
    """Execute entire rectangle routine. Only movie setting/size getters are fixtures."""
    from z50_native import Context, RAM
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as rc
    import build_open_gate_s106 as s106
    cases=[]
    for movie,size,view in [(0,2,(720,480)),(1,2,(720,480)),(1,7,(720,480)),(1,2,(1920,1080))]:
        c=Context(blob);c.map(s106.s84.P,0x1000);c.write(s106.s84.P,bytes(0x1000))
        c.write(RAM,bytes(0x100));c.write(RAM+0x20,struct.pack('<2H',*view))
        c.write(RAM+0x28,struct.pack('<4h',0,0,*view));c.write(RAM+0x30,struct.pack('<2I',1,1))
        writes=[]
        def code(u,address,n,_):
            if address in (s106.dbg.SETTING_GET,s106.SIZE_VALUE):
                u.reg_write(rc.UC_ARM_REG_R0,movie if address==s106.dbg.SETTING_GET else size)
                u.reg_write(rc.UC_ARM_REG_PC,u.reg_read(rc.UC_ARM_REG_LR))
        def write(u,access,address,size,value,_):
            if address<0x60000000 or address>=0x60100000:
                writes.append({'pc':hex(u.reg_read(rc.UC_ARM_REG_PC)),'address':hex(address),'size':size,'value':hex(value)})
        c.u.hook_add(UC_HOOK_CODE,code);c.u.hook_add(UC_HOOK_MEM_WRITE,write)
        try:
            c.call(0x101681f4,(0,RAM,2,RAM+0x20,RAM+0x28,RAM+0x30,RAM+0x40,0x8c3))
            cases.append({'movie':movie,'size_fixture':size,'view':view,'result':struct.unpack('<4h',c.u.mem_read(RAM+0x40,8)),'writes_outside_stack':writes})
        except Exception as e:
            cases.append({'movie':movie,'size_fixture':size,'view':view,'error':str(e),'pc':hex(c.u.reg_read(rc.UC_ARM_REG_PC))})
    return {'fixtures':'RAM geometry and setting/size getters, PRM1 zero; entire rectangle function and math run native, no pixel/display model','cases':cases}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, default=ROOT/'output/open-gate-s122/EG1630VW.BIN')
    p.add_argument('--output', type=Path, default=ROOT/'reports/s125-research/s125_display_asm.json')
    a = p.parse_args()
    blob = a.firmware.read_bytes()
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    def dis(start, size):
        return [f'{i.address:08x}: {i.bytes.hex():12s} {i.mnemonic} {i.op_str}' for i in md.disasm(blob[start-BASE:start-BASE+size], start)]
    functions = {hex(start):dis(start,size) for start,size in [(0x101681f4,0x17c),(0x10168376,0xda),(0x10168e7e,0x86),(0x10168f04,0xb2),(0x10168fb6,0x100),(0x101271c4,0xe6)]}
    refs = {}
    for address in [0xc2364968,0xc236496c,0xc23649be,0xc23649cc,0xc23649d4,0xc23649ec,0xc23649f4,0xc2364d4c,0xc2364d58,0xc2364a10,0x20160000,0x88a4a400]:
        needle = struct.pack('<I',address)
        positions=[]; at=0
        while (at:=blob.find(needle,at))>=0:
            positions.append(hex(BASE+at)); at+=1
        refs[hex(address)]=positions
    report={'firmware':str(a.firmware.resolve()),'sha256':hashlib.sha256(blob).hexdigest(),'evidence':'selected EG bytes, static Thumb disassembly and rectangle execution; no hardware/pixel execution','functions':functions,'literal_candidates_not_exhaustive_xrefs':refs,'native_rect':rect_fixture(blob)}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'output':str(a.output),'sha256':report['sha256'],'literal_candidates':refs},indent=2))

if __name__=='__main__':main()
