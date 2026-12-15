# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from blind_check_lab import ROOT, BASE, patch_image
from pipeline_v9 import inspect_firmware, raster_contracts


class PipelineV9Tests(unittest.TestCase):
    def test_extent_contracts_have_no_mode_or_build_heuristics(self):
        self.assertEqual(raster_contracts([100,80],[96,76],[2,2],[94,74]), [])
        hazards = raster_contracts([90,80],[96,76],[2,2],[94,74])
        self.assertEqual([h['code'] for h in hazards],
                         ['consumer_exceeds_producer','crop_exceeds_producer'])
        self.assertTrue(all(h['axis']=='x' for h in hazards))

    def test_native_sensor_hook_and_horizontal_consumer_contract(self):
        a = (ROOT/'output/open-gate-s54/EG1630TR.BIN').read_bytes()
        b = (ROOT/'output/open-gate-s62/EG1630TZ.BIN').read_bytes()
        base, changed = inspect_firmware(a), inspect_firmware(b)
        self.assertEqual((base['sensor_window_y0'], base['sensor_window_rows']), (32,3728))
        self.assertEqual(base['producer_size'], [4000,2268])
        self.assertEqual(base['contracts'], [])
        self.assertEqual(changed['producer_size'], [3446,2268])
        self.assertTrue(any(c['code']=='consumer_exceeds_producer' and c['axis']=='x'
                            for c in changed['contracts']))
        self.assertEqual(changed['recording_outcome'], 'unknown')
        self.assertEqual(changed['isp_failure'], 3)
        self.assertEqual(changed['resizer_buffer']['size'], [4000,2268])
        self.assertEqual(changed['resizer_buffer']['stride'], 6000)
        self.assertTrue(any(c['code']=='resizer_descriptor_mismatch' for c in changed['contracts']))
        # Counterfactual changes ONLY the uploaded coefficient cycle span.
        # The structural filter failure clears; TZ v10 adds the honest
        # (out_w=3446, b=492) refusal (isp_failure 5, camera S63..S72),
        # so the frame still does not pass and the buffer mismatch stays.
        tail_fixed = inspect_firmware(patch_image(b, [(0x1136d14c+0x176-BASE, b'\x0d')]))
        self.assertEqual(tail_fixed['isp_failure'], 5)
        self.assertTrue(any(c['code']=='width_b_pair_refused' for c in tail_fixed['contracts']))
        self.assertTrue(any(c['code']=='resizer_descriptor_mismatch' for c in tail_fixed['contracts']))
        # Counterfactual: restore only the T1/T2 records in memory. No filename
        # or label enters inspect_firmware; native MMIO restores width 4000.
        edits = [(address-BASE, a[address-BASE:address-BASE+length])
                 for address, length in ((0x1136d14c,0x178),(0x1136e0c8,0x94))]
        reverted = inspect_firmware(patch_image(b, edits))
        self.assertEqual(reverted['producer_size'], base['producer_size'])
        self.assertEqual(reverted['contracts'], [])

    def test_native_new_buffer_geometry_is_independent_of_filter_cycle(self):
        # S66..S68 fix the structural filter cycle but keep the unproven
        # (3446, 492) pair, so the resizer refuses the frame (camera: the
        # 8-line stall). S70R is the camera-verified acceptance reference.
        r70r = inspect_firmware((ROOT/'output/usb-debug-s70r/EG1630UC.BIN').read_bytes())
        self.assertEqual(r70r['isp_failure'], 0)
        for number, width, stride in ((66,4000,6000),(67,3446,5184),(68,3446,5184)):
            r = inspect_firmware(next((ROOT/f'output/open-gate-s{number}').glob('*.BIN')).read_bytes())
            self.assertEqual(r['isp_failure'], 5, number)
            self.assertTrue(any(c['code']=='width_b_pair_refused' for c in r['contracts']), number)
            self.assertEqual(r['resizer_buffer']['size'], [width,2268])
            self.assertEqual(r['resizer_buffer']['stride'], stride)
            self.assertEqual(r['resizer_buffer']['frame_bytes'], (stride*2268+511)&~511)
            self.assertEqual(r['recording_outcome'], 'unknown')

    def test_native_window_override_is_not_a_name_lookup(self):
        # Modify the actual hook immediate by using another real EG input.
        # The C sensor receives exactly what native 1006990c writes.
        paths = list((ROOT/'output/open-gate-s49').glob('*.BIN'))
        r = inspect_firmware(paths[0].read_bytes())
        self.assertEqual((r['sensor_window_y0'],r['sensor_window_rows']), (31,3728))
        self.assertFalse(r['recording_verified'])

    def test_unmodeled_fhd_path_is_unknown_not_a_success(self):
        r = inspect_firmware((ROOT/'output/install-safe/EG1630SD.BIN').read_bytes(), 'fhd_record')
        self.assertEqual(r['prediction'], 'unknown')
        self.assertEqual(r['recording_outcome'], 'unknown')
        self.assertTrue(any(c['severity']=='unknown' for c in r['contracts']))

    def test_split_stage_open_gate_clean_vs_s115_s118_hang_class(self):
        # Camera-verified split-stage Open Gate builds (S94, S114-r1) keep
        # T2 +0x1a == 4000 so ISP bit 6 fires; S115..S118 narrowed T2 +0x1a
        # to 3248 and hung on camera requiring battery pull.
        for rel in ('output/open-gate-s94/EG1630V2.BIN',
                    'output/open-gate-s114/EG1630VL.BIN'):
            r = inspect_firmware((ROOT/rel).read_bytes())
            self.assertEqual(r['contracts'], [], rel)
            self.assertEqual(r['prediction'], 'no_stall_in_executed_stages', rel)
        r117 = inspect_firmware((ROOT/'output/open-gate-s117/EG1630VO.BIN').read_bytes())
        codes117 = {c['code'] for c in r117['contracts']}
        self.assertIn('imp_rect_exceeds_frame', codes117)
        self.assertIn('unit_width_mismatch', codes117)
        self.assertIn('isp_bit6_lost_finalize_hang', codes117)
        self.assertEqual(r117['prediction'], 'stall_risk')
        r118 = inspect_firmware((ROOT/'output/open-gate-s118/EG1630VP.BIN').read_bytes())
        codes118 = {c['code'] for c in r118['contracts']}
        self.assertNotIn('imp_rect_exceeds_frame', codes118)
        self.assertNotIn('unit_width_mismatch', codes118)
        self.assertIn('isp_bit6_lost_finalize_hang', codes118)
        self.assertEqual(r118['prediction'], 'stall_risk')
