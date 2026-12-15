# SPDX-License-Identifier: GPL-3.0-or-later
"""S125 bounded native geometry experiment; no camera, QEMU, or firmware writes.

Executes selected EG instructions. Synthetic descriptor/state inputs and optional
accessor-return-pointer injection are listed explicitly. Cache clean is the only
service substituted. Pixel processing, job dispatch and file completion unknown.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)
import build_z50 as b
from z50_native import Context, RAM

ROOT = Path(__file__).resolve().parents[1]
GENERIC = 0x10127c8e
ACCESSOR = 0x101e6118
CACHE = 0x101db010
CENTRAL = 0x1136b1ac


def base_context(image):
    c = Context(image)
    # Selected S122 accessor contains the real S84 PRM1 guard. Explicitly model
    # its DISARMED RAM state; do not replace the accessor or assume success.
    c.map(0xd038c000, 0x1000)
    c.write(0xd038c000, bytes(0x1000))
    events = []

    def clean(u, address, size, unused):
        events.append({'substitution': 'cache_clean', 'address': hex(address)})
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE, clean, begin=CACHE, end=CACHE)
    return c, events


def descriptor(image, entry, mode, size_code, replacement_width=None):
    c, events = base_context(image)
    desc, state, chain, replacement = RAM, RAM+0x1000, RAM+0x8000, RAM+0x9000
    c.word(desc+4, chain)
    c.word(chain, 0x80000000)
    data = bytearray(0x3000)
    data[0] = size_code if entry == 0x101271c4 else mode
    data[0x170] = 2
    data[0x1a1] = size_code
    c.write(state, data)
    c.write(replacement, struct.pack('<2H', replacement_width or 3248, 2160))
    table_before = bytes(c.u.mem_read(CENTRAL, 24))
    returns = {0x101271fc, 0x10122ec4}

    def trace(u, address, size, unused):
        if address == ACCESSOR:
            events.append({'accessor': hex(address), 'return': hex(u.reg_read(UC_ARM_REG_LR)&~1),
                           'size_code': u.reg_read(UC_ARM_REG_R0)})
        elif address in returns:
            pointer = u.reg_read(UC_ARM_REG_R0)
            before = list(struct.unpack('<2H', u.mem_read(pointer, 4)))
            injected = replacement_width is not None and size_code == 2
            if injected:
                u.reg_write(UC_ARM_REG_R0, replacement)
            events.append({'return_site': hex(address), 'native_size': before,
                           'pointer_injected': injected})
        elif address == GENERIC:
            events.append({'generic_scaler_called': True})
    for address in (ACCESSOR, GENERIC, *returns):
        c.u.hook_add(UC_HOOK_CODE, trace, begin=address, end=address)
    result = {'entry': hex(entry), 'synthetic_mode': mode, 'size_code': size_code,
              'replacement_width': replacement_width, 'events': events}
    try:
        c.call(entry, (desc, state, 0, 0))
        output = bytes(c.u.mem_read(desc, 0x68))
        result.update(outcome='native_return', descriptor_hex=output.hex(),
                      geometry={hex(off):struct.unpack_from('<H',output,off)[0]
                                for off in (0x1a,0x1c,0x1e,0x20,0x22,0x24,0x26,0x28,0x38,0x3a,0x3c,0x3e,0x44,0x46)},
                      central_table_unchanged=table_before==bytes(c.u.mem_read(CENTRAL,24)))
    except Exception as exc:
        result.update(outcome='emulation_error', error=repr(exc), pc=hex(c.u.reg_read(UC_ARM_REG_PC)))
    return result


def scaler(image, dst_width, preserve_aspect, source_width=3976, source_height=2236):
    c, events = base_context(image)
    # Full source, offset (12,16), destination dimensions and output extents.
    args = (source_width,source_height,source_width,source_height,12,16,
            dst_width,2160,dst_width,2160,preserve_aspect,RAM)
    result = {'args': list(args), 'events':events, 'source': [source_width,source_height],
              'destination': [dst_width,2160], 'preserve_aspect':preserve_aspect}
    try:
        c.call(GENERIC, args)
        words = struct.unpack('<8I',c.u.mem_read(RAM,32))
        result.update(outcome='native_return', words=[hex(v) for v in words],
                      horizontal_step=(words[2]&0xffffff)/65536,
                      vertical_step=(words[5]&0xffffff)/65536,
                      origin_q16=[words[0]&0x7fffffff,words[1]&0x7fffffff],
                      extent=[words[6]&0x3fff,(words[6]>>16)&0x3fff])
    except Exception as exc:
        result.update(outcome='emulation_error',error=repr(exc),pc=hex(c.u.reg_read(UC_ARM_REG_PC)))
    return result


def disassemble(image, start, length):
    return [{'address':hex(i.address),'bytes':i.bytes.hex(),'instruction':i.mnemonic+' '+i.op_str}
            for i in Cs(CS_ARCH_ARM,CS_MODE_THUMB).disasm(image[start-b.BASE:start-b.BASE+length],start)]


def job_builder(image, width, preserve_aspect):
    """Real generic job builder with explicitly synthetic wiring of descriptors.

    This does NOT assert that recording dispatch selects this builder. It tests
    the real descriptor -> helper -> coefficient dataflow if that route is used.
    Destination comes from the native 101271c4 result, source from explicit fixture.
    """
    c, events = base_context(image)
    ctx, source, dest, command, job = RAM+0x10000,RAM+0x12000,RAM+0x12100,RAM+0x13000,RAM+0x13100
    c.map(0xc18b6000,0x2000)
    fixture = bytearray(0x68)
    fixture[0x18] = 2
    for off,val in ((0x1a,3984),(0x1c,3984),(0x1e,4000),(0x20,2268),
                    (0x22,3976),(0x24,2236),(0x26,12),(0x28,16)):
        struct.pack_into('<H',fixture,off,val)
    struct.pack_into('<2I',fixture,0x2c,0x80000000,0x81000000)
    c.write(source,fixture)
    native_dest=descriptor(image,0x101271c4,0,2,None if width==3840 else width)
    if native_dest['outcome']!='native_return':
        return {'outcome':'emulation_error','error':'destination descriptor failed'}
    c.write(dest,bytes.fromhex(native_dest['descriptor_hex']))
    c.word(ctx+0x8f8,source+0x18)
    c.word(ctx+0x900,dest+0x18)
    c.word(ctx+0x914,preserve_aspect)
    def trace(u,address,size,unused):
        registers=[u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        stack=struct.unpack('<8I',u.mem_read(u.reg_read(UC_ARM_REG_SP),32))
        events.append({'generic_call_return':hex(u.reg_read(UC_ARM_REG_LR)&~1),
                       'generic_args':registers+list(stack)})
    c.u.hook_add(UC_HOOK_CODE,trace,begin=GENERIC,end=GENERIC)
    result={'entry':'0x1012a2d6','destination_width':width,'preserve_aspect':preserve_aspect,
            'events':events,'wiring':'synthetic ctx+8f8=source+18; ctx+900=native encoder descriptor+18; actual recording route unverified'}
    try:
        c.call(0x1012a2d6,(ctx,command,job))
        words=struct.unpack('<8I',c.u.mem_read(0xc18b6630,32))
        result.update(outcome='native_return',coefficient_words=[hex(v) for v in words],
                      horizontal_step=(words[2]&0xffffff)/65536,vertical_step=(words[5]&0xffffff)/65536,
                      command_hex=bytes(c.u.mem_read(command,8)).hex())
    except Exception as exc:
        result.update(outcome='emulation_error',error=repr(exc),pc=hex(c.u.reg_read(UC_ARM_REG_PC)))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware',type=Path,default=ROOT/'output/open-gate-s122/EG1630VW.BIN')
    p.add_argument('--output',type=Path,default=ROOT/'reports/s125-research/scaler-native.json')
    a=p.parse_args(); image=a.firmware.read_bytes()
    cases=[descriptor(image,0x101271c4,0,size,w) for size in (0,1,2) for w in (None,3248)]
    cases += [descriptor(image,0x10122b76,mode,2,w) for mode in (1,2,3,4,5,6) for w in (None,3248)]
    scales=[scaler(image,w,aspect) for w in (3840,3248) for aspect in (0,1)]
    jobs=[job_builder(image,w,aspect) for w in (3840,3248) for aspect in (0,1)]
    report={'firmware':str(a.firmware.resolve()),'sha256':hashlib.sha256(image).hexdigest(),
            'scope':'native instructions on explicit synthetic inputs; no pixels, real job routing, codec or file close',
            'substitutions':['cache_clean return','optional accessor return pointer at two specified callers'],
            'ram_fixtures':['synthetic descriptors/state', 'PRM1 block 0xd038c000 cleared/disarmed'],
            'descriptor_cases':cases,'scaler_cases':scales,'synthetic_wiring_job_cases':jobs,
            'disassembly':{hex(at):disassemble(image,at,n) for at,n in
                           ((0x101271f2,0x38),(0x10122ebc,0x20),(GENERIC,0x158))},
            'recording_outcome':'unknown','camera_modified':False}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'output':str(a.output),'native_returns':sum(x['outcome']=='native_return' for x in cases+scales+jobs),
                      'errors':[x for x in cases+scales+jobs if x['outcome']!='native_return'],
                      'scales':[{k:x.get(k) for k in ('destination','preserve_aspect','horizontal_step','vertical_step')} for x in scales]},indent=2))


if __name__=='__main__':
    main()
