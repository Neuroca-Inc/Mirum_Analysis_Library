"""CLI contract and negative controls. All inputs are temporary or detached recordings."""
import contextlib
import gzip
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile

from mirum_analysis import analyze, read_ticks, load, compare, verify, discover
from mirum_analysis.__main__ import main
from mirum_analysis.catalog import restore, search
from mirum_analysis.provenance import digest
from mirum_analysis.reconcile import reconcile
from mirum_analysis import events
from mirum_analysis import scalar

def legacy_root():
    if os.getenv('MIRUM_LEGACY_ROOT'):
        return Path(os.environ['MIRUM_LEGACY_ROOT']).expanduser().resolve()
    if os.getenv('MIRUM_RESEARCH'):
        return Path(os.environ['MIRUM_RESEARCH']).expanduser().resolve()/'corpus/analysis-library/legacy'
    return None


LEGACY = legacy_root()


class Contract(unittest.TestCase):
    def setUp(self):
        self.storage=tempfile.TemporaryDirectory()
        self.addCleanup(self.storage.cleanup)
        self.d=Path(self.storage.name)
        self.p=self.d/'series.csv'
        self.p.write_text('t,ts,x,y\n0,1,3,1\n1,2,4,2\n3,4,4,9\n')

    def test_gaps_and_elapsed_time(self):
        job=analyze(self.p,only='clock,telemetry')
        self.assertEqual(job.results['telemetry']['metrics']['missing_ticks'],1)
        self.assertEqual(job.results['clock']['metrics']['intervals'],1)
        self.assertEqual(job.results['clock']['metrics']['gap'],1)

    def test_inputs_immutable_and_tampering_detected(self):
        out=self.d/'out'
        sha=digest(self.p)
        job=analyze(self.p,only='telemetry')
        job.save(out)
        self.assertEqual(sha,digest(self.p))
        self.assertEqual(verify(out,[self.p])['inputs_verified'],1)
        with self.assertRaises(FileExistsError):
            job.save(out)
        self.p.write_text('changed')
        with self.assertRaises(ValueError):
            verify(out,[self.p])
        (out/'report.html').write_text('edited')
        with self.assertRaises(ValueError):
            verify(out)

    def test_repeated_ticks_require_choice(self):
        self.p.write_text('t,tick_idx,x\n0,0,3\n0,1,9\n')
        with self.assertRaises(ValueError):
            read_ticks(self.p)
        self.assertEqual([r['tick'] for r in read_ticks(self.p,clock='tick_idx')],[0,1])

    def test_clock_disagreement(self):
        self.p.write_text('t,endo_tick,x\n1,3,2\n2,3,4\n')
        with self.assertRaises(ValueError):
            load(self.p)
        self.assertEqual(load(self.p,clock='t').rows[0]['tick'],1)

    def test_ignore_opaque_digests(self):
        self.p.write_text('tick,obs_nodes_hash,n,x_sha256\n4,3551469529682e93,4,3\n')
        self.assertEqual(read_ticks(self.p),[{'tick':4,'n':4}])

    def test_channels_and_bounds(self):
        with self.assertRaises(ValueError):
            analyze(self.p,only='flow',signals=['unknown','x'])
        with self.assertRaises(ValueError):
            analyze(self.p,only='flow',max_rows=2)
        self.assertEqual([r['tick'] for r in load(self.p,start=1,stop=3).rows],[1])

    def test_damaged_record(self):
        f=self.d/'events.jsonl'
        for s in ['{"t":1,"t":2,"x":4}', '{"tick": 1,', '[]',
                  '{"tick":1,"run_id":"a","x":0}\n{"tick":2,"run_id":"b","x":1}']:
            f.write_text(s)
            with self.assertRaises(ValueError):
                read_ticks(f)

    def test_rotated_recording(self):
        p=self.d/'trial'
        rot=p/'archived'/'20261201_120000'
        rot.mkdir(parents=True)
        (rot/'events.jsonl').write_text('{"t":0,"x":2,"ts":1}')
        (p/'events.jsonl').write_text('{"t":1,"x":3,"ts":2}')
        (p/'end.json').write_text('{"start":0,"next_tick":2}')
        job=analyze(p,only='telemetry,clock')
        self.assertEqual(job.results['clock']['metrics']['intervals'],1)
        self.assertEqual(len(job.metadata['inputs']),3)
        with self.assertRaises(ValueError):
            job.save(p/'bad')
        (p/'end.json').write_text('{"start":0,"next_tick":3}')
        with self.assertRaises(ValueError):
            analyze(p,only='telemetry')

    def test_truncated_motor_directory(self):
        (self.d/'motor_traces.jsonl').write_text('{"trace_kind":"tick_completed","tick":0}')
        (self.d/'end.json').write_text('{"start":0,"next_tick":2,"runtime":{"runtime_sha256":"x"}}')
        with self.assertRaises(ValueError):
            events.analyze(self.d)

    def test_numeric_sidecars(self):
        r=scalar.derive([dict(tick=0,avg_weight=2,active_synapses=5,connectome_entropy=1,
                              b1_value=3,sie_gate=.2,sie_runtime_valence_01=.2,sie_v2_cached_valence_01=.9)])
        self.assertEqual(r['metrics']['gate_mismatches'],1)
        self.assertEqual(r['tables']['derived'][0]['H_topo'],10.03)
        self.assertEqual(r['tables']['derived'][0]['F'],9)

    def test_presence_control(self):
        rows=[dict(tick=i,has_input=0,ute_in_count=int(i==20),x=1 if 20<=i<24 else 0) for i in range(50)]
        r=scalar.response(rows,width=4,signals=['x'])
        self.assertEqual(r['metrics']['flag_disagreements'],1)
        self.assertEqual(r['tables']['effects'][0]['mean'],1)
        self.assertEqual(rows[20]['has_input'],0)

    def test_zip_ambiguity(self):
        f=self.d/'multi.zip'
        with zipfile.ZipFile(f,'w') as z:
            for k in ('a','b'):
                z.writestr(k+'/events.jsonl.gz',gzip.compress(b'{"tick":0,"metrics":{"x":1}}'))
        with self.assertRaises(ValueError):
            read_ticks(f)
        self.assertEqual(read_ticks(f,member='a/events.jsonl.gz'),[{'tick':0,'x':1}])

    def test_same_folder_inputs(self):
        q=self.d/'b.csv'
        q.write_text(self.p.read_text().replace('4,9','5,9'))
        out=self.d/'out'
        j=compare(self.p,q,signals=['x'])
        self.assertEqual(j.results['compare']['tables']['differences'][0]['first_difference'],3)
        j.save(out)
        self.assertEqual(verify(out,[self.p,q])['inputs_verified'],2)
        with self.assertRaises(ValueError):
            verify(out,[self.p,self.p])

    def test_disjoint_pair(self):
        q=self.d/'b.csv'
        q.write_text('t,x,y\n1,1,\n2,2,5\n')
        with self.assertRaises(ValueError):
            compare(self.p,q,signals=['x','y'])

    def test_named_arms(self):
        p = self.d/'arms.csv.gz'
        samples = 'arm,tick,x\n' + ''.join(
            f'{arm},{tick},{tick * 2}\n' for arm in ('original', 'repeat') for tick in range(5))
        p.write_bytes(gzip.compress(samples.encode('utf-8')))
        with self.assertRaises(ValueError):
            read_ticks(p)
        self.assertEqual(compare(p,p,arm_a='original',arm_b='repeat').results['compare']['metrics']['changed_signals'],0)

    def test_crosscheck_never_hides_mismatch(self):
        r={'telemetry':{'tables':{'ticks':[dict(tick=0,pulse_spikes=3)]}},
           'pulse':{'metrics':dict(start_tick=0,end_tick=0,updates=1,firings=4)}}
        self.assertEqual(reconcile(r)['metrics']['disagreements'],1)

    def archive_fixture(self, directory, *required):
        if not LEGACY:
            self.skipTest('Set MIRUM_RESEARCH or MIRUM_LEGACY_ROOT for archive tests')
        root = LEGACY/directory
        for name in required:
            if not (root/name).is_file():
                self.skipTest(f'External fixture unavailable: {directory}/{name}')
        return root

    def test_archived_arms(self):
        p = self.archive_fixture('examples/recordings', 'stock.csv.gz')/'stock.csv.gz'
        with self.assertRaises(ValueError):
            read_ticks(p)
        result = compare(p,p,arm_a='original',arm_b='repeat')
        self.assertEqual(result.results['compare']['metrics']['changed_signals'],0)

    def test_real_opening(self):
        folder = self.archive_fixture('examples/recordings/opening', 'events.jsonl.gz',
                                      'motor_traces.jsonl.gz', 'pulses.jsonl.gz')
        job=analyze(folder,only='telemetry,events,pulse')
        self.assertEqual(job.results['pulse']['metrics']['firings'],3850)
        self.assertEqual(job.results['crosscheck']['metrics'],{'checks':11,'disagreements':0})

    def test_reference_restart(self):
        folder = self.archive_fixture('examples/recordings/telemetry')
        sessions = [p for p in folder.glob('session-*') if p.is_dir()]
        if len(sessions) < 2:
            self.skipTest('External fixture requires both telemetry sessions')
        for session in sessions:
            self.archive_fixture(session.relative_to(LEGACY), 'events.jsonl.gz',
                                 'runtime_identity.json', 'end.json')
        r=analyze(folder,only='telemetry,clock,derive').results
        self.assertEqual(r['telemetry']['metrics']['ticks'],1000)
        self.assertEqual(r['clock']['metrics']['intervals'],998)
        self.assertEqual(r['derive']['metrics']['gate_checks'],1000)
        self.assertEqual(r['derive']['metrics']['gate_mismatches'],0)

    def test_archived_sources(self):
        self.archive_fixture('mirum_analysis/resources', 'tools.json')
        all_paths=list(search(all_paths=True))
        self.assertEqual(len(all_paths),497)
        self.assertEqual(len(list(search(role='analysis'))),88)
        self.assertTrue(list(search(term='criticality',role='analysis')))
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(['catalog','NoSuchScriptXYZ']),1)

    def test_archived_restore(self):
        self.archive_fixture('mirum_analysis/resources', 'inventory.csv', 'sources.zip')
        self.assertEqual(restore(self.d/'code'),680)
        self.assertEqual(verify(self.d/'code')['files'],680)

    def test_cli(self):
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(['run',str(self.p),'--only','telemetry','-o',str(self.d/'run')]),0)
            self.assertEqual(main(['verify',str(self.d/'run')]),0)
            self.assertEqual(main(['run',str(self.p),'--only','invented','-o',str(self.d/'bad')]),2)
            self.assertFalse((self.d/'bad').exists())


if __name__=='__main__':
    unittest.main()
