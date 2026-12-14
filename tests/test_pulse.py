"""Pulse invariants independent of the runtime. Optional real traces via MIRUM_PULSE_REFERENCE."""
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from mirum_analysis.pulse import analyze, compare_trajectories, critical_drive, responsivity


def fixture():
    rows = []
    for tick in (0, 1):
        visits = [
            dict(surface=k, seq=tick, walker=k, previous=tick-1, born=0, hop=tick, origin=7,
                 source=7 if tick else -1, node=2 if tick else 7, flux=0.001 * tick)
            for k in range(9)]
        rows.append(dict(schema="mirum.pulses.v1", tick=tick,
                         spikes=[] if tick else [[0, 7, .031, .03, .2, 0]],
                         observations=visits, seq=[tick+1]*9, adc=[tick+1]*9, sie=[tick+1]*9,
                         tau_changes=[[7, .2, .1, 20., 20.1]] if tick else [],
                         threshold_changes=[[7, .03, .029]] if tick else [],
                         live=0 if tick else 9, waiting=0, surprise=tick * -.08,
                         closed=[[k, "horizon"] for k in range(9)] if tick else []))
    return rows


def lines(rows):
    return b"".join(json.dumps(r).encode() + b"\n" for r in rows)


class PulseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "pulses.jsonl"

    def test_launch_and_hop(self):
        raw = lines(fixture())
        self.path.write_bytes(raw)
        out = analyze(self.root)
        m = out["metrics"]
        self.assertEqual((1, 9, 18), (m["firings"], m["launches"], m["announcements"]))
        self.assertEqual(1, m["threshold_changes"])
        self.assertEqual(0, m["final_live"])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), m["pulse_log_sha256"])
        self.assertEqual(9, len(out["tables"]["pulse_surfaces"]))
        json.dumps(out, allow_nan=False)
        path = self.root / "pulses.jsonl.gz"
        path.write_bytes(gzip.compress(raw))
        self.assertEqual(m, analyze(path)["metrics"])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            analyze(self.root)

    def test_resumption(self):
        self.path.write_bytes(lines(fixture()[1:]))
        result = analyze(self.path)
        self.assertEqual(9, result["metrics"]["boundary_hops"])
        self.assertTrue(any("Partial trace" in w for w in result["warnings"]))

    def test_session_chain_and_runtime_mismatch(self):
        for i, r in enumerate(fixture()):
            d = self.root / f"session-{9-i}"
            d.mkdir()
            (d / "pulses.jsonl").write_bytes(lines([r]))
            end = dict(start=i, next_tick=i+1, active=r["live"], queued=0, seq=r["seq"], adc=r["adc"],
                       sie=r["sie"], runtime=dict(runtime_sha256="a"*64), total_firings=1)
            (d / "end.json").write_text(json.dumps(end))
        self.assertEqual(18, analyze(self.root)["metrics"]["announcements"])
        end["runtime"]["runtime_sha256"] = "b"*64
        (d / "end.json").write_text(json.dumps(end))
        with self.assertRaisesRegex(ValueError, "incompatible"):
            analyze(self.root)

    def test_partial_family(self):
        r = fixture()[0]
        r["observations"].pop()
        for k in ("seq", "adc", "sie"):
            r[k][-1] = 0
        self.path.write_bytes(lines([r]))
        with self.assertRaisesRegex(ValueError, "partial family"):
            analyze(self.root)

    def test_reject_corruption(self):
        for key in ("seq", "origin", "source", "previous", "walker", "surface", "born"):
            with self.subTest(key=key):
                rows = fixture()
                rows[1]["observations"][0][key] += 1
                self.path.write_bytes(lines(rows))
                with self.assertRaises(ValueError):
                    analyze(self.path)
        for key in ("adc", "sie"):
            rows = fixture()
            rows[0][key][0] = 10
            self.path.write_bytes(lines(rows))
            with self.assertRaisesRegex(ValueError, "subscriber"):
                analyze(self.path)
        self.path.write_bytes(lines([fixture()[0]] * 2))
        with self.assertRaisesRegex(ValueError, "gap"):
            analyze(self.path)

    def test_inconsistent_flux_or_arrival(self):
        r = fixture()
        r[1]["observations"][3]["flux"] *= -1
        self.path.write_bytes(lines(r))
        with self.assertRaisesRegex(ValueError, "signed flux"):
            analyze(self.path)
        r = fixture()
        r[1]["spikes"] = [[1, 2, .04, .03, .25, .111]]
        self.path.write_bytes(lines(r))
        with self.assertRaisesRegex(ValueError, "arrival mismatch"):
            analyze(self.path)

    def test_queued_family(self):
        first, second = fixture()
        second.update(observations=first["observations"], seq=[1]*9, live=9, closed=[],
                      adc=[1]*9, sie=[1]*9)
        first.update(observations=[], seq=[0]*9, live=0, waiting=1, adc=[0]*9, sie=[0]*9)
        self.path.write_bytes(lines([first, second]))
        measured = analyze(self.path)
        self.assertEqual([dict(delay_ticks=1, families=1)], measured["tables"]["launch_delay"])

    def test_legacy_format(self):
        converted = []
        for r in fixture():
            converted.append(dict(t=r["tick"], spikes=r["spikes"], changes=r["tau_changes"],
                                  intrinsic=r["threshold_changes"], queued=r["waiting"], live=r["live"],
                                  closed=r["closed"], seq=r["seq"], readers=[r["adc"], r["sie"]],
                                  rows=[[o[k] for k in ("seq", "walker", "previous", "born", "hop",
                                         "origin", "source", "node")] + [.5, o["flux"], .2, .3, "region_stat", 1]
                                        for o in r["observations"]]))
        self.path.write_bytes(lines(converted))
        self.assertEqual(18, analyze(self.path)["metrics"]["announcements"])

    def test_drive_vs_explicit_recurrence(self):
        for tau in (15., 20., 25.):
            for gap in (0, 1, 6, 24, 120):
                for p in (1/3, .5, 2/3):
                    total = critical_drive(.03, tau, p, gap)
                    for mult in (1.000001, .999999):
                        voltage = total * mult * p
                        peak = voltage
                        for _ in range(gap):
                            voltage *= 1 - 1/tau
                        peak = max(peak, voltage + total * mult * (1-p))
                        self.assertEqual(mult > 1, peak >= .03)
        with self.assertRaises(ValueError):
            critical_drive(.03, 0)
        post = responsivity([.03], [20], [.029], [20])
        self.assertEqual(1, post[0]["easier"])

    def test_walker_feedback_control(self):
        f = self.root / "spike_feedback.json"
        row = dict(graph="example", next_visits=12, next_changed=3, same_map_repeat_exact=False,
                   next_changes_by_specialization={"heat": 3})
        f.write_text(json.dumps([row]))
        result = analyze(self.root)
        self.assertFalse(result["metrics"]["same_map_repeat_exact"])
        self.assertTrue(any("diverged" in w for w in result["warnings"]))
        row["next_changed"] = 4
        f.write_text(json.dumps([row]))
        with self.assertRaises(ValueError):
            analyze(f)

    def test_trajectory_alignment(self):
        paths = [self.root / f"{i}.csv" for i in range(2)]
        fields = "t sites bursts families announcements waiting active flux_effect fixed_effect one_tick firing tau v W adj routes gate scale threshold".split()
        for i, path in enumerate(paths):
            with path.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader()
                for t in (0, 1):
                    d = dict.fromkeys(fields, 0)
                    d.update(t=t, sites=str(t+i) if t else "", firing=t*i, bursts=t,
                             families=t, announcements=t*9, active=t*9)
                    writer.writerow(d)
        self.assertEqual(1, analyze(paths[0])["metrics"]["firings"])
        comp = compare_trajectories(*paths)
        self.assertEqual(2, comp["firing_xor"])
        self.assertEqual(1, comp["changes"][0]["first_tick"])

    @unittest.skipUnless(os.environ.get("MIRUM_PULSE_REFERENCE"), "optional RC1 pulse engrams")
    def test_release_checkpoints(self):
        root = Path(os.environ["MIRUM_PULSE_REFERENCE"]) / "verification/reference/engrams"
        report = analyze(root)
        self.assertEqual(dict(checkpoints=10, final_updates=1000, cells=1000, moved_tau=988,
                              moved_threshold=987), report["metrics"])
        self.assertEqual(50, len(report["tables"]["responsivity"]))
        row = report["tables"]["responsivity"][-2]
        self.assertEqual(24, row["gap"])
        self.assertEqual((675, 313), (row["easier"], row["harder"]))
        self.assertAlmostEqual(.361620201312, row["median_abs_pct"], places=10)

    @unittest.skipUnless(os.environ.get("MIRUM_PULSE_REFERENCE"), "optional RC1 external reference")
    def test_release(self):
        root = Path(os.environ["MIRUM_PULSE_REFERENCE"])
        report = analyze(root / "verification/reference")
        reference = json.loads((root / "evidence/merged/run.json").read_bytes())
        for key in ("firings", "updates", "first_firing_tick", "launches", "announcements",
                    "peak_live", "final_live", "adc_and_sie_match", "cells_fired",
                    "threshold_changes", "pulse_log_sha256", "waiting"):
            self.assertEqual(reference[key], report["metrics"][key])
        self.assertEqual(reference["by_surface"],
                         {s["surface"]: s["visits"] for s in report["tables"]["pulse_surfaces"]})


if __name__ == "__main__":
    unittest.main()
