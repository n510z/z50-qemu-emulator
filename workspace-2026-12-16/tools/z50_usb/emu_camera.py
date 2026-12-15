# SPDX-License-Identifier: GPL-2.0-or-later
"""S111 Ф5a-2: EmuCamera -- a transport for tools/z50_usb DebugClient that
talks to the emulator's virtual-camera PTP endpoint (emulator/ptp_socket_server.py)
instead of a physical camera over WPD.

DebugClient is transport-agnostic (it only duck-types camera.send/read and
camera.device_info), so this class implements exactly that surface:

  send(0x94FD, (sub, p0, p1, p2, p3)) -> (code, (5 response params))
  read(0x1015, (code,))               -> (packed u16/u32 data, (code, ()))
  device_info()                       -> {'model': 'Z 50 ...', 'operations': [...]}

Everything the bridge cannot serve comes back as an honest PTP error
(0xA006 operation-unsupported / 0x2009), never as invented data. The QEMU
side reports its own honest statuses (completed / responded_then_blocked /
no_response service race) in --report.

Usage:
  python tools/z50_usb/z50_debug.py identify --emu 127.0.0.1:55451 --out DIR
  python tools/z50_usb/emu_camera.py probe [--host H] [--port P]
"""
import argparse
import json
import socket
import struct
import sys
from pathlib import Path

OK = 0x2001
OP_UNSUPPORTED = 0x2005
GENERAL_ERROR = 0x2002


class EmuCameraError(RuntimeError):
    pass


class EmuCamera:
    def __init__(self, host='127.0.0.1', port=55451, timeout=600):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.f = self.sock.makefile('rwb', buffering=0)
        self.identity = None

    # -- transport core -----------------------------------------------------
    def _roundtrip(self, request):
        self.f.write((json.dumps(request) + '\n').encode('utf8'))
        line = self.f.readline()
        if not line:
            raise EmuCameraError('bridge closed the connection')
        return json.loads(line.decode('utf8'))

    # -- WpdCamera-compatible surface ----------------------------------------
    def send(self, opcode, params=()):
        opcode = int(opcode)
        if opcode != 0x94FD:
            return OP_UNSUPPORTED, ()
        resp = self._roundtrip({'op': 'send', 'opcode': opcode,
                                'params': [int(p) for p in params]})
        if resp.get('status') == 'unsupported_by_bridge':
            return OP_UNSUPPORTED, ()
        words = resp.get('params') or []
        values = [int(w, 16) for w in words[:5]]
        values += [0] * (5 - len(values))
        # The outer container reached SEND_RESP; the per-command FEE status
        # rides in params[0] (DebugClient._response turns it into PtpError
        # for e.g. ERR_GATE, exactly like the camera).
        if resp.get('status') in ('completed', 'responded_then_blocked') and words:
            return OK, tuple(values)
        return GENERAL_ERROR, ()

    def read(self, opcode, params=()):
        opcode = int(opcode)
        if opcode == 0x1015 and params:
            resp = self._roundtrip({'op': 'setting', 'code': int(params[0])})
            if resp.get('status') != 'completed':
                return b'', (GENERAL_ERROR, ())
            return struct.pack('<I', resp.get('value', 0)), (OK, ())
        if opcode == 0x1001:
            return json.dumps(self.device_info()).encode(), (OK, ())
        # Bulk data phases (0x94FF / GetObject) are not wired through the
        # bridge: honest refusal, never fake bytes.
        return b'', (OP_UNSUPPORTED, ())

    def device_info(self):
        if self.identity is None:
            self.identity = self._roundtrip({'op': 'device_info'})
        return self.identity

    # -- context manager like WpdCamera --------------------------------------
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
        return False

    def close(self):
        try:
            self._roundtrip({'op': 'shutdown'})
        except Exception:
            pass
        try:
            self.f.close()
            self.sock.close()
        except Exception:
            pass


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=55451)
    a = p.parse_args()
    with EmuCamera(a.host, a.port) as cam:
        info = cam.device_info()
        print('device_info:', json.dumps(info))
        code, params = cam.send(0x94FD, (0xFEE1, 0, 0, 0, 0))
        print('FEE1:', hex(code), [hex(x) for x in params])
        data, resp = cam.read(0x1015, (0x158e,))
        print('setting 0x158e:', data.hex(), 'code', hex(resp[0]))
        code, params = cam.send(0x94FD, (0xF02D, 0, 0, 0, 0))
        print('F02D:', hex(code), [hex(x) for x in params])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
