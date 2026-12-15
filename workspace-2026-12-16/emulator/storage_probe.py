# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe native storage startup. Debugger calls, when requested, are explicit fixtures."""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import fat_list
import time
from session_z50 import Session, sd_copy, discard_sd_copy
import record_probe
from guest_evidence import guest_fault_evidence

POINTS = {
    0x10274b34: 'storage phase 0 candidate',
    0x10274b44: 'storage phase 1 candidate',
    0x10274b60: 'storage phase 2 candidate',
    0x10274b6e: 'storage phase 3 candidate',
    0x10283f48: 'storage initialize candidate',
    0x102a8ce4: 'SD GPIO initialize candidate',
    0x10253028: 'filesystem attach candidate',
    0x1026e398: 'recorder filesystem notification',
}

base_capture=record_probe.capture

def capture(remote,regs):
    item=base_capture(remote,regs)
    pc=int(regs['r15'],16)
    item['pc']=hex(pc)
    item['r3']=regs['r3']
    if pc in (0x10261eba,0x10261f36,0x10261fc8,0x10261e30):
        # storage message queue send(queue, message): message +0 id, +4 argument
        item['message']=remote.memory(int(regs['r1'],16),0xc).hex()
    if pc==0x1005c8a8:
        # APPCTL ExMCU handler(obj, message): message +0x10 id (0x0X00000N), +0x1c payload pointer
        message=remote.memory(int(regs['r1'],16),0x20)
        item['appctl_message']=hex(struct.unpack_from('<I',message,0x10)[0])
        item['appctl_hex']=message.hex()
    if pc==0x1023fb2a:
        payload=remote.memory(int(regs['r0'],16),0x20)
        item['card_event']={'id':hex(struct.unpack_from('<I',payload,0x10)[0]),
                            'argument':hex(struct.unpack_from('<I',payload,0x14)[0]),'hex':payload.hex()}
    if pc == 0x1011a85e:
        item['sensor_command_selector'] = int(regs['r0'], 16)
        item['sensor_parameters'] = remote.memory(int(regs['r1'], 16), 0xd0).hex()
    if pc == 0x101209c0:
        item['sequence_bytes'] = remote.memory(int(regs['r0'], 16), 0x40).hex()
        item['sequence_lengths'] = list(struct.unpack('<16H', remote.memory(int(regs['r1'], 16), 0x20)))
    return item


def call_argument(value):
    """S or S+OFFSET addresses a byte inside the saved scratch payload."""
    if value == 'S':
        return ('scratch', 0)
    if value.startswith('S+'):
        offset = int(value[2:], 0)
        if offset < 0:
            raise ValueError('Scratch offset must be nonnegative')
        return ('scratch', offset)
    return int(value, 0)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path)
    p.add_argument('--sd-image', type=Path)
    p.add_argument('--seconds', type=float, default=10)
    p.add_argument('--prefix', default='storage-probe')
    p.add_argument('--output', type=Path)
    p.add_argument('--point', action='append', default=[], type=lambda v:int(v,0))
    p.add_argument('--call', action='append', default=[], type=lambda v:int(v,0))
    p.add_argument('--post-event', action='append', default=[],
                   help='ID:ARG[@THREAD] -> debugger call 0x1005eb10(ID, ARG); a fixture, not modeled hardware')
    p.add_argument('--call-with', action='append', default=[],
                   help='FUNC:ARG,ARG[@THREAD] debugger call after boot, e.g. property set 0x1041e100:0x151f,1; '
                        'devices.log offset before/after each is recorded as a phase marker')
    p.add_argument('--call-wait', type=float, default=5, help='emulated run after each --call-with')
    p.add_argument('--call-payload', action='append', default=[],
                   help='hex bytes for the Nth --call-with; S or S+OFFSET points inside this scratch copy')
    p.add_argument('--dump', action='append', default=[], help='ADDR:LEN guest memory read at the end (hex in report)',
                   type=lambda v: tuple(int(x,0) for x in v.split(':')))
    p.add_argument('--task-stacks', action='store_true',
                   help='read waiting task stacks at the end; code words are candidates, not an unwound chain')
    p.add_argument('--init-image-memory', action='store_true',
                   help='explicit Z7-derived debugger fixture: Z50 0x1012177a at 0x1041178a, 12 zero bytes')
    p.add_argument('--resource', action='append', default=[], type=lambda v: int(v, 0),
                   help='save a native resource RAM buffer and its descriptor, e.g. 0x3b; read-only')
    p.add_argument('--device-env', action='append', default=[])
    p.add_argument('--trace-mmio', action='store_true')
    p.add_argument('--sd-writable-copy', action='store_true',
                   help='attach a disposable copy without snapshot; the original image is never opened for writing')
    p.add_argument('--keep-sd-copy', action='store_true', help='keep the disposable copy (deleted after the run by default)')
    args=p.parse_args()
    env=dict(v.split('=',1) for v in args.device_env)
    if args.trace_mmio:
        env['Z50_MMIO_QUIET']=None
    sd_image=args.sd_image
    if args.sd_writable_copy:
        sd_image=sd_copy(args.sd_image, args.prefix)
        before=fat_list.entries(sd_image)
    s=Session(args.prefix, firmware=args.firmware, sd_image=sd_image, sd_trace=True, device_env=env,
              sd_writable=args.sd_writable_copy)
    report={'firmware_sha256':s.audit[0]['firmware_sha256'], 'directory':str(s.out), 'provenance':s.provenance,
            'debugger_calls':[hex(v) for v in args.call], 'fat_mounted':None,
            'movie_written':False, 'hits':[]}
    record_probe.POINTS={**POINTS,**{v:hex(v) for v in args.point}}
    record_probe.capture=capture    # record_probe.observe() windows decode the same fields
    try:
        if args.init_image_memory:
            # Checkpoint/body matched by disassembly, not the top byte-window vote
            # (0x1012142a was a false match inside data). No allocator return is patched.
            original_run_to = s.run_to
            s.run_to = lambda _address, **kw: original_run_to(0x1041178a, **kw)
            try:
                result = s.input(0x1012177a, [('scratch', 0)], payload=bytes(12), seconds=20)
            finally:
                del s.run_to
            report['image_memory_fixture'] = {'checkpoint': '0x1041178a', 'function': '0x1012177a',
                'payload': bytes(12).hex(), 'source': 'Z7 boot init; Z50 disassembly checked', 'result': result}
        s.run_to(0x100531bc, seconds=240, observe=tuple(record_probe.POINTS), capture=capture)
    # S113 fix: the boot checkpoint needs the same 240 s wall budget the other
    # long-running probes give it (camera_console, soak_boot). With the 20 s
    # default, a host under load (AV scan, parallel jobs) intermittently fails
    # early boot with TimeoutError - that was the whole S112 "boot stall flake";
    # the stalled traces simply ended inside CPU-bound boot stretches with no
    # MMIO writes (image copy, kernel init).
        report['boot_hits']=s.audit[-1].get('observations',[])
        r=s.remote
        table=r.memory(0xc1901a08,0x800)
        (s.out/'resources.bin').write_bytes(table)
        report['resources']={hex(i):hex(struct.unpack_from('<I',table,i*4)[0]) for i in [0x5b,0x149,0x14d]}
        for name,addr,size in [('storage-context',0xc1801548,0x40),('resource149',int(report['resources']['0x149'],16),0x100)]:
            if addr:
                data=r.memory(addr,size); (s.out/(name+'.bin')).write_bytes(data)
                report[name]={'address':hex(addr),'hex':data.hex()}
        for function in args.call:
            result,hits=record_probe.call_on(s,'02',function,[],seconds=20,
                observe=tuple(record_probe.POINTS),capture=record_probe.capture)
            report.setdefault('calls',[]).append({'function':hex(function),'result':hex(result),'hits':hits})
        for text in args.post_event:
            event,_,thread=text.partition('@')
            event,argument=(int(v,0) for v in event.split(':'))
            result,hits=record_probe.call_on(s,thread or '02',0x1005eb10,[event,argument],seconds=20,
                observe=tuple(record_probe.POINTS),capture=capture)
            report.setdefault('debugger_fixtures',[]).append({'call':'0x1005eb10','event':hex(event),
                'argument':hex(argument),'thread':thread or '02','result':hex(result),'hits':hits})
        log_path=s.out/'devices.log'
        for index,text in enumerate(args.call_with):
            call,_,thread=text.partition('@')
            if call.startswith('wait:'):
                # wait:SECONDS lets the guest run without any call, recording hits.
                seconds=float(call.split(':')[1])
                report.setdefault('debugger_fixtures',[]).append({'call':call,'thread':thread or '02',
                    'result':'OK','hits':[],'hits_after':record_probe.observe(s,seconds),
                    'scope':'guest runs freely; no state is written'})
                continue
            if call.startswith('dump:'):
                # dump:ADDR:LEN reads guest memory between recipe steps.
                _,addr_s,len_s=call.split(':')
                data=r.memory(int(addr_s,0),int(len_s,0)).hex()
                report.setdefault('debugger_fixtures',[]).append({'call':call,'thread':thread or '02',
                    'result':'OK','hits':[],'hits_after':[],'readback':data,'scope':'guest RAM read'})
                continue
            if call.startswith('ramwrite:'):
                # ramwrite:ADDR:HEXBYTES writes directly at ADDR;
                # ramwrite:BASE:OFFSET:HEXBYTES writes at *(BASE)+OFFSET (the
                # z7-qemu interactive.py sensor-version-fixture form). Both go
                # through an RSP M packet; the reply is recorded verbatim.
                parts = call.split(':')
                if len(parts) == 4:
                    _, base_s, off_s, data = parts
                    base, off = int(base_s, 0), int(off_s, 0)
                    payload = bytes.fromhex(data)
                    pointer = struct.unpack_from('<I', r.memory(base, 4))[0]
                    address = pointer + off
                elif len(parts) == 3:
                    _, addr_s, data = parts
                    base = off = None
                    payload = bytes.fromhex(data)
                    pointer = None
                    address = int(addr_s, 0)
                else:
                    raise ValueError(f'Bad ramwrite fixture: {call}')
                ack = r.command(f'M{address:x},{len(payload):x}:{payload.hex()}')
                readback = r.memory(address, len(payload)).hex()
                report.setdefault('debugger_fixtures', []).append({
                    'call': call, 'args': [hex(base), hex(off)] if base is not None else [hex(address)],
                    'pointer': hex(pointer) if pointer is not None else None, 'address': hex(address),
                    'payload': payload.hex(), 'ack': ack, 'readback': readback,
                    'thread': thread or '02', 'result': ack,
                    'scope': 'guest RAM write through RSP M packet'})
                continue
            function,_,values=call.partition(':')
            values=[call_argument(v) for v in values.split(',') if v]
            payload=bytes.fromhex(args.call_payload[index]) if index<len(args.call_payload) else None
            for value in values:
                if isinstance(value, tuple) and (payload is None or value[1] >= len(payload)):
                    raise ValueError('Scratch pointer requires a payload containing that offset')
            options={'payload':payload} if payload is not None else {}
            before=log_path.stat().st_size
            result,hits=record_probe.call_on(s,thread or '02',int(function,0),values,seconds=20,
                observe=tuple(record_probe.POINTS),capture=capture,**options)
            after_call=record_probe.observe(s,args.call_wait)
            report.setdefault('debugger_fixtures',[]).append({'call':function,
                'args':[f'scratch+{v[1]:#x}' if isinstance(v,tuple) else hex(v) for v in values],
                'payload':payload.hex() if payload is not None else None,'hits_after':after_call,
                'thread':thread or '02','result':hex(result),'log_before':before,
                'log_after':log_path.stat().st_size,'hits':hits})
        report['hits']=record_probe.observe(s,args.seconds)
        report['slot_state_hex']=r.memory(0xc18e70ec,4).hex()
        report['gpio_level']=r.memory(0x04282014,4).hex()
        report['sdhci_present']=r.memory(0x2a100024,4).hex()
        report['dumps']={f'{address:#x}':r.memory(address,size).hex() for address,size in args.dump}
        for resource in args.resource:
            if not 0 <= resource < 0x3c:
                raise ValueError('Z50 resource ID must be below 0x3c')
            # 1009b8f0: 28-byte resource records; 1009b8de: 44-byte bank records.
            descriptor = r.memory(0xc1889338 + resource * 28, 28)
            ident, offset, pointer, length, flags, bank_id, tail = struct.unpack('<7I', descriptor)
            if ident & 0xff != resource or bank_id >= 0x19 or not 0 < length <= 0x2000000:
                raise ValueError('Unexpected native resource descriptor')
            bank = r.memory(0xc1888eec + bank_id * 44, 44)
            data = r.memory(pointer, length)
            artifact = s.out / f'resource-{resource:02x}.bin'
            artifact.write_bytes(data)
            report.setdefault('resource_buffers', []).append({
                'id': hex(resource), 'descriptor': descriptor.hex(), 'bank_id': hex(bank_id),
                'bank_descriptor': bank.hex(), 'flash_base': hex(struct.unpack_from('<I', bank)[0]),
                'pointer': hex(pointer), 'length': length, 'artifact': str(artifact),
                'sha256': hashlib.sha256(data).hexdigest(), 'zero_bytes': data.count(0),
                'ff_bytes': data.count(255), 'scope': 'guest RAM contents, not a physical flash dump'})
        if args.task_stacks:
            from task_stacks import tasks
            report['task_stack_candidates'] = tasks(r, 0x300)
        for address,size in [(0xc1800000,0x102000)]:
            (s.out/f'ram-{address:08x}.bin').write_bytes(r.memory(address,size))
    except Exception as exc:
        report['emulation_error']=repr(exc)
    finally:
        s.close()
    log=(s.out/'devices.log').read_text(encoding='utf-8',errors='replace')
    report['sd_command_count']=log.count('sdhci_send_command')
    report['sd_block_reads']=log.count('sdcard_read_block')
    report['sd_block_writes']=log.count('sdcard_write_block')
    report['unmodeled']=[line for line in log.splitlines() if 'UNMODELED' in line]
    report['guest_faults'] = guest_fault_evidence(s.out)
    if report['guest_faults']['exceptions']:
        report.setdefault('emulation_error', 'Guest firmware exception; see guest_faults and uart.log')
    if args.sd_writable_copy:
        report['card_files_created']=[e for e in fat_list.entries(sd_image) if e not in before]
        report['sd_copy']=discard_sd_copy(sd_image, args.keep_sd_copy)
    output=args.output or s.out/'storage.json'
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2),flush=True)
    return int('emulation_error' in report)

if __name__=='__main__':
    raise SystemExit(main())
