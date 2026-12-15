# Mirum / VDM analysis standard · v1

An instrument reads a recording and produces an independently checkable measurement. The library owns acquisition, common checks, serialization and delivery. An instrument owns its definition, assumptions, units, controls, exclusions and tests.

## Paths used in the guides

Each shell example uses explicit paths. Set `RUN` to the root of one recording, `TICKS` to a scalar table or compatible journal, and `OUT` to a working directory outside the source package and recordings. Paths for specialized inputs are identified in their respective guides. Every generated directory needs a fresh name. Use an external directory for control inputs, tests and generated measurements.

## 1. Identify the observation

Record a stable input path, exact bytes, runtime version or source digest when present, run, intervention arm, seed, clock and selection. Use closed logs. Finish a recording or use a detached copy before analyzing it. The dispatcher checks file size, identity and modification metadata across analysis and hashing. Read access cannot isolate an actively mutating producer.

- Accept a scalar CSV, JSONL, gzip variant, optional Zstandard stream, explicit ZIP tick member, native run directory or an instrument-specific input. A ZIP containing several tick tables requires a precise member path.
- Use `tick`, `t` or `endo_tick` as the endogenous integer coordinate. If simultaneously present and conflicting, supply an explicit `--clock`. The `tick_idx` fallback counts rows. Identify row-based results as such. `evt_t` can lag the emitting record and belongs to its producer. A full Engram records a completed update and the next pre-ingest boundary. Keep both visible.
- Read tick messages in log order. Reject malformed JSON, duplicate keys, duplicate headers, reversed or repeated ticks, mixed declared run IDs within a stream and mixed arms without an explicit choice. Numeric scalar projection keeps missing cells empty, skips opaque hashes and text, and extracts flat metrics, telemetry and numeric UTD spool fields. A column with only missing or nonnumeric values cannot serve as a signal.
- Select a single arm with `--arm NAME`. Use `--start A --stop B` for [A,B). The default scalar budget is 250,000 selected ticks. The numeric rows and result tables reside in memory. Use explicit bounded intervals on modest hardware. Logs are parsed sequentially and the selected rows are retained. Graph operations use sparse topology. Each instrument documents additional limits.
- A parent may contain ordered `session-*` folders. Multiple native telemetry sessions require matching runtime identity, monotonically increasing ticks and agreement with available end records. Within a session, recognized earlier `archived/*/` rotation files precede the current tail. An explicit file selects only that file. Gaps split supported temporal calculations. Missing ticks remain absent. If an input has several independent runs, submit each separately.
- Require the same acquisition scope for every section of a report. To select a time span or arm on a heterogeneous recording, supply `--only telemetry,dynamics` or another tick-only list. Streams with no matching selector receive a separate run. Graph directories should hold one compatible series. Verify persistent indexing and germ before interpreting drift.
- Use trusted recordings. The library parses scientific formats including native HDF5, NumPy archives, JSONL and ZIP. File validation is a measurement guard. It does not make hostile binary archives safe.

## 2. Scalar definitions

| Measure | Definition | Guard |
|---|---|---|
| `H` | Average weight times active synapses | Positive active count and both observations |
| `H_topo` | `H + 0.01 × b1` | Prefer `b1_value`, otherwise `complexity_cycles`. Leave absent if neither exists |
| `S` and `F` | Recorded connectome entropy and `H − S` | Preserve native units. These are historical scalar proxies |
| `diss_frac` | abs(ω) / (abs(ω) + abs(a) + 10⁻³⁰) | Both coefficients observed |
| `gate_expected` | Clamp the maximum of `sie_runtime_valence_01` and `sie_v2_cached_valence_01` into [0,1] | Compare `sie_gate` within 10⁻⁷. Same-step computed valence is a different observation |
| `clock.seconds` | Positive difference between adjacent recorded timestamps | Same clock at both endpoints, in one session. Prefer ts, wall_time_s, run_elapsed_s, exo_time_s in that order. Check the clock column for mixed sources |
| `ute_activity` | Either recorded UTE count is positive. Use an explicit binary `has_input` only if counts are absent | Retain the historical flag separately and count disagreement. A missing observation stays unknown |
| `response` | Group positives across at most two quiet ticks. For width w, compare mean [t,t+w) minus mean [t−w,t) at an onset and a nearby all-quiet reference | Require w quiet preceding ticks and a fully observed activity window. Greedily choose the nearest nonoverlapping quiet reference, earlier first on ties. Exclude overlaps with eligible onset windows and previously used controls. Onset windows may overlap each other. Report observed pairing counts |
| `compare` | B minus A per signal, only on jointly observed integer coordinates | Report unpaired ticks and exact first difference. Repeated seeds and overlapping windows are dependent observations |

`response` describes activity around UTE, including internal receptor traffic. The physical test for action-contingent learning needs controlled input, a measured intervention and retained influence on a later observation. A fit, information score, phase label or behavioral coincidence alone cannot supply that experimental contrast.

## Instrument guides

| Question | Instrument |
|---|---|
| Which clock resolves a repeating signal? | [Periodicity](periodicity.md), [phase locking](phase_lock.md), [field clock](field_clock.md) |
| Which signals and windows feed the original cognitive measures? | [Cognitive dynamics](cognitive.md) |
| What changes with scale, support or lag? | [Dynamics](dynamics.md), [scaling](scaling.md), [flow and joint information](flow.md) |
| Did actions and feedback cross the boundary? | [Events](events.md), [capture and queues](capture.md) |
| How did cells and walkers respond? | [Pulse](pulse.md), [horizons](horizons.md), [field](field.md), [variance and traffic](field-and-traffic.md) |
| How does connectivity change? | [Graph](graph.md), [trails](trails.md), [turnover and divergence](turnover.md) |

Preserve historical and corrected definitions separately. Keep formula changes distinct from estimator changes, units, cohort selection and regularization.

## 3. Input and output contract

The public `analyze` and `compare` calls construct a Job. `results[name]` returns a dictionary with `metrics`, `warnings` and `tables`. File instruments also declare every consumed `inputs` path. Tables are named sequences of flat dictionaries. Leave undefined values as `None` and explain the missing support. Use finite scalar values. A count of zero requires an observed denominator or a clear count of eligible records. Suppress raw user text in standard outputs.

For each saved job, `result.json` follows the [versioned JSON schema](result.schema.json). It records environment, exact parameters, numbered input roots, file hashes, measured values, warnings, table columns and row counts. CSV stores unrounded numeric results. Open `report.html` to choose a table and build plots. Use the CSV files to inspect every row. CSV strings with spreadsheet formula prefixes receive a leading apostrophe. Empty tables have zero rows and a null path. Choose a fresh destination outside the recordings and the software directory. The writer seals the result with `SHA256SUMS`. Verification checks delivered contents, plus original bytes when `--inputs` is given. Checksums detect byte drift. They provide no signer identity.

`run` and `compare` return 0 once a readable report has been produced. Inspect coverage and disagreements before interpreting the result. Input or command errors return 2. A successful process exit records execution. Interpret results against the measured support and controls.

## 4. Adding another instrument

1. Inspect existing instruments with `python -m mirum_analysis list`. Check their inputs and measurements before adding a new route. Decide whether the change reproduces an earlier method, corrects it or defines a separate readout.
2. Implement a pure module under `mirum_analysis`. A scalar instrument accepts ordered numeric dictionaries and an explicit seed. A file instrument accepts a path, returns the consumed paths and reads only its own format. Never import an arbitrary source ZIP or modify a recording.
3. Give the method one permanent name in `engine.INSTRUMENTS`, add it to the appropriate route and dispatch implementation, and update tests and documentation. Keep route discovery narrow. A new version must not silently change the meaning of an existing field.
4. Record support, unit, clock, field choices, missing-data policy, memory bounds, uncertainty or null where applicable, and failure behavior. Include one historical or current replay, a counterexample and a control. Check at least one observable by an independent route. Compare source hashes before and after the run.
5. Exercise the route against temporary inputs, validate its JSON descriptor and test it again from a fresh extraction. Keep recordings, generated dashboards, benchmark outputs and runtime copies in their own working directory outside the tool package. Increment the minor library version for compatible new instruments and the major schema version for incompatible changes. Preserve earlier results with the tool version that generated them.

```python
def analyze(rows, *, seed=0):
    seen = [r for r in rows if "pulse_spikes" in r]
    return {
        "metrics": {"observed": len(seen),
                    "total": sum(r["pulse_spikes"] for r in seen) if seen else None},
        "tables": {"counts": [{"tick": r["tick"], "count": r["pulse_spikes"]} for r in seen]},
        "warnings": [] if len(seen) == len(rows) else ["Incomplete spike observations."],
    }
```

Use this as an interface illustration. The production pulse route already verifies the spike totals against the native stream.

## Nexus recordings

Select the closed `run/` directory or its enclosing job output. Nexus writes one flat session with names of the form `<name>_<Germ SHA-256>_<kind>_<UTC>.<ext>`. The readers resolve each role to the physical path, and reports keep the original names and hashes. They reject mixed identities and duplicate active streams. Existing runs with `session-*` folders retain their original interpretation. Inspect a standalone Germ JSON or HDF5 Engram with `python3 -B -m mirum_analysis inspect "$FILE"`.

Selecting a Nexus recording joins the event journal and telemetry by exact tick. Selecting an individual event file reads the native signal values alone. The clock report exposes wall seconds, active seconds, work phase, tick duration, the selected coordinate and, when captured, the update duration. Tick duration includes active time between boundaries. Update duration measures the update after pacing. Adjacent differences exclude gaps and session boundaries. A stopped organism can have a valid Engram and accepted messages before its first update. At that boundary, the available views show the graph and motor receipts.

Cross-check streams and complete recording analysis include the writer receipt in `journal_checks.csv` when available. The checks compare published and written counts, per-tick counts, raw sizes, losses, queued messages and closure status. A writer may omit a stream that received zero records. The report hashes the inspected journals for later verification. A size comparison alone cannot detect a same-size alteration made before that first hash. Each check has its own agreement field.

The pending reader checks continuation inputs against the local parent receipt, the end record and the saved ordered queues. It includes deliveries after the last completed tick. Parent receipt paths are never traversed. The horizons reader obtains the proprioceptor identity directly from the embedded device in Nexus Engrams.
