import struct
"""State restoration and failure paths for camera sequence acquisition, no USB."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/z50_usb'))
import z50_sequence_capture as seq
import z50_firmware_identity as identity


class Camera:
    def __init__(self,fail=None,photo=False):
        self.values={0xd1a6:0 if photo else 1,0xd1a2:0,0xd0a0:5,0xd0a4:0,0xd1f0:0}
        self.calls=[]
        self.fail=fail
    def device_info(self):return dict(model='Z 50',version='test')
    def send(self,op,params=()):
        self.calls.append(op)
        if op==self.fail:return 0x2019,[]
        if op==0x9201:self.values[0xd1a2]=1
        if op==0x9202:self.values[0xd1a2]=0
        return 0x2001,[]
    def write(self,op,params,data):
        self.calls.append((op,params[0]))
        self.values[params[0]]=int.from_bytes(data,'little')
        return 0x2001,[]


class Client:
    def __init__(self,camera):self.camera=camera;self.audit=[]
    def probe(self):return dict(build='S70R')
    def property(self,code):return self.camera.values[code]
    def words(self,address):return bytes(16)
    def override_word(self,offset,value):self.camera.calls.append(('override',offset,value))
    def ram(self,address,length):return bytes(length)


class SequenceTest(unittest.TestCase):
    def run_case(self,camera,fail_read=False):
        with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as folder:
            with patch.object(seq,'DebugClient',Client),patch.object(seq,'identify_firmware',return_value={'matches':['S70R']}),patch.object(seq,'lv_frame',return_value=100),patch.object(seq,'events',return_value=[]):
                if fail_read:
                    with patch.object(Client,'words',side_effect=RuntimeError('read failed')):
                        return seq.run_session(camera,Path(folder),2,times=(0,),sleep=lambda _:None)
                return seq.run_session(camera,Path(folder),2,times=(0,),sleep=lambda _:None)
    def test_success_restores_original_video_properties(self):
        camera=Camera();r=self.run_case(camera)
        self.assertEqual(r['outcome'],'captured',r.get('error'));self.assertTrue(r['settings_restored'])
        self.assertEqual(camera.calls.count(0x920b),1)
        self.assertEqual([s['stage'] for s in r['snapshots']],['before-start','preview','record-0','after-stop'])
        self.assertFalse(r['recording_verified'])
    def test_rejected_start_is_error_and_cleanup_runs(self):
        camera=Camera(fail=0x920a);r=self.run_case(camera)
        self.assertEqual(r['outcome'],'error');self.assertIn(0x920b,camera.calls)
        self.assertTrue(r['settings_restored'])
    def test_rejected_stop_never_claims_capture(self):
        camera=Camera(fail=0x920b);r=self.run_case(camera)
        self.assertEqual(r['outcome'],'error');self.assertFalse(r.get('stop_acknowledged',False))
    def test_photo_never_sends_state_changes(self):
        camera=Camera(photo=True);r=self.run_case(camera)
        self.assertEqual(r['outcome'],'error');self.assertEqual(camera.calls,[])
    def test_failed_initial_read_never_starts_movie(self):
        camera=Camera();r=self.run_case(camera,True)
        self.assertEqual(r['outcome'],'error');self.assertNotIn(0x920a,camera.calls)
    def test_failed_frame_read_stops_owned_recording(self):
        camera=Camera()
        with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as folder:
            with patch.object(seq,'DebugClient',Client),patch.object(seq,'identify_firmware',return_value={'matches':['S70R']}),patch.object(seq,'lv_frame',side_effect=RuntimeError('frame failed')):
                r=seq.run_session(camera,Path(folder),2,times=(0,),sleep=lambda _:None)
        self.assertEqual(r['outcome'],'error');self.assertIn(0x920b,camera.calls)
        self.assertTrue(r['settings_restored'])
    def test_descendant_magic_is_not_baseline_identity(self):
        camera=Camera()
        with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as folder:
            with patch.object(seq,'DebugClient',Client),patch.object(seq,'identify_firmware',return_value={'matches':['S77']}):
                r=seq.run_session(camera,Path(folder),sleep=lambda _:None)
        self.assertEqual(r['outcome'],'error');self.assertEqual(camera.calls,[])

    def experiment_case(self,camera,arm_error=False,read_error=False,size=2,build='S77',imp_full=False,single=False,b_override=None,params=None,mmio_scan=False,keep_filter_through_stop=False):
        def arm(client,*args):
            client.camera.calls.append(('arm_b',args[-1]))
            client.override_word(0,0x5452564f)
            if arm_error:raise RuntimeError('partial arm failure')
            return bytes(64)
        def words(client,address):
            if read_error and address==0xd0396000 and 0x920a in client.camera.calls:raise RuntimeError('IRQ read failed')
            client.camera.calls.append(('read',address))
            return bytes(16)
        with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as folder:
            with patch.object(seq,'DebugClient',Client),patch.object(seq,'identify_firmware',return_value={'matches':[build]}),patch.object(seq,'arm_filter',side_effect=arm),patch.object(Client,'words',words),patch.object(seq,'lv_frame',return_value=100),patch.object(seq,'events',return_value=[]):
                return seq.run_session(camera,Path(folder),size,times=(0,),sleep=lambda _:None,experiment=True,experiment_build=build,imp_full=imp_full,single=single,b_override=b_override,params=params,mmio_scan=mmio_scan,keep_filter_through_stop=keep_filter_through_stop)

    def test_s90_invalidates_old_trace_and_reads_finish_first(self):
        import z50_params
        for build in ('S90','S90-r1'):
            camera=Camera();writes=[]
            with patch.object(seq.z50_params,'arm',return_value={}),patch.object(seq.z50_params,'disarm'),patch.object(seq.z50_params,'fee5',side_effect=lambda c,a,v:writes.append((a,v))):
                r=self.experiment_case(camera,build=build,params=z50_params.parameter_set(z50_params.S84))
            self.assertEqual(r['outcome'],'captured',r.get('error'))
            self.assertEqual(writes[0],(z50_params.P,0))
            self.assertIn((0xd038c500,0),writes)
            self.assertIn((0xd038c500+0x2c+32*16,0),writes)
            snap=next(s for s in r['snapshots'] if s['stage']=='after-stop')
            self.assertEqual(list(snap['blocks'])[0],'finish_trace')
            self.assertEqual(snap['blocks']['finish_trace']['length'],0x230)

    def test_filter_retention_is_only_until_stop_snapshot(self):
        camera=Camera()
        r=self.experiment_case(camera,keep_filter_through_stop=True)
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        self.assertGreater(camera.calls.index(('override',0,0)),camera.calls.index(0x920b))
        self.assertTrue(r['settings_restored'])

    def test_s80_control_arms_native_b_and_reads_early(self):
        camera=Camera();r=self.experiment_case(camera,build='S80')
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        self.assertEqual([c for c in camera.calls if isinstance(c,tuple) and c[0]=='arm_b'],[('arm_b',492)])
        stages=[s['stage'] for s in r['snapshots']]
        self.assertLess(stages.index('early-diag'),stages.index('record-0'))

    def test_s80_imp_full_reads_both_blocks_after_prestart(self):
        camera=Camera();r=self.experiment_case(camera,build='S80',imp_full=True)
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        early=next(s for s in r['snapshots'] if s['stage']=='early-diag')
        self.assertEqual(list(early['blocks']),['prestart','irq_log','imp0','imp1'])
        self.assertTrue(all(b['complete'] for b in early['blocks'].values()))

    def test_s81_sets_single_flag_after_arm_and_before_start(self):
        camera=Camera();r=self.experiment_case(camera,build='S81')
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        calls=camera.calls
        sing=calls.index(('override',0x28,0x474e4953))
        self.assertLess(calls.index(('arm_b',738)),sing)
        self.assertLess(sing,calls.index(0x920a))

    def test_s82_clears_count_reads_journal_first(self):
        for build,b_value,single in (('S82',738,False),('S82',738,True),('S82c',492,False)):
            with self.subTest(build=build,single=single):
                camera=Camera();r=self.experiment_case(camera,build=build,single=single)
                self.assertEqual(r['outcome'],'captured',r.get('error'))
                calls=camera.calls
                self.assertLess(calls.index(('override',0x24,256)),calls.index(('arm_b',b_value)))
                release=calls.index(('override',0x24,0))
                self.assertLess(calls.index(('arm_b',b_value)),release)
                self.assertEqual(release+1,calls.index(0x920a))   # last command before start
                self.assertEqual(('override',0x28,0x474e4953) in calls,single)
                stages=[s['stage'] for s in r['snapshots']]
                self.assertLess(stages.index('early-log'),stages.index('record-0'))
                early=r['snapshots'][stages.index('early-log')]
                self.assertEqual(list(early['blocks']),['prestart','ovr','log2'])
                late=r['snapshots'][stages.index('irq-before-stop')]
                self.assertEqual(list(late['blocks']),['ovr','log2','release_snapshot'])

    def test_s83_uses_live_b_and_wide_journal(self):
        camera=Camera();r=self.experiment_case(camera,build='S83',b_override=741)
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        self.assertIn(('arm_b',741),camera.calls)
        self.assertEqual(camera.calls.index(('override',0x24,0))+1,camera.calls.index(0x920a))
        self.assertIn('early-log',[s['stage'] for s in r['snapshots']])

    def test_s84_pushes_params_before_b_and_disarms(self):
        import z50_params
        ps=z50_params.parameter_set(ROOT/'output/open-gate-s83/EG1630UQ.BIN')
        camera=Camera()
        def arm(client,p):
            client.camera.calls.append(('params',p['width'],p['stride']));return dict(width=p['width'])
        def disarm(client):client.camera.calls.append(('params_disarm',))
        with patch.object(seq.z50_params,'arm',side_effect=arm),patch.object(seq.z50_params,'disarm',side_effect=disarm):
            r=self.experiment_case(camera,build='S84',b_override=741,params=ps)
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        calls=camera.calls
        self.assertLess(calls.index(('params',3440,5168)),calls.index(('arm_b',741)))
        self.assertLess(calls.index(0x920b),calls.index(('params_disarm',)))

    def test_s86_mmio_scan_after_journal(self):
        import z50_mmio_scan,z50_params
        ps=z50_params.parameter_set(z50_params.S84)
        camera=Camera()
        with patch.object(seq.z50_params,'arm',return_value={}),patch.object(seq.z50_params,'disarm'):
            r=self.experiment_case(camera,build='S86',params=ps,mmio_scan=True)
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        stages=[s['stage'] for s in r['snapshots']]
        self.assertEqual(stages.index('mmio')+1,stages.index('early-log'))
        mm=r['snapshots'][stages.index('mmio')]['blocks']
        rest=r['snapshots'][stages.index('mmio-rest')]['blocks']
        self.assertEqual(len(mm)+len(rest),len(z50_mmio_scan.ranges()))
        self.assertTrue(all(int(b['address'],16)>>16==0x2020 for b in mm.values()))
        all_blocks={int(b['address'],16)>>16 for b in list(mm.values())+list(rest.values())}
        self.assertFalse(all_blocks&set(z50_mmio_scan.EXCLUDED))

    def test_s87_unit_record_follows_width(self):
        import z50_params
        ps=z50_params.parameter_set(ROOT/'output/open-gate-s83/EG1630UQ.BIN')
        self.assertEqual(struct.unpack_from('<H',ps['unit'],0x18)[0],3440)
        self.assertEqual(struct.unpack_from('<I',ps['unit'],4)[0],0x1400)
        mem=dict(z50_params.plan(ps))
        self.assertEqual(mem[z50_params.P+0x420+0x18],3440)
        self.assertEqual(mem[z50_params.P+4]&0x20,0x20)

    def test_s88_imp_rect_follows_buffer_width(self):
        import z50_params
        stock=z50_params.parameter_set(z50_params.S84)
        self.assertEqual(stock['imp_rect'],0x0f8c000a)
        ps=z50_params.parameter_set(z50_params.S84,buffer_width=3968,stride=6000)
        mem=dict(z50_params.plan(ps))
        self.assertEqual(mem[z50_params.P+0x34],0x0f6c000a)
        self.assertEqual(mem[z50_params.P+4]&0x40,0x40)

    def test_s89_quarter_widths_follow_resizer(self):
        import z50_params
        self.assertEqual(z50_params.parameter_set(z50_params.S84)['quarter'],1000|500<<16)
        ps=z50_params.parameter_set(z50_params.S84,3968)
        mem=dict(z50_params.plan(ps))
        self.assertEqual(mem[z50_params.P+0x3c],992|496<<16)
        self.assertEqual(mem[z50_params.P+4]&0x80,0x80)

    def test_s85_tiles_in_plan(self):
        import z50_params
        ps=z50_params.parameter_set(ROOT/'output/open-gate-s83/EG1630UQ.BIN',tiles=6)
        mem=dict(z50_params.plan(ps))
        self.assertEqual(mem[z50_params.P+0x28],6|3440<<16)
        self.assertEqual(mem[z50_params.P+4]&0x10,0x10)
        self.assertEqual(dict(z50_params.plan(z50_params.parameter_set(z50_params.S84)))[z50_params.P+4]&0x10,0)

    def test_s84_parameter_plan(self):
        import z50_params
        ps=z50_params.parameter_set(ROOT/'output/open-gate-s83/EG1630UQ.BIN')
        self.assertEqual((ps['width'],ps['stride'],ps['height']),(3440,5168,2268))
        plan=z50_params.plan(ps)
        self.assertEqual(plan[:2],[(z50_params.P,0),(z50_params.P+4,0)])
        self.assertEqual(plan[-1],(z50_params.P,z50_params.P_MAGIC))
        mem=dict(plan)
        t1=b''.join(struct.pack('<I',mem[z50_params.P+0x100+4*i]) for i in range(0x178//4))
        self.assertEqual(t1,ps['t1'])
        self.assertEqual(mem[z50_params.ISP_ROW5_RAM]&0xffff,3440)
        self.assertEqual(mem[z50_params.P+8],5168|3440<<16)
        stock=z50_params.parameter_set(z50_params.S84)
        self.assertEqual((stock['width'],stock['stride']),(4000,6000))

    def test_s78_experiment_is_explicit_and_identified(self):
        r=self.experiment_case(Camera(),build='S78')
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        self.assertTrue(r['experiment'].startswith('S78'))

    def test_s79_resets_prestart_flag_and_collects_block(self):
        camera=Camera();r=self.experiment_case(camera,build='S79')
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        self.assertIn(('override',0x30,0),camera.calls)
        snap=next(s for s in r['snapshots'] if s['stage']=='irq-before-stop')
        self.assertTrue(snap['blocks']['prestart']['complete'])
        stages=[s['stage'] for s in r['snapshots']]
        # Early read must precede the long record snapshots (USB dropped ~2 s in on camera).
        self.assertLess(stages.index('early-diag'),stages.index('record-0'))
        early=r['snapshots'][stages.index('early-diag')]
        self.assertEqual(list(early['blocks']),['prestart','irq_log'])

    def test_experiment_captures_irq_and_disarms_before_stop(self):
        camera=Camera();r=self.experiment_case(camera)
        self.assertEqual(r['outcome'],'captured',r.get('error'))
        self.assertFalse(r['memory_read_only']);self.assertFalse(r['firmware_written'])
        self.assertTrue(r['settings_restored'])
        stages=[s['stage'] for s in r['snapshots']]
        self.assertLess(stages.index('irq-before-stop'),stages.index('after-stop'))
        self.assertLess(camera.calls.index(('override',0,0)),camera.calls.index(0x920b))
        self.assertEqual(camera.calls.count(('override',0,0)),1)

    def test_experiment_failed_arm_disarms_without_starting_movie(self):
        camera=Camera();r=self.experiment_case(camera,arm_error=True)
        self.assertEqual(r['outcome'],'error');self.assertIn(('override',0,0),camera.calls)
        self.assertNotIn(0x920a,camera.calls);self.assertTrue(r['settings_restored'])

    def test_experiment_failed_irq_read_disarms_and_stops(self):
        camera=Camera();r=self.experiment_case(camera,read_error=True)
        self.assertEqual(r['outcome'],'error');self.assertIn(('override',0,0),camera.calls)
        self.assertIn(0x920b,camera.calls);self.assertTrue(r['settings_restored'])

    def test_experiment_rejects_wrong_movie_mode_without_changes(self):
        camera=Camera();r=self.experiment_case(camera,size=5)
        self.assertEqual(r['outcome'],'error');self.assertEqual(camera.calls,[])


class FirmwareIdentityTest(unittest.TestCase):
    def test_all_known_images_are_distinguished(self):
        images,addresses=identity.catalog()
        class Rom:
            def __init__(self,image):self.image=image
            def words(self,address):return self.image[address-identity.BASE:address-identity.BASE+16]
        with patch.object(identity,'catalog',return_value=(images,addresses)):
            for name,image in images.items():
                with self.subTest(name=name):self.assertEqual(identity.identify(Rom(image))['matches'],[name])
    def test_modified_sample_does_not_match(self):
        images,addresses=identity.catalog()
        image=bytearray(images['S77']);image[addresses[0]-identity.BASE]^=0xff
        class Rom:
            def words(self,address):return image[address-identity.BASE:address-identity.BASE+16]
        with patch.object(identity,'catalog',return_value=(images,addresses)):
            self.assertEqual(identity.identify(Rom())['matches'],[])


if __name__=='__main__':unittest.main()
