import unittest
import tempfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from mirum_criticality_probe import detect_avalanches_excess, tail_fit, event_alignment, analyze, iaaft_surrogate

class ProbeTests(unittest.TestCase):
    def test_iaaft_preserves_marginal(self):
        x=np.random.default_rng(3).normal(size=501)
        surrogate=iaaft_surrogate(x,np.random.default_rng(4),iterations=30)
        np.testing.assert_array_equal(np.sort(x),np.sort(surrogate))
    def test_avalanche_reference(self):
        durations,sizes=detect_avalanches_excess(np.array([0,2,3,0,5,0]),1)
        np.testing.assert_array_equal(durations,[2,1])
        np.testing.assert_array_equal(sizes,[3,4])

    def test_tail_no_data(self):
        self.assertEqual(tail_fit(np.ones(3),50)['n_tail'],0)

    def test_absent_events_are_not_inferred(self):
        r=event_alignment(np.sin(np.arange(300)),np.zeros(300,dtype=bool),5,0,30)
        self.assertEqual(r['status'],'insufficient_events')

    def test_gap_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'ticks.csv'
            pd.DataFrame({'tick':list(range(100))+list(range(101,300)),
                          'obs':np.sin(np.arange(299))}).to_csv(p,index=False)
            with self.assertRaisesRegex(ValueError,'missing/duplicate/nonunit'):
                analyze(p,signal_column='obs',tick_column='tick',start=None,end=None,event_column=None,
                        q=.75,fmin=.005,fmax=.15,nperseg=128,min_tail=10,seed=0,block_length=16,iaaft_iterations=20,radius=5,shifts=30)

    def test_controlled_run_with_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'ticks.csv'
            n=1024
            e=np.zeros(n,dtype=int);e[np.arange(80,n-40,80)]=1
            pd.DataFrame({'endo_tick':np.arange(n),'x':np.sin(np.arange(n)*.13)+np.arange(n)*.00001,'action':e}).to_csv(p,index=False)
            r=analyze(p,signal_column='x',tick_column='endo_tick',start=None,end=None,event_column='action',
                      q=.75,fmin=.005,fmax=.15,nperseg=128,min_tail=10,seed=0,block_length=16,iaaft_iterations=20,radius=5,shifts=30)
            self.assertEqual(r['n_endo_ticks'],n)
            self.assertEqual(r['event_alignment']['events_total'],len(e[e==1]))
            self.assertIsNotNone(r['event_alignment']['circular_shift_p_two_sided'])

if __name__=='__main__': unittest.main(verbosity=2)
