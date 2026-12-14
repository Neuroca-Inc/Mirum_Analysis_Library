# Pulse paths, response and walker delivery

Use this instrument to trace a recorded membrane firing through its nine walker launches, subsequent visits and recorded subscriber cursors. Historical scout-generated spikes have their own reports and interpretation.

## Run

```sh
python -m mirum_analysis run /data/Mirum_v0.6.0-rc.1/verification/reference --only pulse -o reference-pulses
python -m mirum_analysis run /data/Mirum_v0.6.0-rc.1/verification/reference/engrams --only pulse -o all-cell-response
python -m mirum_analysis run /data/Mirum_Pulse_Study/reconstruction/loop.csv --only pulse -o loop-pulses
python -m mirum_analysis run /data/Mirum_Walker_Bus_20261213 --only pulse -o walker-check
```

| Input | Result and scope |
| --- | --- |
| A session or one `pulses.jsonl` file | Native `mirum.pulses.v1` or historical Pulse Study row layout. Plain JSONL, gzip and zstandard streams are supported. Install `zstandard` for ZST. |
| A parent with `session-*` folders | Sessions are ordered by their declared start. Joining requires compatible runtime identities in `end.json`, contiguous ticks, per-session boundary agreement and continuous pulse records. |
| A trusted full-entity pulse Engram (.h5) or folder of such files | Whole-population response at every available boundary against seeded birth parameters. One germ, branch and pulse version per analysis. Use the engrams directory directly. |
| A study folder or its `reconstruction` directory | Separate arm rows from the study's trajectory CSVs. The study is recognized by its swaps or comparison file. |
| One trajectory CSV | Firing sites, queue balance, launches, visits, peak activity and the three recorded response contrasts. |
| A motion CSV such as `loop_motion.csv` | Unique applied receptors, sensor-to-application delay and receipts with at least one W change. |
| Stock `results/difference.csv` | Dropped scout spikes beginning at first withdrawal. Ordered visit differences, field counts and adjacency differences begin one tick later. |
| Walker Bus directory or any of its three JSON files | Packet accounting, order reversal, subscriber summaries and same-map feedback controls. A saved JSON report from `Mirum_Pulse_Origin_Check.py` also yields paired-origin completion rates. |

A directory scan reads timestamped `archived/*/pulses.jsonl*` before the active segment. Select the file explicitly for a single slice. A stream starting after zero reports its missing boundary checks. A file by itself can establish internal continuity only through its last complete record. A session directory also checks its end record when present. Empty or inconsistent chains fail. The reader retains the active paths, queue, per-cell summaries, and one tick of observations and arrivals. Its memory demand scales with those states and recorded delay bins. It never constructs an adjacency matrix or starts Mirum.

## Interpretation

- **Origin and propagation.** A firing is a recorded cell threshold event. Its nine walkers are indexed by firing ID and surface. Each family's launch must agree with its queued origin and birth tick. Waiting families have no inferred visits. An announcement is one visit, including the launch. Path links must reconcile sequence, previous node, origin, birth, hop, live and closed walkers and both recorded reader cursors. Reader agreement measures cursor parity. Content replay needs the original reducer and state.
- **Charge.** For known origins the first measurable hop determines the observed gain in `flux = gain × signed_charge × 2^(-hop) / 9`. Further hops are checked against it with relative tolerance 1e-12. A zero-gain control is allowed. The delivered amount on a firing record is checked against the previous tick's summed flux at its cell. These consistency checks cannot independently establish the configured gain, membrane dynamics of silent cells, or the cause of a firing.
- **Response.** The JSONL response table uses only cells with both parameter histories. Each cell contributes its first observed pre-update and last observed post-update values. A partial window has a different baseline. The estimate concerns two local deliveries at rest with all other drive held at zero. Gaps use native updates. This measure can reveal a changed response when the observed spike sequence stays fixed.
- **Historical controls.** The three CSV contrasts count changes in firing decisions when immediate arrivals are removed, when only the current integration time is replaced by its initial value, and when the initial response parameters are replayed over the same recorded drive history. The histories remain clamped in the third calculation. Walker Bus reports describe detached graph interventions. Their scout spikes are generated from visits. A changed visit position can reflect every subsequent path choice. A failed same-map repeat triggers a warning.

### Whole-population response

The HDF5 route shares the graph reader and its platform requirements. It checks the germ, selected descriptors, pulse bytes, topology binding, configuration and tick boundary. It replays the two original initialization draws and checks saved charge units or fixed parameters against them. It supports pulse states v1–v4 under the full-entity v2 schema and was exercised on RC1 v4. `updates` is the number of completed ticks, so 100 denotes the boundary after tick 99. This is a projection of the saved state. Restoring all owners would be a separate operation.

## Use from Python

```python
from pathlib import Path
from mirum_analysis.pulse import analyze, compare_trajectories, critical_drive, responsivity

report = analyze(Path("/data/Mirum_v0.6.0-rc.1/verification/reference"))
print(report["metrics"]["firings"], report["tables"]["pulse_surfaces"])
root = Path("/data/Mirum_Pulse_Study/reconstruction")
print(compare_trajectories(root / "v2_live.csv", root / "v2_fixed.csv"))
print(critical_drive(.030, 20., fraction=.5, gap=24))
print(responsivity([.030], [20.], [.029], [20.1]))
```

The two CSVs must be aligned on identical consecutive ticks. The caller chooses comparable arms. The response vectors must have identical cell ordering. With total drive A, first fraction p, gap d, threshold θ and integration time τ, the two possible peaks before a first crossing are pA and A[(1−p) + p(1−1/τ)^d]. The minimum firing drive is θ divided by the larger coefficient. `median_abs_pct` is the median of 100 times the absolute fractional change in that minimum for equal pulses. A single shared amplitude, the median initial equal-pulse minimum for the observed cohort at the same gap, tests the two unequal orders. An order-sensitive cell crosses threshold for one order only. The interval includes its lower endpoint and excludes its upper endpoint.

## Reproduction witnesses

The RC1 comparison used `Mirum_v0.6.0-rc.1/verification/reference`, session lengths 900 and 100. Against `evidence/merged/run.json`, 1,000 updates yielded 10,843 firings in 988 cells, 97,587 launches, 365,373 announcements and a peak of 4,130 live walkers. All nine surface counts agreed. The concatenated decoded JSONL SHA-256 was `b56d93bf136a9f8a955ef78d095b365cd101efcb1d3794efcb4090da02494419`. The stream gave gain 0.65 across 267,786 hops. Its 988 paired cells showed a 0.371481% median absolute shift in equal-pulse drive at gap 24. The 10 corresponding HDF5 checkpoints include all 1,000 cells. At the final boundary, 988 integration times and 987 thresholds differed from birth. For gap 24, 675 cells required less drive, 313 required more and 12 retained the same minimum. The whole-population median absolute shift was 0.361620%. The different denominator explains the change from the trace estimate. An independent read of the second session identified 163 boundary hops whose previous records predated the session.

```sh
MIRUM_PULSE_REFERENCE=/data/Mirum_v0.6.0-rc.1 python -B -m unittest discover -s tests -p test_pulse.py
```

The historical study gave 207,988 firings across 19 reconstructed arms. All 17 original trajectory comparisons reproduced the first difference and count in each of ten fields plus the firing-site symmetric difference. For `v2_live` versus `v2_fixed`, the first firing-site difference occurred at 555, W and adjacency at 575 and gate at 576. The loop motion table had 542 receipts and 518 with measured W changes. On the two detached Walker Bus graphs the same-map control matched while withdrawing scout spikes changed 13,962 of 26,400 next-visit positions. These are distinct experiments.

**Source routes.** Current schema and checks derive from `vdm_rt/io/logging/pulse_trace.py`, `vdm_rt/core/pulse.py`, `vdm_rt/core/cortex/void_walkers/population.py`, and `tools/check_run.py` in RC1. Historical definitions derive from `Analysis_Tools/Mirum_Pulse_Study/{replay_cells.py,review_trajectories.py,measurement.py,responsivity/readout.py,stock/summarize.py}`, `Analysis_Tools/Mirum_Pulse_Origin_Check.py` and `Analysis_Tools/Mirum_Walker_Bus_20261213/{bus_trace,presentation,spike_feedback}.py`. The CSV and detached JSON routes analyze existing observations. Full field regeneration, HDF5 ownership verification and live interventions remain separate experiments.
