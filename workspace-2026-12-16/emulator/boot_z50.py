# SPDX-License-Identifier: GPL-2.0-or-later
"""Boot real Z50 instructions in the experimental QEMU peripheral model.

No code skips, injected initialization data, menu artwork, or codec substitutes.
Reaching a checkpoint validates only that execution path under this model.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from run_evidence import qemu_binary, qemu_path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'upstream/z30-qemu/tools'))
from rsp import Remote

IMAGES = {
    'stock': ('firmware/extracted/z50-eg-stock.bin',
              '57e834fac8f921c18c99abe0b1469edbaca71cb1957794bb9f138bd223d30fc1'),
    'video-v3': ('output/video-v3/z50-c260-video-v3.experimental.eg.bin',
                 '73d9175f681bb95a0fe30c8c32989b262dfa9d34a88fc14937635ffb30db155a'),
    'video-v4': ('output/video-v4/z50-c260-video-v4.experimental.eg.bin',
                 '491aaf539cfda6eee9f966dc9e127373dd90f35eabcfff92edfa3bb35476c909'),
    'video-v5': ('output/video-v5/z50-c260-video-v5.experimental.eg.bin',
                 '76ae9d2d0f3b83cb1e8d0b3677093b59167a9f926019fc057b2caccba8a36880'),
    'video-v6': ('output/video-v6/z50-c260-video-v6.experimental.eg.bin',
                 '58a4b0da28cd4ee9a7e3952f486df2b915095d3a0e722c5f2bba1b3d179f0609'),
    'video-v7': ('output/video-v7/z50-c260-video-v7.experimental.eg.bin',
                 '2942a033af40b8667abf67c07e50f53a80a65705b62be4c1447140e6cdf15cb0'),
}

for _name in ('D1', 'D2', *(f'S{i}' for i in range(10))):
    _manifest = ROOT / f'output/install-safe/EG1630{_name}.json'
    if _manifest.exists():
        _digest = json.loads(_manifest.read_text(encoding='utf-8'))['sha256']
        IMAGES[_name.lower()] = (f'output/install-safe/EG1630{_name}.BIN', _digest)


def resolve_image(image='stock', firmware=None):
    from recording_lab import load_image
    if firmware is not None:
        path = Path(firmware).resolve()
        data = load_image(path)
        return path, hashlib.sha256(data).hexdigest(), len(data)
    relative, expected = IMAGES[image]
    path = ROOT / relative
    data = load_image(path)
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError('Unexpected firmware fingerprint')
    return path, actual, len(data)


def research_env(env, digest, length):
    env['Z50_RESEARCH_SHA256'] = digest
    env['Z50_RESEARCH_LENGTH'] = str(length)


def make_output(prefix):
    if not prefix or Path(prefix).name != prefix or prefix in ('.', '..') or '/' in prefix or '\\' in prefix:
        raise ValueError('prefix must be a directory name, not a path')
    # A framebuffer is rewritten every refresh. On a VMware shared folder
    # synchronous guest traces and PPM writes can dominate boot wall time.
    base = Path(os.environ.get('Z50_SESSION_DIR', ROOT/'emulator/.local')).resolve()
    output = base/prefix
    if output.exists() and any(output.iterdir()):
        output = output.with_name(prefix+'-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    output.mkdir(parents=True, exist_ok=True)
    return output


def sd_arguments(path, snapshot=True):
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError('SD image does not exist')
    # Snapshot preserves the original card image, including guest format/write.
    # snapshot=False is only for a disposable copy whose guest writes are evidence.
    return ['-drive', 'file='+str(path).replace(',', ',,')+',if=sd,format=raw'+(',snapshot=on' if snapshot else '')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', choices=IMAGES, default='stock')
    parser.add_argument('--firmware', type=Path, help='Decoded Z50 C2.60 EG')
    parser.add_argument('--sd-image', type=Path)
    sensor = parser.add_mutually_exclusive_group()
    sensor.add_argument('--sensor-raw', type=Path, help='Experimental synthetic RAW input; Z50 handshake unvalidated')
    sensor.add_argument('--sensor-image', type=Path, help='Fit a still image into the experimental RGGB input')
    parser.add_argument('--preview-pattern', action='store_true', help='Processed NV16 stimulus; NOT a sensor')
    parser.add_argument('--seconds', type=float, default=30)
    parser.add_argument('--observe-seconds', type=float, default=0, help='Continue after reaching checkpoint; record device evidence')
    parser.add_argument('--checkpoint', type=lambda value: int(value, 0), default=0x100531bc)
    parser.add_argument('--prefix', default='boot-stock')
    parser.add_argument('--trace-mmio', action='store_true')
    args = parser.parse_args()
    if not 0 < args.seconds <= 60 or not 0 <= args.observe_seconds <= 60:
        parser.error('seconds must be 1..60; observe-seconds 0..60')
    image, actual_hash, image_length = resolve_image(args.image, args.firmware)
    output = make_output(args.prefix)
    graphics = output / 'graphics'
    graphics.mkdir(exist_ok=True)
    binary = qemu_binary()
    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1', 0))
        port = reservation.getsockname()[1]
    command = [str(binary), '-M', 'nikon-z50-display', '-smp', '2',
               '-accel', 'tcg,thread=single', '-display', 'none', '-serial', 'none',
               '-monitor', 'none', '-chardev', 'stdio,id=z50uart', '-bios', str(image),
               '-device', 'loader,addr=0x10020000,cpu-num=0',
               '-device', 'loader,addr=0x10020000,cpu-num=1',
               '-gdb', f'tcp:127.0.0.1:{port}', '-S',
               '-icount', 'shift=6,align=off,sleep=off', '-d', 'guest_errors']
    if args.sd_image:
        command += sd_arguments(args.sd_image)
    env = {key: value for key, value in os.environ.items() if not key.startswith('Z50_')}
    env['PATH'] = qemu_path(env)
    if not args.trace_mmio:
        env['Z50_MMIO_QUIET'] = '1'
    env['Z50_FRAME_DIR'] = str(graphics)
    research_env(env, actual_hash, image_length)
    if args.preview_pattern:
        env['Z50_PREVIEW_PATTERN'] = '1'
    from sensor_source import configure, image_source
    sensor_input = None
    raw = args.sensor_raw
    if args.sensor_image:
        raw = output / 'scene.raw'
        sensor_input = image_source(args.sensor_image, raw)
    if raw:
        configure(env, raw)
    report = dict(command=command, firmware_sha256=actual_hash, output_directory=str(output),
                  checkpoint=hex(args.checkpoint), checkpoint_reached=False,
                  full_camera_validated=False, video_encoding_tested=False,
                  peripheral_model='Unvalidated Z30 shared-device hypotheses',
                  sd_snapshot=bool(args.sd_image), sensor_emulated=False,
                  processed_preview_stimulus=args.preview_pattern, sensor_image=sensor_input,
                  device_options={key: value for key, value in env.items() if key.startswith('Z50_')})
    remote = None
    start = time.monotonic()
    with (output / 'devices.log').open('w', encoding='utf-8') as log:
        proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            remote = Remote(port)
            report['initial_stop'] = remote.command('?')
            assert remote.command(f'Z1,{args.checkpoint:x},2') == 'OK'
            remote.send('c')
            remote.sock.settimeout(args.seconds)
            try:
                packet = remote.receive()
            except socket.timeout:
                remote.sock.sendall(b'\x03')
                remote.sock.settimeout(5)
                packet = remote.receive()
            report['stop_packet'] = packet
            if 'thread:' in packet:
                thread = packet.split('thread:')[1].split(';')[0]
                assert remote.command('Hg' + thread) == 'OK'
            report['registers'] = registers = remote.registers()
            pc = int(registers['r15'], 16)
            report['checkpoint_reached'] = pc == args.checkpoint
            report['pc_bytes'] = remote.memory(pc & ~1, 64).hex()
            if report['checkpoint_reached'] and args.observe_seconds:
                assert remote.command(f'z1,{args.checkpoint:x},2') == 'OK'
                remote.send('c')
                remote.sock.settimeout(args.observe_seconds)
                try:
                    report['observation_stop'] = remote.receive()
                except socket.timeout:
                    remote.sock.sendall(b'\x03')
                    remote.sock.settimeout(5)
                    report['observation_stop'] = remote.receive()
                report['observation_seconds_requested'] = args.observe_seconds
            report['threads'] = remote.command('qfThreadInfo')
            report['cpu_registers'] = {}
            for thread in ('1', '2'):
                if remote.command('Hg' + thread) == 'OK':
                    report['cpu_registers'][thread] = remote.registers()
        except Exception as exc:
            report['error'] = repr(exc)
        finally:
            if remote:
                remote.sock.close()
            report['host_terminated_after_probe'] = proc.poll() is None
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            report['process_exit_code'] = proc.returncode
            report['elapsed_seconds'] = round(time.monotonic() - start, 3)
    report['frames'] = [str(path.relative_to(ROOT)) for path in graphics.glob('*')]
    from sensor_source import evidence
    report['sensor_evidence'] = evidence((output/'devices.log').read_text(encoding='utf-8',errors='replace'))
    (output / 'boot.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report['checkpoint_reached'] and 'error' not in report else 1


if __name__ == '__main__':
    raise SystemExit(main())
