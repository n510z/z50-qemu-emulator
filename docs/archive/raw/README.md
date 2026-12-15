# Raw research logs (verbatim)

[Русская версия](README.ru.md)

This folder keeps the two append-only research logs of the z50-qemu-emulator
project and the attribution notice of the old documentation tree, exactly as
they were written during the work. They are the primary historical sources for
everything summarised in this repository.

## What is here

| File | What it is | Entries |
|---|---|---|
| [AGENTS-workflow-log.md](AGENTS-workflow-log.md) | The main research workflow log: quality-menu builds (S5…S13), the open-gate campaign (S14…S108), emulator work (S109…S112), kits v2…v10, Ghidra runs, USB debugger. Ends 2026-11-02. | 1148 lines of the original |
| [AGENTS-docs-log.md](AGENTS-docs-log.md) | The continuation log of the same campaign kept in the documentation tree: builds S78…S131, emulator sessions S109…S112, screen/input emulator work S154…S154d. Covers 2026-11-02…2026-11-16. | 1742 lines of the original |
| [NOTICE-docs.md](NOTICE-docs.md) | Attribution notice of the old documentation tree (WonderLantern/Nikon disclaimers, licenses of used components). | 18 lines of the original |

Together the two logs cover dated entries from 2026-10-30 (first hardware
verification of build S11) to 2026-11-16 (S154d). Build numbers that were never
reached by these two logs (S113…S125, S132…S153) are simply absent; the
complete build history distilled from these sources is in
[../../history.md](../../history.md) (English) and
[../../history.ru.md](../../history.md) (Russian).

Each file has a full Russian translation next to it:
[AGENTS-workflow-log.ru.md](AGENTS-workflow-log.md), [AGENTS-docs-log.ru.md](AGENTS-docs-log.md),
[NOTICE-docs.ru.md](NOTICE-docs.md).

## Language and editing rules

- These files are **verbatim historical sources**. The English texts are the
  unchanged originals; each has a full Russian translation next to it
  (`*.ru.md`). Rewriting the originals would destroy their value as evidence.
- Privacy redaction was applied to these copies (and to nothing else):
  public IP addresses were replaced by `A.B.C.D (public IP redacted)`, and
  Windows user-profile paths were replaced by `%USERPROFILE%`. All technical
  content, addresses, dates and outcomes are unchanged.
- No markdown links to repository files were present in the originals, so no
  links were repaired or removed. References to documents outside this
  collection (workspace research files, third-party projects) remain plain
  text and are not included here.

## Safety

The logs describe patched-firmware experiments on a real camera, including
builds that failed on hardware. Do not repeat them from the logs alone: read
the distilled safety rules first — [../../../SAFETY.md](../../../SAFETY.md)
(Russian original: [../../../SAFETY.ru.md](../../../SAFETY.md)). Never
flash any build that the logs mark as rejected, and never claim a hardware
result without a hardware run.

## Provenance

- workspace: Z:\proshivka\emulator\AGENTS.md (copy taken 2026-12-06 →
  AGENTS-workflow-log.md)
- workspace: Z:\proshivka\emulator\docs\AGENTS.md (copy taken 2026-12-06 →
  AGENTS-docs-log.md)
- workspace: Z:\proshivka\emulator\docs\NOTICE.md (copy taken 2026-12-06 →
  NOTICE-docs.md)
