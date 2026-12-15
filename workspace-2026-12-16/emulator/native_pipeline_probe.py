# SPDX-License-Identifier: GPL-2.0-or-later
"""Full-size QEMU RAW/resizer integration using native C2.60 register writers.

The debugger supplies call frames, hardware-input records, DMA allocation and
cadence. No autonomous LV, physical timing, final ISP or recording is claimed.
This probe reads no camera outcomes or reports and has no build-name branches.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

from session_z50 import Session
from record_probe import call_on, write
from tg_register_probe import native_read
from guest_evidence import guest_fault_evidence
from blind_check_lab import (load_hardware_inputs, T1_RECORDS, T2_RECORDS,
                            T1_WRITER, T2_WRITER, RAW_WRITER, TG_WRITER,
                            COLUMN_MAP, MODE_TABLE, MODE_ROW_STRIDE)


def preview_resizer(path, width, height, stride):
    """Visualize guest DMA readback; each RGGB quad produces one RGB pixel."""
    import numpy as np
    from PIL import Image

    raw = path.read_bytes()
    rows = np.frombuffer(raw, dtype=np.uint8).reshape(height, stride)
    pairs = rows[:, :3*(width//2)].reshape(height, width//2, 3).astype(np.uint16)
    even = pairs[:, :, 0] | ((pairs[:, :, 1] & 15) << 8)
    odd = (pairs[:, :, 1] >> 4) | (pairs[:, :, 2] << 4)
    bottom = height & ~1
    rgb = np.stack((even[:bottom:2], (odd[:bottom:2] + even[1:bottom:2]) // 2,
                    odd[1:bottom:2]), axis=-1)
    target = path.with_name('resizer-preview.png')
    linear = np.arange(4096, dtype=np.float64) / 4095
    encoded = np.where(linear <= 0.0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - 0.055)
    display_lut = np.rint(255 * encoded).astype(np.uint8)
    Image.fromarray(display_lut[rgb]).save(target)
    sample = b''.join(raw[y*stride:y*stride+192] for y in (0,height//2,height-1))
    return dict(raw=str(path), sha256=hashlib.sha256(raw).hexdigest(), preview=str(target),
                preview_width=width//2, preview_height=bottom//2,
                sample_sha256=hashlib.sha256(sample).hexdigest())


def run(firmware, prefix, filter_b=None, scene=None):
    if filter_b is not None:
        manifest = json.loads(Path(firmware).with_suffix('.json').read_text(encoding='utf-8'))
        if (not 0 <= filter_b <= 65535 or not manifest.get('override')
                or manifest['sha256'] != hashlib.sha256(Path(firmware).read_bytes()).hexdigest()):
            raise ValueError('Filter override requires an exact manifested firmware with the S73 RAM hook')
    s = Session(prefix, firmware=firmware, frame_image=scene, device_env={
        'Z50_SENSOR_MODEL':'1', 'Z50_FRAME_MODEL':'1', 'Z50_RESIZER_MODEL':'1',
        'Z50_FRAME_PERIOD_NS':'100000000', 'Z50_CAPTURE_TRACE':'1'})
    report = dict(provenance=s.provenance, directory=str(s.out), passed=False,
                  fixtures=['4K request type 5 / readout type 8', 'saved-stack native calls',
                            'S22/S48 hardware-input records', 'DMA buffers/IRQ masks',
                            'explicit 100ms cadence (not a measured camera rate)'],
                  live_view_verified=False, recording_verified=False)
    try:
        s.run_to(0x100531bc, seconds=240)
        s.run_for(1)
        def reg(address, value):
            call_on(s,'02',0x10172fb0,[address,('scratch',0),4],
                    payload=value.to_bytes(4,'little'),seconds=30)
        def read(address):
            return int.from_bytes(native_read(s,address,4),'little')
        # Prevent unrelated firmware tasks from consuming completion in this
        # isolated experiment. The device unit test checks IRQ mask/W1C routing.
        for address in (0x20060034,0x20060040,0x2006004c,
                        *(0x20068200+0x20*i for i in range(8))):
            reg(address,0)
        modes, doc = load_hardware_inputs()
        column, _ = call_on(s,'02',COLUMN_MAP,[('scratch',0)],payload=b'\x05'+bytes(255),seconds=30)
        mode = s.remote.memory(MODE_TABLE+MODE_ROW_STRIDE+(column & 65535),1)[0]
        hw = modes[mode]
        report['sensor_mode'] = mode
        cam = doc['sensor_channel8']['camera_modes']['uhd_4k']
        payload = bytearray(21)
        prefix_bytes = bytes.fromhex(cam['reg_0000_prefix_hex'])
        payload[:len(prefix_bytes)] = prefix_bytes
        struct.pack_into('<HH',payload,10,cam['reg_0000_first_row'],cam['reg_0000_row_count'])
        packets = [b'\x81\0\0'+payload]
        for address in (0x0800,0x0883,0x0887,0x089d,0x0a2b):
            packets.append(b'\x81'+address.to_bytes(2,'big')+bytes.fromhex(cam[f'reg_{address:04x}_hex']))
        reg(0x2c0a083c,1)
        ctx, buf = 0xd0390000, 0xd0390100
        for packet in packets:
            transaction = bytearray(0x40)
            for off,value in ((0x1c,0x2c0a0800),(0x20,16),(0x28,buf),(0x2c,len(packet))):
                transaction[off:off+4] = value.to_bytes(4,'little')
            write(s,ctx,transaction)
            write(s,buf,b''.join(x.to_bytes(2,'little') for x in packet))
            sent = 0
            while sent < len(packet):
                call_on(s,'02',0x1006990c,[ctx],seconds=30)
                s.run_for(.03)
                total = int.from_bytes(s.remote.memory(ctx+0x30,4),'little')
                if total <= sent or total > len(packet):
                    raise RuntimeError(f'ch8 did not advance: {sent}/{total}/{len(packet)}')
                for _ in range(total-sent):
                    native_read(s,0x2c0a0804,4)
                sent = total
        tg = bytearray(0x30)
        struct.pack_into('<IIH',tg,0,hw[28],(hw[11]<<16)|hw[10],hw[12])
        struct.pack_into('<H',tg,0x28,hw[20])
        call_on(s,'02',TG_WRITER,[0,('scratch',0)],payload=tg,seconds=30)
        raw = bytearray(0x80)
        raw[0] = 56
        struct.pack_into('<HHH',raw,2,186,5600,3174)
        struct.pack_into('<H',raw,0x42,186)
        call_on(s,'02',RAW_WRITER,[0,('scratch',0),('scratch',0x40)],payload=raw,seconds=30)
        t1,t2 = T1_RECORDS[8],T2_RECORDS[8]
        call_on(s,'02',T1_WRITER,[0,t1,t1+0x18,t1+0x28],seconds=30)
        if filter_b is not None:
            # QEMU RAM fixture only. No USB commands or physical camera access.
            identity = s.remote.memory(t2+0x14+0x64,8)
            override = bytearray(64)
            struct.pack_into('<I',override,0,0x5452564f)
            override[4:12] = identity
            struct.pack_into('<IHH',override,12,1,0x68,filter_b)
            write(s,0xd0396000,override)
            report['fixtures'].append('explicit S73 volatile RAM override in QEMU only')
        call_on(s,'02',T2_WRITER,[0,t2,t2+0x14],seconds=30)
        if filter_b is not None:
            report['filter_override'] = dict(requested_b=filter_b,
                actual_b=read(0x20069eec)>>16,
                hook_count=int.from_bytes(s.remote.memory(0xd039603c,4),'little'))
            if report['filter_override']['actual_b'] != filter_b or not report['filter_override']['hook_count']:
                raise RuntimeError('Native RAM override did not execute')
        call_on(s,'02',0x10115578,[1,t1+0xd0],seconds=30)
        wh, size = read(0x2006850c),read(0x20069e70)
        w,h,ow,oh = wh&65535,wh>>16,size>>16,read(0x20069ed4)&65535
        report['raw_size'],report['resizer_size'] = [w,h],[ow,oh]
        raw_stride,out_stride = (w*12+7)//8,(ow*12+7)//8
        if not (0 < raw_stride*h <= 0x2000000 and 0 < out_stride*oh <= 0x1000000):
            raise RuntimeError('Native geometry exceeds explicit probe allocations')
        reg(0x20069808,raw_stride)
        reg(0x20069a08,out_stride)
        reg(0x2006983c,0)
        reg(0x20069a3c,0)
        for i in range(8):
            reg(0x20069850+4*i,0x82800000+(i%4)*0x2000000)
            reg(0x20069a50+4*i,0x8a800000+(i%4)*0x1000000)
        reg(0x20060004,3)
        reg(0x20068004,0x600)
        reg(0x20068008,0x600)
        reg(0x20068010,0x600)
        reg(0x20060010,1)
        # Full-size filtering can take longer than virtual cadence. Bounded
        # wall-time slices let the debugger stop between atomic DMA frames.
        for _ in range(16):
            s.run_for(.2)
            log = (s.out/'devices.log').read_text(errors='replace')
            if log.count('Z50_FRAME_DMA ') >= 2 or 'Z50_FRAME_BLOCKED ' in log:
                break
        reg(0x20068014,0x600)
        report['line_count'] = read(0x20069548)
        report['status'] = {hex(a):hex(read(a)) for a in (0x20068210,0x20068270,0x200682f4)}
        report['samples'] = []
        dump = s.graphics / 'resizer.raw12'
        if scene and dump.is_file():
            report['resizer_readback'] = preview_resizer(dump, ow, oh, out_stride)
        for i in range(2):
            sample = b''.join(s.remote.memory(0x8a800000+i*0x1000000+y*out_stride,192)
                              for y in (0,oh//2,oh-1))
            report['samples'].append(dict(slot=i,nonzero=any(sample),
                                          sha256=hashlib.sha256(sample).hexdigest()))
        report['outcome'] = 'completed'
    except Exception as exc:
        report.update(outcome='emulation_error',error=repr(exc))
    finally:
        s.close()
    log = (s.out/'devices.log').read_text(errors='replace')
    report['sensor_packets'] = re.findall(r'Z50_SENSOR_CH8_PACKET[^\n]*',log)
    report['dma_frames'] = re.findall(r'Z50_FRAME_DMA[^\n]*',log)
    report['blocked'] = re.findall(r'Z50_FRAME_BLOCKED[^\n]*',log)
    report['guest_faults'] = guest_fault_evidence(s.out)
    complete = (len(report['dma_frames'])>=2 and report.get('line_count')==report.get('resizer_size',[0,0])[1]
                and ((scene and 'resizer_readback' in report and
                      {x['sha256'] for x in report.get('samples',[])} ==
                      {report['resizer_readback']['sample_sha256']})
                     or (not scene and all(x['nonzero'] for x in report.get('samples',[]))
                         and len({x['sha256'] for x in report.get('samples',[])}) == 2)))
    stalled = bool(report['blocked']) and not report['dma_frames']
    report['device_outcome'] = 'frames_transferred' if complete else 'stalled' if stalled else 'unknown'
    report['passed'] = (report.get('outcome')=='completed' and len(report['sensor_packets'])==6
                        and s.provenance.get('source_matches_build_manifest')
                        and s.provenance.get('binary_matches_build_manifest')
                        and not report['guest_faults']['exceptions'] and (complete or stalled))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--scene',type=Path,help='Pass a photo through the full-size RAW and resizer DMA model')
    p.add_argument('--filter-b',type=lambda x:int(x,0),help='Explicit local QEMU RAM fixture; needs S73-compatible hook')
    a = p.parse_args()
    report = run(a.firmware,a.output.stem,a.filter_b,a.scene)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report.get(k) for k in ('passed','outcome','device_outcome','error','raw_size','resizer_size','line_count')}))
    return int(not report['passed'])


if __name__=='__main__':
    raise SystemExit(main())
