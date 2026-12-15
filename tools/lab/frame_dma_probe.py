# SPDX-License-Identifier: GPL-2.0-or-later
"""Full QEMU device integration via real C2.60 memcpy and ch8 FIFO filler.

Explicit saved-stack call/descriptor/cadence fixtures. This checks sensor
packet -> timed RAW DMA -> resizer DMA, never claims autonomous live view.
No guest firmware bytes or service-state variables are edited.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from session_z50 import Session
from record_probe import call_on, write
from guest_evidence import guest_fault_evidence
from tg_register_probe import native_read


def run(firmware, prefix):
    s = Session(prefix, firmware=firmware, device_env={
        'Z50_SENSOR_MODEL':'1', 'Z50_FRAME_MODEL':'1', 'Z50_RESIZER_MODEL':'1',
        'Z50_FRAME_PERIOD_NS':'33366667', 'Z50_CAPTURE_OBSERVE':'1'})
    report = dict(provenance=s.provenance, directory=str(s.out), passed=False,
                  fixtures=['saved-stack native calls', '1866x12 identity-filter descriptors',
                            'ch8 transaction', 'explicit 33366667 ns cadence', 'IRQ masks disabled'],
                  live_view_verified=False, recording_verified=False)
    try:
        s.run_to(0x100531bc)
        s.run_for(1)
        def reg(address, value):
            call_on(s, '02', 0x10172fb0, [address, ('scratch',0), 4],
                    payload=value.to_bytes(4,'little'), seconds=20)
        # Enter the actual serial controller, not the sensor parser directly.
        reg(0x2c0a083c, 1)
        ctx, buf = 0xd0390000, 0xd0390100
        blob = bytearray(0x40)
        for off, val in ((0x1c,0x2c0a0800),(0x20,16),(0x28,buf),(0x2c,24)):
            blob[off:off+4] = val.to_bytes(4,'little')
        packet = bytearray([0x81,0,0]+[0]*21)
        packet[15:17] = (12).to_bytes(2,'little')
        write(s, ctx, blob)
        write(s, buf, b''.join(x.to_bytes(2,'little') for x in packet))
        call_on(s,'02',0x1006990c,[ctx],seconds=20)
        s.run_for(.1)
        sent = int.from_bytes(s.remote.memory(ctx+0x30,4),'little')
        report['first_fifo_chunk'] = sent
        for i in range(sent):
            native_read(s,0x2c0a0804,4)
        call_on(s,'02',0x1006990c,[ctx],seconds=20)
        s.run_for(.1)
        for _ in range(24-sent):
            native_read(s,0x2c0a0804,4)
        # Native 1018bb82 establishes 0x82 + address, discard three RX words.
        # Exercise it through the real FIFO in two chunks, ending with the
        # physical sensor CS pin (native GPIO resource 0x1a).
        reg(0x04282004,0x08000000)
        request = bytes([0x82,0,0]+[0]*21)
        write(s,ctx,blob)
        write(s,buf,b''.join(x.to_bytes(2,'little') for x in request))
        received = bytearray()
        while len(received) < len(request):
            call_on(s,'02',0x1006990c,[ctx],seconds=20)
            s.run_for(.03)
            total = int.from_bytes(s.remote.memory(ctx+0x30,4),'little')
            if total <= len(received):
                raise RuntimeError('Sensor read FIFO did not advance')
            for _ in range(total-len(received)):
                received.append(int.from_bytes(native_read(s,0x2c0a0804,4),'little') & 255)
        reg(0x04282004,0x08000800)
        report['sensor_readback'] = dict(payload=received[3:].hex(), expected=packet[3:].hex(),
                                         equal=received[3:]==packet[3:])
        # No registered capture pipeline exists in this isolated transaction.
        # Observe completion status without waking unrelated firmware workers.
        for address in (0x20060034,0x20060040,0x2006004c,
                        *(0x20068200+0x20*i for i in range(8))):
            reg(address,0)
        regs = {0x2006123c:12, 0x20068508:0, 0x2006850c:(12<<16)|1866,
                0x20069808:2799, 0x2006983c:0,
                0x20069a08:2799, 0x20069a3c:0,
                0x20069d00:12<<16, 0x20069e78:12<<16,
                0x20069e70:(1866<<16)|1866, 0x20069ed4:12,
                0x20069ee8:1, 0x20069eec:(333<<16)|2,
                0x20069e84:1, 0x20069eac:1, 0x20069e94:128, 0x20069ebc:128}
        for i in range(8):
            regs[0x20069850+4*i] = 0x82800000+0x10000*i
            regs[0x20069a50+4*i] = 0x82900000+0x10000*i
        for address, value in regs.items():
            reg(address,value)
        reg(0x20060004,3)
        reg(0x20068004,0x600)
        reg(0x20068008,0x600)
        reg(0x20068010,0x600)
        reg(0x20060010,1)
        s.run_for(.3)
        reg(0x20068014,0x600)
        before = (s.out/'devices.log').read_text(errors='replace').count('Z50_FRAME_DMA ')
        s.run_for(.1)
        after = (s.out/'devices.log').read_text(errors='replace').count('Z50_FRAME_DMA ')
        report['frames_after_stop'] = [before,after]
        report['slots'] = []
        for i in range(4):
            raw = s.remote.memory(0x82800000+i*0x10000,33588)
            out = s.remote.memory(0x82900000+i*0x10000,33588)
            report['slots'].append(dict(slot=i, equal=raw==out, nonzero=any(raw),
                                       sha256=hashlib.sha256(out).hexdigest()))
        report['line_count'] = int.from_bytes(native_read(s,0x20069548,4),'little')
        report['outcome'] = 'completed'
    except Exception as exc:
        report.update(outcome='emulation_error',error=repr(exc))
    finally:
        s.close()
    log = (s.out/'devices.log').read_text(errors='replace')
    report['sensor_packets'] = log.count('Z50_SENSOR_CH8_PACKET ')
    report['dma_frames'] = log.count('Z50_FRAME_DMA ')
    report['blocked'] = re.findall(r'Z50_FRAME_BLOCKED[^\n]*',log)
    report['guest_faults'] = guest_fault_evidence(s.out)
    report['passed'] = (report.get('outcome')=='completed' and report['sensor_packets']==1
                       and s.provenance.get('source_matches_build_manifest')
                       and s.provenance.get('binary_matches_build_manifest')
                       and report['dma_frames']>=4 and report['line_count']==12
                       and report['sensor_readback']['equal']
                       and all(r['equal'] and r['nonzero'] for r in report['slots'])
                       and len({r['sha256'] for r in report['slots']})==4
                       and before==after and not report['guest_faults']['exceptions'])
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a = p.parse_args()
    report = run(a.firmware,a.output.stem)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report.get(k) for k in ('passed','outcome','error','dma_frames','sensor_packets')}))
    return int(not report['passed'])


if __name__=='__main__':
    raise SystemExit(main())
