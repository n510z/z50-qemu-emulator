"""S232 offline: back-end load per profile vs camera outcomes (no device access)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, r"Z:\proshivka\open+lut\s174-tools")
import s228_wide as m  # noqa: E402

OUT = Path(r"Z:\proshivka\emulator\reports\s232-evidence")
OUT.mkdir(parents=True, exist_ok=True)

# name, w, h, pitch, fps, camera outcome (source)
rows = [
    ("stock 4K30", 3840, 2160, 3984, 29.97, "ok: 5 clips to 9.7 s, IIP 5-6, continuous polling (S227)"),
    ("guard 3840x2560 25p", 3840, 2560, 3984, 25, "ok: 60.12 s, 1503 distinct frames, 2 polls (S199)"),
    ("4096s 4096x2304 25p", 4096, 2304, 4240, 25, "4.0 s only, no growth by 4.0 s (S229)"),
    ("4096t 4096x2560 25p", 4096, 2560, 4240, 25, "IIP grows from 4.23-4.84 s in every take > 4.2 s (S229-S230)"),
    ("4096t 4096x2560 24p", 4096, 2560, 4240, 24, "not run (needs a 24p container row)"),
    ("4096x2432 25p (34x20 mesh)", 4096, 2432, 4240, 25, "not built"),
    ("3840x2160 35p", 3840, 2160, 3984, 35, "input queue grew on camera at 35.09 fps (report 17)"),
    ("3840x2160 40p", 3840, 2160, 3984, 40, "AVC estimate 25.37 ms per frame vs 25 ms budget; 35p already grew the input queue on camera (report 17)"),
    ("4096x2160 40p", 4096, 2160, 4240, 40, "not built"),
]
table = []
for name, w, h, pitch, fps, outcome in rows:
    nv12 = pitch * h * 3 // 2
    mbs = (w // 16) * ((h + 15) // 16)
    table.append(dict(name=name, w=w, h=h, pitch=pitch, fps=fps,
                      mpix_s=round(w * h * fps / 1e6, 1),
                      wi_mb_s=round(nv12 * fps / 1e6, 1),
                      avc_mb_per_s=round(mbs * fps),
                      outcome=outcome))
base = next(r for r in table if r["name"].startswith("guard"))
for r in table:
    r["wi_vs_guard"] = round(r["wi_mb_s"] / base["wi_mb_s"], 3)
# Check the plan() frames agree with the simple NV12 size for the camera steps.
plans = {}
for step in ("guard", "4096s", "4096t"):
    pl = m.plan(step)
    plans[step] = dict(w=pl["w"], h=pl["h"], pitch=pl["pitch"], ring=pl["ring"],
                       slot=pl["frame"]["slot"], y=pl["frame"]["y"], uv=pl["frame"]["uv"])
res = dict(note="Back-end write of the NV12 frame (pitch x h x 1.5) per second. Front end (sensor, IMP 3988x2656) "
                "is identical for all Guard-derived steps, so only the back end differs.",
           table=table, plans=plans)
(OUT / "load-table.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
for r in table:
    print(f"{r['name']:28} {r['mpix_s']:7} Mpix/s {r['wi_mb_s']:7} MB/s x{r['wi_vs_guard']:<6} "
          f"{r['avc_mb_per_s']:>8} MB/s(AVC)  {r['outcome']}")
print(json.dumps(plans))
