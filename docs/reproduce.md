# Run the checks

Use a new working directory on the designated work volume. Extract the ZIP completely. Start in its top-level project directory. Keep the original ZIPs and the extracted recordings separate from the code. The wheel in `dist/` preserves 1.0.0. Use the current checkout for the combined library. See [Nexus verification](../RELEASE_CHECKS.md) for the native build and external integration checks.

The recorded environment was CPython 3.12.16, Linux x86-64, NumPy 2.3.5, SciPy 1.17.0, zstandard 0.25.0 and system libhdf5 1.14.5. The native code needs neither pandas nor a running Mirum process. External archive examples may need the archived dependencies in [original runs](original-runs.md). Python 3.11+ is the target interface. The recorded test host used 3.12.16.

## Self-contained

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONHASHSEED=0
export PYTHONDONTWRITEBYTECODE=1
sha256sum -c SHA256SUMS
python -m mirum_analysis verify evidence/rc1
python -m mirum_analysis verify evidence/response
python -m mirum_analysis verify evidence/withdrawal
python -m mirum_analysis verify evidence/aura
python tools/build_catalog.py --project . --check-only
PYTHONPATH=. python tools/replay.py
make -C native/transport
python -m unittest discover -s tests -v
```

The compact replay checks the exact 1,000-tick scalar projection, the first 32 updates of the native traces, one real detached graph, three recorded stock arms and the historical Aura clock. The compact example represents the two sessions as scalar projections with their original identity and end records. `examples/recordings/origins.json` lists the original digests. The projections deliberately omit heavy state dictionaries. The opening example contains selected native trace records. It has a short, explicitly bounded clock.

With Node installed, `node tests/offline_ui.cjs` exercises local JavaScript filters, example selection and chart callbacks using a small DOM test double. To check JSON against the supplied schema, install jsonschema and run the following.

```sh
python - <<'PY'
import json, jsonschema
from pathlib import Path
schema=json.loads(Path("docs/result.schema.json").read_text())
for p in Path("evidence").glob("*/result.json"):
    jsonschema.validate(json.loads(p.read_text()),schema)
    print(p,"valid")
PY
```

## With the original evidence

Set the environment variables to the real paths on your work volume. The external regressions depend on the original layouts and source data. Without them, the core tests use the packaged cases and selected external tests are skipped or omitted from discovery.

```sh
export SRC="/path/to/Analysis_Tools"
export RC="/path/to/Mirum_v0.6.0-rc.1"
export ARCHIVE="/path/to/Mirum_Analysis_Tools-20261213-185642.zip"
export MIRUM_GRAPH_RC="$RC/verification/reference/engrams"
export MIRUM_GRAPH_AURA="$SRC/vdm_data_analysis/Aura_VDM"
export MIRUM_PULSE_REFERENCE="$RC"
export MIRUM_ANALYSIS_SOURCE="$SRC"
python -m unittest discover -s tests -v
PYTHONPATH=. python tools/replay.py --rc "$RC" --archive "$ARCHIVE"
PYTHONPATH=. python tests/independent_information.py "$ARCHIVE"
python -m mirum_analysis.flow_replay "$ARCHIVE"
python -m mirum_analysis run "$RC/verification/reference" -o results/rc1
python -m mirum_analysis verify results/rc1 --inputs "$RC/verification/reference"
python -m mirum_analysis run "$RC/verification/reference/engrams" --only pulse -o results/all-cells
python -m mirum_analysis run "$MIRUM_GRAPH_AURA/Aura_run_20260222_083552" -o results/aura
```

The retained runs are [source tests](../evidence/tests.txt), [wheel tests](../evidence/installed-tests.txt), [replay](../evidence/replay.json) and [QR cross-check](../evidence/independent_information.json). Expect exact counts, ticks and original byte digests. Floating-point differences can follow numerical library versions. Check the explicit error tolerances and eligibility conditions in the replay and tests. HTML includes the installed dependency versions.

## Rebuild in a fresh copy

The catalog builder accepts this release's exact original ZIP. It indexes nested ZIPs, identifies byte duplicates and preserves aliases in the inventory. Use a new destination. The index generator writes START.html in its working directory, so run it in your development copy only.

```sh
python tools/build_catalog.py --archive "$ARCHIVE" --project rebuilt
PYTHONPATH=. python tools/make_examples.py "$SRC" "$RC" rebuilt/recordings
PYTHONPATH=. python tools/index.py
python -m pip wheel . --no-deps --no-build-isolation --no-index --no-cache-dir -w rebuilt/dist
```

The build used setuptools 84.2.1 and wheel 0.48.0. The wheel includes all modules, tools.json, inventory.csv and sources.zip. It can be installed with local scientific dependencies. When changing code, regenerate reports and archive checksums in a new release tree. The top-level SHA256SUMS lists the distributed files. The individual report manifests also reject extra, missing or altered files within each report directory.
