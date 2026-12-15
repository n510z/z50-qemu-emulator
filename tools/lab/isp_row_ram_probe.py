"""Locate the RAM copy of the ISP row table (EG 0x11e07dc4.., row 5 at 0x11e07e64) after a QEMU boot.

Hypothesis: the boot scatter copies EG 0x11d0d614.. to 0xc1800000.., so row 5 lands at
0xc1800000 + (0x11e07e64 - 0x11d0d614). Reads only; reports the candidate and a byte compare.
"""
import argparse, json
from pathlib import Path
from session_z50 import Session

ROOT = Path(__file__).resolve().parents[1]
SRC, DST, ROWS = 0x11d0d614, 0xc1800000, 0x11e07dc4


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, default=ROOT/'output/open-gate-s82c/EG1630UP.BIN')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    image = a.firmware.read_bytes()
    want = image[ROWS-0x10020000:ROWS-0x10020000+0xc0]
    cand = DST + (ROWS - SRC)
    report = dict(firmware=str(a.firmware), candidate=hex(cand), rows_eg=hex(ROWS))
    s = Session(a.output.stem, firmware=a.firmware, sd_image=ROOT/'emulator/.local/sd-lab.img')
    try:
        s.run_to(0x100531bc, seconds=240); s.run_for(1)
        got = bytes(s.remote.memory(cand, len(want)))
        report.update(match=got == want, got_row5=got[0xa0:0xc0].hex(), want_row5=want[0xa0:0xc0].hex(),
                      outcome='completed', provenance=s.provenance)
    except Exception as exc:
        report.update(outcome='emulation_error', error=repr(exc)[:300])
    finally:
        s.close()
    a.output.write_text(json.dumps(report, indent=1), encoding='utf8')
    print(json.dumps({k: report.get(k) for k in ('outcome', 'candidate', 'match', 'error')}))


if __name__ == '__main__':
    main()
