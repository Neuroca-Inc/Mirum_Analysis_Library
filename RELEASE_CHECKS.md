# Nexus verification

Start with a clean extraction. Keep study data on the external work volume. Check generated browser entry points with `python3 -B tools/build_dashboard.py --check`. The temporary tests use synthetic data. For optional browser tests, install Playwright and set `CHROMIUM_BIN` to a Chromium executable. For historical tests, set `MIRUM_RESEARCH` to the root of an authorized extraction of the analysis archive. Results and experiment records live separately in Mirum-Research.

## Reproduce

In a Git checkout, run `sha256sum -c SHA256SUMS` in place of the first command below. Full inventory verification expects a clean archive without Git metadata or build files. Choose absolute external paths and a fresh directory for each smoke test and long run.

```sh
python3 -B -m mirum_analysis verify .
python3 -B -m mirum_analysis source verify
python3 -B start.py --build-only
make -C native/transport check-schema
make -C native build/test-live
export TMPDIR="$(realpath ../test-work)"
export MIRUM_RUNTIME="$(realpath ../Mirum_v0.6.0-rc.2)"
export MIRUM_AUGUST="$(realpath ../August/source)"
export MIRUM_REGISTER="$(realpath ../Mirum_Experiment_Register_20261215T204154Z.csv)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
native/build/test-live --test "$(mktemp -d "$TMPDIR"/monitor-XXXXXXXX)"
python3 -B tests/long_replay.py "$TMPDIR/long-replay"
export NEXUS_TEST_RUN="$TMPDIR/long-replay/observed/run"
python3 -B -m unittest discover -s tests -v
NEXUS_REFERENCE_PARITY=1 python3 -B tests/test_driver.py RuntimeIntegration.test_native_pulse_identity_and_continuation -v
for c in native work wall
do
  MIRUM_RUNTIME="$MIRUM_AUGUST" NEXUS_TEST_CLOCK="$c" python3 -B tests/test_engram.py -v
done
python3 -B start.py --smoke "$TMPDIR/frames" --workspace "$TMPDIR/ui-work" --input "$NEXUS_TEST_RUN"
```

Create the test-work parent first. Omit environment exports for unavailable external resources. Individual tests skip cases with missing inputs. The `NEXUS_TEST_RUN` variable accepts a completed recording from birth. Use a different test workspace from the input. Launching with `--smoke` uses Mesa's EGL pbuffer to render the actual desktop pages to PPM files without a window server. For live views, pass an additional `NEXUS_TEST_RINGS` directory produced by `native/build/test-live --publish`. The standard GUI uses GLFW. Native window-manager operations and physical integrated graphics require a desktop host.

The driver and instrument source are verified in place. Use `sha256sum -c SHA256SUMS` to recheck source files after compiling, when the native build directory contains new unlisted files. The CLI wheel inside the companion skill is for analysis use. Build and launch the desktop from this distribution.
