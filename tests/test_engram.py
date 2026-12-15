"""Run from the release root with MIRUM_RUNTIME set and TMPDIR on the work volume."""
from __future__ import annotations
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
from pathlib import Path
import io
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@unittest.skipUnless(os.environ.get("MIRUM_RUNTIME"), "Set MIRUM_RUNTIME to a trusted rc.2 or August tree")
class BoundaryTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(Path(os.environ["MIRUM_RUNTIME"]).resolve()))
        self.addCleanup(sys.path.pop, 0)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def fresh(self, label):
        from vdm_rt.nexus import Nexus
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            nx = Nexus(run_dir=str(self.root / label), seed=3, N=64, k=4,
                       walkers=900, hops=3, checkpoint_every=0, log_every=1)
        nx.dt = 0.0
        return nx

    def test_stop_at_birth(self):
        from mirum_analysis import nexus_engram as e
        from mirum_analysis.nexus_tap import Clock
        from vdm_rt.identity.germ import derive_germ
        from vdm_rt.io.sessions.terminal import TerminalSession
        native = self.fresh("birth")
        germ = derive_germ(name_prefix="birth", surname_prefix="test",
                           genesis_timestamp_utc="20261215T120000Z",
                           source_sha256=native.runtime_identity["runtime_sha256"],
                           effective_birth_configuration=dict(seed=3, N=64, k=4, walkers=900, hops=3,
                                                              runtime=native.runtime_identity))
        saved = {}
        clock = Clock("native")

        def stop(*, final=False):
            self.assertTrue(final)
            term = TerminalSession()
            self.assertTrue(term.submit("αβFirst input"))
            term.pump(native, endo_tick=0)
            self.assertGreater(term.accepted_units, 0)
            saved["pending"] = list(native.ute.q.queue)
            saved["file"] = e.save(native, self.root / "files", germ, clock.state)

        native._persist_full_engram = stop
        native.request_stop()
        with clock.route(native), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(native.run(max_endo_ticks=1), 0)
        resumed = self.fresh("continued")
        info = e.restore(resumed, saved["file"])
        self.assertEqual(info["clock"], clock.state)
        self.assertEqual((info["completed_tick"], resumed.start_step), (-1, 0))
        self.assertEqual(saved["pending"], list(resumed.ute.q.queue))
        with clock.route(resumed), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            clock.begin()
            self.assertEqual(resumed.run(max_endo_ticks=1), 1)
        self.assertGreater(resumed.history[-1]["ute_in_count"], 0)

    def test_legacy_pair(self):
        from mirum_analysis import nexus_engram as e
        from vdm_rt.identity.germ import derive_germ
        from vdm_rt.engram.engram_v2_container import EngramPolicy
        from vdm_rt.io.actuators.checkpoint import capture_virtual_device
        native = self.fresh("legacy")
        germ = derive_germ(name_prefix="legacy", surname_prefix="test",
                           genesis_timestamp_utc="20261215T120000Z",
                           source_sha256=native.runtime_identity["runtime_sha256"],
                           effective_birth_configuration=dict(seed=3, N=64, k=4, walkers=900, hops=3,
                                                              runtime=native.runtime_identity))
        store = self.root / "legacy" / "engrams"
        native.attach_full_engram(germ, directory=store, policy=EngramPolicy(engram_every=25))
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            native.run(max_endo_ticks=3)
        path, = store.glob("*.h5")
        self.assertIsNone(e.describe(path)["nexus_schema"])
        resumed = self.fresh("resumed")
        info = e.restore(resumed, path)
        self.assertEqual(info["clock"]["legacy_origin_tick"], 3)
        self.assertEqual(capture_virtual_device(native), capture_virtual_device(resumed))
        self.assertEqual(resumed.start_step, 3)
        # A missing legacy device must never be filled by a fresh keyboard.
        shutil.rmtree(store/"io_device")
        with self.assertRaises(ValueError):
            e.restore(self.fresh("missing"), path)

    def test_single_file_resume(self):
        import h5py
        from mirum_analysis import nexus_engram as e
        from mirum_analysis.graph_hdf import read_hdf
        from mirum_analysis.nexus_tap import Clock
        from vdm_rt.identity.germ import derive_germ
        from vdm_rt.io.sessions.terminal import TerminalSession
        from vdm_rt.engram.engram_v2_container import state_payloads_equal as same
        from vdm_rt.io.actuators.checkpoint import capture_virtual_device
        native = self.fresh("first")
        germ = derive_germ(name_prefix="boundary", surname_prefix="test",
                           genesis_timestamp_utc="20261215T120000Z",
                           source_sha256=native.runtime_identity["runtime_sha256"],
                           effective_birth_configuration=dict(seed=3, N=64, k=4, walkers=900, hops=3,
                                                              runtime=native.runtime_identity))
        cut, horizon = 25, 52
        saved = {}

        # Drive the actual port with known active intervals so both work and
        # wall variants can compare the same forcing across a long shutdown.
        mode = os.environ.get("NEXUS_TEST_CLOCK", "work")
        now = [100.0]
        clock = Clock(mode, now=lambda: now[0])

        def advance(nx):
            now[0] += 1/32
            clock.advance(nx.history[-1])
            clock.begin()

        def boundary(*, final=False):
            if not final:
                advance(native)
            if native.next_endo_tick == cut and not final:
                terminal = TerminalSession()
                self.assertTrue(terminal.submit("αβ\nLine two"))
                terminal.pump(native, endo_tick=cut)
                self.assertGreater(terminal.accepted_units, 0)
                s = e.capture(native, germ, clock.state)
                saved["cut"] = s
                saved["file"] = e.publish(self.root / "files", s)
            if final:
                saved["end"] = e.capture(native, germ, clock.state)
        native._persist_full_engram = boundary
        clock.begin()
        with clock.route(native), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            native.run(max_endo_ticks=horizon)
        self.assertGreater(native.connectome.pulse.next_id, 0)
        pulse_lines = (self.root / "first" / "pulses.jsonl").read_bytes().splitlines(True)
        self.assertEqual(len(pulse_lines), horizon)
        path = saved["file"]
        self.assertTrue(path.name.startswith(f"{germ.assigned_name}_{germ.germ_sha256}_engram_bmain_"))
        self.assertEqual(read_hdf(path)["next_tick"], cut)
        self.assertEqual(e.read_germ(path), germ)
        self.assertEqual(e.describe(path)["clock"], saved["cut"][4])
        # Remove the whole source session, then continue from the H5 alone.
        single = self.root / "detached"
        single.mkdir()
        copy = single / path.name
        shutil.copyfile(path, copy)
        shutil.rmtree(self.root / "files")
        shutil.rmtree(self.root / "first")
        continuation = self.fresh("second")
        receipt = e.restore(continuation, copy)
        self.assertEqual(receipt["clock"], saved["cut"][4])
        self.assertEqual(receipt["next_tick"], cut)
        self.assertEqual(continuation.start_step, cut)
        q = saved["cut"][2]["sensory_afference"]["UTE"]
        self.assertGreater(len(q["pending"]), 1)
        self.assertTrue(same(list(continuation.ute.q.queue), q["pending"]))
        self.assertEqual(continuation.ute._sequence, q["sequence"])
        self.assertTrue(same(saved["cut"][3], capture_virtual_device(continuation)))
        self.assertTrue(same(saved["cut"][5], e._extras(continuation)))

        now[0] += 1_000_000
        clock = Clock(mode, receipt["clock"], now=lambda: now[0])
        clock.begin()
        self.assertEqual(clock.active(), receipt["clock"]["active_s"])

        def resumed(*, final=False):
            if not final:
                advance(continuation)
            if final:
                saved["after"] = e.capture(continuation, germ, clock.state, sequence=2)
                saved["child"] = e.save(continuation, self.root / "new", germ, clock.state, copy)
        continuation._persist_full_engram = resumed
        with clock.route(continuation), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            continuation.run(max_endo_ticks=horizon-cut)
        after = (self.root / "second" / "pulses.jsonl").read_bytes()
        self.assertEqual(sha256(after).hexdigest(), sha256(b"".join(pulse_lines[cut:])).hexdigest())
        self.assertEqual(saved["after"][2]["neural_substrate"]["pulse"],
                         saved["end"][2]["neural_substrate"]["pulse"])
        for owner in saved["end"][2]:
            self.assertTrue(same(saved["end"][2][owner], saved["after"][2][owner]), owner)
        for idx in (3, 4, 5):
            self.assertTrue(same(saved["end"][idx], saved["after"][idx]), idx)
        child = e.describe(saved["child"])
        self.assertEqual(child["sequence"], 2)
        self.assertEqual(child["lineage"]["parent_sha256"], sha256(copy.read_bytes()).hexdigest())
        self.assertEqual(child["lineage"]["parent_next_tick"], cut)
        self.assertEqual(child["lineage"]["parent_branch_id"], "main")
        with h5py.File(copy, "r") as h:
            self.assertEqual(set(h["state"]), set(e.GROUPS) | {"event_reducer", "device"})
            self.assertEqual(set(h), {"state", "entity", "germ", "boundary", "lineage",
                                      "germ_json", "boundary_json"})
        for i, field in enumerate(("state/device/json", "state/runtime/clock", "state/walkers/descriptor",
                                   "state/sensory_input/descriptor", "germ_json")):
            broken = self.root / "broken.h5"
            shutil.copyfile(copy, broken)
            with h5py.File(broken, "r+") as h:
                h[field][2] ^= 1
            candidate = self.fresh("bad"+str(i))
            with self.assertRaises(ValueError):
                e.restore(candidate, broken)
            self.assertEqual(candidate.next_endo_tick, 0)


if __name__ == "__main__":
    unittest.main()
