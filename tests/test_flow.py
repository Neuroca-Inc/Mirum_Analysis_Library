"""Direct witnesses for lag, conditioning, information units and null controls."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import numpy as np

from mirum_analysis import flow, flow_replay


def delayed(n=600, shift=2, seed=33):
    x = np.random.default_rng(seed).integers(2, size=n)
    y = np.roll(x, shift)
    return [dict(tick=i, x=int(a), y=int(b)) for i, (a, b) in enumerate(zip(x, y))]


class FlowTests(unittest.TestCase):
    def test_binary_exact_and_conditioning(self):
        # y realizes all four adjacent transitions once. x perfectly predicts next y.
        y = [0, 0, 1, 1, 0]
        x = [0, 1, 1, 0, 1]
        self.assertEqual(flow.transfer_entropy(x, y), dict(te_bits=1.0, n_pairs=4))
        self.assertEqual(flow.transfer_entropy(y, y)["te_bits"], 0.0)
        self.assertEqual(flow.transfer_entropy([0] * len(x), y)["te_bits"], 0.0)
        with self.assertRaises(ValueError):
            flow.transfer_entropy(x, y, lag=0)

    def test_macrostate_endpoints_are_explicit(self):
        x = [0, 1, 1, 0, 1, 1]
        y = [0, 0, 1, 1, 0, 0]
        states = [0, 0, 0, 1, 1, 1]
        self.assertEqual(flow.transfer_entropy(x, y, state=states, level=0)["n_pairs"], 2)
        self.assertEqual(flow.transfer_entropy(x, y, state=states, level=1, lag=2)["n_pairs"], 1)
        self.assertIsNone(flow.transfer_entropy(x, y, state=states, level=2)["te_bits"])
        with self.assertRaises(ValueError):
            flow.transfer_entropy(x, y, state=states)
        with self.assertRaises(ValueError):
            flow.transfer_entropy(x, y[:-1] + [np.nan])

    def test_controlled_delay_and_null(self):
        rows = delayed()
        prior = deepcopy(rows)
        a = flow.analyze(rows, seed=27)
        self.assertEqual(a, flow.analyze(rows, seed=27))
        self.assertEqual(rows, prior)
        json.dumps(a, allow_nan=False)
        pairs = {x["source"]: x for x in a["tables"]["flow_pairs"]}
        p = pairs["x"]
        self.assertEqual(p["lag_ticks"], 2)
        self.assertEqual(p["n_pairs"], len(rows) - 2)
        self.assertGreater(p["te_bits"], 0.98)
        self.assertLess(p["null_mean_bits"], 0.05)
        self.assertLessEqual(p["p_holm"], 0.05)
        self.assertGreaterEqual(p["p_holm"], p["p_maxlag"])
        self.assertGreaterEqual(p["p_maxlag"], p["p_shift"])
        self.assertLess(pairs["y"]["te_bits"], 0.025)

    def test_reversal_and_gap_never_joined(self):
        rows = delayed(201)
        del rows[90]
        rows[150]["x"] = float("nan")
        report = flow.analyze(rows, null_draws=5, lags=[2])
        p = report["tables"]["flow_pairs"][0]
        self.assertEqual(report["metrics"]["tick_breaks"], 1)
        self.assertEqual(p["n_segments"], 3)
        self.assertEqual(p["n_samples"], 199)
        self.assertEqual(p["n_pairs"], 199 - 3 * 2)
        self.assertEqual(p["n_lag5"], 199 - 3 * 5)
        self.assertEqual(report["tables"]["flow_windows"][0]["status"], "tick_gap")
        json.dumps(report, allow_nan=False)
        with self.assertRaises(ValueError):
            flow.analyze(rows + [rows[0]])
        with self.assertRaises(ValueError):
            flow.analyze(rows + [rows[-1]])

    def test_explicit_cadence(self):
        rows = delayed(200)
        for r in rows:
            r["tick"] *= 5
        self.assertFalse(flow.analyze(rows)["tables"]["flow_pairs"])
        p = flow.analyze(rows, sample_step=5, null_draws=13)["tables"]["flow_pairs"]
        self.assertEqual(next(i["lag_ticks"] for i in p if i["source"] == "x"), 10)

    def test_affine_duplicate_and_constants(self):
        rows = delayed(180)
        for r in rows:
            r.update(vt_coverage=1.0 + 2.0*r["x"], fixed=0)
        result = flow.analyze(rows, null_draws=7)
        inv = {i["channel"]: i for i in result["tables"]["flow_channels"]}
        self.assertEqual(inv["fixed"]["status"], "constant")
        self.assertEqual(inv["x"]["duplicate_of"], "vt_coverage")
        self.assertEqual(result["metrics"]["n_channels"], 2)
        requested = flow.analyze(rows, columns=["x", "vt_coverage"], null_draws=5)
        self.assertEqual(requested["tables"]["flow_joint"], [])
        self.assertEqual(requested["tables"]["flow_windows"][0]["status"], "constant_or_singular")
        for records in ([], [{"tick": 0}], [{"tick": i, "x": 2} for i in range(80)]):
            self.assertEqual(flow.analyze(records)["metrics"]["n_directed_pairs"], 0)

    def test_lag5_sse_witness(self):
        rng = np.random.default_rng(11)
        x, e = rng.normal(size=(2, 400))
        y = e + np.roll(x, 3)
        rows = [dict(tick=t, x=x[t], y=y[t]) for t in range(len(x))]
        result = flow.analyze(rows, null_draws=9, lags=[1, 3, 5])
        p = next(v for v in result["tables"]["flow_pairs"] if v["source"] == "x")
        self.assertEqual(p["lag_ticks"], 3)
        self.assertGreater(p["delta_r2"], 0.35)
        self.assertLess(p["p_f_holm"], 1e-5)
        self.assertAlmostEqual(p["f_lag5"], self._f(x, y), places=9)

    @staticmethod
    def _f(x, y):
        # Alternate QR projection of the nested models.
        base = [np.ones(len(x)-5)] + [y[i:len(y)-5+i] for i in range(5)]
        add = [x[i:len(x)-5+i] for i in range(5)]
        def sse(cols):
            q = np.linalg.qr(np.column_stack(cols))[0]
            return np.sum((y[5:] - q @ (q.T @ y[5:]))**2)
        return ((sse(base) / sse(base + add)) - 1) * (len(x) - 16) / 5

    def test_unit_invariant_gaussian_information(self):
        rng = np.random.default_rng(4)
        x = rng.normal(size=(512, 4))
        x[:, 3] += x[:, 0] + x[:, 2]
        a = flow.gaussian_information(x)
        b = flow.gaussian_information(x * [1, 1000, 1e-9, -2] + [2, 1, 0, 9])
        for k in a:
            self.assertAlmostEqual(a[k], b[k], places=11)
        pair = flow.gaussian_information(x[:, [0, 3]])
        r = np.corrcoef(x[:, 0], x[:, 3])[0, 1]
        self.assertAlmostEqual(pair["tc_bits"], -np.log2(1 - r*r) / 2)
        self.assertAlmostEqual(pair["o_bits"], 0.0, places=12)
        # Direct DTC from marginal covariance determinants in original units.
        cov = np.cov(x.T)
        lp = sum(np.linalg.slogdet(np.delete(np.delete(cov, i, 0), i, 1))[1] for i in range(4))
        self.assertAlmostEqual(a["dtc_bits"], (lp - 3*np.linalg.slogdet(cov)[1])/(2*np.log(2)))
        with self.assertRaises(ValueError):
            flow.gaussian_information(x[:, [0, 0]])

    def test_window_status_and_boundaries(self):
        x = np.random.default_rng(0).normal(size=(180, 3))
        x[151, 0] = np.nan
        windows = list(flow.information_windows(x, range(180)))
        self.assertEqual(len(windows), 4)
        self.assertEqual(windows[0]["center_tick"], 75)
        self.assertEqual(windows[0]["status"], "ok")
        self.assertEqual(windows[1]["status"], "missing")
        self.assertIsNone(windows[1]["o_bits"])
        with self.assertRaises(ValueError):
            list(flow.information_windows(x, [0]*len(x)))

    def test_replay_requires_correct_inputs(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "other.zip"
            with ZipFile(p, "w") as z:
                z.writestr(flow_replay._FILES["goal_results"][0], b"altered")
            with self.assertRaisesRegex(ValueError, "changed"):
                flow_replay.replay(p)


if __name__ == "__main__":
    unittest.main()
