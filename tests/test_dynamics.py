"""Controls and optional full-source replays for the Mirum dynamics instruments."""
import csv
import gzip
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import unittest

import numpy as np

from mirum_analysis import dynamics as dyn
from mirum_analysis import dynamics_core as core


def _legacy_count(s):
    """Independent direct search for the exhaustive overlapping LZ76 factorization."""
    phrases = 0
    pos = 0
    while pos < len(s):
        end = pos + 1
        while end < len(s) and s[pos:end] in s[:end-1]:
            end += 1
        phrases += 1
        pos = end
    return phrases


class DynamicsTests(unittest.TestCase):
    def test_avalanche_excess_counts_and_censoring(self):
        a, b, heights = core.avalanche_runs([2, 3, 1, 0, 5], 1.)
        np.testing.assert_array_equal(a, [0, 4])
        np.testing.assert_array_equal(b, [2, 5])
        np.testing.assert_array_equal(heights, [3, 4])
        self.assertIsNone(core.tail_fit([2]*100)["alpha"])

    def test_permutation_entropy_ties(self):
        self.assertEqual(core.permutation_entropy([1]*30), 0.)
        self.assertAlmostEqual(core.permutation_entropy([1, 0, 1, 0, 1], order=2), 1.)
        self.assertIsNone(core.permutation_entropy([1]*5))
        with self.assertRaises(ValueError):
            core.permutation_entropy([1, math.nan, 3])

    def test_lz_overlapping_history(self):
        for n in range(2, 9):
            for bits in itertools.product("01", repeat=n):
                s = "".join(bits)
                self.assertEqual(core.lz76_count(list(map(int, bits))), _legacy_count(s))
        with self.assertRaises(ValueError):
            core.lz76_count([0, 1, 2])

    def test_calibrated_frequency_axis(self):
        x = np.tile(np.sin(np.arange(32)*2*np.pi/32), 32)
        rows = [{"tick": k+1000, "v": v} for k, v in enumerate(x)]
        result = dyn.analyze(rows)
        json.dumps(result, allow_nan=False)
        first = result["tables"]["signals"][0]
        self.assertAlmostEqual(first["peak_period_ticks"], 32.)
        self.assertEqual(len(result["tables"]["windows"]), 9)
        self.assertAlmostEqual(result["tables"]["windows"][-1]["hellinger_previous_512"], 0.)
        self.assertEqual(result["tables"]["controls"][0]["relative_fft_error"], 0.)

    def test_surrogate_reproducibility(self):
        x = np.random.default_rng(73).normal(size=301)
        surrogate = core.iaaft(x, rng=np.random.default_rng(7), iterations=8)
        np.testing.assert_array_equal(np.sort(x), np.sort(surrogate))
        a = core.surrogate_controls(x, seed=71, iterations=2, replicates=2)
        self.assertEqual(a, core.surrogate_controls(x, seed=71, iterations=2, replicates=2))
        self.assertEqual(len(a), 7)
        self.assertNotEqual(a[1]["psd_beta"], a[4]["psd_beta"])

    def test_constant_and_bad_clock(self):
        self.assertTrue(dyn.analyze([])["warnings"])
        rows = [{"tick": k, "gate": .25} for k in range(520)]
        a = dyn.analyze(rows)
        self.assertEqual(a["tables"]["signals"][0]["status"], "constant")
        self.assertFalse(a["tables"]["controls"])
        for invalid in ([rows[0]]*2, rows[::-1], [{"tick": 1.5}], [{"tick": True}]):
            with self.assertRaises(ValueError):
                dyn.analyze(invalid)

    def test_explicit_signals(self):
        rows = [{"tick": k, "gate": k, "firing_var": -k, "td_signal": k*k} for k in range(128)]
        result = dyn.analyze_signals(rows, signals="td_signal", max_ticks=100)
        self.assertEqual(result["metrics"]["inspected"], 100)
        self.assertEqual([x["signal"] for x in result["tables"]["signals"]], ["td_signal"])
        self.assertNotIn("state_segments", result["tables"])
        with self.assertRaises(ValueError):
            dyn.analyze_signals(rows, signals=["absent"])

    def test_missing_values_split_without_mutation(self):
        rows = [{"tick": k, "v": float(k)} for k in range(201) if k != 30]
        rows[100]["v"] = math.nan
        del rows[101]["v"]
        r = dyn.analyze(rows)
        self.assertEqual(r["metrics"]["tick_gaps"], 1)
        s = r["tables"]["signals"][0]
        self.assertEqual((s["runs"], s["start_tick"], s["end_tick"]), (3, 103, 200))
        self.assertEqual([x["n"] for x in r["tables"]["segments"]], [30, 70, 98])
        self.assertFalse(r["tables"]["controls"])
        self.assertTrue(math.isnan(rows[100]["v"]))
        json.dumps(r, allow_nan=False)

    def test_basin_switch_at_sparse_observations(self):
        rows = [{"tick": k*60, "N": 100, "gini_out": .6 if k < 4 else .3,
                 "nnz": 30 if k < 4 else 80} for k in range(9)]
        result = dyn.analyze(rows)
        self.assertEqual(result["metrics"]["basin_transitions"], 1)
        rec = result["tables"]["basin_dwells"][1]
        self.assertEqual((rec["basin"], rec["prior_observation_tick"], rec["start_tick"]),
                         ("dense", 180, 240))
        rows[0]["nnz"] = 10001
        self.assertNotIn("basins", dyn.analyze(rows)["tables"])

    def test_state_recurrence_splits_and_denominators(self):
        rows = [{"tick": k, "PC1": k % 4, "PC2": k % 3, "PC3": k % 2}
                for k in range(171) if k != 90]
        result = dyn.analyze(rows)
        rec = result["tables"]["recurrence"]
        self.assertEqual([r["n"] for r in result["tables"]["state_segments"]], [90, 80])
        self.assertEqual([(r["pairs"], r["recurrence_rate"]) for r in rec if r["lag"] == 12],
                         [(78, 1.), (68, 1.)])

    def test_event_reference_support(self):
        fields = ["entropy", "complexity", "firing_var", "active_synapses",
                  "vt_unique", "reward_mean", "novelty"]
        rows = [{"tick": k, "text_emissions": (20 if k == 300 else 0),
                 **{name: k % (j+2) for j, name in enumerate(fields)}} for k in range(820)]
        result = dyn.analyze(rows)
        self.assertEqual(result["metrics"]["epci_events"], 1)
        curve = result["tables"]["correlation_integral"]
        self.assertEqual(len(curve), 24)
        self.assertTrue(all(a["fraction"] <= b["fraction"] for a,b in zip(curve, curve[1:])))
        self.assertGreater(result["metrics"]["epci_baselines"], 0)
        for r in result["tables"]["epci"]:
            if r["kind"] == "baseline":
                self.assertTrue(r["end_tick"] < 300 or r["start_tick"] > 555)
        self.assertEqual(dyn.analyze(rows[:400])["metrics"]["epci_events"], 0)


# Large private recordings stay in the source collection. Setting the path
# expands discovery with regression cases and requires the exact files.
if os.environ.get("MIRUM_ANALYSIS_SOURCE"):
    ROOT = Path(os.environ["MIRUM_ANALYSIS_SOURCE"])
    COG = ROOT / "Mirum_Cognition_Analytics"

    class OriginalRecordings(unittest.TestCase):
        def test_two_criticality_sections_and_all_controls(self):
            path = ROOT / "vdm_data_analysis/bundles/vdm_four_proofs_fullrun_pack_v2/tables/tick_table_full.csv.gz"
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                             "af6ea8ea187f1f9e3a293ac8ffc9365bd2945af18114fdfc91d76c01f8b3b636")
            with gzip.open(path, "rt", encoding="utf8", newline="") as src:
                samples = {int(r["t"]): float(r["firing_var"] or "nan") for r in csv.DictReader(src)}
            for section in ("begin", "mid"):
                file = COG / f"Mirum_Criticality_Reuse_v0_1/baseline/criticality_{section}.json"
                ref = json.loads(file.read_text(encoding="utf8"))
                x = [samples[k] for k in range(ref["endo_tick_start"], ref["endo_tick_end"]+1)]
                controls = core.surrogate_controls(x)
                labels = ["original", "iid_shuffle", "block_shuffle", "iaaft_surrogate"]
                for label, row in zip(labels, controls):
                    self.assertAlmostEqual(row["psd_beta"], ref[label]["psd_beta"], delta=1e-9)
                    self.assertEqual(row["avalanches"], ref[label]["n_avalanches"])
                    self.assertEqual(row["longest_ticks"], ref[label]["maximum_duration_endo_ticks"])
                events = core._episodes(np.asarray(x), tails=True)
                self.assertAlmostEqual(events["size_alpha"], ref["original"]["size_tail"]["alpha"],
                                       delta=1e-9)

        def test_eight_structural_transitions(self):
            file = COG / "Mirum_Cognitive_Runtime_Paper_Reuse_v0.1/fixtures/snapshot_metrics_fullrun.csv"
            with file.open(encoding="utf8", newline="") as src:
                rows = [{**r, "tick": int(r["tick"])} for r in csv.DictReader(src)]
            intervals = dyn.analyze(rows)["tables"]["basin_dwells"]
            self.assertEqual([v["start_tick"] for v in intervals[1:]],
                             [1260,6060,7020,8880,9180,22560,22980,25500])

        def test_aura_original_epoch_and_gap_support(self):
            file = ROOT / "vdm_data_analysis/Aura_VDM/aura_analysis_bundle/tables/pca/pca_state_space_Aura.csv"
            with file.open(encoding="utf8", newline="") as src:
                rows = [{**r, "tick": int(r["t"])} for r in csv.DictReader(src)]
            tables = dyn.analyze_signals(rows, ["PC1", "PC2", "PC3"])["tables"]
            parts = tables["state_segments"]
            self.assertEqual(len(parts), 5)
            self.assertEqual([r["returns_20_200"] for r in parts[:2]], [9815, 25440])
            self.assertEqual([r["baseline_random_pair_rr"] for r in parts[:2]], [.09154, .20482])
            xyz = np.array([[r[k] for k in ("PC1", "PC2", "PC3")] for r in rows], float)
            z = (xyz-xyz.mean(0))/xyz.std(0)
            for part in (0, 1):
                subset = np.array([r["epoch"] == parts[part]["epoch"] for r in rows])
                x = z[subset]
                for obs in tables["recurrence"]:
                    if obs["segment"] == part:
                        k = obs["lag"]
                        expected = np.mean(np.sum((x[:-k]-x[k:])**2, axis=1) <= .25)
                        self.assertEqual(expected, obs["recurrence_rate"])
