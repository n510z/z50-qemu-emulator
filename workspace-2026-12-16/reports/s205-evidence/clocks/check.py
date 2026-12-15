"""Isolated WI clock paths. Saved firmware only. No USB or live emulator access."""
import hashlib
import json
import struct
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

ROOT = Path(__file__).resolve().parents[4]
SHA = "11e4ec2479de6061ac94127063c8c6be94179c89a8d85e17549bec7c0fddd180"
src = Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"mv10/apps/out/usbw/EG1630WI.BIN"
b = src.read_bytes()
if hashlib.sha256(b).hexdigest() != SHA:
    raise ValueError("Not WI")

def machine():
    m = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for a in (0x10248000, 0x10249000, 0x10277000, 0x10278000, 0x10297000, 0x104f2000, 0x104f1000, 0x104f5000, 0x10463000, 0x10276000, 0x102ab000):
        m.mem_map(a,4096)
        m.mem_write(a,b[a-0x10020000:a-0x10020000+4096])
    m.mem_map(0x30000000,0x10000)
    m.mem_map(0xc1f6a000,4096)
    m.mem_map(0xc1f76000,8192)
    return m

def run(m, start, end=0x30000000, r0=0, r1=0):
    m.reg_write(UC_ARM_REG_SP,0x3000f000)
    m.reg_write(UC_ARM_REG_LR,0x30000001)
    m.reg_write(UC_ARM_REG_R0,r0)
    m.reg_write(UC_ARM_REG_R1,r1)
    m.emu_start(start|1,end,count=4096)
    if m.reg_read(UC_ARM_REG_PC)!=end:
        raise ValueError(hex(m.reg_read(UC_ARM_REG_PC)))
    return m.reg_read(UC_ARM_REG_R0)

def pair(m, a):
    return list(struct.unpack("<II",m.mem_read(a,8)))

def case(num,den,gop,code):
    m=machine()
    ptr=0x30001000
    dst=0x30003000
    # Unrecognized rates fall back to 2 in the format classifier.
    idx=run(m,0x104f22ae,0x104f1d02,num,den)
    # WI recorder descriptor. Provide geometry and timebase row at the observed address.
    m.mem_write(0xc1f777b0,struct.pack("<HHIIIHH",3840,2160,num,den,0,1,gop))
    m.mem_write(ptr+0x67,bytes([idx]))
    m.reg_write(UC_ARM_REG_R4,dst)
    m.reg_write(UC_ARM_REG_R5,ptr)
    m.reg_write(UC_ARM_REG_R6,0)
    run(m,0x10277dd6,0x10277e2a)
    row=pair(m,dst+0x20)
    # Independent metadata helpers, service selector 0. No proof of live invocation.
    m.mem_write(ptr,struct.pack("<I",ptr+0x1000))
    m.mem_write(ptr+6,bytes([idx]))
    run(m,0x10297524,r0=ptr,r1=dst)
    run(m,0x1029759e,r0=ptr,r1=dst)
    first=pair(m,dst+0x84)
    second=pair(m,dst+0x8c)
    # PCM byte count, non-AAC path only.
    m.mem_write(0xc1f76be7,bytes([idx]))
    chunk_idx=run(m,0x102762ae)
    m.mem_write(0xc1f6a8a8,struct.pack("<I",den))
    chunk_scale=run(m,0x104f50ee)
    packed=run(m,0x102ab51c,r0=code)
    ideal=48000*4*den*gop//num
    if row!=[den,num] or first!=second or chunk_idx not in (92160,96096):
        raise ValueError("Unexpected output")
    return dict(input=[num,den],gop=gop,reverse_index=idx,recorder_scale_rate=row,
                metadata_rate1=first,metadata_rate2=second,pcm_idx_bytes=chunk_idx,
                pcm_scale_bytes=chunk_scale,pcm_gop_bytes=ideal,codec_input_code=code,
                codec_rate=[packed&65535,packed>>16])

def stop(num,den,gop):
    m=machine()
    dst=0x30003000
    m.mem_write(0xc1f777b0,struct.pack("<HHIIIHH",3840,2160,num,den,0,1,gop))
    cases={}
    for count in (gop-1,gop,gop+1,2*gop,2400):
        row=[]
        for patch in (False,True):
            # Use the generic duration computation for whole GOP as well.
            m.mem_write(0x102776cc,bytes.fromhex("00bf") if patch else bytes.fromhex("9eb1"))
            m.ctl_remove_cache(0x102776a2,0x102776fa)
            m.mem_write(0xc1f77890,struct.pack("<I",count))
            run(m,0x102776a2,r0=dst)
            row.append(struct.unpack("<I",m.mem_read(dst,4))[0])
        row.append(count*48000*den//num)
        if row[1]!=row[2]: raise ValueError(row)
        cases[count]=row
    return cases
result=[case(30000,1001,15,29),case(25000,1000,12,25),case(40000,1000,20,40)]
for row in result: row["stop_original_generic_expected"]=stop(*row["input"],row["gop"])
print([x["stop_original_generic_expected"] for x in result])
report=dict(wi_sha256=SHA,rows=result,scope="Isolated Thumb execution with fixture register and RAM inputs. Runtime selection, actual codec code, MOV output and PCM use remain unverified. The recorder order is scale/rate. Other pairs are rate/scale.")
Path(__file__).with_name("isolated.json").write_text(json.dumps(report,indent=2))

