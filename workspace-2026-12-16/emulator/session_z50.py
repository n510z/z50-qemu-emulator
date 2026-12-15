# SPDX-License-Identifier: GPL-2.0-or-later
"""Z50 native menu session; GPU output is never replaced by host artwork.

Reuses upstream's GDB call/restore transport. Z50 addresses are independently
bound to C2.60. Diagnostic calls are inputs, not proof of autonomous UI boot.
"""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'upstream/z30-qemu/tools'))
from display_session import Session as UpstreamSession
from rsp import Remote
from boot_z50 import IMAGES, resolve_image, research_env, sd_arguments, make_output
from run_evidence import identity, qemu_binary, qemu_path, local_qemu
import z50_addresses as a

SD_COPIES = Path(__file__).resolve().parent / '.local'


def sd_copy(source, prefix):
    """Disposable writable copy of an SD image; leftovers no QEMU holds open are removed first."""
    for old in SD_COPIES.glob('*-sd-written.img'):
        try:
            old.unlink()
        except PermissionError:    # still attached to a running QEMU (Windows keeps it locked)
            pass
    copy = SD_COPIES / f'{prefix}-sd-written.img'
    shutil.copyfile(source, copy)
    return copy


def discard_sd_copy(copy, keep=False):
    """Delete a copy from sd_copy() after the run unless asked to keep it; returns the kept path or None."""
    if keep:
        return str(copy)
    Path(copy).unlink(missing_ok=True)
    return None


class Session(UpstreamSession):
    def __init__(self, prefix, image='stock', firmware=None, sd_image=None, preview_pattern=False, sensor_raw=None,
                 device_env=None, sd_trace=False, sd_writable=False, sensor_image=None, frame_image=None,
                 frame_video=None, h264_model=False, h264_all_intra=False, lcd_live_bridge=False,
                 disp_lut_model=False, copy_fill_model=False, mipu_lut_model=False,
                 mipu_lut_file=None, output=None, icount_shift=6, full_scene=False):
        if type(icount_shift) is not int or not 0 <= icount_shift <= 6:
            raise ValueError('icount_shift must be an integer from 0 through 6')
        a.audit()
        firmware, digest, length = resolve_image(image, firmware)
        self.out = output if output is not None else make_output(prefix)
        self.graphics = self.out / 'graphics'
        self.graphics.mkdir(parents=True, exist_ok=True)
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0))
            port = reservation.getsockname()[1]
        self.args = [str(qemu_binary(frame_scene=frame_image is not None)),
                     '-M', 'nikon-z50-display', '-smp', '2', '-accel', 'tcg,thread=single',
                     '-display', 'none', '-serial', 'none', '-monitor', 'none',
                     '-chardev', f'file,id=z50uart,path={self.out / "uart.log"}', '-bios', str(firmware),
                     '-device', 'loader,addr=0x10020000,cpu-num=0',
                     '-device', 'loader,addr=0x10020000,cpu-num=1',
                     '-gdb', f'tcp:127.0.0.1:{port}', '-S',
                     '-icount', f'shift={icount_shift},align=off,sleep=off', '-d', 'guest_errors']
        if sd_image:
            self.args += sd_arguments(sd_image, snapshot=not sd_writable)
        if sd_trace:
            self.args += ['-trace', 'enable=sdhci_*', '-trace', 'enable=sdcard_read_block',
                          '-trace', 'enable=sdcard_write_block', '-trace', 'enable=sdcard_*command']
        env = {key: value for key, value in os.environ.items() if not key.startswith('Z50_')}
        env['PATH'] = qemu_path(env)
        env['Z50_MMIO_QUIET'] = '1'
        env['Z50_FRAME_DIR'] = str(self.graphics)
        research_env(env, digest, length)
        if preview_pattern:
            env['Z50_PREVIEW_PATTERN'] = '1'
        scene = None
        if sensor_image is not None:
            if sensor_raw is not None:
                raise ValueError('Select one sensor input')
            from sensor_source import image_source
            sensor_raw = self.out / 'scene.raw'
            scene = image_source(sensor_image, sensor_raw)
        if sensor_raw:
            from sensor_source import configure
            configure(env, sensor_raw)
        if frame_image is not None:
            if sensor_raw or frame_video is not None:
                raise ValueError('Select one RAW transport')
            from sensor_source import image_source
            plane = self.out / 'frame-scene.le16'
            scene = image_source(frame_image, plane, 5600, 3728, 11200, linearize=True)
            env['Z50_FRAME_SCENE'] = str(plane)
            env.update(Z50_SENSOR_MODEL='1', Z50_FRAME_MODEL='1', Z50_RESIZER_MODEL='1')
        if frame_video is not None:
            if sensor_raw:
                raise ValueError('Select one RAW transport')
            from video_source import video_source
            vid_path = self.out / 'frame-video.z50vid'
            if full_scene:
                if not Path(frame_video).is_dir():
                    raise ValueError("Full sensor chart requires an image directory")
                scene = video_source(frame_video, vid_path, width=5600, height=3728, max_frames=4)
            else:
                scene = video_source(frame_video, vid_path)
            env['Z50_FRAME_VIDEO'] = str(vid_path)
            env.update(Z50_SENSOR_MODEL='1', Z50_FRAME_MODEL='1', Z50_RESIZER_MODEL='1',
                       Z50_FRAME_PERIOD_NS='33366667')
        if h264_model:
            env['Z50_H264_MODEL'] = '1'
            if h264_all_intra:
                env['Z50_H264_ALL_INTRA'] = '1'
        if lcd_live_bridge:
            env['Z50_LCD_LIVE_BRIDGE'] = '1'
        if disp_lut_model:
            env['Z50_DISP_LUT_MODEL'] = '1'
        if copy_fill_model:
            env['Z50_COPY_FILL_MODEL'] = '1'
        if mipu_lut_model or mipu_lut_file is not None:
            env['Z50_MIPU_LUT_MODEL'] = '1'
        if mipu_lut_file is not None:
            lut_src = Path(mipu_lut_file)
            if lut_src.suffix.lower() == '.cube':
                from cube_to_expeed6_mipu import fit_cube_to_expeed6_mipu, write_mipulut
                lut_out = self.out / (lut_src.stem + '.mipulut')
                write_mipulut(fit_cube_to_expeed6_mipu(lut_src), lut_out)
                env['Z50_MIPU_LUT_FILE'] = str(lut_out)
            else:
                env['Z50_MIPU_LUT_FILE'] = str(lut_src.resolve())
        for key, value in (device_env or {}).items():
            if not key.startswith('Z50_'):
                raise ValueError('Device options must be Z50_* variables')
            if value is None:
                env.pop(key, None)  # e.g. Z50_MMIO_QUIET: full MMIO trace
            else:
                env[key] = str(value)   # recorded below in device_options/audit
        self.device_options = {key: value for key, value in env.items() if key.startswith('Z50_')}
        self.provenance = identity(firmware, self.args[0])
        self.args[0] = str(local_qemu(self.args[0]))
        self.provenance.update(command=self.args, device_options=self.device_options)
        if scene is not None:
            self.provenance['sensor_image'] = scene
        self.log = (self.out / 'devices.log').open('w', encoding='utf-8')
        try:
            self.proc = subprocess.Popen(self.args, stdin=subprocess.DEVNULL, stdout=self.log,
                                         stderr=self.log, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            self.log.close()
            raise
        self.packet = None
        # S163 virtual-time mode: the machine pauses every Z50_VPAUSE_MS virtual ms
        # (prepare_z50.z50_vclock_pause) and logs Z50_VCLOCK_PAUSE; see run_virtual().
        self.vpause_ms = int(env['Z50_VPAUSE_MS']) if env.get('Z50_VPAUSE_MS') else 0
        self.vclock_ms = 0
        self.vpauses = 0
        self._log_offset = 0
        self.audit = [dict(firmware_sha256=digest, provenance=self.provenance, z50_platform_validated=False,
                           video_encoding_tested=False, host_drawn_menu=False,
                           sensor_emulated=False, sd_snapshot=bool(sd_image) and not sd_writable,
                           sd_writable_copy=str(sd_image) if sd_writable else None,
                           processed_preview_stimulus=preview_pattern)]
        try:
            # S112: upstream Remote() connects with a 0.2 s timeout; a cold
            # QEMU start on Windows (fresh binary / AV scan) binds the gdb
            # socket only after board initialization reads the ROM and NOR.
            # A cold shared-folder boot can spend over a minute at this stage.
            deadline = time.monotonic() + 240
            while True:
                try:
                    self.remote = Remote(port)
                    break
                except (TimeoutError, OSError):
                    if self.proc.poll() is not None:
                        raise RuntimeError(f'QEMU exited before opening its debugger. See {self.out / "devices.log"}')
                    if time.monotonic() > deadline:
                        raise TimeoutError(f'QEMU debugger did not listen within 240 seconds. See {self.out / "devices.log"}')
                    time.sleep(0.2)
            self.packet = self.remote.command('?')
        except Exception:
            self.proc.terminate()
            self.proc.wait(timeout=5)
            self.log.close()
            raise

    def _new_pauses(self):
        """Count Z50_VCLOCK_PAUSE lines written since the last call; update vclock_ms."""
        if not self.vpause_ms:
            return 0
        with (self.out / 'devices.log').open('rb') as stream:
            stream.seek(self._log_offset)
            data = stream.read()
        cut = data.rfind(b'\n') + 1
        self._log_offset += cut
        found = 0
        for line in data[:cut].split(b'\n'):
            if line.startswith(b'Z50_VCLOCK_PAUSE n='):
                found += 1
                self.vclock_ms = int(line.split(b'virtual_ms=')[1])
        self.vpauses += found
        return found

    def _wait_stop(self, wall_limit):
        """Continue and wait for the next stop reply (pause, breakpoint or fault)."""
        self.remote.send('c')
        self.remote.sock.settimeout(wall_limit)
        try:
            packet = self.remote.receive()
        except socket.timeout:
            self.remote.sock.sendall(b'\x03')
            self.remote.sock.settimeout(5)
            self.packet = self.remote.receive()
            raise RuntimeError(f'No virtual-time pause within {wall_limit} wall seconds')
        self.packet = packet
        if packet.startswith('T02'):
            # The pause line is flushed before vm_stop(); a T02 without one is a queued debugger SIGINT.
            for _ in range(50):
                if self._new_pauses():
                    return 'pause'
                time.sleep(0.02)
            self.audit.append(dict(queued_debugger_interrupt=packet))
            return 'interrupt'
        return 'other'

    def run_virtual(self, seconds, wall_limit=1800):
        """Run for `seconds` of guest VIRTUAL time (needs Z50_VPAUSE_MS); host load only changes wall time."""
        if not self.vpause_ms:
            raise RuntimeError('run_virtual needs device_env Z50_VPAUSE_MS')
        self._new_pauses()
        target = self.vclock_ms + seconds * 1000
        interruptions = 0
        while self.vclock_ms + self.vpause_ms / 2 < target:
            kind = self._wait_stop(wall_limit)
            if kind == 'interrupt':
                interruptions += 1
                if interruptions > 3:
                    raise RuntimeError('Repeated debugger interrupts: ' + self.packet)
            elif kind == 'other':
                raise RuntimeError('Guest stopped unexpectedly: ' + self.packet)

    def run_to(self, address, seconds=20, **kw):
        """In virtual-time mode `seconds` is a VIRTUAL deadline; pauses on the way are resumed."""
        if not self.vpause_ms:
            return super().run_to(address, seconds, **kw)
        if kw.get('observe') or kw.get('capture'):
            raise RuntimeError('run_to observe/capture is not supported in virtual-time mode')
        r = self.remote
        self._new_pauses()
        deadline = self.vclock_ms + seconds * 1000
        assert r.command(f'Z1,{address:x},2') == 'OK'
        try:
            while True:
                kind = self._wait_stop(1800)
                if kind in ('pause', 'interrupt'):
                    if self.vclock_ms >= deadline:
                        break
                    continue
                thread = self.packet.split('thread:')[1].split(';')[0]
                assert r.command('Hg' + thread) == 'OK'
                break
        finally:
            r.command(f'z1,{address:x},2')
        regs = r.registers()
        self.audit.append(dict(checkpoint=hex(address), registers=regs, virtual_ms=self.vclock_ms))
        if int(regs['r15'], 16) != address:
            raise RuntimeError('Checkpoint not reached: ' + regs['r15'])

    def run_for(self, seconds):
        """Windows QEMU can deliver a queued debugger SIGINT after resume.

        Record that transport event and resume within the original deadline;
        breakpoints, guest signals and repeated interrupts remain failures.
        """
        deadline = time.monotonic() + seconds
        interruptions = 0
        while time.monotonic() < deadline:
            self.remote.send('c')
            self.remote.sock.settimeout(max(.01, deadline-time.monotonic()))
            try:
                self.packet = self.remote.receive()
            except socket.timeout:
                self.remote.sock.sendall(b'\x03')
                self.remote.sock.settimeout(5)
                self.packet = self.remote.receive()
                return
            if not self.packet.startswith('T02') or interruptions >= 3:
                raise RuntimeError('Guest stopped unexpectedly: '+self.packet)
            if self._new_pauses():    # S163: a virtual-time pause, not a queued SIGINT
                continue
            interruptions += 1
            self.audit.append(dict(queued_debugger_interrupt=self.packet))

    def commit_card_snapshot(self, capture_copy):
        """Commit the overlay only to the caller's dedicated capture copy."""
        if sd_arguments(capture_copy, snapshot=True) != self.args[-2:]:
            raise ValueError('The capture copy must be the attached SD snapshot backing file')
        self.remote.sock.settimeout(60)
        try:
            reply = self.remote.command('qRcmd,' + b'commit all'.hex())
            output = bytearray()
            while reply.startswith('O') and reply != 'OK':
                output.extend(bytes.fromhex(reply[1:]))
                reply = self.remote.receive()
            if reply != 'OK' or output.strip():
                raise RuntimeError(f'QEMU card commit: {reply} {output.decode(errors="replace")}')
            self.audit.append(dict(committed_card=str(capture_copy.resolve())))
        finally:
            self.remote.sock.settimeout(5)

    def close(self):
        try:
            self.audit.append(dict(final_registers=self.remote.registers()))
            if (self.graphics / 'gui-latest.ppm').exists():
                self.frame('last-observed')
        except (OSError, ValueError, EOFError) as exc:
            self.audit.append(dict(capture_error=str(exc)))
        self.write_audit()
        self.remote.sock.close()
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.log.close()
        from sensor_source import evidence
        self.audit.append(dict(sensor_evidence=evidence((self.out/'devices.log').read_text(encoding='utf-8',errors='replace'))))
        self.write_audit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', default='menu-stock')
    parser.add_argument('--image', choices=IMAGES, default='stock')
    parser.add_argument('--quality-page', action='store_true')
    args = parser.parse_args()
    session = Session(args.prefix, args.image)
    try:
        session.input(a.OPEN_MENU, [a.MENU_OBJECT, 1])
        session.run_for(3)
        print(session.frame('01-menu'), flush=True)
        if args.quality_page:
            session.input(0x1041cada, [2, a.QUALITY_PAGE])
            session.run_for(2)
            print(session.frame('02-quality'), flush=True)
    finally:
        session.close()


if __name__ == '__main__':
    main()
