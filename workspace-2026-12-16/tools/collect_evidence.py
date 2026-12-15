"""Record source provenance, issue context, and bounded local disassembly."""
from pathlib import Path
import concurrent.futures
import contextlib
import datetime
import hashlib
import json
import struct
import subprocess
import sys
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'python-libs'),str(ROOT/'tools')]
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from inspect_code import disasm
BASE=0x10020000

def get_json(url):
    # Use the OS TLS trust store via curl; no certificate checks are disabled.
    raw=subprocess.check_output(['curl.exe','--fail','--silent','--show-error',
                                 '--retry','2','--max-time','40','-L',url])
    return json.loads(raw)

def main():
    sources=[]
    for repo in sorted((ROOT/'upstream').iterdir()):
        if not (repo/'.git').exists(): continue
        def git(*args):
            return subprocess.check_output(['git','-C',str(repo),*args],text=True).strip()
        sources.append({'name':repo.name,'url':git('remote','get-url','origin'),
                        'commit':git('rev-parse','HEAD'),
                        'commit_date':git('show','-s','--format=%cI','HEAD'),
                        'dirty':bool(git('status','--porcelain'))})
    (ROOT/'reports/source-snapshots.json').write_text(json.dumps(sources,indent=2),encoding='utf-8')
    repo_names=['wonder-lantern-z30','WonderLantern-z6','nikon-fw-key-tool']
    issues={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        tasks={pool.submit(get_json,f'https://api.github.com/repos/WonderLantern/{n}/issues?state=all&per_page=100'):n for n in repo_names}
        for future in concurrent.futures.as_completed(tasks):
            n=tasks[future]
            try:
                entries=future.result()
                issues[n]=[]
                for item in entries:
                    row={k:item.get(k) for k in ('number','title','state','html_url','body','created_at','updated_at')}
                    if item.get('comments'):
                        row['comments']=get_json(item['comments_url'])
                    issues[n].append(row)
            except Exception as exc: issues[n]={'error':str(exc)}
    (ROOT/'reports/upstream-issues.json').write_text(json.dumps(issues,ensure_ascii=False,indent=2),encoding='utf-8')
    z50=(ROOT/'firmware/extracted/z50-eg-stock.bin').read_bytes()
    z30=(ROOT/'firmware/extracted/z30-eg-stock.bin').read_bytes()
    def word(blob,a): return struct.unpack_from('<I',blob,a-BASE)[0]
    with (ROOT/'reports/z50-disassembly.txt').open('w',encoding='utf-8') as f,contextlib.redirect_stdout(f):
        for label,addr,size in [
                ('mode index and reader',0x103542dc,0x12c),
                ('property resolver',0x100c484c,0x7c),
                ('recording file count',0x1026ee52,0x3c),
                ('recording setup part 1',0x1026e104,0x68),
                ('recording setup part 2',0x1026e188,0x70),
                ('MTP builder candidate',0x1053c0dc,0xa0),
                ('orientation getter candidate',0x101af4ce,0x3a),
                ('movie configure candidate',0x102c4eda,0x4c),
                ('histogram gate candidate',0x1040db82,0x38),
                ('header verifier setup',0x101b91ee,0x84),
                ('digest key setup',0x101c0806,0x22),
                ('digest verifier',0x101c194a,0x84)]:
            print('\n'+label)
            disasm(z50,addr,size)
        print('\nWi-Fi table candidate, no patch applied:')
        for a in range(0x112b6d60-36,0x112b6d60+48,12):
            print(hex(a),z50[a-BASE:a-BASE+12].hex())
        print('\nPotential slow-motion limit:')
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB); md.detail=True;md.skipdata=True
        from capstone.arm_const import ARM_OP_MEM,ARM_REG_PC
        for ins in md.disasm(z50[0x1026e000-BASE:0x1026f008-BASE],0x1026e000):
            if ins.mnemonic.startswith('ldr') and ins.id:
                for operand in ins.operands:
                    if operand.type==ARM_OP_MEM and operand.mem.base==ARM_REG_PC:
                        literal=((ins.address+4)&~3)+operand.mem.disp
                        if literal==0x1026effc:
                            print('Reference to 180000ms literal:',hex(ins.address),ins.mnemonic,ins.op_str)
                            disasm(z50,ins.address-24,72)
        print('\nProperty 0x11a3 is NOT assumed portable:')
        z50_groups=word(z50,0x100c4c58)
        z50_desc=word(z50,0x100c4c5c)
        print('resolver literal values',hex(z50_groups),hex(z50_desc))
        # Only record raw literal evidence; table roles require interpretation.
        print('updater callback',hex(word(z50,0x101b95f0)))
        print('updater seed source outside EG',hex(word(z50,0x101b95fc)))
        print('EG range',hex(BASE),hex(BASE+len(z50)))
    print('Saved',len(sources),'repository commit snapshots and upstream issues.')
    for name,items in issues.items():
        if isinstance(items,list):
            for item in items: print(name,item['number'],item['title'])

if __name__=='__main__': main()
