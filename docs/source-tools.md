# Original analysis tools

The public 2.0 catalog has 286 files. The original 1.5 inventory described below included two additional copies of a study transcript. Both stay with the internal research materials. All 140 code entries are included.

Mirum Analysis Library 1.5.0 includes the analysis source from both requested Git trees and from the original eight-paper corpus. The source registry is searchable in **Original tools** on the local dashboard and in `mirum-analysis source list`. No runtime is included or launched by the analysis commands.

| Origin | Commit or exact source | Imported original script paths |
| --- | --- | ---: |
| Neuroca-Inc/VDM, main, data_analysis | 7d5d6bc31b491ccdd71169b8ed4f249ba2b6e393 | 71 |
| Neuroca-Inc/vdm_rt, sensorimotor-loop, tools/data_analysis | 8c4bf82d149de932ed990c0b81314bfff758b562 | 22 |
| Cognitive_Runtime_Papers.zip | SHA-256 95af3b25361743244e8e653bb8668366d501fc6f3a0bef8fca3385f4b60ea820 | 45 |

The first row includes all 42 Python/shell paths in Aura's scripts folder, all of its nested script folders, and its dashboard HTML template. History is not deduplicated by filename: two tools called `02_four_proofs.py` can have different provenance. Two separate repairs are provided for upstream syntax errors: two copies of the same Python source have escaped f-string quotes, and Aura’s shell wrapper has broken quoting. The original copies are preserved. The repaired shell wrapper was syntax-checked, not run on a complete Aura recording.

`mirum_analysis/source_tools/catalog.json` records each path, source commit and Git-blob ID or nested ZIP member, SHA-256, observed import names, CLI flags and literal historical paths when detectable. It also inventories the 75 inspected archives and every omitted top-level path. Raw recordings, saved states, generated figures and result tables stay external. These are not required to open the dashboard. Supply the corresponding recording/table/archive when running a historical instrument. Original reproduction scripts that render precomputed tables retain that contract; they are not advertised as fresh-test implementations.

## Discover and run

From the extracted library directory with its Python environment active:

```sh
python -B -m mirum_analysis source list
python -B -m mirum_analysis source list 'four_proofs' --repo vdm_rt
python -B -m mirum_analysis source list 'Aura_VDM/aura_analysis_bundle/scripts/' --repo VDM --all
python -B -m mirum_analysis source info 'vdm_rt/tools/data_analysis/03_dynamics_timeseries/02_four_proofs.py'
python -B -m mirum_analysis source verify
```

Use exact catalog IDs when a basename appears more than once. The original CLI receives everything after `--`. For example, pass an archived tick table and per-snapshot metrics as absolute paths:

```sh
python -B -m mirum_analysis source run \
  'vdm_rt/tools/data_analysis/03_dynamics_timeseries/02_four_proofs.py' \
  --work /path/to/new-analysis-output -- \
  --tick_table /path/to/tick_table_full.csv.gz \
  --snapshot_metrics /path/to/snapshot_metrics.csv --out_dir results
```

The above runs the original **all-pairs top-20 hub Jaccard and RQA**, not the dashboard's PCA-state recurrence. It also produces the original script's spectra, burst plots, KDE landscape and adjacent ADC Hellinger table. Native `run --only dynamics` and the v1.4.0 analysis instruments remain available.

Historical Python source sometimes uses fixed absolute paths. `source info` lists detected literals. Prefer original CLI flags where present. When a literal must change, repeat `--map /old/exact/path=/new/path` before `--`; a relative new path is resolved inside the new work directory. The launcher changes only exact string literals at execution, refuses unused bindings, and does not alter the stored script. An upstream helper with its own paths or a script that launches subordinate processes may still require its original input layout. Imported source is inspectable, not automatically executed.

By default the launcher uses Linux bubblewrap with the host filesystem read-only, network namespace isolated and only the newly named work directory writable. Inputs are provided read-only. A Linux distribution may restrict the required namespaces. The explicit `--allow-unisolated` option is for trusted code in a user-controlled environment; in that mode the read-only and network restrictions do not apply. Output includes stdout, stderr, return code, exact selected source digest and supplied argument/path bindings. No credentials are passed intentionally. In the connected dashboard, expand a tool and choose **Run in Mirum job queue**. Enter its original arguments as a JSON array and optional path bindings as a JSON object. Point absolute input paths at folders registered with `--input`; keep outputs relative to the new job directory. The job appears beside native analysis jobs and publishes downloadable files. Its working directory and console logs are separate. The offline catalog only displays commands. For trusted code on hosts without working bubblewrap, the same explicit opt-in is available at service launch as `--allow-unisolated-source-tools`.

Install analysis dependencies in your existing environment or use `python -m pip install '.[historical]'`. Optional legacy standalone web dashboards also use `.[historical-web]`. Some original scripts depend on a compatible external runtime checkout or historical artifacts specified in their READMEs; the capsule does not invent missing runtime code or sample data.

## Paper entry points

- **Four Signatures / Criticality:** search `four_proofs`, `criticality_probe`, and `iaaft_ensemble`; the original `Cognitive_Runtime_Papers/Historical/` routes restore paper-specific reproduction code. The current scaling CLI offers a separate tick-aware analysis.
- **Phase Transitions:** search `reproduce_phase_transitions` and `mirum_regime_observer`. Their calibration/fixture and input contracts are distinct.
- **Dynamic Signal Phase:** search `deep_transduction_regimes` and `analyze_phase_action`. These are not aliases for F13.
- **Complexity Dashboard:** search `dashboard_engine` and the corresponding `reproduce_paper_artifacts`; the current cognitive dashboard is available independently.
- **Causal Density:** search `audit_causal_package` and the Causal Density paper reproducer. Audit entry points verify and analyze supplied paper tables, not a new six-channel conditional VAR from arbitrary telemetry.
- **Integration–Segregation:** search `mirum_isb_recover` and the corresponding original reproducer. Its archived partition tables are not by themselves a new MIP run.
- **Predictive Feature Architectures:** search `analyze_gate`, the paper's archived `run_all.py`, and VDM's `vdm_high_impact_scalar_analysis_v1` unpacked source. Modern keyboard actuation should not be silently mapped to legacy speech.

See `RELEASE_CHECKS.md` for the paths verified and the tests executed. Original repository notices are under `docs/upstream`.
