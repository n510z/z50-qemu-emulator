# SPDX-License-Identifier: GPL-2.0-or-later
"""S111 Ф5a: virtual-camera PTP endpoint -- a TCP bridge over the live S70R
firmware in QEMU (extension of the S110 ptp_virtual_session).

There is no USB device-controller model in this emulator (the DWC3 lead was
refuted: usb30regs/usbssphy strings belong to the Broadcom BCM43455 Wi-Fi
firmware). This bridge is the honest alternative: it drives the REAL PTP
operation-table wrapper (dispatch_fd 0x11e13d20) with wire containers and
captures response parameters at the native SEND_RESP breakpoint -- the same
evidence class as the camera, minus the wire.

Protocol (JSON lines over TCP):
  {"op":"device_info"}                      -> static Z 50 info (ops the bridge really serves)
  {"op":"send","opcode":N,"params":[...]}   -> 0x94FD service commands (FEE0-FEE3, F02D...)
  {"op":"setting","code":N}                 -> native settings read (e.g. 0x158e movie gate)
  {"op":"shutdown"}                         -> close the server

Every send() answer carries "status": completed / responded_then_blocked /
no_response (service race) -- the same honest statuses as the S110 session;
nothing is ever invented. The transport stub (SEND_RESP -> return 0) is a
gdb M-write into the RUNNING image only; the EG file is untouched.
"""
import argparse
import json
import socket
import struct
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'tools'))

from session_z50 import Session          # noqa: E402
import record_probe                       # noqa: E402
import build_usb_debug_s69 as s69         # noqa: E402
import build_usb_debug_s70r as s70        # noqa: E402

SEND_RESP = s69.SEND_RESP
SETTING_GET = s69.SETTING_GET
REQ_BUF = 0xd0395200
CTX = 0

DEVICE_INFO = {
    'model': 'Z 50 (emulator bridge)',
    'device_version': 'C2.60-virtual',
    'operations': [0x1001, 0x1015, 0x9201, 0x94FD, 0x94FE, 0x94FF],
    'source': 'emulator bridge; not a USB enumeration',
}


def container(sub, params):
    body = struct.pack('<HHI', 1, 0x94FD, 0x51) + struct.pack('<5I', sub, *params)
    return struct.pack('<I', len(body) + 4) + body


class VirtualCamera:
    """One booted S70R instance serving PTP commands (single client)."""

    def __init__(self, firmware, sd_image, report_path):
        self.layout = {k: int(v, 16) for k, v in
                       json.loads(firmware.with_suffix('.json')
                                  .read_text(encoding='utf8'))['debug_layout'].items()}
        self.gate_setting = s70.GATE_SETTING
        self.session = Session('ptp-socket-server', firmware=firmware, sd_image=sd_image)
        self.report_path = report_path
        self.report = dict(firmware=str(firmware), usb_transport_modeled=False,
                           captured_at='SEND_RESP breakpoint',
                           transport_stub='SEND_RESP returns 0 (memory-only patch)',
                           commands=[])
        self.session.run_to(0x100531bc, seconds=240)
        self.session.run_for(1)
        self.report['provenance'] = self.session.provenance
        # transport stub into the RUNNING image only
        record_probe.write(self.session, SEND_RESP, bytes([0x00, 0x20, 0x47, 0x70]))
        # Pre-read the settings this bridge serves BEFORE any FEE handler
        # runs: after a blocked handler the settings-service race is always
        # lost (S110 finding), so later live reads would fail honestly.
        self.settings_cache = {}
        for code in (0x158e, 0xd1a6, 0xd1f0, 0xd0a0, 0xd0a4):
            try:
                self.settings_cache[code] = record_probe.call_on(
                    self.session, '02', SETTING_GET, [code, 0, 0, 0])[0]
            except RuntimeError:
                pass
        self.report['settings_cache'] = {hex(k): v for k, v in
                                         self.settings_cache.items()}

    def handler_call(self, fn, args, attempts=2):
        s = self.session
        for _ in range(attempts):
            audit_mark = len(s.audit)
            try:
                r0, obs = record_probe.call_on(s, '02', fn, args,
                                               observe=(SEND_RESP,), seconds=15)
                params = None
                hits = [o for o in obs if isinstance(o, dict) and 'registers' in o]
                if hits:
                    r3 = int(hits[0]['registers'].get('r3', '0'), 16)
                    if r3:
                        params = [hex(w) for w in struct.unpack('<5I', s.remote.memory(r3, 20))]
                return dict(ret=r0, params=params, status='completed')
            except RuntimeError:
                entry = next((e for e in reversed(s.audit[audit_mark:])
                              if isinstance(e, dict) and e.get('observations')), None)
                if entry:
                    hits = [o for o in entry['observations']
                            if isinstance(o, dict) and o.get('pc') == hex(SEND_RESP)]
                    if hits:
                        r3 = int(hits[0].get('registers', {}).get('r3', '0'), 16)
                        params = None
                        try:
                            params = [hex(w) for w in struct.unpack('<5I', s.remote.memory(r3, 20))]
                        except Exception:
                            params = None
                        return dict(ret=None, params=params,
                                    status='responded_then_blocked')
        return dict(ret=None, params=None, status='no_response (service race)')

    def cmd_send(self, opcode, params):
        """Serve one PTP operation. Only the service channel (0x94FD) is
        wired to the real dispatcher; anything else is honestly unsupported."""
        if opcode not in (0x94FD,):
            return dict(code='0xA006', status='unsupported_by_bridge',
                        note='only the 0x94FD service channel is modeled')
        if len(params) < 1 or len(params) > 5:
            return dict(code='0x201D', status='rejected', note='1..5 params required')
        sub = params[0] & 0xffffffff
        rest = [p & 0xffffffff for p in params[1:5]]
        rest += [0] * (4 - len(rest))
        record_probe.write(self.session, REQ_BUF, container(sub, rest))
        answer = self.handler_call(self.layout['dispatch_fd'], [CTX, REQ_BUF], attempts=2)
        answer['opcode'] = hex(opcode)
        answer['sub'] = hex(sub)
        # service-channel convention: first response word is the FEE status
        if answer['params']:
            answer['code'] = answer['params'][0]
        else:
            answer['code'] = '0x2006'
        self.report['commands'].append({'op': 'send', 'sub': hex(sub),
                                        'status': answer['status']})
        return answer

    def cmd_setting(self, code):
        if code in self.settings_cache:
            return dict(code='0x2001', value=self.settings_cache[code],
                        status='completed', source='boot_cache '
                        '(live read after a blocked FEE handler always '
                        'loses the settings race, S110)')
        return dict(code='0x2002', status='no_response (service race)',
                    note='code not pre-read at boot')

    def close(self):
        self.report['outcome'] = 'closed'
        try:
            if self.report_path:
                self.report_path.parent.mkdir(parents=True, exist_ok=True)
                self.report_path.write_text(json.dumps(self.report, indent=1) + '\n',
                                            encoding='utf8')
        finally:
            self.session.close()


def _num(v, base=0):
    """JSON numbers arrive as int/float; strings (hex) convert by base."""
    if isinstance(v, (int, float)):
        return int(v)
    return int(str(v), base)


def serve(camera, host, port):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(1)
    print('ptp_socket_server listening on %s:%d' % (host, port), flush=True)
    shutdown = threading.Event()

    # Sequential multi-client loop: probe/health connections that close
    # without a request must not consume the server.
    while not shutdown.is_set():
        try:
            conn, addr = srv.accept()
        except OSError:
            break
        with conn:
            f = conn.makefile('rwb', buffering=0)
            while not shutdown.is_set():
                line = f.readline()
                if not line:
                    break
                try:
                    req = json.loads(line.decode('utf8'))
                except ValueError:
                    f.write((json.dumps({'error': 'bad json'}) + '\n').encode())
                    continue
                op = req.get('op')
                if op == 'device_info':
                    resp = DEVICE_INFO
                elif op == 'send':
                    resp = camera.cmd_send(_num(req.get('opcode', 0)),
                                           [_num(p) for p in req.get('params', [])])
                elif op == 'setting':
                    resp = camera.cmd_setting(_num(req.get('code', 0)))
                elif op == 'shutdown':
                    f.write((json.dumps({'ok': True}) + '\n').encode())
                    shutdown.set()
                    break
                else:
                    resp = {'error': 'unknown op'}
                f.write((json.dumps(resp) + '\n').encode())
    srv.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path,
                   default=ROOT / 'output/usb-debug-s70r/EG1630UC.BIN')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=55451)
    p.add_argument('--report', type=Path, default=ROOT / 'reports/ptp-socket-server.json')
    a = p.parse_args()
    cam = VirtualCamera(a.firmware, ROOT / 'emulator/.local/sd-lab.img', a.report)
    try:
        serve(cam, a.host, a.port)
    finally:
        cam.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
