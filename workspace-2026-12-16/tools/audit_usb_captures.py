"""Verify saved USB block files; this never opens a camera or proves MOV success."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def audit(path):
    document = json.loads(path.read_text(encoding='utf-8'))
    blocks = []
    for m in document.get('measurements', []):
        if m.get('complete'):
            blocks.append((m['file'], m))
    for snapshot in document.get('snapshots', []):
        for name, m in snapshot.get('blocks', {}).items():
            if m.get('sha256'):
                blocks.append((f"{snapshot['stage']}-{name}.bin", m))
    checks = []
    for name, m in blocks:
        target = (path.parent / name).resolve()
        inside = target.is_relative_to(path.parent.resolve())
        data = target.read_bytes() if inside and target.is_file() else None
        checks.append(dict(file=name, address=m.get('address'), length=m['length'],
                           ok=data is not None and len(data) == m['length']
                           and hashlib.sha256(data).hexdigest() == m['sha256']))
    return dict(report=str(path.relative_to(ROOT)), outcome=document.get('outcome'),
                blocks=checks, verified_blocks=sum(c['ok'] for c in checks),
                integrity_passed=bool(checks) and all(c['ok'] for c in checks),
                scope='Integrity of completed blocks only; incomplete sessions remain incomplete')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=ROOT/'reports/v10-hardware-input-audit.json')
    a = p.parse_args()
    if not a.output.resolve().is_relative_to(ROOT):
        p.error('Output must stay inside workspace')
    cases = []
    folder = ROOT/'reports/usb-captures'
    for path in sorted([*folder.glob('*/snapshot.json'), *folder.glob('*/report.json')]):
        try:
            result = audit(path)
            if result['blocks']:
                cases.append(result)
        except (ValueError, KeyError, OSError) as exc:
            cases.append(dict(report=str(path.relative_to(ROOT)), integrity_passed=False, error=str(exc)))
    result = dict(cases=cases, passed=bool(cases) and all(c['integrity_passed'] for c in cases),
                  model_validation=False, recording_verified=False)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'], cases=len(cases),
                         failed=[c['report'] for c in cases if not c['integrity_passed']])))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
