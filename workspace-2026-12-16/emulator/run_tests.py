# SPDX-License-Identifier: GPL-2.0-or-later
"""Run real libraries and native unit tests; any skip makes acceptance fail."""
import argparse
import importlib
import json
from pathlib import Path
import sys
import time
import unittest

from run_evidence import ROOT, qemu_binary, fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'reports/tests.json')
    parser.add_argument('--pattern', default='test*.py')
    args = parser.parse_args()
    report = dict(command=[sys.executable, *sys.argv], passed=False, skipped=0,
                  scope='unit/native-helper tests; does not establish T1-T7 integration acceptance',
                  live_view_verified=False, recording_verified=False)
    start = time.monotonic()
    try:
        report['libraries'] = {}
        for name in ('capstone', 'keystone', 'unicorn'):
            module = importlib.import_module(name)
            report['libraries'][name] = dict(version=module.__version__, file=module.__file__)
        report['qemu'] = fingerprint(qemu_binary())
        paths = sorted({*ROOT.glob('firmware/extracted/*.bin'), *ROOT.glob('output/**/*.BIN'),
                        *ROOT.glob('output/**/*.eg.bin')})
        report['firmware_inputs'] = [fingerprint(path) for path in paths]
        if not paths:
            raise RuntimeError('No EG images available')
        suite = unittest.defaultTestLoader.discover(str(ROOT/'emulator'), pattern=args.pattern)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        report.update(tests_run=result.testsRun, skipped=len(result.skipped),
                      skipped_tests=[(str(t), reason) for t, reason in result.skipped],
                      failures=[(str(t), error) for t, error in result.failures],
                      errors=[(str(t), error) for t, error in result.errors],
                      expected_failures=[(str(t), error) for t, error in result.expectedFailures],
                      unexpected_successes=[str(t) for t in result.unexpectedSuccesses],
                      passed=result.wasSuccessful() and result.testsRun > 0 and not result.skipped
                      and not result.expectedFailures)
    except Exception as exc:
        report['setup_error'] = repr(exc)
    report['elapsed_seconds'] = round(time.monotonic() - start, 3)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: report.get(k) for k in ('passed', 'tests_run', 'skipped', 'setup_error')}))
    return int(not report['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
