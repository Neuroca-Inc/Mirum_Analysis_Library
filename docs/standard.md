# Mirum / VDM analysis standard · v1

An instrument reads a recording and produces an independently checkable measurement. The library owns acquisition, common checks, serialization and delivery. An instrument owns its definition, assumptions, units, controls, exclusions and tests.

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

See [timing](periodicity.md), [dynamics](dynamics.md), [flow](flow.md), [events](events.md), [pulse](pulse.md) and [graph](graph.md) for individual definitions. Preserve historical and corrected definitions separately. Keep formula changes distinct from estimator changes, units, cohort selection and regularization.

## 3. Input and output contract

The public `analyze` and `compare` calls construct a Job. `results[name]` returns a dictionary with `metrics`, `warnings` and `tables`. File instruments also declare every consumed `inputs` path. Tables are named sequences of flat dictionaries. Leave undefined values as `None` and explain the missing support. Use finite scalar values. A count of zero requires an observed denominator or a clear count of eligible records. Suppress raw user text in standard outputs.

Each saved result carries the [versioned JSON schema](result.schema.json), environment, exact parameters, numbered input roots, file hashes, measured values, warnings, table columns and row counts. CSV stores unrounded numeric results. HTML uses limited previews and a sampled plot of up to 24 changing fields. CSV strings with spreadsheet formula prefixes receive a leading apostrophe. Empty tables have zero rows and a null path. A fresh destination and a final SHA256SUMS are mandatory. Verification checks delivered contents, plus original bytes when `--inputs` is given. Checksums detect byte drift. They provide no signer identity.

`run` and `compare` return 0 once a readable report has been produced. Inspect coverage and disagreements before interpreting the result. Search returns 1 on no matches. Input or command errors return 2. Check the whole evidence branch before promoting a finding to the registry. An execution grants no publication authority.

## 4. Adding another instrument

1. Search the original catalog by filename, method, aliases and import. Record the representative SHA-256 and the statement it actually measured. Decide whether the change reproduces an earlier method, corrects it or defines a separate readout.
2. Implement a pure module under `mirum_analysis`. A scalar instrument accepts ordered numeric dictionaries and an explicit seed. A file instrument accepts a path, returns the consumed paths and reads only its own format. Never import an arbitrary source ZIP or modify a recording.
3. Give the method one permanent name in `engine.INSTRUMENTS`, add it to the appropriate route and dispatch implementation, and update tests and documentation. Keep route discovery narrow. A new version must not silently change the meaning of an existing field.
4. Record support, unit, clock, field choices, missing-data policy, memory bounds, uncertainty or null where applicable, and failure behavior. Include one historical or current replay, a counterexample and a control. Check at least one observable by an independent route. Compare source hashes before and after the run.
5. Add an example and a regression test, rebuild `START.html`, validate the JSON descriptor, rebuild the wheel and clean-replay the package. Increment the minor library version for compatible new instruments and the major schema version for incompatible changes. Preserve original sources and earlier result files.

A minimal measurement function can be as small as the following.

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
