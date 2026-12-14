"""Clock discrimination, no invented clocks, and explicit sampling boundaries."""
import json
import unittest

import numpy as np

from mirum_analysis.periodicity import analyze


def controls(n=201):
    x = np.arange(n)
    wall = np.r_[0., np.cumsum(np.random.default_rng(17).uniform(.1,1.9,n-1))]
    signal = np.sin(2*np.pi*x/20)
    elapsed = np.sin(2*np.pi*wall*10/wall[-1])
    return [dict(tick=i, wall_s=float(wall[i]), signal=float(signal[i]), elapsed=float(elapsed[i]))
            for i in range(n)]


class TestPeriodicity(unittest.TestCase):
    def test_discriminates_planted_clocks(self):
        r = analyze(controls(), signals=["signal","elapsed"])
        t, w = r["tables"]["comparison"]
        self.assertAlmostEqual(t["tick_r2"], 1.)
        self.assertAlmostEqual(t["tick_period"], 20.)
        self.assertLess(t["wall_minus_tick_r2"], -.15)
        self.assertAlmostEqual(w["wall_r2"], 1.)
        self.assertGreater(w["wall_minus_tick_r2"], .15)
        self.assertAlmostEqual(w["dt_shuffle_wall_p_ge"], 1./40)
        self.assertAlmostEqual(t["tick_peak_r"], 1.)
        self.assertEqual(t["peaks"], 10)
        self.assertEqual(r, analyze(controls(), signals=["signal","elapsed"]))
        self.assertEqual(w,analyze(controls(), signals=["elapsed"])["tables"]["comparison"][0])
        json.dumps(r,allow_nan=False)

    def test_checks_ols_independently(self):
        rows=controls(80)
        r=analyze(rows)["tables"]["comparison"][0]
        x=np.array([v["wall_s"] for v in rows])
        y=np.array([v["signal"] for v in rows])
        theta=2*np.pi*x/r["wall_period_s"]
        design=np.column_stack((np.ones_like(x),np.sin(theta),np.cos(theta)))
        beta=np.linalg.lstsq(design,y,rcond=None)[0]
        score=1-np.sum((y-design@beta)**2)/np.sum((y-y.mean())**2)
        self.assertAlmostEqual(score,r["wall_r2"],places=11)

    def test_no_discrimination_under_uniform_sampling(self):
        rows = [dict(r, wall_s=.1*i) for i,r in enumerate(controls(61))]
        result=analyze(rows)["tables"]["comparison"][0]
        self.assertFalse(result["distinguishable_clock_axes"])
        self.assertIsNone(result["dt_shuffle_wall_p_ge"])
        self.assertEqual(result["constant_dt_r2"],result["tick_r2"])
        self.assertAlmostEqual(result["constant_dt_period_s"],result["wall_period_s"])
        self.assertEqual(result["wall_minus_tick_r2"],0.)

    def test_gaps_breaks_and_missingness(self):
        rows = controls(161)
        del rows[120]["signal"]
        del rows[80]
        report=analyze(rows, boundaries=(0,40))
        pairs=[(r["start_tick"],r["end_tick"]) for r in report["tables"]["comparison"]]
        self.assertEqual(pairs,[(0,39),(40,79),(81,119),(121,160)])
        self.assertEqual(report["metrics"]["valid_intervals"],157)
        self.assertEqual(report["tables"]["coverage"][0]["omitted"],1)
        self.assertEqual(analyze([{"tick":0,"signal":1}])["tables"],{})
        with self.assertRaises(ValueError):
            analyze([rows[0],rows[0]])
        with self.assertRaises(ValueError):
            analyze(rows,signals=["wall_s"])

    def test_short_constant_and_reset(self):
        rows=controls(70)
        for r in rows[35:]:
            r["wall_s"] -= 40
        self.assertEqual(analyze(rows)["metrics"]["windows"],2)
        self.assertEqual(analyze(rows[:31])["metrics"]["windows"],0)
        constants=[dict(r,signal=1.) for r in rows]
        self.assertEqual(analyze(constants, signals=["signal"])["metrics"]["signals_tested"],0)

    def test_eight_channels_and_budget(self):
        rows=controls(2000)
        names=[f"variable{i}" for i in range(8)]
        for r in rows:
            for i,k in enumerate(names):
                r[k] = i+r["signal"]
            r["wall_s"]=r["tick"]
        report=analyze(rows,signals=names)
        self.assertEqual(report["metrics"]["signals_tested"], 8)
        self.assertEqual(report["metrics"]["windows"],4)
        self.assertTrue(all(c["omitted"]>0 for c in report["tables"]["coverage"]))
        self.assertLessEqual(max(c["n"] for c in report["tables"]["comparison"]),384)

    def test_prespecified_period_and_forward_evaluation(self):
        from mirum_analysis.periodicity import check_period
        rows=controls()
        rec=check_period(rows,"signal",20,clock="tick",fit_rows=101)
        self.assertAlmostEqual(rec["fit_r2"],1.)
        self.assertAlmostEqual(rec["evaluation_r2"],1.)
        self.assertEqual(rec["evaluation_rows"],100)
        with self.assertRaises(ValueError):
            check_period(rows,"signal",20,clock="tick",boundaries=[0,104])
        with self.assertRaises(ValueError):
            check_period(rows,"signal",0,clock="wall_s")
