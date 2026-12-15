# SPDX-License-Identifier: GPL-2.0-or-later
"""S111 Ф5a: virtual-camera PTP socket bridge -- protocol and transport
tests against an in-process STUB server (no QEMU boot here, so the suite
stays fast and deterministic).

The full end-to-end (real S70R firmware behind the bridge) is a manual run:
    python emulator/ptp_socket_server.py --port 55451
    python tools/z50_usb/emu_camera.py probe --port 55451
    python tools/z50_usb/z50_debug.py identify --emu 127.0.0.1:55451 --out DIR
Evidence lands in reports/ptp-socket-server.json (booted-session variant).
"""
import json
import socket
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'z50_usb'))

from emu_camera import EmuCamera, OK, OP_UNSUPPORTED, GENERAL_ERROR  # noqa: E402

OK_WORDS = ['0x2001', '0x53373052', '0x0', '0x0', '0x0']


class StubServer(threading.Thread):
    """Serves the documented bridge protocol with canned honest answers."""

    def __init__(self):
        super().__init__(daemon=True)
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(('127.0.0.1', 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.requests = []

    def run(self):
        conn, _ = self.srv.accept()
        with conn:
            f = conn.makefile('rwb', buffering=0)
            while True:
                line = f.readline()
                if not line:
                    break
                req = json.loads(line.decode('utf8'))
                self.requests.append(req)
                if req['op'] == 'device_info':
                    resp = {'model': 'Z 50 (stub)', 'operations': [0x1001, 0x1015,
                                                                   0x9201, 0x94FD]}
                elif req['op'] == 'send' and req['opcode'] == 0x94FD:
                    if (req['params'][0] & 0xffffffff) == 0xFEE1:
                        resp = {'status': 'completed', 'params': OK_WORDS,
                                'code': '0x2001'}
                    else:
                        resp = {'status': 'no_response (service race)',
                                'params': None, 'code': '0x2006'}
                elif req['op'] == 'setting':
                    resp = {'code': '0x2001', 'value': 0, 'status': 'completed'}
                elif req['op'] == 'shutdown':
                    f.write(b'{"ok": true}\n')
                    break
                else:
                    resp = {'error': 'unknown op'}
                f.write((json.dumps(resp) + '\n').encode())
        self.srv.close()


class TBridgeProtocol(unittest.TestCase):
    def setUp(self):
        self.stub = StubServer()
        self.stub.start()

    def tearDown(self):
        try:
            with EmuCamera('127.0.0.1', self.stub.port):
                pass
        except Exception:
            pass
        self.stub.join(timeout=5)

    def test_device_info_shape(self):
        with EmuCamera('127.0.0.1', self.stub.port) as cam:
            info = cam.device_info()
        self.assertIn('Z 50', info['model'])
        self.assertTrue({0x9201, 0x1015}.issubset(set(info['operations'])))

    def test_fee1_maps_to_debugclient_shape(self):
        with EmuCamera('127.0.0.1', self.stub.port) as cam:
            code, params = cam.send(0x94FD, (0xFEE1, 0, 0, 0, 0))
        self.assertEqual(code, OK)
        self.assertEqual(len(params), 5)
        self.assertEqual(params[0], OK)
        self.assertEqual(params[1], 0x53373052)

    def test_service_race_maps_to_general_error(self):
        with EmuCamera('127.0.0.1', self.stub.port) as cam:
            code, params = cam.send(0x94FD, (0xFEE2, 0x20068508, 0x10, 0, 0))
        self.assertEqual(code, GENERAL_ERROR)
        self.assertEqual(params, ())

    def test_unsupported_is_honest(self):
        with EmuCamera('127.0.0.1', self.stub.port) as cam:
            self.assertEqual(cam.send(0x9201, ())[0], OP_UNSUPPORTED)
            data, resp = cam.read(0x94FF, (0xFEE0, 0x10020000, 0x100, 0))
        self.assertEqual(resp[0], OP_UNSUPPORTED)
        self.assertEqual(data, b'')

    def test_property_read_packs_u32(self):
        with EmuCamera('127.0.0.1', self.stub.port) as cam:
            data, resp = cam.read(0x1015, (0x158e,))
        self.assertEqual(resp[0], OK)
        self.assertEqual(int.from_bytes(data, 'little'), 0)

    def test_shutdown_sent_on_exit(self):
        with EmuCamera('127.0.0.1', self.stub.port):
            pass
        self.assertIn('shutdown', [r['op'] for r in self.stub.requests])


if __name__ == '__main__':
    unittest.main()
