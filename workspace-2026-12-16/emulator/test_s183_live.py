# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the interactive launcher's SD ownership without spawning Tk or QEMU."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
import live_camera
import session_z50
import boot_health
import camera_console


class IipLaunchTests(unittest.TestCase):
    def launch(self, experimental, fail=False, stream=False, paced=False, encode=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / 'base.img'
            original.write_bytes(b'base')
            fw = root / 'test.bin'
            fw.write_bytes(b'WI')
            command = ['live_camera.py', '--firmware', str(fw), '--sd-image', str(original), '--ftz']
            if encode:
                command += ['--encode-input', '--frame-video', 'input.mp4']
                paced = True
            elif paced:
                command.append('--paced-ftz')
            if stream:
                command += ['--iip-stream', '--icount-shift', '5']
            else:
                command += ['--iip-row-input'] if experimental else ['--live-view']
            captured = []

            def start(*args, **kwargs):
                card = kwargs['sd_image']
                captured.append(card)
                self.assertEqual(card.read_bytes(), b'base')
                self.assertEqual(kwargs['sd_writable'], experimental)
                env = kwargs['device_env']
                self.assertEqual(env['Z50_LENS_PROFILE'], 'ftz')
                self.assertEqual(env.get('Z50_H264_FLOW'), '1' if paced else None)
                for key in ('Z50_IIP_VIDEO_DMA', 'Z50_H264_X264', 'Z50_H264_SERIAL_BANKS',
                            'Z50_M3_IPCU', 'Z50_AUDIO_FHD60_PACE'):
                    self.assertEqual(env.get(key), '1' if encode else None)
                if encode:
                    self.assertEqual(kwargs['frame_video'], 'input.mp4')
                    self.assertEqual(env['Z50_LV_CPU_SHIFT'], '3')
                self.assertEqual(env.get('Z50_PPC_PREROLL_NS'), '100000000' if paced else None)
                self.assertEqual(env.get('Z50_IIP_FE_SYNC'), '1' if experimental else None)
                self.assertEqual(env.get('Z50_IIP_ROW_INPUT'), '1' if experimental and not stream else None)
                for option in ('Z50_IMP_STREAM', 'Z50_IIP_CH1_LATENCY', 'Z50_IDMAC_ERROR_IRQ',
                               'Z50_EXMCU_RTC', 'Z50_AUDIO_DMA', 'Z50_H264_STREAM', 'Z50_H264_PREVIEW',
                               'Z50_JPEG_MODEL'):
                    self.assertEqual(env.get(option), '1' if stream else None)
                if stream:
                    self.assertEqual(kwargs['icount_shift'], 5)
                    delays = [int(x.split(':')[0]) for x in env['Z50_EXMCU_BOOT_FRAMES'].split(';')]
                    self.assertEqual(delays, [500, 200, 200, 800, 200, 1600, 2600, 3900])
                    self.assertEqual(env['Z50_H264_FPS'], '15')
                if experimental:
                    self.assertNotEqual(card, original)
                    card.write_bytes(b'changed')
                else:
                    self.assertEqual(card, original)
                if fail:
                    raise RuntimeError('simulated boot failure')
                return Mock(out=root, graphics=root)

            window = Mock(stdout=[])
            window.poll.return_value = 0
            with patch.object(sys, 'argv', command), patch.object(live_camera, 'make_output', return_value=root), \
                 patch.object(live_camera.shutil, 'which', return_value=sys.executable), \
                 patch.object(live_camera.subprocess, 'Popen', return_value=window), \
                 patch.object(boot_health, 'calibration_nor', return_value=({},)), \
                 patch.object(session_z50, 'Session', side_effect=start):
                if fail:
                    with self.assertRaisesRegex(RuntimeError, 'simulated boot failure'):
                        live_camera.main()
                else:
                    live_camera.main()
            self.assertEqual(original.read_bytes(), b'base')
            self.assertEqual(len(captured), 1)
            if experimental:
                self.assertFalse(captured[0].exists())

    def test_disposable(self):
        self.launch(True)

    def test_stream(self):
        self.launch(True, stream=True)
        self.launch(True, stream=True, fail=True)

    def test_paced_stream(self):
        self.launch(True, stream=True, paced=True)

    def test_encode_input(self):
        self.launch(True, stream=True, encode=True)

    def test_failure_cleanup(self):
        self.launch(True, fail=True)

    def test_previous_profile(self):
        self.launch(False)


if __name__ == '__main__':
    unittest.main()
