# Verification and integration of the v10 update

[Русская версия](V10-INTEGRATION-REVIEW.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator, 2026-11-03.

The base `z50-project-backup-20261102.zip`, the delta `z50-tz10-changes-20261103.zip` and the accompanying documents were read without modifying the sources on E:. The working folder is only `%USERPROFILE%\Desktop\emulator`. The previous local code is preserved in `upstream/tz10-import/local-before-tz10-complete.zip`. The inventory and the import actions are in `reports/tz10-import-actions.json` and `upstream/tz10-import`.

## Accepted and fixed

- IMP0/1, native configuration probes, the diagnostic builds S71–S77, the SVD and the hardware-data parsing tools were added.
- The builds S71–S77 were reproduced with a SHA-256 match against the archived manifests. The missing diagnostic S66–S68 were also restored with an exact hash match; the first full run revealed precisely their absence.
- The stricter local DMA, ROM, boundary and filter tests were preserved. For the known mode b333 the full real buffer of 1866 pixels in width is verified; the weakened incoming test was not accepted.
- An unknown width/b pair no longer receives an invented hardware stop at eight lines. The unknown-mode error is separated from the measured failure.
- The IMP counter reading, the offset verification, the tile arithmetic and the size overflows were fixed. IMP completion is allowed only in a separate explicitly enabled experimental bridge.
- In the SVD the T1 coefficient address and the description of the trailing field were fixed; the unconfirmed CPU/reset metadata was removed. The `eg_query.py reg` command and the atlas relation tables, missing from the archive, were implemented.
- The boot soak compares the multiplicities of MMIO writes, requires a non-empty trace and a confirmed EXE provenance. Empty identical results are no longer counted as success.
- The PTP probe is limited to the helpers that were actually executed. A call with a null context and any exception are not presented as a reproduction of the S76 hang.
- The USB CLI by default reads RAM via FEE2. An IRQ profile and an offline decoder were added, taking into account the partially published final record of S77.

## Sources of evidence

The incoming separate package `z50-v10/run_tests.py` passed 35 tests. This is an additional check of that package; it does not replace the main suite of the project, QEMU and the physical camera. Its patch/inject/TMonitor materials are preserved as research sources and were not applied to a connected camera.

`reports/v10-tests-final.json` contains the results of the main suite; `reports/v10-validation.json` combines them with the checks of the built EXE. The native helper tests run with explicitly prepared arguments and do not prove a natural Live View start.

On 2026-11-03 the camera was identified as a Z50 with the responding debugger S70R. The full register snapshot and the calibration were preserved. All five blocks of the calibration snapshot matched byte for byte the snapshot transferred on 2026-11-02; 24 mode records matched the S22 table already used by the model. The integrity check of the 25 preserved sessions passed. This is a check of the completed blocks, not a statement that all the original video recording sessions completed successfully.

See `reports/v10-calibration-comparison.json`, `reports/v10-sensor-table-comparison.json`, `reports/v10-hardware-input-audit.json`. The S70R identifier confirms a responding handler but is not a read of the hash of the entire installed firmware.

## Remaining limits

The new square-pixel open gate with a successful MOV finalization is not confirmed. There is no full model of the IMP pixel processing, H.264, or an autonomous StartLV. Additional documents do not fill these gaps with Z50 specifications: their applicability is analysed in [DOCX-REVIEW.md](DOCX-REVIEW.md). The historical VERDICT and reports from the archives are preserved as statements of previous runs, not as results of this build.
