# Open-gate preview comparisons: the camera series of 2026-11-05

[Русская версия](open-gate-compare.ru.md)

This page walks through two sets of files in this repository:
[reports/open-gate/](../reports/open-gate) — 15 small result files — and
[images/open-gate-compare/](../images/open-gate-compare) — 4 images. All of
them belong to the camera-side open-gate series (the S96–S108 build line, the
report dates are 2026-11-05), when the camera was driven over USB (PTP/WPD):
clips were recorded and decoded, preview frames were grabbed over the debug
channel.

**Important and honest:** these are **camera** results, not emulator results
and not QEMU recordings — the files contain PTP commands
(`StartMovieRecord: PTP 0xa004`), WPD errors (`0x800703E3`) and decoded camera
MOVs (`DSC_0080.MOV` and its neighbours). In the emulator repository they are
kept as hardware evidence of the camera behaviour that the emulator models are
checked against (the encoder register protocol, the "two distinct frames" rule
for the preview and so on). The wall photos of the set also serve as scene
inputs of the `native_pipeline_probe.py` probe
([docs/archive/emulator/README.md](archive/emulator/README.md)). The chronicle
of that series in build context — the S98…S108 rows in
[history.md](history.md); the open-gate recipes and outcomes live in the
[z50-open-gate](https://github.com/n510z/z50-open-gate/blob/main/README.md) repository.

## Live size overrides: S101 and S105

- `s101-results.json` — S101 (`EG1630V9.BIN`): live edits of the writer fields.
  The ctl/b370/b398/all/150mbps variants show the same ripple 0.53 at different
  bitrates (72.1 → 27.7 → 149.7 Mbps) — the ripple is not controlled by that
  group; the `0x2006b370` group is refuted. The b374 variant records
  1920×1080 (38.1 Mbps).
- `s105-results.json` — S105 (`EG1630VD.BIN`): 14 size sites from a single
  build. Variant a (3840×2160 + pasp 56/65) — 153.6 Mbps, variant b
  (3280×2160, sar 0/1) — 149.6 Mbps: a real 3:2 is achievable from one build.
  Variant c (the encoder 3840×2560) dies right after the recording starts:
  `OSError('WPD command HRESULT 0x800703E3')`, no file.

## The grid and encoder-width sweeps

- `grid-sweep-results.json/.log` — the T1 input-width sweep on S108: 4000
  gives p28 0.314 (the period 28 remains), 3968 records without metrics. The
  conclusion of the "grid sweep" row in the history: the contributor is the
  encoder width, not T1.
- `grid-encoder-results.json/.log` — the encoder width: 3280 records
  (p28 0.981, period 28.0, right 56), 3328 fails with the error
  `StartMovieRecord: PTP 0xa004`.
- `grid-row5.log` — the row-5 RAM edit and a 1:1 crop: the recorded picture
  does not change (the hypothesis is neither confirmed nor refuted); the
  control clip is 3280×2160, 120 frames, 149.5 Mbps.

## The resizer filter sweep

`filter-sweep-results.json` — 11 filter variants (t2-138, t2-75-nikon,
t2-32-z6, t1-75, t1-75-w3446, nikon-both, stock-308, start-38/50/14,
imp-3446): for each, the residual ripple RMS and the period spectrum were
taken. The best is `nikon-both` (RMS 0.502); `imp-3446` degrades sharply
(RMS 11.1, peaks of 8.83 at period 6.13). The periods 27.87/7.14/8.27 are
present in every variant — the ripple source is not in the swept filter set.

## The sensor input-width sweep

`sensor-sweep-results.json` — 17 variants (chain-s50, w28…w308, a26…b32):
row lines (line_rows) and brightness were taken. The narrow windows 26/28/38
are almost clean (0–2 rows), the wide ones carry hundreds of rows; two runs
were stopped by hand (`client hung`, `watchdog` — marked in the file itself
as a partial fetch).

## The preview: strict runs and the taps sweep

- `preview-compare-strict.json` — strict preview repeats: stock (step
  `0x20004`) and box9 (step `0x20009`) are live — 3 distinct frame hashes
  (`live: true`), residual lines 1.342 and 1.416; box6 never comes alive
  (`live: false`).
- `preview-strict.log`, `preview-strict2.log`, `preview-strict3.log` — three
  series of strict runs with coefficient variants (c25, q5, b1000/b1195/b1400,
  box12): the live variants give lines 0.58–1.67; the ones that never came
  alive end with `Stall: stopping`. The `record (8193, (0,))` / `stop (8193,
  ())` commands in the logs — the recording starts and stops normally during
  the series.
- `preview-compare-sweep.json` — the taps/coefficients sweep of the 9/2 step
  (6 variants): lines 1.255–1.466, live at 8–9 taps.

The preview frames of the series (a wall; by the "two distinct consecutive
frames" rule a variant was only accepted when live):

![Camera preview, the strict stock run (step 0x20004): a wall, three distinct live frames, residual lines 1.34](../images/open-gate-compare/preview-compare-strict-stock-0.jpg)

![Camera preview, box9 (step 0x20009): a flat 9-tap filter, live, lines 1.416](../images/open-gate-compare/preview-compare-strict-box9-0.jpg)

![A camera preview frame from the run with recording (in the logs of the series the recording starts and stops by the 8193 commands)](../images/open-gate-compare/preview-compare-record.jpg)

## The stable build S108 check

`s108-check.log` — the S108 check (`EG1630VG.BIN`): three decoded clips
(3280×2160 23.98p and 29.97p at ~158 Mbps; 1920×1080 29.97p at 43.1 Mbps, no
lines), five 1080p↔4K USB cycles alive (the `0x31a`/`0x20009` codes), the
"preview vs record" comparison: scale 0.99, dy 6. The comparison sheet:

![A comparison of camera wall recordings: S97 3280×2160 (the 13/8 filter and the right band) against S98 3840×2160 (full width, window 26) and 1080p of the same S98 firmware; columns: as is ×2, contrast ×10, the row-only pattern ×40](https://github.com/n510z/z50-open-gate/blob/main/collection/figures/images/open-gate-compare/s98-camera-compare-s97-s98-1080p-wall.png)

The description of all 15 files with tags — in the table of
[reports/README.md](../reports/README.md).

## Provenance

- workspace: [`emulator/hardware-evidence/open-gate`](../workspace-2026-12-16/hardware-evidence/open-gate/) — the source folder of the camera-side results of the series (copies: [../reports/open-gate/](../reports/open-gate) and [../images/open-gate-compare/](../images/open-gate-compare)).
- workspace: [`emulator/hardware-evidence/open-gate/run-tests-20261105.log`](../workspace-2026-12-16/hardware-evidence/open-gate/run-tests-20261105.log) — the full log of that series (123 KB of text, not copied into the repository).
- The build context of S96–S108: the S98…S108 rows in [history.md](history.md) (the original source — the working kit's logs).
