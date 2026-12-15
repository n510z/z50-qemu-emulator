"""Bounded read-only S125 baseline: no camera properties or RAM are written."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/z50_usb'))
from z50_ptp import WpdCamera
from z50_debug import DebugClient
import z50_params as prm

out = ROOT / 'reports/s125-research/camera-baseline.json'
out.parent.mkdir(parents=True, exist_ok=True)
report = {'memory_writes': False, 'selected_ranges_only': True, 'complete': False}
def save():
    out.write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('blocks', 'audit')}), flush=True)

try:
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam:
        info = cam.device_info()
        report['device'] = {k:info[k] for k in ('manufacturer','model','version')}
        save()
        cl = DebugClient(cam)
        cl.ram_via_words = True
        report['protocol'] = cl.probe()
        report['properties'] = {hex(p):cl.property(p) for p in (0xd1a6,0xd0a0,0xd0a4,0xd1f0)}
        save()
        paths = list((ROOT/'output').glob('open-gate-s12[0234]/*.BIN'))
        imgs = {p.parent.name:p.read_bytes() for p in paths}
        addresses = [0x104f4420,0x1136b1b0,0x1136b1c0,0x1136d2b0,0x1136d2c0,
                     0x11369490,0x1136e0e0,0x11e15fd0]
        report['blocks'] = {hex(a):cl.words(a).hex() for a in addresses}
        report['rom_matches'] = [name for name,img in imgs.items() if all(
            img[a-0x10020000:a-0x10020000+16].hex()==report['blocks'][hex(a)] for a in addresses)]
        report['candidate_sha256'] = {name:hashlib.sha256(img).hexdigest() for name,img in imgs.items()}
        report['prm'] = prm.read(cl)
        report['overrides'] = {hex(off):cl.words(prm.P+off).hex() for off in (0x6e0,0xa00,0xa10,0xbe0,0xbf0)}
        report['complete'] = True
        report['audit'] = cl.audit
        save()
except Exception as exc:
    report['error'] = repr(exc)
    save()
    raise
