# SPDX-License-Identifier: GPL-3.0-or-later
"""Pack the emulator, tools, documents, decoded evidence and key EG builds into one clean zip.

Read-only for the project. Excluded: QEMU build tree, run folders, SD images, toolchains, Nikon firmware containers, Ghidra
exports, movies, raw capture folders and caches. Key EG builds are modified Nikon code: keep the archive private.
"""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile
import pack_emulator_kit as kit

ROOT=kit.ROOT
BUILDS=('install-safe/EG1630SD','open-gate-s40/EG1630TD','open-gate-s50/EG1630TN','open-gate-s54/EG1630TR','open-gate-s57/EG1630TU','usb-debug-s70r/EG1630UC','open-gate-s82/EG1630UO',
        'open-gate-s94/EG1630V2','open-gate-s96/EG1630V4','open-gate-s97/EG1630V5','open-gate-s98/EG1630V6','open-gate-s102/EG1630VA','open-gate-s103/EG1630VB','open-gate-s104/EG1630VC',
        'open-gate-s105/EG1630VD','open-gate-s106/EG1630VE','open-gate-s107/EG1630VF','open-gate-s108/EG1630VG')
EVIDENCE=('reports/sensor-sweep/results.json','reports/filter-sweep/results.json','reports/s101/results.json','reports/s105/results.json','reports/grid-sweep/results.json','reports/grid-encoder/results.json',
          'reports/preview-compare/sweep.json','reports/preview-compare/strict.json','reports/s98-camera/compare/s97-s98-1080p-wall.png','reports/preview-compare/strict-box9-0.jpg','reports/preview-compare/strict-stock-0.jpg','reports/preview-compare/record.jpg',
          'reports/preview-strict.log','reports/preview-strict2.log','reports/preview-strict3.log','reports/s108-check.log','reports/grid-row5.log','reports/grid-sweep.log','reports/grid-encoder.log','reports/run-tests-20261105.log')
README='''# Z50 open gate: архив на 05.11.2026

Начать с docs/EXPERIMENTS-S1-S108-RU.md (сводка опытов), затем docs/TZ-S109-RU.md (задачи). Полная хронология: docs/AGENTS.md.

- docs/, docs/research/: документы
- emulator/: исходники эмулятора и тесты (QEMU собирается заново, см. docs/emulator-README-RU.md)
- tools/: сборщики прошивок, USB-клиент в tools/z50_usb
- firmware-builds/: ключевые EG, рядом манифесты и INSTALL-RU.md, контрольные суммы в MANIFEST.json
- hardware-evidence/: результаты с камеры без видео

Прошивки: S107 (3840×2160 + метка, файл чище), S108 (настоящий 3280×2160, есть сетка). Обе не проверены кнопками на камере.
EG содержит код Nikon: архив личный, не публикуйте. Оригинальной прошивки здесь нет, сборщикам нужен исходный EG.
Камера: только UHS-I, битрейт не выше штатного High.
'''


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('Output exists')
    entries,missing=[],[]
    for src,dst in kit.ITEMS+[('docs','docs')]:
        s=ROOT/src
        if not s.exists():missing.append(src);continue
        for f in ([s] if s.is_file() else kit.walk(s)):
            if kit.wanted(f):entries.append((f,f'{dst}/{f.relative_to(s).as_posix()}' if s.is_dir() else dst))
    for build in BUILDS:
        base=ROOT/'output'/build
        for f in (base.with_suffix('.BIN'),base.with_suffix('.json'),base.parent/'INSTALL-RU.md'):
            if f.exists():entries.append((f,f'firmware-builds/{base.parent.name}/{f.name}'))
            elif f.suffix.upper()=='.BIN':missing.append(str(f))
    for src in EVIDENCE:
        f=ROOT/src
        if f.exists():entries.append((f,'hardware-evidence/open-gate/'+src.replace('reports/','').replace('/','-')))
        else:missing.append(src)
    seen,manifest={},[]
    with zipfile.ZipFile(a.output,'x',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        z.writestr('README-RU.md',README)
        for f,target in entries:
            if target in seen:continue
            seen[target]=1;data=f.read_bytes()
            if f.suffix.lower() in kit.TEXT_SUFFIX:
                for old,new in kit.REDACT:data=data.replace(old,new)
            z.writestr(target,data);manifest.append(dict(path=target,bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
        z.writestr('MANIFEST.json',json.dumps(dict(files=manifest,missing_sources=missing),indent=1))
    print(json.dumps(dict(zip=str(a.output),files=len(manifest),zip_mb=round(a.output.stat().st_size/2**20,1),raw_mb=round(sum(m['bytes'] for m in manifest)/2**20,1),missing=missing),indent=1))


if __name__=='__main__':main()
