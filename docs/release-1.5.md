# Mirum Analysis Library 1.5.0 release checks
2026-12-15 UTC

## Complete tool-source intake

Pinned GitHub tree responses reported no truncation. Every downloaded source candidate and ZIP matched the pinned Git blob SHA-1 and size. The source catalog carries SHA-256 for all 288 bundled tool, support, documentation and repair files. It retains the member inventory of 75 examined ZIPs, including nested ZIPs. The VDM and sensorimotor direct Python/shell path sets matched their Git trees exactly. Archive-contained tool source was added in its own original subtree, not flattened or substituted. Counts: 71 VDM, 22 sensorimotor, 45 additional paper-source script paths; 2 repairs. All 42 Aura script paths are included. Historical run data and generated artifacts are not inside the release.

All Python sources were compiled without execution and shell sources were checked with `bash -n`. Three pinned original paths (two byte-identical copies of one Python file, and one shell wrapper) fail parsing upstream. All three are preserved and flagged. Both separately labeled repairs pass their syntax checks. No claim is made that all original data-bound scripts ran end to end.

## Executed on the original saved evidence

| Launch through `mirum-analysis source run` | Outcome |
| --- | --- |
| Sensorimotor `02_four_proofs.py` | Ran on the original two paper tables. 1,738 RQA recurrence points at θ=.30, RR .007403936269915651, and generated the ADC Hellinger time series. |
| Aura `02_four_proofs.py` | Ran independently on the same historical paper inputs; agreed on the RQA witness and generated the Hellinger series. |
| Sensorimotor `derive_h.py` | Generated the scalar output from the archived full tick table. |
| Original B1Z PFA package reanalysis | Verified 36 original manifest entries; 68,403 ticks, 312 emissions, 60 recorded boundary spikes. Same-tick gate AUC matched the archive exactly and AP differed by 1.1×10⁻¹⁶. |
| Causal Density archive audit | Original package hashes passed; recomputed summary counts from the archived significance matrices and stationary entropy from π. Raw transition matrices and native replay prerequisites were reported absent in that package; this is not an independent fresh conditional VAR run. |
| Integration–Segregation archive audit | Ran its original archived-table audit and retained its missing-member assessment; this is not a fresh MIP run on current Mirum. |

## Integration and install

- The local dashboard served the full searchable catalog and its JavaScript. A real authenticated dashboard request rejected an input outside registered roots and rejected a parent-directory escape. An accepted request queued the original H tool, completed it in the existing job queue, and made its output downloadable. No runtime was connected or started for the test. This cloud verification used the explicit unisolated option because its container prohibits bubblewrap's network namespace; default isolation is not silently disabled.
- Built and installed the wheel into a fresh virtual environment using the skill’s checksum-checking offline installer. The installed agent CLI verified every bundled source byte. The skill passed Codex’s SKILL.md validator.
- Source version selectors: `VDM@7d5d6bc31b491ccdd71169b8ed4f249ba2b6e393:data_analysis` and `vdm_rt@8c4bf82d149de932ed990c0b81314bfff758b562:tools/data_analysis`. Original paper-bundle and release SHA-256 values are pinned in the catalog and manifest.
