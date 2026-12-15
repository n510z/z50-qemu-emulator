# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 46 runner: launch lv_step46_probe (producer -> StartLV), 3 attempts.

Environment = step 45 mode2ack (SDES + 2016 model): the boot fixtures inside
the probe are the mode2ack base with its StartLV fixture removed. Retry on
emulation_error (S112 intermittent early-boot stall, ~50%). Prints the
verdict fields; exits 0 only on verdict.pass.
"""
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ENV = ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132', 'Z50_SDES_MODEL=1']


def run(out_name='lv-step46-producer', attempts=3, rounds=6):
    out = ROOT / ('reports/%s.json' % out_name)
    if out.exists():
        raise SystemExit('output exists: %s' % out)
    cmd = [sys.executable, str(ROOT / 'emulator/lv_step46_probe.py'),
           '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
           '--prefix', out_name, '--output', str(out),
           '--rounds', str(rounds)]
    for kv in ENV:
        cmd += ['--device-env', kv]
    report = None
    for attempt in range(1, attempts + 1):
        code = subprocess.call(cmd)
        try:
            report = json.loads(out.read_text(encoding='utf8'))
        except (OSError, ValueError):
            report = None
        if report is not None and not report.get('emulation_error'):
            break
        if attempt < attempts:
            print('retry %d after emulation_error: %s'
                  % (attempt, str((report or {}).get('emulation_error'))[:120]))
            out.unlink(missing_ok=True)
    if report is None:
        raise SystemExit('no report produced')
    print('== %s exit %d attempt %d' % (out_name, code, attempt))
    print('producer posts:', len(report.get('producer_posts', [])))
    for post in report.get('producer_posts', []):
        print('  round %d setter_r0 %s flag %s' %
              (post.get('round', -1), post.get('setter_r0'),
               post.get('flag_word_hex')))
    print('transition point hits:', report.get('transition_point_hits'))
    killer = report.get('killer_event') or {}
    print('killer event: op=%s err=%s is_error5=%s'
          % (killer.get('op'), killer.get('err'), killer.get('is_error5')))
    print('startlv:', report.get('startlv'))
    print('watch hits:', len(report.get('watch_hits') or []))
    verdict = report.get('verdict') or {}
    print('VERDICT:', json.dumps(verdict))
    return 0 if verdict.get('pass') else 1


if __name__ == '__main__':
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    raise SystemExit(run(rounds=rounds))
