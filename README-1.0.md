# Mirum Analysis Library · 1.0.0

A private, offline Python library for Justin K. Lietz and Neuroca. It works on recorded Mirum and VDM observations. The original runtime, Germ, Engram, Stemma and research archive stay untouched.

**Open [START.html](START.html)** in a browser after extracting the entire package. Search the original instruments, inspect the completed 1,000-tick report and copy a command for a new run. Everything in that page works with local files. Python is required to compute new results.

## Three ways in

- **Inspect a recording.** Open [the Mirum v0.6.0-rc.1 report](evidence/rc1/report.html). Choose a signal and open a section to see its measured support, warnings and downloadable CSV tables.
- **Analyze a new run.** Point the command below at the directory containing `session-*` folders and `engrams`, an individual session or one data file. An output path must be new and outside the recording.
- **Recover a specific instrument.** Search the [original catalog](docs/catalog.md), then restore the code in its original relative folders. Detailed historical commands are [here](docs/original-runs.md).

## Use from the extracted directory

Python 3.11 or later, NumPy and SciPy handle the standard examples. HDF5 snapshots require h5py or one of the supported Linux libhdf5 versions. Zstandard streams require zstandard. Linux examples use a working volume of your choice. Put this directory, the environment and report outputs there.

```sh
# In an existing scientific environment
python -m mirum_analysis list
python -m mirum_analysis run examples/recordings/telemetry -o results/first
python -m mirum_analysis verify results/first --inputs examples/recordings/telemetry
```

Open `results/first/report.html`. The included numeric projection contains 1,000 ticks in two sessions. You should see 998 within-session clock intervals and 1,000 SIE gate checks with zero discrepancies.

For a separate installation, create the environment in the extracted folder or on the same work volume. The following commands use the included wheel. The optional libraries are dependencies and may require package access. If your environment already supplies the dependencies, use `python -m pip install --no-index --no-deps dist/*.whl`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-cache-dir dist/*.whl h5py zstandard
mirum-analysis --version
```

The wheel installs the Python modules, the console command and the original-source catalog. Keep the extracted project for the examples, tested reports, standards and replay scripts. Source rebuild instructions are in [Reproduction](docs/reproduce.md).

## Your own data

```sh
RUN="/path/to/a/closed/Mirum/run"
python -m mirum_analysis inspect "$RUN"
python -m mirum_analysis run "$RUN" -o results/run-001
python -m mirum_analysis verify results/run-001 --inputs "$RUN"

# Restrict computation to a scalar question
python -m mirum_analysis run "$RUN" --only dynamics,flow --signals firing_var,vt_entropy \
  --start 200 --stop 1000 --seed 317 -o results/late

# Compare two experimental arms on the same observed tick axis
python -m mirum_analysis compare examples/recordings/stock.csv.gz examples/recordings/stock.csv.gz \
  --arm-a original --arm-b withdraw -o results/paired

# Analyze all cells across compatible pulse-bearing v2 checkpoints
python -m mirum_analysis run "$RUN/engrams" --only pulse -o results/all-cells
```

`inspect` lists candidate routes. `run` checks the actual input and chooses instruments, or accepts a comma-separated `--only` selection. Give one recording at a time. A ZIP with multiple tick tables needs `--member` and the exact internal path. An explicit log file selects that file. A run directory includes supported rotations and checks session continuity. Use `--help` on each command to inspect options.

| Question | Route | Readout |
|---|---|---|
| What did the logger actually measure? | `telemetry` | Scalar projection, ranges, missing ticks, sessions and field coverage |
| Do the SIE inputs reproduce the gate? | `derive` | Cached gate check, H, topology-adjusted H, F and dissipative fraction |
| How much time elapsed per observed update? | `clock` | Adjacent intervals without restart pauses, state associations |
| Does a cycle track ticks or elapsed time? | [periodicity](docs/periodicity.md) | Harmonic fits, clock controls and a fixed-period replay |
| What changed around UTE activity? | `response` | Episode boundaries, preserved historical flags, matched quiet-window contrasts |
| Which patterns recur? | [dynamics](docs/dynamics.md) | Avalanche and surrogate controls, entropy, PSD, DFA, PCA, recurrence, regime transitions and event complexity |
| What predicts a later signal? | [flow](docs/flow.md) | Lagged conditional information, rotation controls, joint TC/DTC/O and predictive increments |
| Did the action reach a receptor? | [events](docs/events.md) | Native releases, UTD, keyboard, acceptance, poll and application. Separate legacy Aura readout |
| Where did a pulse go? | [pulse](docs/pulse.md) | Launch, flux, cell shifts, paired trajectories, subscriber cursors and detached Walker Bus checks |
| How did connectivity change? | [graph](docs/graph.md) | Sparse degree and components, hub and edge overlap, field geometry, ADC territories and Hellinger change |
| Did the evidence streams agree? | `crosscheck` | Automatically compares shared tick, pulse, motor and snapshot measurements when telemetry is selected |
| How do two runs differ? | `compare` | Per-channel B−A on actual overlapping ticks, first divergence, means and RMS differences |

## Python

```python
from mirum_analysis import analyze, compare, load, verify
from mirum_analysis.flow import gaussian_information

job = analyze("examples/recordings/opening", only="telemetry,pulse,events")
assert job.results["crosscheck"]["metrics"]["disagreements"] == 0
print(job.results["pulse"]["metrics"]["firings"])  # 3,850 in the first 32 ticks
job.save("results/opening")
verify("results/opening", ["examples/recordings/opening"])

recording = load("examples/recordings/aura.csv.gz")
print(recording.clock, len(recording.rows), recording.warnings)
```

The command-line and Python dispatchers use the same implementations. A job remains in memory until `save`. Every completed report has a self-contained HTML view, machine-readable `result.json`, full CSV tables under `tables/` and a `SHA256SUMS` file. Retain all four together.

## Recover earlier work

```sh
python -m mirum_analysis catalog "recurrence"
python -m mirum_analysis catalog "criticality" --role analysis --json
python -m mirum_analysis restore -o originals
python -m mirum_analysis verify originals
```

For the original dashboard open `originals/Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/MIRUM_Dashboard.html`. The restored tree contains 680 files. It preserves exact script bytes, dependencies that were part of the selected source tree, licenses, the archived dashboard and selected fixtures. Other full experimental payloads remain in your original ZIP. One historical script has a parse error, and some expect hard-coded legacy layouts. Their limitations and a syntax correction are recorded in the catalog. The dispatcher never executes them automatically.

## Maintenance

- [Standard and contribution contract](docs/standard.md)
- [Calibration, interventions and the Aura correction](docs/validation.md)
- [Run all checks or rebuild the catalog](docs/reproduce.md)
- [Provenance and continuation](CONTINUATION.md)
- [Output schema](docs/result.schema.json)
- [Private-use notes](NOTICE.md)
