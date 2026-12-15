# SPDX-License-Identifier: GPL-3.0-or-later
"""Regressions anchored to firmware branches and reported hardware failures."""
import binascii
from pathlib import Path
import struct
import tempfile
import unittest
from recording_lab import RecordingLab, ROOT, load_image, PROPERTY, quality_contract
from create_sd import create, SECTOR, START, TOTAL
from boot_z50 import resolve_image, sd_arguments
import sensor_source


class NativeRecordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = {s: load_image(ROOT/f'output/install-safe/EG1630{s}.BIN')
                      for s in ('S0','S1','S4','S5','S7','S8','S9')}

    def test_actual_start_boundaries(self):
        for name, upper in [('S0',1799000),('S5',7500000)]:
            lab = RecordingLab(self.images[name])
            for ms, verdict in [(0,'rejected'),(999,'rejected'),(1000,'gate_passed'),
                                (upper,'gate_passed'),(upper+1,'rejected'),(0xffffffff,'rejected')]:
                with self.subTest(name=name, ms=ms):
                    got = lab.start_gate(ms,(0,2,0))
                    self.assertEqual(got['status'],verdict)
                    self.assertIsNone(got['recording_started'])

    def test_historical_failure_and_small_card_exception(self):
        for name in ('S1','S4'):
            lab = RecordingLab(self.images[name])
            full = lab.run(free_bytes=256*1024**3)
            small = lab.run(free_bytes=1024**3)
            self.assertEqual(full['verdict'],'native_start_rejected')
            self.assertEqual(full['start']['reasons'][0]['pc'],'0x1026cbe6')
            self.assertEqual(small['verdict'],'unknown_after_start_gate')
            self.assertLess(small['recordable_ms'],1799000)

    def test_no_card_and_full_card(self):
        lab = RecordingLab(self.images['S5'])
        for kwargs in ({'card_present':False},{'free_bytes':0}):
            r=lab.run(**kwargs)
            self.assertEqual(r['recordable_ms'],0)
            self.assertEqual(r['verdict'],'native_start_rejected')

    def test_quality_chain_distinguishes_s7_s8_s9(self):
        for name, quality, rates in [('S7',1,[144,120]),('S8',0,[144,120]),('S9',0,[180,150])]:
            lab=RecordingLab(self.images[name])
            r=lab.run(requested=0)
            self.assertEqual(r['native_mode'][2],quality)
            self.assertEqual(r['bitrate_max_average_mbps'],rates)
            self.assertEqual(r['encoder_max_average_mbps'],rates)
            self.assertEqual(r['verdict'],'unknown_after_start_gate')
            self.assertIsNone(r['recording_started'])
            self.assertFalse(r['movie_written'])

    def test_quality_contract_4k_vs_1080p(self):
        # S7 copies the 1080p NORMAL mechanism (config byte 12); S8 keeps 4K
        # native high, so only the row bitrate differs after the recorder.
        modes = ('4k30','1080p30')
        for name, same, config in [('S7',True,[12]),('S8',False,[])]:
            lab = RecordingLab(self.images[name])
            cases = [lab.run(m,q) for m in modes for q in (1,0)]
            got = quality_contract(cases)
            with self.subTest(name=name):
                self.assertEqual(got['1080p30']['config_bytes'],[12])
                self.assertEqual(got['4k30']['config_bytes'],config)
                self.assertIs(got['4k30']['same_as_1080p'],same)
                self.assertEqual(got['4k30']['mbps_normal'],[144,120])

    def test_s11_keeps_native_4k_quality_property(self):
        # Hardware: S7/S8/S10 put 0x151c=0 in 4K and 4K NORMAL is cancelled.
        # S11 keeps the stock coercion (0x151c=1 in 4K, as stock with menu NORMAL)
        # and takes the lower rate from the menu value 0xb04.
        image = load_image(ROOT/'output/install-safe/EG1630SB.BIN')
        stock = RecordingLab(load_image(ROOT/'firmware/extracted/z50-eg-stock.bin'))
        lab = RecordingLab(image)
        for mode in ('4k30', '4k25', '4k24'):
            for menu, rates in ((1, [180, 150]), (0, [144, 120])):
                with self.subTest(mode=mode, menu=menu):
                    got = lab.run(mode, menu)
                    self.assertEqual(got['effective_property'], 1)
                    self.assertEqual(got['effective_property'], stock.run(mode, menu)['effective_property'])
                    self.assertEqual(got['native_mode'][2], 0)
                    self.assertEqual(got['encoder_max_average_mbps'], rates)
        for mode, menu, rates in (('1080p30', 0, [14, 12]), ('1080p60', 0, [28, 24]), ('1080p30', 1, [48, 40])):
            with self.subTest(mode=mode, menu=menu):
                got = lab.run(mode, menu)
                self.assertEqual(got['effective_property'], menu)
                self.assertEqual(got['encoder_max_average_mbps'], rates)

    def test_s13_early_labels_once(self):
        # Slot buffers allocated: first reader call writes three labels via
        # SET_TEXT, later calls see 'L' and do not call it again.
        from unicorn import UC_HOOK_CODE
        from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_PC, UC_ARM_REG_LR
        lab = RecordingLab(load_image(ROOT/'output/install-safe/EG1630SD.BIN'))
        c, calls = lab.c, []
        buffers = 0xc201f000
        c.map(buffers, 0x200)
        for i, slot in enumerate((0x3a, 0x3b, 0x3c)):
            c.word(0xc201d9c8 + slot * 12 + 4, buffers + i * 0x40)
        def set_text(u, address, size, data):
            text = bytes(u.mem_read(u.reg_read(UC_ARM_REG_R0), 24)).split(b'\0')[0]
            slot = u.reg_read(UC_ARM_REG_R1)
            calls.append((slot, text))
            u.mem_write(0xc201f000 + (slot - 0x3a) * 0x40, text + b'\0')
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        c.u.hook_add(UC_HOOK_CODE, set_text, begin=0x10413658, end=0x10413658)
        first = lab.run('4k30', 2)
        self.assertEqual(first['encoder_max_average_mbps'], [72, 60])
        self.assertEqual(sorted(s for s, _ in calls), [0x3a, 0x3b, 0x3c])
        self.assertIn((0x3c, b'Low 4K72 FHD20/10'), calls)
        before = len(calls)
        self.assertEqual(lab.run('1080p30', 2)['encoder_max_average_mbps'], [10, 8])
        self.assertEqual(len(calls), before)

    def test_s12_low_value_never_reaches_0x151c(self):
        lab = RecordingLab(load_image(ROOT/'output/install-safe/EG1630SC.BIN'))
        expect = {'4k30': {1: [180, 150], 0: [144, 120], 2: [72, 60]},
                  '1080p60': {1: [84, 70], 0: [28, 24], 2: [20, 16]},
                  '1080p30': {1: [48, 40], 0: [14, 12], 2: [10, 8]}}
        for mode, rows in expect.items():
            for menu, rates in rows.items():
                with self.subTest(mode=mode, menu=menu):
                    got = lab.run(mode, menu)
                    self.assertIn(got['effective_property'], (0, 1))
                    if mode.startswith('4k'):
                        self.assertEqual(got['effective_property'], 1)
                    self.assertEqual(got['encoder_max_average_mbps'], rates)
        self.assertEqual(lab.run('1080p120', 2)['encoder_max_average_mbps'], [144, 120])

    def test_s8_selection_does_not_leak(self):
        lab=RecordingLab(self.images['S8'])
        for quality, expected in [(0,120),(1,150),(0,120),(1,150)]:
            self.assertEqual(lab.run(requested=quality)['encoder_max_average_mbps'][1],expected)
        r=lab.run('1080p30',0)
        self.assertEqual(r['native_mode'],[1,2,1])
        self.assertEqual(r['bitrate_max_average_mbps'],[14,12])

    def test_other_start_flags_not_bypassed(self):
        lab=RecordingLab(self.images['S5'])
        for mode, flags, reason in [((0,2,0),{0x64:1,0x69:1},'state_64_and_69'),
                                    ((0,7,0),{},'special_fps_requires_resolution_1'),
                                    ((1,3,0),{0x6a:1},'state_6a_for_this_fps')]:
            r=lab.start_gate(60000,mode,flags)
            self.assertEqual(r['status'],'rejected')
            self.assertIn(reason,[x['reason'] for x in r['reasons']])

    def test_unmodeled_memory_is_error(self):
        lab=RecordingLab(self.images['S8'])
        lab.c.u.mem_unmap(PROPERTY & ~4095,4096)
        self.assertEqual(lab.run()['verdict'],'emulation_error')

    def test_image_guards(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bad.bin'
            bad=bytearray(self.images['S0']);bad[0]^=1
            path.write_bytes(bad)
            with self.assertRaisesRegex(ValueError,'CRC'):load_image(path)
            bad[-2:]=binascii.crc_hqx(bad[:-2],0).to_bytes(2,'big')
            path.write_bytes(bad)
            with self.assertRaisesRegex(ValueError,'layout'):load_image(path)
            path.write_bytes(bad[:100])
            with self.assertRaises(ValueError):load_image(path)

    def test_qemu_catalog_supports_ladder_and_custom(self):
        for name in ('s0','s5','s8','s9'):
            path,digest,length=resolve_image(name)
            self.assertEqual((path,digest,length),resolve_image(firmware=path))


class SdImageTests(unittest.TestCase):
    def test_fat32_geometry_backup_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'card.img'
            report=create(path)
            self.assertEqual(path.stat().st_size,TOTAL*SECTOR)
            with path.open('rb') as f:
                mbr=f.read(SECTOR)
                self.assertEqual(mbr[510:],b'\x55\xaa')
                self.assertEqual(struct.unpack_from('<II',mbr,454),(START,TOTAL-START))
                f.seek(START*SECTOR);boot=f.read(SECTOR)
                f.seek((START+6)*SECTOR);self.assertEqual(boot,f.read(SECTOR))
                self.assertEqual(boot[82:90],b'FAT32   ')
                self.assertGreaterEqual(report['clusters'],65525)
                self.assertGreaterEqual(report['fat_sectors']*SECTOR//4,report['clusters']+2)
            self.assertIn('snapshot=on',sd_arguments(path)[1])
            with self.assertRaises(FileExistsError):create(path)


class SensorSourceTests(unittest.TestCase):
    def test_raw_contract_does_not_invent_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'sensor.raw'
            report=sensor_source.create(path)
            self.assertEqual(path.stat().st_size,5568*932)
            self.assertFalse(report['z50_validated'])
            env={}
            sensor_source.configure(env,path)
            self.assertEqual(env['Z50_TG_PERIODIC_TEST'],'1')
            self.assertNotIn('Z50_ISP_BOUNDARY_TEST',env)
            with self.assertRaises(FileExistsError):sensor_source.create(path)
            path.write_bytes(b'bad')
            with self.assertRaises(ValueError):sensor_source.configure({},path)

    def test_loaded_source_is_not_a_delivered_frame(self):
        self.assertEqual(sensor_source.evidence('Z50_TG_PERIODIC_TEST_SOURCE') ['raw_transfers'],0)
        self.assertEqual(sensor_source.evidence('Z50_RAW_NATIVE0_STREAM seq=1\n')['raw_transfers'],1)


if __name__=='__main__':unittest.main(verbosity=2)
