# SPDX-License-Identifier: GPL-3.0-or-later
"""Run an EG logger spawner against the native SMP kernel in full QEMU.

The debugger supplies one descriptor and calls the spawner from a live task.
This bypasses capture initialization; kernel, delays and file APIs are NOT stubbed.
No result from this probe is evidence of sensor frames or movie recording.
"""
import argparse
import json
from pathlib import Path
import struct
import sys
import shutil
import tempfile
import fat_list

from session_z50 import Session
import record_probe
from guest_evidence import guest_fault_evidence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_z50 as b
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB


MALLOC, CACHE_CLEAN, FILE_WRITE = 0x10172348, 0x101db010, 0x102924fa


def cache_contract(hits, manifest):
    """QEMU has no data cache, so check the contract instead of the bytes: every
    card write whose source is the malloc'd log buffer must follow a native clean
    (0x101db010) of the whole buffer. S28 hardware WSC lost its last header word
    without it (SD DMA read RAM while the line was still dirty in L1)."""
    total = manifest.get('log_layout', {}).get('total_bytes')
    buf = next((int(h['r0'], 16) for h in hits if h.get('returned_from') == hex(MALLOC)), None)
    if buf is None or not total:
        return dict(applies=False)
    cleaned, bad = False, []
    for h in hits:
        if h['stage'] != 'payload call':
            continue
        target = int(h['target'], 16)
        r0, r1 = int(h['r0'], 16), int(h['r1'], 16)
        if target == CACHE_CLEAN and r0 <= buf and r0 + r1 >= buf + total:
            cleaned = True
        if target == FILE_WRITE and buf <= r1 < buf + total and not cleaned:
            bad.append(hex(r1))
    return dict(applies=True, buffer=hex(buf), bytes=total, cleaned_before_card_write=cleaned and not bad,
                violation=bool(bad), uncleaned_writes=bad[:8])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--manifest', type=Path)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--seconds', type=float, default=12)
    p.add_argument('--sd-image', type=Path, default=ROOT/'emulator/.local/sd-lab.img')
    p.add_argument('--mounted-sd', action='store_true', help='Enable existing MCU model and write to a new disposable SD copy')
    p.add_argument('--synthetic-pixels', action='store_true', help='Explicit debugger pool+pixel fixture; tests file transport, never sensor/DMA')
    p.add_argument('--repeat', type=int, default=1, help='Sequential spawns to check task deletion/reuse')
    p.add_argument('--require-log', action='store_true', help='Exit nonzero unless a closed WT file and all requested task exits are observed')
    p.add_argument('--mutate-after', type=float, help='S28: after this many seconds rewrite 0x1b slot 1 fixture bytes (pattern B)')
    p.add_argument('--quiet-target', action='append', default=[], help='Do not break on blx to this hex target (frequent loop calls)')
    p.add_argument('--keep-sd', action='store_true', help='Keep the 4 GB disposable SD copy (default: delete after logs are extracted)')
    p.add_argument('--state', choices=('preview-fhd', 'record-4k'), default='preview-fhd',
                   help='Gate context passed in r1 (S29+ spawners, S20-style loggers)')
    p.add_argument('--device-env', action='append', default=[], metavar='Z50_KEY=VALUE')
    p.add_argument('--cache-model', action='store_true', help='enable opt-in C cache/DMA coherency tracker (Z50_CACHE_MODEL=1)')
    a = p.parse_args()
    if a.cache_model and 'Z50_CACHE_MODEL=1' not in a.device_env:
        a.device_env.append('Z50_CACHE_MODEL=1')
    if a.repeat<1:p.error('--repeat must be positive')
    if a.require_log and not a.mounted_sd:p.error('--require-log needs --mounted-sd')
    raw = a.firmware.read_bytes()
    manifest = json.loads((a.manifest or a.firmware.with_suffix('.json')).read_text(encoding='utf-8'))
    if manifest['sha256'] != b.sha(raw):
        raise ValueError('Firmware and manifest SHA mismatch')
    logger = int(manifest['layout']['logger'], 16)
    points = {}
    returns = {}
    entries = []
    quiet = {int(t, 16) & ~1 for t in a.quiet_target}
    ws_layout = manifest.get('log_layout') if manifest.get('step') in ('S28-diag', 'S29-diag') else None
    # S29 reads the gate context: r1 state ([4] != 0 preview branch, [0x491] size), r3 S19 condition.
    with_state = manifest.get('step') in ('S29-diag', 'S30-diag', 'S31-diag', 'S32-diag', 'S33-diag',
                                          'S34-diag', 'S35-diag', 'S36-diag', 'S37-diag', 'S39-diag', 'S41-diag', 'S43-diag',
                                          'S46-diag', 'S47-diag', 'S58-diag')
    synchronous_wd = manifest.get('step') in ('S33-diag', 'S34-diag', 'S35-diag', 'S37-diag', 'S39-diag', 'S41-diag', 'S43-diag',
                                              'S46-diag', 'S47-diag')
    wh_layout = manifest.get('log_layout') if manifest.get('step') == 'S31-diag' else None
    wr_layout = manifest.get('log_layout') if manifest.get('step') == 'S32-diag' else None
    # S31 reads pools in the 0x8xxxxxxx window (mapped by the firmware page tables in QEMU).
    POOL8 = (0x23, 0x88a00000, 0x100000, 4)
    wg_layout = manifest.get('log_layout') if manifest.get('step') == 'S30-diag' else None
    DESC_FIXTURE = 0xdfff0000   # S30 accepts descriptor pointers only in 0xc0000000..0xdfffffc0
    last_movw = last_movt = 0
    # Record caller-side returns, including kernel error codes, without modifying execution.
    for ins in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(raw[logger-b.BASE:logger-b.BASE+manifest['layout']['logger_bytes']], logger):
        if ins.mnemonic == 'movw' and ins.op_str.startswith('ip,'):
            last_movw = int(ins.op_str.split('#')[1], 16)
        if ins.mnemonic == 'movt' and ins.op_str.startswith('ip,'):
            last_movt = int(ins.op_str.split('#')[1], 16)
        if ins.mnemonic == 'blx' and ((last_movt << 16 | last_movw) & ~1) in quiet:
            continue
        if ins.mnemonic == 'blx':
            points[ins.address] = 'payload call'
            points[ins.address + ins.size] = 'payload call returned'
        if ins.mnemonic.startswith('push') and (manifest.get('step') != 'S58-diag' or
                ins.address in (logger, int(manifest['layout']['task'],16))):
            entries.append(ins.address)
            points[ins.address] = 'spawner entry' if len(entries)==1 else 'task entry'
    hits = []
    def capture(r, regs):
        pc = int(regs['r15'], 16)
        h = {k: regs[k] for k in ('r0', 'r1', 'r2', 'r3', 'r12', 'r13', 'r14', 'r15')}
        h['stage'] = points.get(pc, 'task entry')
        target = int(regs['r12'], 16) & ~1
        if h['stage']=='payload call':
            h['target'] = hex(target)
            returns[(pc+2,regs['r13'])] = hex(target)
        if h['stage']=='payload call returned':
            h['returned_from'] = returns.pop((pc,regs['r13']),None)
            if h['returned_from'] is None:
                h['stage']='payload return-site reached without observed call'
        if h['stage']=='payload call' and target == 0x10035fdc:
            h['ctsk'] = r.memory(int(regs['r0'],16),0x38).hex()
        if h['stage']=='payload call' and target == 0x102e3642:
            h['path'] = r.memory(int(regs['r1'],16),32).split(b'\0')[0].decode('ascii','replace')
        hits.append(h)
        return h
    record_probe.POINTS, record_probe.capture = points, capture
    report = dict(firmware=str(a.firmware.resolve()), firmware_sha256=b.sha(raw),
                  fixture='Debugger calls logger with synthetic descriptor from existing task on CPU 02',
                  kernel_stubs=[], file_stubs=[], capture_pipeline_executed=False,
                  movie_written=False, hits=hits)
    report['synthetic_pixels'] = a.synthetic_pixels
    sd = a.sd_image
    before = fat_list.entries(sd)
    if a.mounted_sd:
        with tempfile.NamedTemporaryFile(prefix=a.output.stem+'-', suffix='.img', dir=ROOT/'emulator/.local', delete=False) as f:
            sd = Path(f.name)
        shutil.copyfile(a.sd_image, sd)
    env = {'Z50_EXMCU_TEST_DEVICE':'1','Z50_EXMCU_SYSTEM':'1'} if a.mounted_sd else {}
    env.update(item.split('=', 1) for item in a.device_env)
    s = Session(a.output.stem, firmware=a.firmware, sd_image=sd, sd_writable=a.mounted_sd,
                device_env=env or None)
    report['directory'] = str(s.out)
    report['provenance'] = s.provenance
    try:
        s.run_to(0x100531bc)
        s.run_for(6 if a.mounted_sd else 1)
        report['card_slot_before'] = s.remote.memory(0xc18e70ec,4).hex()
        if a.synthetic_pixels:
            # Addresses are test inputs, never taken to be camera allocation evidence.
            base,slot=0xe1000000,0x200000
            pool=bytearray(0x1450)
            struct.pack_into('<6I',pool,0x1b*0x68,0x20,base,slot*2,slot,0,2)
            sample=bytes(range(256))*256
            if wr_layout:
                # S32 samples a fixed pool list: 0x1b (frame region) and 0x23 (0x8xxxxxxx region).
                bid, b8, s8, n8 = POOL8
                struct.pack_into('<6I',pool,bid*0x68,0x20,b8,s8*n8,s8,0,n8)
                regions=[(base+k*slot,0x40) for k in (0,1)]+[(b8+k*s8,0x40) for k in range(n8)]
            elif wh_layout:
                bid, b8, s8, n8 = POOL8
                struct.pack_into('<6I',pool,bid*0x68,0x20,b8,s8*n8,s8,0,n8)
                regions=[(base+k*slot+o,0x40) for k in (0,1) for o in (0,slot//2)]
                regions+=[(b8+k*s8+o,0x40) for k in range(n8) for o in (0,s8//2)]
            elif wg_layout:
                # In-use descriptors (words 9/10, count 11) pointing at both 0x1b slots.
                struct.pack_into('<3I',pool,0x1b*0x68+36,DESC_FIXTURE,DESC_FIXTURE+0x40,2)
                descs=bytearray(0x80)
                for k in (0,1):
                    struct.pack_into('<H',descs,k*0x40+0x1a,1392)
                    struct.pack_into('<2H',descs,k*0x40+0x1e,1390,928)
                    struct.pack_into('<I',descs,k*0x40+0x2c,base+k*slot)
                record_probe.write(s,DESC_FIXTURE,bytes(descs))
                if s.remote.memory(DESC_FIXTURE,0x80)!=bytes(descs):
                    raise RuntimeError('Descriptor fixture RAM is not writable at %#x' % DESC_FIXTURE)
                regions=[(base+k*slot+o,0x40) for k in (0,1) for o in (0,0x10000)]
            elif ws_layout:
                # Second pool (0x20) for S28 fingerprints; same debugger pattern.
                struct.pack_into('<6I',pool,0x20*0x68,0x23,base+0x800000,slot*2,slot,0,2)
                regions=[(base+k*slot+o,0x40) for k in (0,1) for o in (0x22000,0x110000)]
                regions+=[(base+0x800000+k*slot+o,0x40) for k in (0,1) for o in (0x10000,0xa0000,0x180000)]
                regions+=[(base+k*slot+0xa0000,0x4000) for k in (0,1)]
            else:
                regions=[(base+o,0x10000) for o in (0,slot,0xa0000,slot+0xa0000)]
            record_probe.write(s,0xc1f1dbe4,pool)
            for at,n in regions:
                for chunk in range(0,n,512):
                    record_probe.write(s,at+chunk,sample[chunk:min(n,chunk+512)])
            report['pixel_fixture']={'base':hex(base),'slot':slot,'window_sha256':b.sha(sample),
                                     'source':'debugger-written repeating bytes, no hardware producer'}
        desc = bytearray(0x80)
        struct.pack_into('<I', desc, 0x2c, 0xefc2c000)
        report['spawns'] = []
        args, blob = [('scratch',0)], bytes(desc)
        if with_state:
            state = bytearray(0x500)
            state[0], state[4], state[0x491] = (1, 0, 2) if a.state == 'record-4k' else (1, 1, 1)
            # Scratch payloads are limited to 512 bytes; the state block lives in fixture RAM.
            state_at = 0xe1f00000
            for chunk in range(0, len(state), 256):
                record_probe.write(s, state_at+chunk, bytes(state[chunk:chunk+256]))
            args = [('scratch',0), state_at, 0x1b, 1]
            report['state_fixture'] = f'{state_at:#x}: state[0]=1 movie, [4]/[0x491] = {a.state}; r3=1'
        for iteration in range(a.repeat):
            result, _ = record_probe.call_on(s, '02', logger, args, payload=blob,
                                             seconds=20, observe=tuple(points), capture=capture)
            report['spawns'].append({'iteration':iteration,'return':hex(result)})
            if a.mutate_after and a.synthetic_pixels and (wh_layout or wr_layout):
                record_probe.observe(s, a.mutate_after)
                # Pattern B at the start of slot 2 of the 0x8xxxxxxx pool only.
                bid, b8, s8, n8 = POOL8
                record_probe.write(s, b8+2*s8, bytes(255-x for x in range(64)))
                report.setdefault('mutations',[]).append({'iteration':iteration,'after_s':a.mutate_after,
                                                          'region':f'{bid:#x} slot 2 start {b8+2*s8:#x}'})
                record_probe.observe(s, max(0, a.seconds-a.mutate_after))
            elif a.mutate_after and a.synthetic_pixels and (ws_layout or wg_layout):
                record_probe.observe(s, a.mutate_after)
                # Pattern B in 0x1b slot 1 only: the sampler must see exactly one change there.
                flipped=bytes(255-x for x in range(256))*64
                for o in ((0,) if wg_layout else (0x22000,0x110000,0xa0000)):
                    n=0x4000 if o==0xa0000 else 0x40
                    for chunk in range(0,n,512):
                        record_probe.write(s,0xe1000000+0x200000+o+chunk,flipped[chunk:min(n,chunk+512)])
                report.setdefault('mutations',[]).append({'iteration':iteration,'after_s':a.mutate_after,
                                                          'region':'0x1b slot 1 fingerprints + middle window'})
                record_probe.observe(s, max(0, a.seconds-a.mutate_after))
            else:
                record_probe.observe(s, a.seconds)
        report['outcome'] = 'native_probe_completed'
    except Exception as e:
        report['outcome'] = 'emulation_error'
        report['error'] = str(e)
    finally:
        s.close()
        if a.mounted_sd:
            report['sd_copy'] = str(sd)
            report['files_before'] = before
            report['files_after'] = fat_list.entries(sd)
            report['extracted_logs'] = []
            for e in report['files_after']:
                if e['path'].startswith(('/WK','/WT','/WS','/WG','/WH','/WR','/WD','/W58')) and not e['directory']:
                    data=fat_list.read_file(sd,e['path'])
                    dest=s.out/Path(e['path']).name
                    dest.write_bytes(data)
                    report['extracted_logs'].append(dict(path=str(dest),bytes=len(data),sha256=b.sha(data)))
            # Logs and the FAT listing are already saved; each copy is 4 GB.
            if not a.keep_sd:
                sd.unlink()
                report['sd_copy_deleted'] = True
        report['guest_faults'] = guest_fault_evidence(s.out)
        if report['guest_faults']['exceptions']:
            report['outcome'] = 'emulation_error'
            report.setdefault('error', 'Guest exception observed; see guest_faults')
        report['task_body_observed'] = any(h['stage']=='task entry' for h in hits)
        report['file_open_observed'] = any(h.get('target')=='0x102e3646' for h in hits)
        report['task_entries'] = sum(h['stage']=='task entry' for h in hits)
        report['exit_delete_calls'] = sum(h.get('target')=='0x1005223c' for h in hits)
        wt=[e for e in report.get('extracted_logs',[]) if Path(e['path']).name.startswith('WT')]
        report['closed_wt_log_verified'] = any(e['bytes'] in (6512,530800) for e in wt)
        if a.synthetic_pixels:
            expected=(bytes(range(256))*256)*8
            report['all_pixel_windows_match'] = bool(wt) and all(
                Path(e['path']).read_bytes()[6512:]==expected for e in wt)
        if wr_layout:
            sys.path.insert(0, str(ROOT/'tools'))
            import read_diag_s32
            wr=[e for e in report.get('extracted_logs',[]) if Path(e['path']).name.startswith('WR')]
            report['wr_logs']=[read_diag_s32.decode(Path(e['path']),wr_layout) for e in wr]
            ok=bool(wr) and all(w['status']=='complete' and not w['delay_errors'] for w in report['wr_logs'])
            if a.synthetic_pixels:
                for w in report['wr_logs']:
                    pools={p['id']:p for p in w.get('pools',[])}
                    p8=pools.get(hex(POOL8[0]));p1b=pools.get('0x1b')
                    ok&=bool(p8 and p8['read'] and len(p8['slots'])==min(POOL8[3],4))
                    ok&=bool(p1b and p1b['read'] and p1b['write_samples']==0)
                    if p8:
                        changed=[x['slot'] for x in p8['slots'] if x['writes']]
                        ok&=changed==([2] if a.mutate_after else []) and p8['write_samples']==(1 if a.mutate_after else 0)
            report['closed_wt_log_verified']=ok
            report['all_pixel_windows_match']=ok
        elif wh_layout:
            sys.path.insert(0, str(ROOT/'tools'))
            import read_diag_s31
            wh=[e for e in report.get('extracted_logs',[]) if Path(e['path']).name.startswith('WH')]
            report['wh_logs']=[read_diag_s31.decode(Path(e['path']),wh_layout) for e in wh]
            ok=bool(wh) and all(w['status']=='complete' and not w['delay_errors'] for w in report['wh_logs'])
            if a.synthetic_pixels:
                for w in report['wh_logs']:
                    pools={p['id']:p for p in w.get('pools',[])}
                    p8=pools.get(hex(POOL8[0]));p1b=pools.get('0x1b')
                    ok&=bool(p8 and p8['read'] and len(p8['slots'])==POOL8[3]*2)
                    ok&=bool(p1b and p1b['read'] and len(p1b['slots'])==4 and not p1b['live'])
                    if p8:
                        changed=[(x['slot'],x['where']) for x in p8['slots'] if x['writes']]
                        ok&=changed==([(2,'slot start')] if a.mutate_after else [])
                        ok&=all(x['writes']<=1 for x in p8['slots'])
            report['closed_wt_log_verified']=ok
            report['all_pixel_windows_match']=ok
        elif wg_layout:
            sys.path.insert(0, str(ROOT/'tools'))
            import read_diag_s30
            wg=[e for e in report.get('extracted_logs',[]) if Path(e['path']).name.startswith('WG')]
            report['wg_logs']=[read_diag_s30.decode(Path(e['path']),wg_layout) for e in wg]
            ok=bool(wg) and all(w['status']=='complete' and not w['delay_errors'] for w in report['wg_logs'])
            if a.synthetic_pixels:
                for w in report['wg_logs']:
                    row=next((r for r in w.get('ids',[]) if r['id']=='0x1b'),None)
                    ok&=row is not None and len(row['in_use_snapshots'])==w.get('snapshots')
                    ok&=bool(row) and row['fingerprinted'] and len(row['live_snapshots'])==(1 if a.mutate_after else 0)
                    ok&=w.get('spawn_context',{}).get('size')=='1080p'
            report['closed_wt_log_verified']=ok
            report['all_pixel_windows_match']=ok
        elif ws_layout:
            sys.path.insert(0, str(ROOT/'tools'))
            import read_diag_s28
            ws=[e for e in report.get('extracted_logs',[]) if Path(e['path']).name.startswith('WS')]
            report['ws_logs']=[read_diag_s28.decode(Path(e['path']),ws_layout) for e in ws]
            ok=bool(ws) and all(w['status']=='complete' and not w['index_mismatch'] and not w['delay_errors']
                               for w in report['ws_logs'])
            if a.synthetic_pixels:
                for w in report['ws_logs']:
                    if w.get('status')!='complete':
                        ok=False;continue
                    ch={f['name']:f['changes'] for f in w['fingerprints']}
                    ok&=w['header']['flags']==7
                    expect_slot1=1 if a.mutate_after else 0
                    ok&=all(v==(expect_slot1 if n.startswith('0x1b slot1') else 0) for n,v in ch.items())
                    ok&=all(not f['zero'] for f in w['fingerprints'])
                    ok&=all(x['stride'] is not None for x in w['windows'])
            report['closed_ws_log_verified']=ok
            # S28 opens no WT file; the S27 checks below do not apply.
            report['closed_wt_log_verified']=ok
            report['all_pixel_windows_match']=ok
        report['cache_contract'] = cache_contract(hits, manifest)
        if report['cache_contract'].get('violation'):
            report['closed_wt_log_verified'] = False
        report['required_log_passed'] = (report['outcome']!='emulation_error'
            and report['task_entries']==a.repeat and report['exit_delete_calls']==a.repeat
            and report['closed_wt_log_verified'] and report.get('all_pixel_windows_match',True))
        if manifest.get('step') == 'S58-diag':
            from read_diag_s58 import decode
            decoded=[]
            for e in report.get('extracted_logs',[]):
                if Path(e['path']).name.startswith('W58'):
                    try:
                        result=decode(Path(e['path']).read_bytes())
                        decoded.append({k:result[k] for k in ('complete','bytes','mode','size_code','resource')})
                    except ValueError as exc:
                        decoded.append(dict(complete=False,error=str(exc)))
            report['s58_logs']=decoded
            closes=[h for h in hits if h.get('returned_from')=='0x102e36d2']
            report['required_log_passed']=(report['outcome']!='emulation_error' and bool(decoded)
                and all(r['complete'] and r['mode']==1 for r in decoded)
                and len(closes)>=a.repeat and report['exit_delete_calls']==a.repeat)
        if synchronous_wd:
            # These are synchronous WLD1 loggers, not background WT tasks.
            # A completed native close plus exact FAT bytes is the contract.
            expected_size = 0x570 + 4 * manifest['register_words']
            if manifest.get('sensor_dump'):
                expected_size += 0x200 + 24 * 0x50
            expected_size += manifest.get('blob2', {}).get('bytes', 0)   # S46: sensor setting blocks
            expected_name = 'WD21B.BIN' if a.state == 'record-4k' else 'WDb1B.BIN'
            expected_magic = b'WLD1'
            if manifest.get('journal'):   # S47: raw 4 KiB serial-command journal
                expected_name, expected_size, expected_magic = 'WSN20.BIN', manifest['journal']['bytes'], b'WSN8'
            wd = [e for e in report.get('extracted_logs', [])
                  if Path(e['path']).name.upper() == expected_name.upper()]
            close_returns = [h for h in hits if h.get('returned_from') == '0x102e36d2']
            verified = bool(wd) and all(e['bytes'] == expected_size
                and Path(e['path']).read_bytes()[:4] == expected_magic for e in wd)
            report['synchronous_log'] = dict(expected_name=expected_name, expected_bytes=expected_size,
                                             close_returns=len(close_returns), file_verified=verified)
            report['required_log_passed'] = (report['outcome'] != 'emulation_error'
                                             and verified and len(close_returns) >= a.repeat)
        if report['outcome']=='emulation_error':
            report['logger_outcome']='emulation_error'
        elif synchronous_wd and report['required_log_passed']:
            report['logger_outcome']='synchronous_log_verified'
        elif not report['task_body_observed']:
            report['logger_outcome']='task_not_started'
        elif report.get('extracted_logs'):
            report['logger_outcome']='log_files_written'
        elif not report['file_open_observed']:
            report['logger_outcome']='task_entered_no_file_open'
        else:
            report['logger_outcome']='file_persistence_not_verified'
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({k:report[k] for k in ('outcome','logger_outcome','task_body_observed','file_open_observed','directory')}))
    return 1 if report['outcome']=='emulation_error' else (2 if a.require_log and not report['required_log_passed'] else 0)


if __name__ == '__main__':
    raise SystemExit(main())
