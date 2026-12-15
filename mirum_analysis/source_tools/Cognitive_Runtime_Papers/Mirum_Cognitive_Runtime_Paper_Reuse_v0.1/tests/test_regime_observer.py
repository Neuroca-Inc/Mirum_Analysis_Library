"""Regression and negative-control tests for read-only archived observer."""
import sys
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import adjusted_rand_score

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from mirum_regime_observer import (
    read_snapshots,classify_two_basins,read_observations,transition_event_windows,
    hub_recurrence_and_fisher,exact_circular_shift_null
)

class ArchivedRegimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshots=read_snapshots(ROOT/'fixtures/snapshot_metrics_fullrun.csv',None,None,None,None)
        cls.segmented,cls.centers=classify_two_basins(cls.snapshots,0)
        cls.observations=read_observations(ROOT/'fixtures/input_flags_fullrun.csv.gz','has_input',None)
        cls.transitions,cls.null=transition_event_windows(cls.segmented,cls.observations,120,1,0)

    def test_original_eight_transition_ticks(self):
        self.assertEqual(self.transitions.endo_tick.tolist(),
                         [1260,6060,7020,8880,9180,22560,22980,25500])

    def test_exact_input_circular_shift_surrogate(self):
        self.assertEqual(self.null['matches'],8)
        self.assertEqual(self.null['null_nonzero_circular_shifts'],29176)
        self.assertEqual(self.null['null_greater_or_equal'],155)
        self.assertAlmostEqual(self.null['p_one_sided_exact_with_identity_correction'],156/29177,places=15)

    def test_inverted_expectations_negative_control(self):
        wrong=np.where(self.transitions.structural_regime=='sparse',0,1)
        result=exact_circular_shift_null(self.observations,self.transitions.endo_tick.to_numpy(),wrong)
        self.assertEqual(result['matches'],0)
        self.assertEqual(result['p_one_sided_exact_with_identity_correction'],1.0)

    def test_constant_input_negative_control(self):
        ones=self.observations.copy();ones['control_state']=1
        expected=np.where(self.transitions.structural_regime=='sparse',1,0)
        result=exact_circular_shift_null(ones,self.transitions.endo_tick.to_numpy(),expected)
        self.assertEqual(result['matches'],4)
        self.assertEqual(result['p_one_sided_exact_with_identity_correction'],1.0)

    def test_hubs_and_adc_recapture(self):
        metrics=hub_recurrence_and_fisher(ROOT/'fixtures/snapshot_metrics_fullrun.csv',50,0.6)
        self.assertEqual(metrics['hubs']['far_recurrences'],17)
        self.assertEqual(metrics['hubs']['largest_recurrence_separation_endo_ticks'],6480)
        self.assertAlmostEqual(metrics['hubs']['mean_adjacent_jaccard'],0.11698931447461929)
        self.assertTrue(3.0 < metrics['adc_territory_distribution']['early_over_late_ratio'] < 3.5)

    def test_sorted_snapshot_alignment(self):
        original=pd.read_csv(ROOT/'fixtures/snapshot_metrics_fullrun.csv')
        shuffled=original.sample(frac=1,random_state=17).reset_index(drop=True)
        import tempfile
        with tempfile.TemporaryDirectory() as path:
            f=Path(path)/'snap.csv';shuffled.to_csv(f,index=False)
            got=read_snapshots(f,None,None,None,None)
        self.assertTrue(np.allclose(got['adc_hellinger_from_previous'].to_numpy()[1:],
                                     self.snapshots['adc_hellinger_from_previous'].to_numpy()[1:]))

    def test_missing_observation_tick_rejected(self):
        obs=self.observations.iloc[1:].copy()
        # Force a hole at a known interior tick.
        obs=obs[obs.endo_tick!=200]
        wrong=np.where(self.transitions.structural_regime=='sparse',1,0)
        with self.assertRaises(ValueError):
            exact_circular_shift_null(obs,self.transitions.endo_tick.to_numpy(),wrong)

if __name__=='__main__':unittest.main()
