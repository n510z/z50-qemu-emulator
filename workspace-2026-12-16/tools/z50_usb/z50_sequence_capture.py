"""Bounded video measurement, with checked commands and best-effort restoration.

Makes one short movie on the camera. Never flashes or enters photo mode.
The explicit S77 experiment writes only the volatile override area.
Sequential snapshots have per-block timing, not atomic semantics.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import time

from z50_ptp import WpdCamera
from z50_debug import DebugClient, QUICK, IRQ, MMIO_SCAN_RANGES, save_report
from z50_record_capture import events, lv_frame
from z50_firmware_identity import identify as identify_firmware, FILES as FIRMWARE_FILES
from z50_filter_override import arm as arm_filter, RECORD_4K, BASE as FW_BASE
import z50_params
import z50_mmio_scan

ROOT = Path(__file__).resolve().parents[2]
RANGES = QUICK + [('sensor_request',0xc18fae0c,16,'ram'),
                  ('sensor_context',0xc18faf34,48,'ram'),
                  ('imp0_progress',0x20380360,16,'words'),
                  ('imp1_progress',0x203c0360,16,'words')]


# S82 wide IMP journal (tools/build_open_gate_s82.py): 64-byte entries, count at OVR+0x24.
LOG2,LOG2_ENTRY,LOG2_MAX,LOG2_COUNT=0xd0388000,64,256,0x24
EARLY_LOG2_ENTRIES,LATE_LOG2_ENTRIES=96,128
RESTORE_DELAY=3


def log2_ranges(client,limit):
    # Tail of the journal: the newest entries up to the live count (S82c 2026-11-03: preview alone filled 256).
    count=min(struct.unpack_from('<I',client.ram(0xd0396000,0x40),LOG2_COUNT)[0],LOG2_MAX)
    n=max(1,min(count,limit))
    start=max(0,count-n)
    return [('ovr',0xd0396000,0x40,'ram'),('log2',LOG2+start*LOG2_ENTRY,n*LOG2_ENTRY,'ram')]


# MovieRecordApplicationService: 0xc18e70b0 state (1 record, 2 finishing) feeds D0A4 0x400.
MOVIE_STATE=[('movie_app',0xc18e70b0,0x30,'words'),('movie_app2',0xc288ff40,0x30,'words')]
# Stop path before finalization: MOVIE thumbnail job. CaptureService msg 3 -> 0x101491b4 reads job result
# c2380dd8 (job c2380db0 +0x28) and sends MRAP event 0x40 only when it is nonzero.
FRAME_JOURNAL_COUNT,FRAME_JOURNAL_CAP=0xd038c7f0,1280
# A frame leaves CaptureService (c18c0650) only after BACKEND stage queues c233f2a0/2c0/2e0 finish it.
FRAME_PROGRESS=[('capture_state',0xc18c05f8,0x100,'words'),('backend_queues',0xc233f2a0,0x60,'words'),
                ('backend_mailbox',0xc1890920,0x80,'words'),('backend_stage',0xc1890860,0x60,'words'),
                # FrontEnd frame lists: flushed at stop, so only a read during record shows a backlog.
                ('fe_lists',0xc261dd40,0xf0,'words'),('fe_active',0xc25590f4,0x10,'words'),
                ('fe_counters',0xc18db5c0,0x20,'words'),('isp_irq',0x20068200,0x40,'words'),('isp_busy',0x20068140,0x10,'words'),('stats_geometry',0x2006a200,0x180,'words'),('force_eof',0xd038c7e0,0x20,'words'),('sensor_patch',0xd038c8f0,0x40,'words'),('s101_hits',0xd038ca00,0x20,'words')]
CAPTURE_FINISH=FRAME_PROGRESS+[('capture_job',0xc2380d28,0xd8,'words'),('frame_list',0xc233f30c,0x20,'words'),
                               ('scale_job',0xc232cee8,0x28,'words')]


def run_session(camera, folder, size=None, times=(1,3), clock=time.monotonic, sleep=time.sleep, experiment=False, experiment_build='S77', imp_full=False, single=False, b_override=None, params=None, mmio_scan=False, isp_full=False, keep_filter_through_stop=False, force_eof=0, journal_at_stop=False, force_stop=0, rearm_mode=False, rom=None, sensor_patch=(), pokes=(), struct_patch=(), bitrate=None, encoder=None, row5=None):
    client = DebugClient(camera)
    client.ram_via_words = True
    report = dict(schema=2,kind='record_capture',outcome='in_progress',snapshots=[],steps=[],
                  memory_read_only=not experiment,snapshot_atomic=False,recording_verified=False,
                  firmware_written=False,restoration=[],host_started_utc=datetime.now(timezone.utc).isoformat())
    origin = clock()
    original = {}
    movie_attempted = False
    live_attempted = False
    app_changed = False
    size_changed = False
    override_attempted = False
    params_armed = False

    def persist():
        report['transactions'] = client.audit
        save_report(folder/'report.json',report)

    def log(name, **value):
        report['steps'].append(dict(step=name,t_host=round(clock()-origin,6),**value))
        persist()
        print(name, json.dumps(value),flush=True)

    def command(name, opcode, params=(), data=None):
        start = clock()-origin
        response = camera.send(opcode,params) if data is None else camera.write(opcode,params,data)
        log(name,started=start,opcode=hex(opcode),params=list(params),response=hex(response[0]),response_params=list(response[1]))
        if response[0]!=0x2001:
            raise RuntimeError(f'{name}: PTP {response[0]:#x}')

    def properties():
        return {hex(p):client.property(p) for p in (0xd1a6,0xd1a2,0xd0a0,0xd0a4,0xd1f0)}

    def snapshot(stage,ranges=RANGES):
        snap=dict(stage=stage,utc=datetime.now(timezone.utc).isoformat(),started=clock()-origin,
                  properties_before=properties(),blocks={})
        report['snapshots'].append(snap)
        persist()
        for name,address,length,_ in ranges:
            block=dict(address=hex(address),length=length,started=clock()-origin,complete=False)
            snap['blocks'][name]=block
            persist()
            data=b''.join(client.words(address+off) for off in range(0,length,16))[:length]
            if len(data)!=length:raise RuntimeError('Short block')
            path=folder/f'{stage}-{name}.bin'
            with path.open('xb') as f:f.write(data)
            block.update(complete=True,finished=clock()-origin,sha256=hashlib.sha256(data).hexdigest(),
                         words={hex(address+i):hex(int.from_bytes(data[i:i+4],'little')) for i in range(0,length,4)})
            if name=='finish_trace':
                from read_finish_trace import decode
                block['decoded']=decode(data)
            persist()
        snap.update(finished=clock()-origin,properties_after=properties())
        snap['mode_stable']=snap['properties_before']['0xd1a6']==snap['properties_after']['0xd1a6']==1
        if not snap['mode_stable']:raise RuntimeError('Video mode changed during snapshot')
        persist()

    try:
        if experiment_build not in ('S77','S78','S79','S80','S81','S82','S82c','S83','S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96'):
            raise ValueError('Unsupported experimental build')
        if experiment and size != 2 and experiment_build not in ('S93','S96'):
            raise ValueError('S77 b738 experiment requires movie size 2 (4K24)')
        info=camera.device_info()
        if info['model'].replace(' ','')!='Z50':raise RuntimeError('Expected Nikon Z50')
        report['camera']=dict(model=info['model'],version=info['version'])
        report['debugger']=client.probe()
        if report['debugger']['build']!='S70R':raise RuntimeError('Require checked S70R read protocol')
        original=properties()
        report['properties_original']=original
        if original['0xd1a6']!=1 or original['0xd1a2']!=0:
            raise RuntimeError('Require video mode with Live View initially stopped; do not interrupt an existing session')
        report['firmware_identity']=identify_firmware(client)
        expected_build=rom or (experiment_build if experiment else 'S70R')
        if report['firmware_identity']['matches']!=[expected_build]:
            raise RuntimeError(f'Recording requires selected ROM bytes matching {expected_build} only; shared debugger magic is insufficient')
        report['experiment']=f'{experiment_build} b738 volatile override and IRQ log' if experiment else 'baseline'
        log('preflight')
        snapshot('before-start')
        if original['0xd1f0']!=1:
            app_changed=True
            command('application_mode',0x1016,(0xd1f0,),b'\x01')
            if client.property(0xd1f0)!=1:raise RuntimeError('Application mode readback failed')
        first_size=7 if rearm_mode else size
        if first_size is not None and first_size!=original['0xd0a0']:
            size_changed=True
            command('movie_size',0x1016,(0xd0a0,),bytes([first_size]))
            if client.property(0xd0a0)!=first_size:raise RuntimeError('Movie size readback failed')
        live_attempted=True
        command('StartLiveView',0x9201)
        sleep(.5)
        snapshot('preview')
        prohibit=client.property(0xd0a4)
        if prohibit:raise RuntimeError(f'Movie prohibited: {prohibit:#x}')
        if experiment:
            override_attempted=True
            firmware=ROOT/FIRMWARE_FILES[experiment_build]
            if experiment_build in ('S79','S80','S81','S82','S82c','S83','S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96'):
                client.override_word(0,0)
                client.override_word(0x30,0)
            if experiment_build in ('S82','S82c','S83','S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96'):
                # Journal held 'full' while preview runs; released just before StartMovieRecord.
                client.override_word(LOG2_COUNT,LOG2_MAX)
            # S80 control: arm with the record's own b (no-op patch); the gate only opens the snapshots.
            b_value=struct.unpack_from('<H',firmware.read_bytes(),RECORD_4K+0x68-FW_BASE)[0] if experiment_build in ('S80','S82c') or (experiment_build in ('S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96') and not b_override) else (b_override or 738)
            if experiment_build in ('S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96'):
                # S84: live pipeline parameters (T1/T2/size/buffer/ISP row 5) before the b override.
                params_armed=True
                if experiment_build in ('S90','S90-r1','S91-r1','S92','S93','S96'):
                    # Invalidate old breadcrumbs before arming; record tags identify fresh entries.
                    z50_params.fee5(client,0xd038c000,0)
                    for offset in (0,4,12,*[0x2c+16*i for i in range(1,33)]):
                        z50_params.fee5(client,0xd038c500+offset,0)
                if experiment_build in ('S91-r1','S92','S93','S96'):
                    z50_params.fee5(client,FRAME_JOURNAL_COUNT,FRAME_JOURNAL_CAP)
                log('arm_s84_params',**z50_params.arm(client,params))
                if experiment_build in ('S92','S93','S96'):
                    for offset,value in ((0x7e8,0),(0x7e4,0),(0x7e0,force_eof)):z50_params.fee5(client,z50_params.P+offset,value)
                if experiment_build in ('S93','S96'):
                    for offset,value in ((0x7f4,0),(0x7ec,force_stop)):z50_params.fee5(client,z50_params.P+offset,value)
            ovr=arm_filter(client,firmware,b_value)
            if experiment_build=='S81' or (experiment_build in ('S82','S83','S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96') and single):
                # S81: dual decision 0x100ac084 returns single IMP while OVRT and OVR+0x28 == 'SING'.
                client.override_word(0x28,0x474e4953)
                ovr=client.ram(0xd0396000,0x40)
            log(f'arm_{experiment_build.lower()}_b{b_value}',override=ovr.hex(),volatile_ram_only=True)
            if experiment_build=='S96':
                z50_params.fee5(client,z50_params.P+0x900,0)
                for i,(reg,index,value) in enumerate(sensor_patch):
                    z50_params.fee5(client,z50_params.P+0x904+8*i,reg|index<<16)
                    z50_params.fee5(client,z50_params.P+0x908+8*i,value)
                z50_params.fee5(client,z50_params.P+0x8fc,0)
                z50_params.fee5(client,z50_params.P+0x900,len(sensor_patch))
            if rom in ('S103','S104','S105','S106','S107','S108'):
                # Uninitialised P reads 0x55555555: clear every override before the magic takes effect.
                for off in (0x6e0,0xa00,0xa04,0xa10,0xbe8,0xbec,0xbf0,0xbf4,0xbf8,0xbfc):z50_params.fee5(client,z50_params.P+off,0)
            if row5:
                # ISP row 5 lives in RAM: words input W, H, x, y, crop W, H, output W, H.
                for i,value in enumerate(row5):z50_params.fee5(client,z50_params.ISP_ROW5_RAM+4*i,value)
            if rom in ('S105','S106','S107','S108'):
                z50_params.fee5(client,z50_params.P+0xbe0,(encoder or (0,0))[0])
                z50_params.fee5(client,z50_params.P+0xbe4,(encoder or (0,0))[1])
            if rom=='S101':
                for i,(offset,size,value) in enumerate(struct_patch):
                    z50_params.fee5(client,z50_params.P+0xa14+8*i,offset|size<<16)
                    z50_params.fee5(client,z50_params.P+0xa18+8*i,value)
                z50_params.fee5(client,z50_params.P+0xa10,len(struct_patch))
                z50_params.fee5(client,z50_params.P+0xa04,(bitrate or (0,0))[1])
                z50_params.fee5(client,z50_params.P+0xa00,(bitrate or (0,0))[0])
            if rearm_mode:
                # NikonFirmwarePatch d8_hooks: geometry tables changed under a running LV state are not set up again.
                # Enter 4K only after arming, so mode setup runs with the live parameters.
                command('stop_live_view_for_rearm',0x9202)
                sleep(1)
                size_changed=True
                command('movie_size_rearm',0x1016,(0xd0a0,),bytes([size]))
                if client.property(0xd0a0)!=size:raise RuntimeError('Movie size readback failed')
                command('StartLiveView_rearm',0x9201)
                sleep(2)
                snapshot('preview-rearmed',FRAME_PROGRESS)
                prohibit=client.property(0xd0a4)
                if prohibit:raise RuntimeError(f'Movie prohibited after rearm: {prohibit:#x}')
        if experiment and experiment_build in ('S82','S82c','S83','S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96'):
            client.override_word(LOG2_COUNT,0)
            log('release_log2_before_start',volatile_ram_only=True)
        if experiment_build in ('S91-r1','S92','S93','S96') and not journal_at_stop:
            # Hold the frame journal at its cap during preview; release as the last command before start.
            z50_params.fee5(client,FRAME_JOURNAL_COUNT,0)
        movie_attempted=True
        command('StartMovieRecord',0x920a)
        record_origin=clock()
        for at,address,value in pokes:
            # S100: live RAW block writes; the clip itself shows the effect, frame = at * fps.
            sleep(max(0,at-(clock()-record_origin)))
            response=client.camera.send(0x94fd,(0xfee6,address,value,0,0))
            log('poke',at=at,address=hex(address),value=hex(value),response=[hex(x) for x in client._response(response)],t=clock()-record_origin)
            sleep(.4);snapshot(f'poke-{at}',[('raw_block',0x20068500,0x100,'words')])
        if experiment and experiment_build in ('S82','S82c','S83','S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96'):
            # S82: wide journal first (all groups, IMP state registers), sized by the live count.
            sleep(max(0,.5-(clock()-record_origin)))
            if experiment_build in ('S90-r1','S91-r1','S92','S93','S96'):
                # Frames-in-flight trend first: c18c0650 must stay small; a rising count dates the fault.
                snapshot('frames-0',FRAME_PROGRESS)
                sleep(max(0,2.5-(clock()-record_origin)))
                snapshot('frames-1',FRAME_PROGRESS)
                if experiment_build in ('S91-r1','S92','S93','S96') and not journal_at_stop:
                    snapshot('journal',[('frame_journal_head',z50_params.P+0x7f0,16,'words'),('frame_journal',0xd0390000,0x5000,'words')])
            if mmio_scan and not isp_full:
                # S86: block 0x2020 first (it may be all we get before USB drops on a failing width), journal, then the rest.
                client.extra_ranges=MMIO_SCAN_RANGES
                snapshot('mmio',z50_mmio_scan.pipeline_first())
            snapshot('early-log',[('prestart',0xd03960c0,64,'ram')]+log2_ranges(client,8 if isp_full else EARLY_LOG2_ENTRIES))
            if isp_full:
                # S87: whole ISP status + resizer blocks; the second resizer channel 0x20069300 was never compared on full frames.
                snapshot('isp-full',MOVIE_STATE+[('unit3000_list',0xc920b200,0x800,'words'),('imp0_out',0x20380400,0xd0,'words'),('imp1_out',0x203c0400,0xd0,'words'),('ch2',0x20069300,0x100,'words'),('rout',0x20069a00,0x100,'words'),('rs5',0x20069500,0x100,'words'),('rs0',0x20069000,0x300,'words'),('isp',0x20068000,0x400,'words')])
                # S99: same 4632-word span as the S39/S41 stop logs, so stock can be diffed against the full-height chain.
                if rom in ('S99','S100'):snapshot('isp-wide',[('tg',0x20061230,0x60,'words'),('isp_all',0x20068000,0x4000,'words'),('imp0_all',0x20380000,0x400,'words'),('imp1_all',0x203c0000,0x400,'words')])
            if mmio_scan:
                snapshot('mmio-rest',[r for r in z50_mmio_scan.ranges() if r[1]>>16!=0x2020])
        if experiment and experiment_build in ('S79','S80','S81'):
            # S79 camera run 2026-11-03: USB dropped ~2 s after start, before the late IRQ read;
            # read the pre-activation snapshot and IRQ journal first, while PTP still answers.
            sleep(max(0,.3-(clock()-record_origin)))
            early=[('prestart',0xd03960c0,64,'ram'),('irq_log',0xd0396b00,40*16,'ram')]
            if imp_full:
                # Whole IMP register blocks (read on camera before in s70r-4k30-record-full).
                early+=[('imp0',0x20380000,0x400,'words'),('imp1',0x203c0000,0x400,'words')]
            snapshot('early-diag',early)
        for index,when in enumerate(times):
            sleep(max(0,when-(clock()-record_origin)))
            snapshot(f'record-{index}')
            report['snapshots'][-1]['requested_seconds_after_start']=when
            report['snapshots'][-1]['actual_seconds_after_start']=clock()-record_origin
            log('live_view_frame',bytes_or_error=lv_frame(camera,folder/f'live-{index}.jpg'))
        if experiment:
            if experiment_build in ('S82','S82c','S83','S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96'):
                ranges=log2_ranges(client,LATE_LOG2_ENTRIES)+[('release_snapshot',0xd0396100,0xa00,'ram')]
                if experiment_build in ('S84','S85','S86','S87','S88','S89','S90','S90-r1','S91-r1','S92','S93','S96'):
                    ranges=[('params',0xd038c000,0x34,'ram')]+ranges   # magic, flags, buffer, hit counters
            else:
                ranges=IRQ+[('prestart',0xd03960c0,64,'ram')] if experiment_build in ('S79','S80','S81') else IRQ
            snapshot('irq-before-stop',ranges)
            if not keep_filter_through_stop:
                client.override_word(0,0)
                override_attempted=False
                log('disarm_before_stop',volatile_ram_only=True)
            else:
                log('keep_filter_through_stop',volatile_ram_only=True)
        if journal_at_stop:
            z50_params.fee5(client,FRAME_JOURNAL_COUNT,0)
        command('EndMovieRecord',0x920b)
        movie_attempted=False
        report['stop_acknowledged']=True
        persist()
        sleep(2)
        log('events_after',events=events(camera))
        if journal_at_stop:
            snapshot('journal',[('frame_journal_head',z50_params.P+0x7f0,16,'words'),('frame_journal',0xd0390000,0x5000,'words')])
        snapshot('after-stop', ([('finish_trace',0xd038c500,0x230,'words')]+MOVIE_STATE+CAPTURE_FINISH+RANGES) if experiment_build in ('S90','S90-r1','S91-r1','S92','S93','S96') else RANGES+MOVIE_STATE if experiment_build=='S89' else RANGES)
        if experiment_build in ('S90-r1','S91-r1','S92','S93','S96'):
            # A second read separates a slow job from one that never completes.
            sleep(8)
            snapshot('after-stop-late',[('finish_trace',0xd038c500,0x230,'words')]+MOVIE_STATE+CAPTURE_FINISH)
        report['outcome']='captured'
    except Exception as exc:
        report.update(outcome='error',error=repr(exc))
    finally:
        if params_armed:
            try:
                z50_params.disarm(client)
                report['restoration'].append(dict(action='disarm_s84_params',acknowledged=True))
            except Exception as exc:
                report['restoration'].append(dict(action='disarm_s84_params',acknowledged=False,error=repr(exc)))
        if override_attempted:
            try:
                client.override_word(0,0)
                report['restoration'].append(dict(action='disarm_override',acknowledged=True))
            except Exception as exc:
                report['restoration'].append(dict(action='disarm_override',acknowledged=False,error=repr(exc)))
        # A command can fail after taking effect, so attempted starts require cleanup.
        actions=[]
        if movie_attempted:actions.append(('stop_movie',0x920b,(),None))
        if live_attempted:actions.append(('stop_live_view',0x9202,(),None))
        if size_changed:actions.append(('restore_movie_size',0x1016,(0xd0a0,),bytes([original['0xd0a0']])))
        if app_changed:actions.append(('restore_application_mode',0x1016,(0xd1f0,),bytes([original['0xd1f0']])))
        for name,op,params,data in actions:
            # After a cleanup stop the camera is still writing the file; settings refuse 0x200f until then.
            if name.startswith('restore') and any(n=='stop_movie' for n,*_ in actions):sleep(RESTORE_DELAY)
            try:
                command(name,op,params,data)
                report['restoration'].append(dict(action=name,acknowledged=True))
            except Exception as exc:
                report['restoration'].append(dict(action=name,acknowledged=False,error=repr(exc)))
        try:
            report['properties_final']=properties()
            report['settings_restored']=all(report['properties_final'][k]==original[k] for k in ('0xd1a6','0xd1a2','0xd0a0','0xd1f0')) if original else False
        except Exception as exc:
            report['settings_restored']=False
            report['final_properties_error']=repr(exc)
        persist()
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--size',type=int,choices=range(13))
    p.add_argument('--label',required=True)
    p.add_argument('--out',type=Path)
    p.add_argument('--worker',action='store_true')
    group=p.add_mutually_exclusive_group()
    group.add_argument('--experiment-s77-b738',action='store_true',help='One experimental 4K24 trial on S77; may require physical restart')
    group.add_argument('--experiment-s78-b738',action='store_true',help='One experimental 4K24 trial on S78; may require physical restart')
    group.add_argument('--experiment-s79-b738',action='store_true',help='One S79 4K24 trial with pre-activation snapshot; may require physical restart')
    group.add_argument('--experiment-s96',action='store_true',help='S93 plus sensor frame patch table')
    group.add_argument('--experiment-s93',action='store_true',help='S92 plus ISP stop substitute')
    group.add_argument('--experiment-s92',action='store_true',help='S91-r1 plus ISP interrupt journal')
    group.add_argument('--experiment-s91',action='store_true',help='S90-r1 plus per-frame completion journal')
    group.add_argument('--experiment-s90-r1',action='store_true',help='S90 plus encoder drain and semaphore trace')
    group.add_argument('--experiment-s90',action='store_true',help='S89 plus finalization RAM trace')
    group.add_argument('--experiment-s89',action='store_true',help='One S89 4K24 trial: S88 + quarter/eighth buffers')
    group.add_argument('--experiment-s88',action='store_true',help='One S88 4K24 trial: S87 + IMP output rectangle')
    group.add_argument('--experiment-s87',action='store_true',help='One S87 4K24 trial: S86 + unit 0x2020 width record')
    group.add_argument('--experiment-s86',action='store_true',help='One S86 4K24 trial: S85 parameters + MMIO scan of pipeline blocks (--mmio-scan)')
    group.add_argument('--experiment-s85',action='store_true',help='One S85 4K24 trial: S84 live parameters + forced IMP tile count (--tiles)')
    group.add_argument('--experiment-s84',action='store_true',help='One S84 4K24 trial with live parameters from --from IMAGE (+ --width/--stride, --b)')
    group.add_argument('--experiment-s83',action='store_true',help='One S83 4K24 trial: width 3440, live b (--b, default 741), wide IMP journal')
    group.add_argument('--experiment-s82',action='store_true',help='One S82 4K24 trial: width 3446, b=738, wide IMP journal (add --single for one IMP)')
    group.add_argument('--experiment-s82c-control',action='store_true',help='One S82c 4K24 control: width 4000, no-op arm, wide IMP journal')
    group.add_argument('--experiment-s81-single',action='store_true',help='One S81 4K24 trial: width 3446, b=738, forced single IMP; may require physical restart')
    group.add_argument('--experiment-s80-control',action='store_true',help='One S80 4K24 control (width 4000, no-op override) with pre-activation snapshot')
    p.add_argument('--from',dest='params_from',type=Path,help='S84: EG image whose 4K tables are pushed live')
    p.add_argument('--mmio-scan',action='store_true',help='S86: read firmware-written pipeline registers after the journal');p.add_argument('--tiles',type=int);p.add_argument('--buf-width',type=int,help='Buffer/IMP width apart from the resizer width');p.add_argument('--width',type=int);p.add_argument('--stride',type=int)
    p.add_argument('--force-eof',type=lambda v:int(v,0),help='S92: status mask that substitutes ISP frame end while frames are queued')
    p.add_argument('--force-stop',type=lambda v:int(v,0),help='S93: status dispatched after msg 0x4180041')
    p.add_argument('--rearm-mode',action='store_true',help='Arm parameters at 1080p, then enter 4K so mode setup sees them')
    p.add_argument('--sensor-patch',action='append',type=lambda v:tuple(int(x,0) for x in v.split(':')),help='S96: reg:index:value, repeatable; use with --rearm-mode')
    p.add_argument('--poke',action='append',type=lambda v:(float(v.split(':')[0]),*(int(x,0) for x in v.split(':')[1:])),help='S100: seconds:address:value after record start')
    p.add_argument('--struct-patch',action='append',type=lambda v:tuple(int(x,0) for x in v.split(':')),help='S101: offset:size:value of the 0x1011643a struct')
    p.add_argument('--bitrate',type=lambda v:tuple(int(x,0) for x in v.split(':')),help='S101: max:avg bps for 3840 records')
    p.add_argument('--encoder',type=lambda v:tuple(int(x,0) for x in v.split(':')),help='S105: coded width:height')
    p.add_argument('--row5',type=lambda v:tuple(int(x,0) for x in v.split(':')),help='ISP row 5 RAM words')
    p.add_argument('--journal-at-stop',action='store_true',help='S92: start the frame journal right before EndMovieRecord')
    p.add_argument('--t2-width',type=int,help='Bisect: T2 output width apart from T1 (--width)')
    p.add_argument('--rom',help='Plain record on this catalogued build, nothing armed')
    p.add_argument('--stock-size',action='store_true',help='Bisect: keep the S84 stock size table with --from tables')
    p.add_argument('--keep-row5',action='store_true',help='Bisect: ISP row 5 as in the source image')
    p.add_argument('--isp-full',action='store_true',help='S87: read ISP/resizer blocks 0x20068000-0x20069fff after the journal')
    p.add_argument('--keep-filter-through-stop',action='store_true',help='Bisect cleanup ordering: retain filter override until after the stop snapshot')
    p.add_argument('--b',type=int,help='S82/S83: live vertical filter b (S83 default 741)')
    p.add_argument('--single',action='store_true',help='S82 only: also force single IMP (S81 SING flag)')
    p.add_argument('--imp-full',action='store_true',help='S79/S80: also read IMP0/IMP1 0x400 blocks in early-diag')
    a=p.parse_args()
    folder=(a.out or ROOT/'reports/usb-captures'/f'{datetime.now():%Y%m%d-%H%M%S}-{a.label}').resolve()
    if not folder.is_relative_to(ROOT):p.error('Output must stay inside workspace')
    if a.worker:
        with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
            experiment=a.experiment_s77_b738 or a.experiment_s78_b738 or a.experiment_s79_b738 or a.experiment_s80_control or a.experiment_s81_single or a.experiment_s82 or a.experiment_s82c_control or a.experiment_s83 or a.experiment_s84 or a.experiment_s85 or a.experiment_s86 or a.experiment_s87 or a.experiment_s88 or a.experiment_s89 or a.experiment_s96 or a.experiment_s93 or a.experiment_s92 or a.experiment_s91 or a.experiment_s90_r1 or a.experiment_s90
            result=run_session(camera,folder,(a.size if (a.experiment_s93 or a.experiment_s96) and a.size is not None else 2) if experiment else a.size,experiment=experiment,
                               experiment_build='S96' if a.experiment_s96 else 'S93' if a.experiment_s93 else 'S92' if a.experiment_s92 else 'S91-r1' if a.experiment_s91 else 'S90-r1' if a.experiment_s90_r1 else 'S90' if a.experiment_s90 else 'S89' if a.experiment_s89 else 'S88' if a.experiment_s88 else 'S87' if a.experiment_s87 else 'S86' if a.experiment_s86 else 'S85' if a.experiment_s85 else 'S84' if a.experiment_s84 else 'S83' if a.experiment_s83 else 'S82' if a.experiment_s82 else 'S82c' if a.experiment_s82c_control else 'S81' if a.experiment_s81_single else 'S80' if a.experiment_s80_control else 'S79' if a.experiment_s79_b738 else ('S78' if a.experiment_s78_b738 else 'S77'),
                               imp_full=a.imp_full,single=a.single,
                               b_override=a.b or (741 if a.experiment_s83 else None),
                               params=z50_params.parameter_set(a.params_from or z50_params.S84,a.width,a.stride,tiles=a.tiles,buffer_width=a.buf_width,keep_row5=a.keep_row5,size_source=z50_params.S84 if a.stock_size else None,t2_width=a.t2_width) if (a.experiment_s84 or a.experiment_s85 or a.experiment_s86 or a.experiment_s87 or a.experiment_s88 or a.experiment_s89 or a.experiment_s96 or a.experiment_s93 or a.experiment_s92 or a.experiment_s91 or a.experiment_s90_r1 or a.experiment_s90) else None,
                               mmio_scan=a.mmio_scan,isp_full=a.isp_full,keep_filter_through_stop=a.keep_filter_through_stop,force_eof=a.force_eof or 0,journal_at_stop=a.journal_at_stop,force_stop=a.force_stop or 0,rearm_mode=a.rearm_mode,rom=a.rom,sensor_patch=a.sensor_patch or (),pokes=a.poke or (),struct_patch=a.struct_patch or (),bitrate=a.bitrate,encoder=a.encoder,row5=a.row5)
        print(json.dumps(dict(folder=str(folder),outcome=result['outcome'],settings_restored=result['settings_restored'])))
        return int(result['outcome']!='captured' or not result['settings_restored'])
    folder.mkdir(parents=True,exist_ok=False)
    save_report(folder/'report.json',dict(outcome='starting'))
    cmd=[sys.executable,__file__,'--worker','--label',a.label,'--out',str(folder)]
    if a.size is not None:cmd+=['--size',str(a.size)]
    if a.experiment_s77_b738:cmd+=['--experiment-s77-b738']
    if a.experiment_s78_b738:cmd+=['--experiment-s78-b738']
    if a.experiment_s79_b738:cmd+=['--experiment-s79-b738']
    if a.experiment_s80_control:cmd+=['--experiment-s80-control']
    if a.experiment_s81_single:cmd+=['--experiment-s81-single']
    if a.experiment_s82:cmd+=['--experiment-s82']
    if a.experiment_s83:cmd+=['--experiment-s83']
    if a.experiment_s84:cmd+=['--experiment-s84']
    if a.experiment_s85:cmd+=['--experiment-s85']
    if a.experiment_s86:cmd+=['--experiment-s86']
    if a.experiment_s87:cmd+=['--experiment-s87']
    if a.experiment_s88:cmd+=['--experiment-s88']
    if a.experiment_s89:cmd+=['--experiment-s89']
    if a.experiment_s96:cmd+=['--experiment-s96']
    if a.experiment_s93:cmd+=['--experiment-s93']
    if a.experiment_s92:cmd+=['--experiment-s92']
    if a.experiment_s91:cmd+=['--experiment-s91']
    if a.experiment_s90_r1:cmd+=['--experiment-s90-r1']
    if a.experiment_s90:cmd+=['--experiment-s90']
    if a.mmio_scan:cmd+=['--mmio-scan']
    if a.isp_full:cmd+=['--isp-full']
    if a.keep_filter_through_stop:cmd+=['--keep-filter-through-stop']
    if a.force_eof:cmd+=['--force-eof',hex(a.force_eof)]
    if a.force_stop:cmd+=['--force-stop',hex(a.force_stop)]
    if a.rearm_mode:cmd+=['--rearm-mode']
    for e in a.sensor_patch or ():cmd+=['--sensor-patch',':'.join(hex(x) for x in e)]
    for e in a.struct_patch or ():cmd+=['--struct-patch',':'.join(hex(x) for x in e)]
    if a.bitrate:cmd+=['--bitrate',':'.join(hex(x) for x in a.bitrate)]
    if a.encoder:cmd+=['--encoder',':'.join(str(x) for x in a.encoder)]
    if a.row5:cmd+=['--row5',':'.join(str(x) for x in a.row5)]
    for e in a.poke or ():cmd+=['--poke',f'{e[0]}:{e[1]:#x}:{e[2]:#x}']
    if a.journal_at_stop:cmd+=['--journal-at-stop']
    if a.t2_width:cmd+=['--t2-width',str(a.t2_width)]
    if a.rom:cmd+=['--rom',a.rom]
    if a.stock_size:cmd+=['--stock-size']
    if a.keep_row5:cmd+=['--keep-row5']
    if a.tiles:cmd+=['--tiles',str(a.tiles)]
    if a.params_from:cmd+=['--from',str(a.params_from)]
    if a.width:cmd+=['--width',str(a.width)]
    if a.buf_width:cmd+=['--buf-width',str(a.buf_width)]
    if a.stride:cmd+=['--stride',str(a.stride)]
    if a.b:cmd+=['--b',str(a.b)]
    if a.experiment_s82c_control:cmd+=['--experiment-s82c-control']
    if a.single:cmd+=['--single']
    if a.imp_full:cmd+=['--imp-full']
    child=subprocess.Popen(cmd,creationflags=subprocess.CREATE_NO_WINDOW if sys.platform=='win32' else 0)
    try:return child.wait(timeout=230)
    except subprocess.TimeoutExpired:
        child.kill();child.wait()
        report=json.loads((folder/'report.json').read_text(encoding='utf8'))
        report.update(outcome='timeout',camera_state_after='unknown',automatic_retry=False,
                      operator_action='Check camera recording indicator and stop locally if needed; host timeout cannot guarantee camera stop')
        save_report(folder/'report.json',report)
        print(json.dumps(dict(outcome='timeout',folder=str(folder))))
        return 2


if __name__=='__main__':raise SystemExit(main())
