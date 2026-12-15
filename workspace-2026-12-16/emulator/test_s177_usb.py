# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline regression for a real Z50 FTZ recording. Never opens WPD."""
from pathlib import Path
import json
import runpy
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'hardware-evidence/camera/s177-usb'
REC = BASE / 'rec-061525'
sys.path.insert(0, str(ROOT / 'tools/z50_usb'))


def read(folder, name):
    return json.loads((folder / (name + '.json')).read_text(encoding='utf8'))


class Reference(unittest.TestCase):
    def test_card_live_view_matches_usb_before_rec(self):
        folder = BASE.parent / 'LENS177-e2cf8525384b'
        decode = runpy.run_path(str(ROOT.parent / 'mv10/apps/lens177/decode.py'))['decode']
        data = decode((folder / 'LENS177.BIN').read_bytes())
        self.assertEqual(json.loads(json.dumps(data)), read(folder, 'decoded'))
        self.assertEqual(data['available'], {'16a': 64, '16b': 64, 'history': 64})
        for stage in ('before', 'remote'):
            ram = read(REC, stage)['ram']
            for sample in data['samples']:
                self.assertEqual(sample['video'], [720, 404, 1, 4])
                self.assertEqual(sample['clear_points'], 15)
                self.assertEqual(sample['svc15'][:64], ram['0xc18c05f8'])
                self.assertEqual(sample['state'], 9)
                for field, addr in [('capture', '0xc18db25c'), ('ready', '0xc18c0658'),
                                    ('queue', '0xc237f730'), ('lock', '0xc182c8dc')]:
                    self.assertEqual(sample[field], int.from_bytes(bytes.fromhex(ram[addr]), 'little'))

    def test_movie_fnumber(self):
        from z50_record_capture import props
        for row in read(BASE, 'aperture-061849'):
            class Replay:
                def property(self, code):
                    return row[hex(code)]
            result = props(Replay())
            self.assertEqual(result['0xd1a9'], 220)
            self.assertEqual(result['0x5007'], 280)
            self.assertEqual(result['0x5008'], 1800)

    def test_frame_path(self):
        for stage, sizes in [('remote', [0x0578031a, 0]),
                             ('record', [0x0fa008dc, 0x0fa008dc]),
                             ('stopped', [0x0578031a, 0])]:
            frame = read(REC, stage)
            self.assertEqual([int.from_bytes(bytes.fromhex(frame['words'][k])[8:12], 'little')
                              for k in ('0x20380040', '0x203c0040')], sizes)
            self.assertEqual(frame['ram']['0xc18c0658'], '03000000')
            self.assertEqual(frame['ram']['0xc18c05f8'][2:4], '09')
            self.assertEqual(frame['props']['0xd0a4'], 1024 if stage == 'record' else 0)

    def test_file_and_completion(self):
        obj = read(REC, 'object')
        steps = {r['tag']:r['value'] for r in read(REC, 'steps')}
        self.assertEqual(steps['StartMovieRecord'], '0x2001')
        self.assertEqual(steps['EndMovieRecord'][0], '0x2001')
        self.assertIn(['0x4002', obj['handle']], steps['after_events'])
        self.assertIn(['0xc108', '0x0'], steps['after_events'])
        self.assertEqual(sum(n for _, n in obj['atoms']), obj['size'])
        self.assertEqual(obj['NCTG']['0x110829d'], [200,100])
        video = next(x for x in obj['tracks'] if x['type']=='vide')
        self.assertEqual(video['dimensions'], [3840,2160])
        self.assertEqual(video['samples'], 135)
        self.assertAlmostEqual(video['samples']*1001/30000, obj['seconds'])
        self.assertEqual(read(BASE,'session-end')['app_mode_after'], 0)
        self.assertEqual(read(BASE,'session-end')['usb_lv_after'], 0)

    def test_ftz_buffers(self):
        slots = read(BASE, 'lens-slots') + read(BASE, 'lens-iris')
        for packet in slots:
            for side in ('tx','rx0','rx1'):
                if packet[side]['valid']:
                    data = bytes.fromhex(packet[side]['data'])
                    self.assertEqual(data[0], 0x55)
                    self.assertEqual(sum(data) % 256, 0)
        self.assertTrue(any(p['command']=='7600' and p['rx1']['valid'] for p in slots))
        self.assertGreater(len({x[2] for x in read(BASE,'lens-clock')}), 10)


if __name__ == '__main__':
    unittest.main(verbosity=2)
