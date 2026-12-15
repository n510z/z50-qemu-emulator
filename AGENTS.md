# AGENTS — rules for AI agents and contributors

[Русская версия](AGENTS.ru.md)

Instruction file for AI assistants; it is bilingual like the rest of the
documentation: [`AGENTS.ru.md`](AGENTS.ru.md) (Russian) and `AGENTS.md` (English). Human-readable
entry points are [README.md](README.md) (EN) and [README.ru.md](README.ru.md) (RU).

This repository holds the documentation, builders, patches and evidence of the
Nikon Z50 firmware research (emulator + patched-firmware experiments) — not
the firmware itself. Read the rules below before touching anything.

## 1. Read SAFETY.md first

- Before running, building or flashing anything, read [SAFETY.md](SAFETY.md)
  (Russian original: [SAFETY.ru.md](SAFETY.md)). It distils every safety
  rule learned in the hardware campaign, with dates and builds.
- Never flash a build marked rejected in [docs/history.md](docs/history.md);
  the register of never-flash builds is at the end of that document.

## 2. What must never be committed

- Stock Nikon firmware in any form (containers `*.BIN` such as `EG1630*`,
  `Z_*.bin`, dumps, decompile trees, NOR partitions, Ghidra projects).
- Produced firmware/EG builds of our own: builds live outside the git tree
  (release assets if published), never in it.
- Third-party firmware blobs and third-party PDFs: link + SHA-256 instead.
- Build products larger than 200 KB; `.gitignore` encodes the forbidden
  classes. Allowed: our own small artifacts (patches, diffs, logs, JSON,
  screenshots), each ≤ 200 KB.

## 3. Honesty about evidence

- A QEMU result is not a camera result, and a Unicorn/host-stand result is
  neither. Never claim a hardware result without a recorded hardware run.
- Use the common evidence tags everywhere: `[CAM]` (confirmed on the physical
  camera), `[QEMU]` (real firmware code executed in QEMU), `[UNI]`
  (Unicorn/host stand), `[STATIC]` (derived from bytes/disassembly), `[HYP]`
  (hypothesis), `[PLANNED]` (not done). Never lump static analysis with
  camera tests.
- Report rejected, unknown and emulation-error outcomes separately; never
  turn an unmodeled peripheral into an unreported success stub.

## 4. Working rules

- Run one QEMU instance at a time, and keep active session directories on
  local disk (the collection root is a slow network drive).
- Build firmware only through the builders/generator (see
  [docs/firmware-and-builds.md](docs/firmware-and-builds.md)); manual binary
  patches and patch-bypass scripts are rejected. Record SHA-256 of every
  build; keep originals and saved builds intact.
- Do not write to the EG image region at run time and do not break the
  proven hardware laws (resizer phases ≤ 5, T1 cycle S ≥ 12, IMP rectangle
  `W_rect = W_in − 20`, sensor window start ≡ 2 mod 12) — see [SAFETY.md](SAFETY.md).

## 5. Documentation rules

- Documentation is bilingual: Russian `name.ru.md` (primary) + English
  `name.md` (full translation, not a summary). Line 3 of every pair is the
  cross-link to the sibling.
- The raw research journals ([docs/archive/raw/](docs/archive/raw/README.md))
  are verbatim English sources with a full Russian translation each; they are
  not rewritten. The license text (`COPYING`) stays verbatim.
- No local absolute paths and no personal data in documentation: public IPs
  are redacted as `A.B.C.D (public IP redacted)`, Windows profiles as
  `%USERPROFILE%`, personal logins neutralised. Workspace references only in
  a `Provenance` block at the end of a document.
- Every status claim must carry its evidence tag; status legends live in the
  READMEs and in [docs/history.md](docs/history.md).

## 6. Where things live

- [docs/history.md](docs/history.md) — the log of what was tried, build by
  build (S5…S154 era); [docs/history.ru.md](docs/history.md) is the
  Russian original. Update it (both languages) when you repeat an experiment
  or add a build.
- `docs/` — setup, build, usage, capabilities, upstream repos, sources audit.
- `patches/` — builders and patch sources; `reports/` — evidence exports;
  `hardware-evidence/` — camera-side artifacts; `images/` — screenshots.
- Raw verbatim research logs: [docs/archive/raw/](docs/archive/raw/README.md)
  — historical sources, do not rewrite them.
