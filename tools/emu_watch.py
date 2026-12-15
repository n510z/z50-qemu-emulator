#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""emu_watch.py — запустить эмулятор Z50 (штатные модули проекта, только чтение) и снять кадры ЖК в видео.

Рецепт тот же, что у boot_health.py в S167 (Z:\\proshivka\\emulator\\S167-STATUS-RU.md):
--lens-ack + --calibration-nor + --paired-tg + карта (snapshot=on), плюс Z50_LCD_SCANOUT_TEST=1,
чтобы модель scanout писала Z50_FRAME_DIR/gui-latest.ppm (display.c:3382 — без флага выходит сразу).

Отличия от boot_health.py:
  * все выходы — на ЛОКАЛЬНЫЙ диск (Z50_SESSION_DIR): на Z: файл кадра перезаписывается каждые 100 мс
    и бывают OSError 22 (main/emu-video/out/TEST-LOG-RU.txt);
  * параллельно запускается рекордер (по умолчанию main/emu-video/emurec.py) в режиме --watch.

Честные метки: это кадры ЭКРАНА (720x480: OSD прошивки + вставка live view), а не видеотракт.
Пиксели сенсора в таком прогоне не идут (frame-device без сцены и без настройки захвата прошивкой).
Модель scanout — функциональная гипотеза («conversion matrix and presentation cadence are functional
assumptions», display.c:3374-3377).

Пример:
  python -I -B -X utf8 emu_watch.py --seconds 120 --out-mp4 Z:\\...\\a2-emulator\\out\\emu\\watch.mp4
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parents[1]                      # ...\2026-11-24-socionext-lcd
DEFAULT_EMULATOR = Path(r'Z:\proshivka\emulator\emulator')
DEFAULT_FIRMWARE = Path(r'Z:\proshivka\mv10\apps\out\usbw\EG1630WO.BIN')
DEFAULT_RECORDER = RESEARCH / 'main' / 'emu-video' / 'emurec.py'
LOCAL_TEMP = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / 'AppData' / 'Local' / 'Temp'))
CHECKPOINT = 0x10035708                         # как в boot_health.py:162


def qemu_running():
    """Имена работающих процессов QEMU (tasklist печатает в OEM-кодировке — читаем байты)."""
    names = []
    for exe in ('qemu-system-arm.exe', 'qemu-system-arm-frame-scene.exe'):
        r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ' + exe, '/NH'], capture_output=True)
        text = r.stdout.decode('mbcs', errors='replace')
        names += [line.split()[0] for line in text.splitlines() if 'qemu-system' in line.lower()]
    return names


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--emulator-dir', type=Path, default=DEFAULT_EMULATOR)
    ap.add_argument('--firmware', type=Path, default=DEFAULT_FIRMWARE)
    ap.add_argument('--sd-image', type=Path, default=None, help='по умолчанию <emulator-dir>/.local/sd-lab.img')
    ap.add_argument('--session-root', type=Path, default=LOCAL_TEMP / 'a2emu' / 'run')
    ap.add_argument('--seconds', type=float, default=120, help='секунд наблюдения после контрольной точки')
    ap.add_argument('--sample', type=float, default=5)
    ap.add_argument('--recorder', type=Path, default=DEFAULT_RECORDER)
    ap.add_argument('--out-mp4', type=Path, default=None, help='куда пишет рекордер')
    ap.add_argument('--fps', type=float, default=10)
    ap.add_argument('--rec-idle', type=float, default=20, help='рекордер: --idle (закончить самому после паузы)')
    ap.add_argument('--rec-segment', type=float, default=10, help='рекордер: --segment (закрывать файл каждые S секунд)')
    ap.add_argument('--no-rec', action='store_true')
    ap.add_argument('--no-sd', action='store_true')
    ap.add_argument('--no-scanout', action='store_true', help='контроль: не включать Z50_LCD_SCANOUT_TEST (тогда gui-latest.ppm не пишется)')
    ap.add_argument('--key', default='', help='например rec@60: нажать клавишу через штатный путь MCU через 60 с после контрольной точки')
    ap.add_argument('--report', type=Path, default=None)
    a = ap.parse_args()

    running = qemu_running()
    if running:
        print('REFUSED: another QEMU is running: %s (README-RU.md:140-142: не запускать QEMU параллельно)' % running)
        return 3
    for p in (a.emulator_dir, a.firmware):
        if not p.exists():
            print('MISSING', p)
            return 2
    sd = None if a.no_sd else (a.sd_image or a.emulator_dir / '.local' / 'sd-lab.img')
    if sd is not None and not sd.exists():
        print('MISSING', sd)
        return 2
    a.session_root.mkdir(parents=True, exist_ok=True)
    os.environ['Z50_SESSION_DIR'] = str(a.session_root)       # boot_z50.make_output:70
    sys.path.insert(0, str(a.emulator_dir))
    import z50_input
    import boot_health
    import session_z50

    device_env = z50_input.camera_status_env()
    device_env['Z50_EXMCU_LENS_ACK'] = '1'                      # boot_health.py:147-148
    nor_env, nor_inputs = boot_health.calibration_nor()
    device_env.update(nor_env)                                  # boot_health.py:149-152
    device_env.update(Z50_TG_PERIODIC_TEST='1', Z50_TG_PAIRED_TEST='1')   # boot_health.py:155-156
    if not a.no_scanout:
        device_env['Z50_LCD_SCANOUT_TEST'] = '1'                # display.c:3382
    key_name, key_at = None, None
    if a.key:
        key_name, key_at = a.key.split('@')
        key_at = float(key_at)

    report = dict(scope='LCD scanout frames of the emulator boot; not the video pipeline; synthetic models',
                  recording_verified=False, live_view_verified=False, samples=[],
                  started=time.strftime('%Y-%m-%d %H:%M:%S'))
    t_start = time.monotonic()
    session = session_z50.Session('a2emu-watch', firmware=a.firmware, device_env=device_env, sd_image=sd)
    report.update(directory=str(session.out), graphics=str(session.graphics), provenance=session.provenance,
                  nor_inputs=nor_inputs)
    print('SESSION_DIR', session.out, flush=True)
    frames_dir = Path(session.out) / 'frames'
    frames_dir.mkdir(exist_ok=True)
    rec = None
    rec_log = None
    if not a.no_rec and a.out_mp4 is not None:
        a.out_mp4.parent.mkdir(parents=True, exist_ok=True)
        rec_log = open(a.out_mp4.with_suffix('.log'), 'w', encoding='utf-8')
        # Рекордер (emurec.py v3, 16:19): кадр = СОДЕРЖИМОЕ файла; --idle — заканчивает сам после паузы;
        # --segment — каждые S секунд закрывает файл и открывает следующий, поэтому при аварийном
        # завершении теряется только текущая часть. Убивать рекордер нельзя: у незакрытого MP4 нет moov
        # (так погиб out\emu\watch-boot.mp4 в прогоне 1).
        cmd = [sys.executable, '-I', '-X', 'utf8', str(a.recorder), '--watch',
               str(session.graphics / 'gui-latest.ppm'), '--out', str(a.out_mp4),
               '--fps', str(a.fps), '--idle', str(a.rec_idle), '--segment', str(a.rec_segment)]
        rec = subprocess.Popen(cmd, stdout=rec_log, stderr=subprocess.STDOUT, cwd=str(a.session_root))
        report['recorder'] = dict(pid=rec.pid, out=str(a.out_mp4), fps=a.fps, idle=a.rec_idle, segment=a.rec_segment,
                                  command=cmd)
        print('RECORDER_PID', rec.pid, flush=True)
    saved = 0
    last_key = None
    try:
        session.run_to(CHECKPOINT, seconds=240)
        report['checkpoint_seconds'] = round(time.monotonic() - t_start, 1)
        t_check = time.monotonic()
        print('CHECKPOINT reached after %.1f s' % report['checkpoint_seconds'], flush=True)
        deadline = time.monotonic() + a.seconds
        pressed = False
        while time.monotonic() < deadline:
            if key_name is not None and not pressed and time.monotonic() - t_check >= key_at:
                # клавиша штатным путём MCU (z50_input.live_key): записываются только кадры ключей,
                # как на камере (z50_input.py:57-62); это не эмуляция физической кнопки
                report['key'] = dict(name=key_name, at_seconds=round(time.monotonic() - t_start, 1),
                                     result=z50_input.live_key(session, key_name))
                pressed = True
                print('KEY', json.dumps(report['key']), flush=True)
            session.run_for(min(a.sample, max(0.5, deadline - time.monotonic())))
            state = boot_health.snapshot(session)
            state['elapsed_seconds'] = round(time.monotonic() - t_start, 1)
            report['samples'].append(state)
            ppm = session.graphics / 'gui-latest.ppm'
            if ppm.is_file():
                st = ppm.stat()
                key = (st.st_mtime_ns, st.st_size)
                if key != last_key:
                    last_key = key
                    shutil.copyfile(ppm, frames_dir / ('frame-%04d.ppm' % saved))
                    saved += 1
            print(json.dumps({k: state.get(k) for k in ('power', 'pending_mask', 'setup_state', 'elapsed_seconds')}
                             | {'lcd_osd': state['lcd'].get('osd_on'), 'lcd_live': state['lcd'].get('live_on'),
                                'saved_ppm': saved}), flush=True)
        report['outcome'] = 'completed'
    except Exception as exc:
        report.update(outcome='emulation_error', error='%s: %s' % (type(exc).__name__, exc))
    finally:
        try:
            session.close()
        except Exception as exc:
            report['close_error'] = '%s: %s' % (type(exc).__name__, exc)
        if rec is not None:
            try:
                rec.wait(timeout=240)          # рекордер закрывает MP4 сам (--idle); убивать его нельзя
            except subprocess.TimeoutExpired:
                rec.terminate()
                rec.wait(timeout=10)
                report['recorder_killed'] = True
        mp4s = sorted(a.out_mp4.parent.glob(a.out_mp4.stem + '*')) if a.out_mp4 is not None else []
        report['mp4_files'] = [dict(file=str(p), bytes=p.stat().st_size) for p in mp4s if p.suffix == '.mp4']
        if rec_log is not None:
            rec_log.close()
        report['frames_saved_ppm'] = saved
        report['wall_seconds'] = round(time.monotonic() - t_start, 1)
        for event in session.audit:
            if 'sensor_evidence' in event:
                report['sensor_evidence'] = event['sensor_evidence']
        (Path(session.out) / 'a2emu-report.json').write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
        print('DONE', report.get('outcome'), report.get('error', ''), 'ppm saved', saved, 'wall', report['wall_seconds'], flush=True)
    if a.report is not None:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
    return 0 if report.get('outcome') == 'completed' else 1


if __name__ == '__main__':
    sys.exit(main())
