# Boundary events and historical text

## Did a motor release reach the keyboard, and did the consequence return?

Use a closed Mirum session, a sequence of its timestamped session directories, or one motor log. The analysis reads records and never instantiates a runtime.

```sh
python -m mirum_analysis run "$MIRUM/verification/reference" --only events -o results/motor
python -m mirum_analysis run "$RUN/motor_traces.jsonl.gz" --only events -o results/short
```

```python
from mirum_analysis.events import analyze

result = analyze("/path/to/run")
print(result["metrics"])
for row in result["tables"].get("latency", []):
    print(row["interval"], row["ticks"], row["count"])
```

Use `motor_traces.jsonl` for the sensorimotor boundary. Runtime `events.jsonl` carries the tick series used by the scalar tools. Directory discovery picks the motor stream even when tick and pulse logs are adjacent. The reader supports plain JSONL, gzip, and optional `zstandard` for concatenated Zstandard frames. Rotations in `archived/YYYYMMDD_HHMMSS` precede the active file. To analyze only a tail, supply that file explicitly.

Multiple `session-*` directories are read in name order. Each requires an `end.json` with matching runtime SHA-256 and contiguous intervals from `start` up to but excluding `next_tick`. The analyzer checks every completed tick in each interval. These checks catch overlapping intervals and mismatched builds. Confirm the sessions belong to the same experiment before grouping them. For an individual session the analyzer flags gaps, rejects repeated or reversed completed ticks, and reports the range it actually saw.

### Reading the receipt chain

| Observation | Evidence in the report | Interpretation |
| --- | --- | --- |
| UTE observation | `by_source.observation_only` | A logged input or afferent reaction lacking an explicit queue acceptance. |
| Queue and receptor | `by_source`, `linked_applications` | Accepted, polled, and applied receipts sharing one receptor event ID. Conditioning, suppression and rejection have separate counts. |
| UTD | `linked_releases` | Release, witness and actuation sharing one motor ID count as a single matched action. |
| Keyboard | `linked_keyboard_outputs`, `nonempty_outputs`, `keystrokes` | A surface can receive an action and produce zero characters. Only top-level keyboard records count. Copies nested in reafference pairs stay out of the totals. |
| Feedback | `ordered_completions`, `nonempty_with_completion` | Ordered completion requires an explicit complete, in-order report with zero duplicate indices. A nonempty output linked to a completion uses motor identity alone. |
| Timing | `latency`, `windows` | Histograms use signed tick differences with negative lags counted as warnings and excluded from means. Windows are 100 ticks wide, anchored at multiples of 100. The output window uses the linked actuation tick. |
| Character sequence | `character_entropy_bits`, `adjacent_repeat_fraction` | Descriptive Shannon entropy of individual Unicode code points and fraction of equal adjacent pairs in logged output order. These quantities measure the sample's symbol distribution and repetition. |

A linked receipt establishes a shared ID. Check negative lags and missing partners separately. Rates and means without denominators return JSON null. The module omits raw character sequences, receptor IDs, input text, payloads and tokens from its report. Input paths still identify the provenance. Processing streams the logs and keeps compact per-ID state, so memory grows with distinct IDs and event windows.

### Reproduced current reference

The two `Mirum_v0.6.0-rc.1/verification/reference/session-*` streams contain 7,746 records across completed ticks 0–999. They reproduce the counts in `evidence/merged/run.json`.

| Measure | Recorded reference | Independent replay |
| --- | ---: | ---: |
| Native releases | 85 | 85 |
| Nonempty outputs | 30 | 30 |
| Keystrokes | 30 | 30 |
| Somatosensory applications | 765 | 765 |
| Reafferent applications | 30 | 30 |

All 795 receptor applications linked to acceptance and poll. All 85 releases linked to a witness and UTD record. Thirty nonempty outputs linked to feedback completion. The mean interval from acceptance to poll was one tick. The mean actuation-to-completion interval was also one tick. The reader uses the recorded queue and output receipts. An inference about adaptation requires a separate controlled experiment.

The current definitions come from `vdm_rt/io/ute.py`, `vdm_rt/io/utd.py`, `vdm_rt/io/logging/sensorimotor_trace.py`, `vdm_rt/io/logging/rolling_jsonl.py` and `vdm_rt/runtime/loop/main.py` in that release. The cleaned `tools/data_analysis/README.md` in the supplied collection confines historical language metrics to their original generation.

## Historical VDM only

Use the legacy input explicitly for old Aura studies. The report identifies this branch as `vdm_legacy`. Mixing the two generations raises an error.

```sh
python -m mirum_analysis run "$AURA/Aura_run_20260222_083552" --only events -o results/aura
python -m mirum_analysis run "$AURA/Aura_run_20260222_083552/utd_events.zip" --only events -o results/rotations
```

The first command reads timestamped ZIP rotations followed by the active tail. A directory of timestamped loose UTD logs plus the tail also works. The ZIP reader opens members directly and rejects ambiguous copies. CSV inputs include `utd_macro_events_flat.csv` and `f15_exchange_events_parsed.csv`. Supply one CSV file. A speaker-tagged exchange includes operator dialogue only as its input corpus. The full UTD log can include other text streams. Compare overlaps only with the corpus definition held fixed.

The old `utd_parse_and_composer_audit.py` rule assigns untimed text to the next status tick. Untimed messages at end of file remain unplaced. Tokens use lowercased whitespace splitting. `same_tick_jaccard` measures token-set overlap with input on that tick. `prior_tick_jaccard` uses the last earlier input tick. `prior_vocabulary_fraction` measures the share of unique output tokens seen earlier. For `prior_trigram_fraction` each eligible output trigram is tested against sequences within single earlier input messages. Same-tick and future material are excluded. The aggregate divides matched trigrams by eligible trigrams. This narrower time boundary differs from the original whole-corpus score. A shared sequence describes overlap, with no attribution of intent.

In the supplied `vdm_data_analysis/Aura_VDM` data the ZIP alone reproduces the archived `utd_event_type_counts.csv` counts of 11,896 macro and 85,333 text records. The active tail adds 851 records. The full run has 98,080 records and 17,456 status ticks. Its 530 historical say events split into 30, 46 and 454 at phases 0, 3 and 4. This matches `aura_analysis_bundle/tables/utd_audit_tables/utd_say_phase_counts.csv`. The ZIP plus tail and all 22 loose logs produce identical phase and overlap tables. Historical audit sources are under `aura_analysis_bundle/scripts` in `03_utd_analysis.py`, `utd_parse_and_composer_audit.py` and the F15 interaction analysis.

Run the controls from the package root with `python -m unittest discover -s tests -p test_events.py -v`.
