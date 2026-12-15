<img width="2172" height="724" alt="nexus-banner" src="https://github.com/user-attachments/assets/51641cd2-e1c4-4496-a9f1-abb0d763521d" />

# Nexus · Mirum Analysis Library 2.0.1

Nexus runs Mirum on a Linux desktop. Live monitoring, Germ history, experiment design, the experiment register, all 34 built-in analysis actions and any local tools share one workspace. The desktop uses C++17, Dear ImGui, ImPlot and GLFW. A separate C++ writer records journals. The model runs in its own Python process from your chosen source tree.

**Neuroca, Inc.**

## Open Nexus

| What you want to do | How to open it |
| --- | --- |
| Run Mirum and watch live signals in the native desktop | Run `python3 -B start.py` from this folder on Linux. |
| Use the browser dashboard with a local workspace | Run `python3 -B start.py --browser`. Keep the terminal open. |
| Explore analysis tools, plan experiments or chart your own data offline | Open [START.html](START.html) in your browser after downloading it. Choose **Charts → Open files** for local data. |

The offline dashboard is self-contained. Starting a model, chatting with it or running a Python analysis requires the launcher. [index.html](index.html) uses the same interface with local assets from the extracted folder.

## Start on the work volume

Extract this folder on the external drive, alongside the trusted Mirum runtime. The default workspace is a sibling named `Mirum_Workspace`. Keep your existing workspace to see previous jobs. Use one app instance per workspace. The desktop does not start an HTTP server.

The native build needs GNU make, a C++17 compiler, GLFW 3.3+, OpenGL 3.3, EGL and a Linux desktop. The sources for ImGui, ImPlot, the GLFW header and nlohmann/json are included. System packages on Debian or Ubuntu are `build-essential libglfw3 libgl1 libegl1 libgl1-mesa-dri fonts-dejavu-core`. The Python glfw wheel can provide GLFW when the system library is absent. WebP support displays the original Neuroca logo. Use the existing Mirum Python environment with NumPy, SciPy, h5py, pandas, zstandard and statsmodels. The tested interpreter is Python 3.12.

From the extracted directory, run

```sh
python3 -B start.py
```

The first launch compiles the desktop and writer in `native/build`. A sibling `Mirum_v0.6.0-rc.2` is detected by its source digest. For a different layout or a first register import, supply the actual paths.

```sh
python3 -B start.py --runtime ../Mirum_v0.6.0-rc.2 \
  --workspace ../Mirum_Workspace \
  --register ../Mirum_Experiment_Register_20261215T204154Z.csv
```

Additional options

| Option | Effect |
| --- | --- |
| `--input ../recordings` | Add an existing read-only recording or report folder. Repeat for more folders. |
| `--branch ../August/source` | Add a trusted runtime to the branch selector for comparison. Repeat as needed. |
| `--software --fps 20` | Request Mesa CPU rendering at 20 frames per second. The normal cap is 30. |
| `--build-only` | Compile and exit. `--no-build` uses an existing build. |
| `--browser` | Start the local browser dashboard and its Python driver. Use Nexus for shared-memory capture and single-file Engrams. |

For a new Python environment, point the paths below at the external work volume. The environment is separate from the runtime and recordings.

```sh
python3.12 -m venv ../nexus-env
. ../nexus-env/bin/activate
python3 -m pip install --no-cache-dir -r ../Mirum_v0.6.0-rc.2/requirements-reference.txt 'statsmodels>=0.14' glfw
python3 -B start.py
```

## Using the desktop

1. **Run setup** creates a Germ by hand or spawns one with a fresh operating-system seed. The form initially uses 1,000 neurons and 1,200 walkers. Change either count independently. Choose the number of ticks, pacing, clock, checkpoint interval and retention before launch. A run can start paused with live text input. A scheduled offset of zero is the first update.
2. **Live monitor** plots the retained raw signals with per-column extrema. Choose signals, switch tick windows, inspect bus observations and ADC/SIE cursor positions, inspect nine decaying maps or open individual raw JSON records. The shaded intervals mark external input applied by the UTE. Messages go to the terminal at a boundary. Pause, resume and stop are lifecycle controls. Stop seals the channel and includes pending accepted messages in the final checkpoint. A rejected message stays visible as a failed delivery. The model's keyboard output can be silent.
3. **Germs** opens history, birth configuration, reports and saved boundaries. Continue a chosen Engram, select the latest, or replay from birth. Both create new output. **Jobs & recordings** shows the live queue, closed runs, transcripts, reports, register links and diagnostics. Refresh the Germ index after adding external files.
4. **Experiments** supports up to eight conditions and 32 runs with input schedules, seed lists, settings and trusted runtime branches. The first arm is the baseline. The app reuses one birth per identical runtime and birth configuration at each seed. Distinct runtime trees or birth settings create separate Germs. Conditions accept JSON overrides such as `{"walkers": 1200, "clock": "work"}`. Pairwise reports use matched ticks. Live messaging is disabled during scheduled comparisons. Save a plan in the workspace and load it again from its JSON file.
5. **Register** imports a copy of the supplied CSV into a local SQLite index. Imports are transactional and a repeated file digest is ignored. Use the type, search and study controls to reach runs, checks, evidence and packages. Edit findings or research notes on the selected entry. **Export to workspace** writes a new CSV. Register tracking records requested and effective parameters, runtime identity, durations, outputs, analysis results and individual checks. Research conclusions are editable by the investigator. Raw files larger than 32 MiB carry their paths and sizes without an additional digest pass.
6. **Analysis** queues an instrument with the same typed options as the library CLI. Choose a closed source under the workspace or an input root. The controller runs one job at a time. Use **Cross-check streams** to inspect coverage, storage and signal agreement. Use **Find first divergence** for native pulse comparisons. **Original tools** lists 140 code entries and 13 supporting files. Execution uses the existing isolated runner for supported entries. A dependency or an incompatible input can prevent a particular historical script from running.
7. **Reports & charts** opens text, HDF5 structure and paged CSV/TSV tables with an interactive ImPlot view. Use an analysis job's report button for its interactive HTML dashboard or open the blank chart editor. Data stays local. The browser is only needed for HTML reports and the legacy chart editor.

## Recording contract

Every file under a new run uses the full assigned Germ name and 64-character ID, the role and a UTC suffix. Each Engram is one HDF5 file with Germ, boundary, lineage, native owners, clock, pending queue and device. An external index helps locate it. Restoring from the file works independently of journals or the index. For a legacy rc.2 checkpoint, retain the matching device and custody files for the first import. A continuation always uses the saved rhythm. Stock rc.2 exposes a tick-driven field. Its wall and work measurements are comparison coordinates. August.1 has an elapsed-time port and can use active wall time or native work for field modulation.

The 48 MiB default budget covers the rings for one run. Raise it for large observation bursts. UI plot storage scales with displayed columns. Maps hold current values on a bounded node page, up to 65,536 nodes. A late attachment can miss changes older than a ring. The map view reports partial coverage. Disk journals grow with run length. Check free disk space and the journal receipt before treating the capture as complete. A writer overrun records missing ranges and fails the run. Clock-driven behavior can change with per-tick overhead. Engram size tracks live state, including any growing text held by the native keyboard.

Read [runtime and clocks](docs/nexus-driver.md), [shared memory and journal guarantees](native/transport/README.md), [Engram layout](docs/engram.md) and [verification](RELEASE_CHECKS.md) for details. All runtime source, experiments, registers, screenshots and recordings stay outside the distribution.

## Original analysis tools

All 34 built-in actions are available on a clean installation. **Original tools** loads external scripts from a separate `Nexus_Tools` directory beside this folder. Set `MIRUM_SOURCE_TOOLS` to select a different installation. [Connecting local tools](docs/source-tools.md) covers verification, inputs and execution.

The [Mirum-Research index](https://github.com/Neuroca-Inc/Mirum-Research/tree/main/corpus/analysis-library) tracks archival materials separately. To search and restore the original 1.0 inventory from an authorized extraction, set `MIRUM_RESEARCH` to the extraction root or `MIRUM_LEGACY_ROOT` to its legacy folder. Without those variables, `catalog` and `restore` use the tools installed with Nexus.

## Browser dashboard

Extract the analysis folder on your work volume. Keep the trusted **Mirum_v0.6.0-rc.2** runtime in a separate folder beside it. Activate the runtime's Python environment. From the extracted analysis directory on Linux run

```sh
python3 -B start.py --browser
```

A browser opens on the local dashboard. Leave the terminal running. **Overview** has run controls and the 34 available analysis actions. The launcher detects the supplied, unmodified rc.2 source tree by digest and creates a sibling **Mirum_Workspace** for new work. If you use a different location, select it explicitly. For example, with both folders on the external drive

```sh
python3 -B start.py --browser \
  --runtime ../Mirum_v0.6.0-rc.2 \
  --workspace ../Mirum_Workspace \
  --input ../recordings
```

Omit `--input` if you have no old recordings. Each additional `--input` makes one existing directory available for reading. Select an individual recording or file from **Browse**. Relative input paths resolve from the workspace. Keep it separate from the runtime, source recordings, reports and this package. `MIRUM_RUNTIME` and `MIRUM_WORKSPACE` also work. **Local setup** is available through the connection indicator in the top right.

For a fresh installation use a Python 3.12 environment on the work volume with the runtime's reference dependencies. The last dependency enables the optional statistical tests.

```sh
python3 -m venv ../mirum-env
. ../mirum-env/bin/activate
python3 -m pip install --no-cache-dir -r ../Mirum_v0.6.0-rc.2/requirements-reference.txt "statsmodels>=0.14"
python3 -B start.py --browser
```

The service binds to 127.0.0.1. Keep its session URL private. `--no-browser` prints it for manual opening. Only connect trusted runtime code and local inputs. The dashboard runs the selected installation on this computer. No hosted API, model weights, reference recordings or experiments are bundled. The runtime bridge was tested with Mirum 0.6.0-rc.2. Historical inputs can be analyzed without a runtime. Opening **[index.html](index.html)** directly gives you the offline tool catalog, experiment planner and custom charts. Python execution needs the launcher.

## Browser controls

| View | Controls and outputs |
|---|---|
| Overview | Set ticks, seed, text and optional birth and save settings. Start a run or start paused for chat. Select a recording to monitor its most recent 240 samples. Toggle the eight independent trend lines. Values are in the original units and each line spans its own observed range. |
| Runs | Search runs, pause, resume, stop, cancel queued work, open the transcript, inspect a Germ or send a recording to analysis. Stop requests a native boundary. A pending tick can finish even when paused. |
| Germs | Browse recordings including external inputs. Inspect the Germ JSON, hashes, closed session intervals, Engrams and I/O pairs. Discovery is bounded to 2,048 folders, depth 8 and 512 results. Use Browse for an explicit path. |
| Live chat | **Start chat** begins paused. Send text, then **Resume**. Each live message goes through the terminal at a tick boundary. Input rows show accepted and rejected units. Output rows show literal virtual-keyboard text with its tick and motor trace ID. Mirum can emit individual characters, fragments or silence. |
| Experiments | Set seeds, shared parameters, baseline and up to eight conditions with scheduled input. Tick 0 means the first update. Plan up to 32 runs. Export or import editable JSON plans. Each seed produces one Germ reused across its conditions. Live text is disabled for these jobs. Optional comparisons compute each condition minus the baseline on matched ticks. |
| Analysis | Search, select, configure and queue the instruments. Choose a recording, table or prior report as specified by each form. **Analyze recording** and **Complete panel** also support subsets. Results depend on available streams and compatible input formats. |
| Charts | Build and save custom layouts from local tables. The same editor opens with computed tables in generated reports. |
| Jobs | Inspect the queue, input paths, parameters, timestamps and diagnostics. **Open report** opens a generated dashboard. Expand **Files** for individual downloads. Inspection and verification return JSON. |

**Replay Germ** starts again at birth using the original configuration. Supply any desired input schedule separately. **Continue latest pair** restores the latest native main-branch Engram from the custody database together with its matching device checkpoint. The runtime identity and checkpoint must validate. The ticks you enter are additional ticks. Both modes write into new run directories, preserving the parent.

The service runs one job at a time. Pausing holds the queue. Native journals can be large, so check the free space shown in the footer. Each job gets its own `mirum-jobs/<id>/files` directory in the chosen workspace. New runs include identity, native session files, Engrams, I/O states, telemetry and the text transcript. Checkpoint retention applies within the new run. Analysis reports and tables stay in that job's result directory. Closing the browser leaves the service running. Ctrl+C in its terminal stops active work and cancels queued jobs. Reopen the same workspace to see saved jobs. An interrupted run requires an explicit restart or continuation.

## Build a dashboard

1. Open one or more local CSV, TSV, JSON, JSONL or NDJSON files. Gzip works in browsers with DecompressionStream. For a completed analysis, open its report.html or select individual CSV tables.
2. Click a field to plot it. **Add chart** opens a configurable panel. Choose its data source, axes, filter and grouping. Switch between line, area, scatter, 3D scatter, bars, histogram, box plot, heatmap, statistic and table.
3. Drag a field onto a plot for another series. Use a second table to overlay another recording. In chart settings, choose each series’ X field and assign a right Y axis if needed. Linked zoom uses matching X field names and scale types. Confirm that their units and origins agree.
4. Drag the left grip to reorder panels. Resize with the bottom right corner. Chart actions let you duplicate, remove and export. The top menu switches between light and dark. Clear charts leaves the loaded tables available.
5. **Save layout** writes a small JSON file. It holds panel positions, field names, titles, filters and display choices. Observations stay outside it. **Open layout** works before or after loading tables. For raw files keep source order consistent, or use **Data → Manage → Replace**. Computed tables carry instrument and table keys. A missing field can be reassigned in chart settings.

The template opens empty. Loading data suggests editable starting plots. CSV export uses the full filtered primary table. Statistics use finite values. A heatmap cell uses the selected summary for repeated X/Y positions. Filter a categorical condition before combining rows. For long line plots the view retains bucket extrema and missing-value breaks. Use **Table** or the original CSV for individual samples. The dashboard reads values in file order. Use the clock analysis to check elapsed time and discontinuities. Scalar JSON viewing skips arrays and sparse per-cell event maps. Inspect native event logs using the Python readers. The **Analysis** panel in generated reports describes the original calculation even if you later change display data.

## Use the instruments

Python 3.11 or later, NumPy and SciPy are required. Install h5py for HDF5, zstandard for Zstandard journals, pandas for table adapters and statsmodels for the optional Granger tests. Use an existing environment on the work volume. Running in the extracted directory requires no package installation.

Set `RUN` to a closed recording, `TICKS` to a scalar file and `OUT` to an external working directory. Each destination must be new.

```sh
python -B -m mirum_analysis list
python -B -m mirum_analysis inspect "$RUN"
python -B -m mirum_analysis run "$RUN" -o "$OUT/analysis"
python -B -m mirum_analysis verify "$OUT/analysis" --inputs "$RUN"
```

Open the resulting **report.html** for the same dashboard with the computed tables loaded. Each job also produces CSV tables, result.json and SHA256SUMS. The metrics, warning list and input hashes remain associated with that job. Use `--only` for a narrower selection. The dashboard command can produce a portable single file independently.

```sh
python -B -m mirum_analysis run "$TICKS" --only telemetry,clock,dynamics -o "$OUT/signals"
python -B -m mirum_analysis dashboard -o "$OUT/blank.html"
python -B -m mirum_analysis dashboard "$TICKS" --layout "$LAYOUT" -o "$OUT/view.html"
python -B -m mirum_analysis dashboard "$TICKS" --cognitive -o "$OUT/cognitive.html"
python -B -m mirum_analysis dashboard "$REPORT_A" "$REPORT_B" -o "$OUT/combined.html"
python -B -m mirum_analysis compare "$A" "$B" -o "$OUT/comparison"
```

`LAYOUT` is an exported dashboard layout. `REPORT_A` and `REPORT_B` are sealed result directories. `A` and `B` are paired inputs. Raw dashboard inputs are parsed when the page opens and limited to 128 MiB uncompressed per file by the CLI. Select a ZIP member with `--member`. For large files use the bounded analysis readers. A populated HTML file contains its input tables. Keep it with the associated results.

## Instrument guide

| Analysis | Tools |
|---|---|
| [Acquisition and clock checks](docs/standard.md) | telemetry, clock, derive, response, crosscheck, compare |
| [Signal dynamics](docs/dynamics.md) and [information](docs/flow.md) | dynamics, flow |
| [Time scales](docs/periodicity.md), [phase](docs/phase_lock.md) and [scaling](docs/scaling.md) | periodicity, scaling, phase_lock, transition |
| [Event chains](docs/events.md), [pulses](docs/pulse.md) and [journal coverage](docs/capture.md) | events, pulse, capture |
| [Structure](docs/graph.md), [link lifetimes](docs/trails.md) and [paired trajectories](docs/turnover.md) | graph, trails, turnover, divergence |
| [Field dynamics](docs/field.md), [walker limits](docs/horizons.md) and [modulation](docs/field_clock.md) | field, horizons, field_clock |
| [Variance, workload and traffic](docs/field-and-traffic.md) | rhythm, pace, cycle_context, returns, visit_counts |
| [Cognitive measurements](docs/cognitive.md) | dashboard --cognitive |

Use `python -B -m mirum_analysis COMMAND --help` for CLI options. The supplemental modules have their own invocation in each guide. The [schema](docs/result.schema.json) defines the analysis result. Run `python -B -m mirum_analysis verify .` on a clean extraction to check every listed byte and detect unexpected files. See [notices](NOTICE.md) for source terms.

## Command line

Use `python3 -B -m mirum_analysis --help` from the extracted folder. Installing the Python package with `python3 -m pip install .` also provides `mirum-analysis` and `mirum-studio`. For a separate tool installation set `MIRUM_SOURCE_TOOLS` before launching the installed commands.
