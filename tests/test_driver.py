"""Exercise the actual launcher, C++ transport and independent native journals.

Build the native transport and set MIRUM_RUNTIME to an external rc.2 root.
Optionally set MIRUM_AUGUST to the August source root. Set
NEXUS_REFERENCE_PARITY=1 for a 38-update replay of the original 1,000-neuron
reference Germ. Scratch files are created under TMPDIR and discarded at exit.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mirum_analysis import nexus_driver as driver
from mirum_analysis.nexus_ring import send
from mirum_analysis.nexus_paths import one, PREFIXED
from mirum_analysis.nexus_tap import Clock, map_delta


class ClockAndMapTests(unittest.TestCase):
    def test_pause_and_continuation(self):
        now = [10.]
        clock = Clock("wall", now=lambda: now[0])
        clock.begin()
        now[0] += 1.
        a = clock.advance(dict(tick=0, active_edges_pre=8))
        clock.pause()
        now[0] += 18000.
        self.assertEqual(clock.active(), 1.)
        clock.begin()
        now[0] += 2.
        b = clock.advance(dict(tick=1, active_edges_pre=4))
        self.assertEqual((a["work_phase"], b["work_phase"]), (.02, .02+.02*(4/6)))
        self.assertEqual((b["wall_s"], b["active_s"], b["tick_s"]), (18003., 3., 2.))
        now[0] += 86400.
        resumed = Clock("native", b, now=lambda: now[0])
        resumed.begin()
        self.assertEqual(resumed.active(), 3.)
        self.assertEqual(resumed.mode, "wall")
        now[0] += 1.
        c = resumed.advance(dict(tick=2, active_edges_pre=0))
        self.assertEqual((c["wall_s"], c["active_s"], c["tick_s"]), (18004., 4., 1.))

    def test_two_ended_memory_delta(self):
        from types import SimpleNamespace
        m = SimpleNamespace(n=100, stores=[{} for _ in range(9)], retention=[.9]*9)
        m.stores[5] = {2: (.25, 6), 92: (.12, 6), 80: (.02, 1)}
        obs = [dict(surface=5, source=92, node=2)]*2
        self.assertEqual(map_delta(m, obs, 6, False)["changes"], [[5,2,.25,6], [5,92,.12,6]])
        self.assertEqual(map_delta(m, [], 6, True)["count"], 3)


def records(run, kind):
    return [json.loads(line) for line in one(run, kind+".jsonl").read_bytes().splitlines()]


def read_status(out):
    return json.loads((out/"status.json").read_bytes())


class RuntimeIntegration(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.cfg = dict(seed=317, neurons=96, k=6, walkers=180, ticks=18, hz=1000000,
                        every=7, keep=2, hops=3)
        self.env = dict(os.environ, PYTHONHASHSEED="0", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")

    def launch(self, name, runtime, cfg, *, commands=(), **sources):
        out = self.root/name
        argv = driver.prepare(runtime, out, cfg, **sources)
        with subprocess.Popen(argv, stdout=subprocess.DEVNULL, env=self.env) as p:
            try:
                if commands:
                    deadline = time.monotonic()+180
                    while p.poll() is None:
                        self.assertLess(time.monotonic(), deadline)
                        if (out/"status.json").exists() and read_status(out)["state"] == "paused":
                            directory = read_status(out)["directory"]
                            time.sleep(.2)
                            for cmd in commands:
                                self.assertTrue(send(directory, cmd))
                            break
                        time.sleep(.02)
                self.assertEqual(p.wait(timeout=240), 0)
            finally:
                if p.poll() is None:
                    p.terminate()
        self.assertFalse(Path(read_status(out)["directory"]).exists())
        self.assertTrue(json.loads(one(out/"run", "journal_status.json").read_bytes())["complete"])
        for f in (out/"run").rglob("*"):
            if f.is_file():
                self.assertRegex(f.name, PREFIXED)
        return out/"run"

    @unittest.skipUnless(os.getenv("MIRUM_RUNTIME"), "Set MIRUM_RUNTIME to an unmodified rc.2 tree")
    def test_native_pulse_identity_and_continuation(self):
        from mirum_analysis import compare
        from mirum_analysis.graph_hdf import _open, _bytes, _descriptor
        from mirum_analysis.nexus_ring import SURFACES
        from mirum_analysis.pending import check
        runtime = Path(os.environ["MIRUM_RUNTIME"]).resolve()
        if os.getenv("NEXUS_REFERENCE_PARITY") == "1":
            germ = runtime/"verification"/"reference"/"germ.json"
            cfg = dict(self.cfg,ticks=38,every=12)
        else:
            germ = driver.create_germ(runtime, self.root/"germs", self.cfg)
            cfg = self.cfg
        ticks, interval = cfg["ticks"], cfg["every"]
        split = (ticks-1)//interval*interval
        # Control has no Nexus imports, tap, clock intervention or ring writer.
        native = self.root/"untapped"
        command = """
import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from vdm_rt.nexus import Nexus
from vdm_rt.identity.germ import Germ
from vdm_rt.engram.engram_v2_container import EngramPolicy
source,root=map(Path,sys.argv[2:4])
g=Germ.from_dict(json.loads(source.read_bytes()))
b=g.initial_configuration
session=root/"session-control"
nx=Nexus(run_dir=str(session), N=b["N"], k=b["k"], walkers=b["walkers"], hops=b["hops"],
         hz=1000000, seed=b["seed"], checkpoint_every=0, log_every=1)
assert not nx.use_time_dynamics, "select rc.2 for the unmodulated control"
(root/"germ.json").write_bytes(source.read_bytes())
nx.attach_full_engram(g,directory=root/"engrams",policy=EngramPolicy(engram_every=int(sys.argv[5]),engram_keep=2))
end=nx.run(max_endo_ticks=int(sys.argv[4]))
p=nx.connectome.pulse
(session/"end.json").write_text(json.dumps(dict(start=0,next_tick=end,runtime=nx.runtime_identity,
    external_text=False,active=len(p.flights),queued=len(p.queue),total_firings=p.next_id,
    seq=p.seq,adc=p.cursors[0],sie=p.cursors[1])))
"""
        subprocess.run([sys.executable, "-B", "-P", "-c", command, str(runtime), str(germ), str(native),
                        str(ticks), str(interval)],
                       env=self.env, stdout=subprocess.DEVNULL, check=True, timeout=240)
        tapped = self.launch("tapped", runtime, cfg, birth=germ)
        metrics = compare(native, tapped, only="divergence", strict_germ=True).results["divergence"]["metrics"]
        self.assertTrue(metrics["identical_journals"])
        self.assertEqual(metrics["identical_pulse_records"], ticks)
        if os.getenv("NEXUS_REFERENCE_PARITY") == "1":
            self.assertEqual(metrics["common_uncompressed_sha256"],
                             "5100d83b5b3878a333032405413d4ec060e4093be3de3834a8cf3bb289e0188d")
        self.assertEqual(len(list((tapped/"engrams").glob("*.h5"))), 2)
        observations = 0
        with one(tapped,"bus.jsonl").open("rb") as bus, one(tapped,"pulses.jsonl").open("rb") as pulses:
            for first, second in zip(bus, pulses, strict=True):
                b, p = json.loads(first), json.loads(second)
                observations += b["count"]
                self.assertEqual(b["observations"], p["observations"])
                self.assertEqual(b["seq"], b["adc"])
                self.assertEqual(b["seq"], b["sie"])
        self.assertGreater(observations, 0)
        for name in ("telemetry", "bus", "maps", "pulses", "motor", "ute", "aperture"):
            with one(tapped, name+".jsonl").open("rb") as stream:
                self.assertEqual([json.loads(line)["tick"] for line in stream], list(range(ticks)))
        maps = [{} for _ in SURFACES]
        for row in records(tapped, "maps"):
            for surface, node, value, last in row["changes"]:
                maps[surface][node] = value, last
            boundary = row["tick"] + 1
            if boundary in (split, ticks):
                file = next((tapped/"engrams").glob(f"*_t{boundary:012d}_*.h5"))
                with _open(file) as h:
                    item = _descriptor(h, "neural_substrate")["pulse"]["value"]["dataset"]
                    native_maps = json.loads(_bytes(h, "entity/neural_substrate/arrays/"+item))["maps"]["maps"]
                self.assertEqual(maps, [{n:(v,t) for n,v,t in native_maps[k]} for k in SURFACES])
        save = next((tapped/"engrams").glob(f"*_t{split:012d}_*.h5"))
        continued = self.launch("continued", runtime, dict(cfg,ticks=ticks-split), resume=save)
        self.assertEqual(one(continued,"pulses.jsonl").read_bytes(),
                         b"".join(one(tapped,"pulses.jsonl").read_bytes().splitlines(True)[split:]))
        self.assertEqual(check(continued)["status"], "verified")
        self.assertTrue(records(continued, "maps")[0]["snapshot"])

    @unittest.skipUnless(os.getenv("MIRUM_RUNTIME"), "Set MIRUM_RUNTIME to an unmodified rc.2 tree")
    def test_paused_message_and_stop(self):
        from mirum_analysis.pending import pending_at
        runtime = Path(os.environ["MIRUM_RUNTIME"]).resolve()
        message = "boundary"
        stopped = self.launch("birth", runtime, dict(self.cfg,paused=True),
                              commands=[dict(op="text",text=message),dict(op="stop")])
        self.assertEqual(read_status(stopped.parent)["state"], "stopped")
        tick, items = pending_at(next((stopped/"engrams").glob("*.h5")))
        self.assertEqual(tick, 0)
        self.assertEqual(bytes(r["atom"] for r in items), message.encode())
        continued = self.launch("resume", runtime, dict(self.cfg,ticks=2),resume=stopped)
        self.assertEqual(records(continued, "ute")[0]["external_applied"], len(items))

    @unittest.skipUnless(os.getenv("MIRUM_AUGUST"), "Set MIRUM_AUGUST to the August source tree")
    def test_august_clock_routing(self):
        runtime = Path(os.environ["MIRUM_AUGUST"]).resolve()
        for mode in ("work","wall"):
            original = self.launch(mode, runtime, dict(self.cfg,ticks=5,paused=True,clock=mode),
                                   commands=[dict(op="resume")])
            a = records(original, "telemetry")[-1]
            self.assertEqual(a["field_mode"], mode)
            self.assertGreaterEqual(a["wall_s"] - a["active_s"], .18)
            resumed = self.launch(mode+"2", runtime, dict(self.cfg,ticks=2), resume=original)
            b = records(resumed, "telemetry")[0]
            self.assertEqual(b["mode"], mode)
            self.assertGreaterEqual(b["active_s"], a["active_s"])
            self.assertGreaterEqual(b["work_phase"], a["work_phase"])
            if mode == "wall":
                self.assertGreaterEqual(b["field_elapsed_s"], a["active_s"])
            else:
                self.assertEqual(b["clock_value"], b["work_phase"])


if __name__ == "__main__":
    unittest.main()
