# SPDX-License-Identifier: GPL-3.0-or-later
"""Export connected video limits, units, quality namespaces and candidate xrefs.

This map describes known contracts; raw literal/BL matches are candidates and
must not be treated as complete data-flow analysis or automatic patch sites.
"""
import argparse
import json
import struct
from pathlib import Path
import build_z50 as b
from find_calls import calls

SYMBOLS = {
    'quality_callback': (0x1014cdb6,'menu property 0x151c: 1=high,0=normal'),
    'recorder_config': (0x10255532,'native resolution=0 is 4K; quality=0 is high'),
    'recorder_force_high': (0x102556f0,'4K quality forced to native 0'),
    'start_gate': (0x1026cb6e,'ordinary duration and additional state predicates'),
    'start_time_branch': (0x1026cbe4,'unsigned lower-than branch after subtracting 1000 ms'),
    'start_limit': (0x1026cea8,'uint32: maximum recordable_ms minus 999'),
    'duration_reader': (0x1026ee8e,'milliseconds; minimum of table/card-dependent capacity'),
    'file_count_reader': (0x1026ee52,'per-recording file budget'),
    'mode_index': (b.INDEX,'index into 30 x 28-byte records'),
    'mode_copy': (b.COPY,'native row copy; S8 jumps to appended hook'),
    'encoder_parameters': (0x10276bec,'builds parameter block; not encoding/completion'),
    'mode_table': (b.TABLE,'+20 maximum bits/sec; +24 average bits/sec'),
    'duration_table': (0x11382fb4,'3 resolutions x 7 fps x 2 qualities, uint32 ms'),
    'file_count_table': (0x11383104,'same indexing, uint32 count'),
}


def occurrences(data, value):
    raw=struct.pack('<I',value)
    out=[];start=0
    while True:
        start=data.find(raw,start)
        if start<0:return out
        out.append(hex(b.BASE+start));start+=1


def export(paths):
    stock=(b.ROOT/'firmware/extracted/z50-eg-stock.bin').read_bytes()
    z30=(b.ROOT/'firmware/extracted/z30-eg-stock.bin').read_bytes()
    if b.sha(stock)!=b.EG_SHA:raise ValueError('Stock reference changed')
    report={'schema':1,'base':hex(b.BASE),'endianness':'little','instruction_sets':['Thumb','ARM memcpy'],
            'quality_namespaces':{'menu_property_151c':{'high':1,'normal':0},'native_mode':{'high':0,'normal':1}},
            'symbols':{},'images':[],
            'limitations':['Raw xrefs include data false positives and miss computed references.',
                           'The map is not an exhaustive list of all recording restrictions.',
                           'Decompiled C is reconstructed; local variable meanings require validation.']}
    for name,(addr,meaning) in SYMBOLS.items():
        report['symbols'][name]={'address':hex(addr),'meaning':meaning,
            'literal_reference_candidates':occurrences(stock,addr),
            'thumb_bl_candidates':list(map(hex,calls(stock,addr)))}
    for path in paths:
        data=path.read_bytes()
        limit=struct.unpack_from('<I',data,0x1026cea8-b.BASE)[0]
        entry={'path':str(path.relative_to(b.ROOT)),'sha256':b.sha(data),
               'start_max_ms':limit+999,'mode_rows':[],'limits':[]}
        for row in range(30):
            address=b.TABLE+row*28
            width,height=struct.unpack_from('<2H',data,address-b.BASE)
            rates=struct.unpack_from('<2I',data,address-b.BASE+20)
            entry['mode_rows'].append({'row':row,'address':hex(address),'width':width,'height':height,
                                      'max_bps':rates[0],'average_bps':rates[1]})
        for res in range(3):
            for fps in range(7):
                for quality in (0,1):
                    off=((res*7+fps)*2+quality)*4
                    word=lambda blob,addr:struct.unpack_from('<I',blob,addr-b.BASE+off)[0]
                    ms=word(data,0x11382fb4)
                    entry['limits'].append({'resolution':res,'fps_id':fps,'quality':quality,
                        'time_address':hex(0x11382fb4+off),'count_address':hex(0x11383104+off),
                        'milliseconds':ms,'files':word(data,0x11383104),
                        'z30_region_30min':{'milliseconds':word(z30,0x115c72c4),'files':word(z30,0x115c7564)},
                        'z30_region_125min':{'milliseconds':word(z30,0x115c736c),'files':word(z30,0x115c760c)},
                        'table_above_start_bound':ms>limit+999})
        entry['constant_candidates']={str(n):occurrences(data,n) for n in (1799000,7500000,1798001,7499001,120000000,60000000)}
        report['images'].append(entry)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=b.ROOT/'reports/video-map.json')
    a=p.parse_args()
    paths=[b.ROOT/'firmware/extracted/z50-eg-stock.bin']+sorted((b.ROOT/'output/install-safe').glob('EG1630*.BIN'))
    report=export(paths)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# Карта ограничений Z50 C2.60','',
           'Сначала проверять всю цепочку: свойство меню → конфигурация рекордера → запись режима → время/число файлов → проверка старта → параметры кодировщика → RTOS/сенсор/кодировщик/SD.', '',
           '**Разные пространства значений:** меню HIGH=1, NORMAL=0; рекордер HIGH=0, NORMAL=1. FPS и resolution также преобразуются штатной функцией.', '',
           '| Узел | Адрес | Значение |','|---|---|---|']
    for name,(addr,meaning) in SYMBOLS.items():lines.append(f'| {name} | `{addr:#x}` | {meaning} |')
    lines += ['', '## Связанные ограничения', '',
              '| Образ | Верхняя граница старта, мс | Строки времени выше неё |', '|---|---:|---:|']
    for r in report['images']:
        lines.append(f"| {Path(r['path']).stem} | {r['start_max_ms']} | {sum(x['table_above_start_bound'] for x in r['limits'])} |")
    lines += ['', '## Формула и пример', '', '```c',
              '// Восстановлено по исполняемым инструкциям; не исходник Nikon.',
              'uint32_t delta = recordable_ms - 1000; // unsigned underflow rejects <1000',
              'if (delta >= start_limit_word) reject_start();',
              '// stock: start_limit_word=1798001 -> [1000, 1799000] ms',
              '// S5..S9: start_limit_word=7499001 -> [1000, 7500000] ms',
              '```', '',
              'S4 уже имеет таблицы Z30 на 125 минут, но старую проверку старта. S5 меняет ещё и проверку. Поэтому одной найденной константы недостаточно.', '',
              'Подробные значения каждой строки, её адрес, Z30-регионы, хеши образов, кандидаты ссылок и вызовов находятся в соседнем JSON. Совпадение числа не разрешает автоматически менять все совпадения.', '',
              'Полная цепочка запуска записи не покрыта. Для S7/S8 отсутствие отказа в проверенных функциях не отменяет отказ на камере.']
    a.output.with_suffix('.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(f"Exported {len(paths)} images and {len(SYMBOLS)} symbols")


if __name__=='__main__':main()
