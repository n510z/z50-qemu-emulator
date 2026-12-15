"""Index existing reconstructed C with hashes, warnings and explicit annotations.

This is an inventory of exported functions, not whole-firmware coverage or a
proof that every decompiler edge is real. Original exports are never modified.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SUPERSEDED = {'ghidra-capture-ready', 'ghidra-capture-ready-v2', 'ghidra-capture-ready-v3'}


def build():
    annotations = json.loads((ROOT / 'research/open-gate-symbols.json').read_text(encoding='utf-8'))
    exports, digests = [], {}
    for folder in sorted((ROOT / 'reports').glob('ghidra-*')):
        if not folder.is_dir() or folder.name in SUPERSEDED:
            continue
        manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8-sig'))
        firmware = Path(manifest['firmware'])
        if not firmware.is_file():
            raise ValueError(f'Missing input for {folder}: {firmware}')
        if firmware not in digests:
            digests[firmware] = hashlib.sha256(firmware.read_bytes()).hexdigest()
        if digests[firmware] != manifest['sha256']:
            raise ValueError(f'Input changed since export: {folder}')
        if (folder / 'COMPLETE.txt').read_text().strip() != manifest['project']:
            raise ValueError(f'Incomplete export: {folder}')
        calls = []
        if (folder / 'calls.tsv').exists():
            with (folder / 'calls.tsv').open(encoding='utf-8') as stream:
                calls = list(csv.DictReader(stream, delimiter='\t'))
        for source in sorted(folder.glob('*.c')):
            match = re.match(r'^([0-9a-fA-F]{8})_(.+)$', source.stem)
            if not match:
                continue
            address = '0x' + match[1].lower()
            text = source.read_text(encoding='utf-8')
            asm = source.with_suffix('.txt')
            exports.append({'address': address, 'annotation_name': match[2],
                            'firmware_sha256': manifest['sha256'], 'export': folder.name,
                            'c': source.relative_to(ROOT).as_posix(),
                            'assembly': asm.relative_to(ROOT).as_posix() if asm.exists() else None,
                            'warnings': re.findall(r'WARNING:[^\n]*', text),
                            'decompiler_calls': [r for r in calls if r['function'].lower() == match[1].lower()],
                            'review': annotations['symbols'].get(address),
                            'runtime_verified': False})
    return {'schema': 1, 'scope': 'existing targeted exports only; names are research annotations',
            'export_count': len(exports),
            'unique_firmware_functions': len({(e['firmware_sha256'], e['address']) for e in exports}),
            'superseded_exports_excluded': sorted(SUPERSEDED),
            'annotations': annotations, 'functions': exports}


def markdown(report):
    lines = ['# Атлас исследуемого кода Nikon Z50', '',
             '[Путь к open gate и результаты проверок](../../research/OPEN-GATE-RU.md).', '',
             f"В каталоге {report['export_count']} экспортов, {report['unique_firmware_functions']} разных пар SHA-256/адрес.",
             'Это весь имеющийся целевой экспорт, не вся прошивка. Число ещё не найденных функций неизвестно.',
             'Имена — исследовательские аннотации. Отсутствие предупреждения Ghidra не доказывает правильность C.',
             'SHA-256 каждого входного EG повторно проверен. Кандидаты вызовов и предупреждения сохранены в JSON.', '',
             '| Адрес | Аннотация | Сборка / экспорт | C | ASM | Предупреждения |',
             '|---|---|---|---|---|---:|']
    for e in sorted(report['functions'], key=lambda x: (x['address'], x['export'])):
        name = (e['review'] or {}).get('meaning', e['annotation_name'])
        asm = f"[ASM](../../{e['assembly']})" if e['assembly'] else 'нет'
        lines.append(f"| `{e['address']}` | {name} | `{e['firmware_sha256'][:12]}` / {e['export']} | "
                     f"[C](../../{e['c']}) | {asm} | {len(e['warnings'])} |")
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=ROOT / 'reports/firmware-atlas')
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new directory to preserve the previous atlas')
    report = build()
    args.output.mkdir(parents=True)
    (args.output / 'atlas.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (args.output / 'INDEX.md').write_text(markdown(report), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('export_count', 'unique_firmware_functions')}))


if __name__ == '__main__':
    main()
