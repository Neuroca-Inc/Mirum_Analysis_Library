"""Offline compatibility and original-file receipt checks. Run with unittest."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mirum_analysis import analyze, compare, discover, verify
from mirum_analysis import ingest, nexus_paths, recordings


def digest(value):
    return sha256(recordings._canonical(value)).hexdigest()


class RecordingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.run = self.root / 'job' / 'run'
        self.run.mkdir(parents=True)
        self.stamp = '20260121T130000Z'
        runtime = dict(version='test', source_sha256='1'*64, config_sha256='a'*64)
        runtime['runtime_sha256'] = sha256(json.dumps(runtime,sort_keys=True).encode()).hexdigest()
        config = dict(N=100, k=7, seed=4, runtime=runtime)
        germ = dict(schema='vdm.germ.v1', source_sha256=runtime['runtime_sha256'],
                    assigned_name=f"mirum_sample_{digest(config)[:10]}_{self.stamp}",
                    genesis_timestamp_utc=self.stamp, initial_configuration=config)
        germ['germ_sha256'] = digest(germ)
        self.prefix = germ['assigned_name']+'_'+germ['germ_sha256']
        self.role('germ','json').write_text(json.dumps(germ))
        self.role('runtime_identity','json').write_text(json.dumps(runtime))
        self.role('end','json').write_text(json.dumps(dict(start=0, next_tick=3, runtime=runtime,
            active=0, queued=0, adc=[0]*9, sie=[0]*9, seq=[0]*9, total_firings=0)))
        self.rows('events', [dict(tick=i, msg='tick', ts=float(i), signal=i**2) for i in range(3)])
        self.rows('telemetry', [dict(tick=i, next_tick=i+1, wall_s=i+(i>=1)*5,
             active_s=i, tick_s=1., clock_value=i+1, work_phase=i*0.25) for i in range(3)])
        self.rows('pulses', [dict(tick=i, schema='mirum.pulses.v1', live=0, waiting=0,
             adc=[0]*9, sie=[0]*9, seq=[0]*9, observations=[], spikes=[], structural_edges=0,
             topology_edits=[], threshold_changes=[]) for i in range(3)])

    def role(self, name, ext='jsonl'):
        return self.run / f"{self.prefix}_{name}_{self.stamp}.{ext}"

    def rows(self, name, entries):
        self.role(name).write_text(''.join(json.dumps(obj)+'\n' for obj in entries))

    def test_clocks_receipts_and_legacy(self):
        self.assertTrue(recordings.inspect_run(self.role('germ','json'))['valid'])
        self.assertEqual(recordings.inspect_run(self.run)['ticks'], 3)
        self.assertIn('pulse', discover(self.run.parent))
        self.assertEqual(discover(self.role('pulses')), ['pulse'])
        job = analyze(self.run, only='telemetry,clock')
        self.assertEqual(job.results['clock']['metrics']['wall_minus_active_s'], 5.)
        self.assertEqual(job.results['clock']['metrics']['clock_samples'], 3)
        self.assertEqual(job.results['telemetry']['tables']['ticks'][-1]['work_phase'], .5)
        self.assertNotIn('work_phase', ingest.load(self.role('events')).rows[-1])
        self.assertEqual(ingest.load(self.run, start=2).rows, [job.results['telemetry']['tables']['ticks'][-1]])
        report = self.root / 'results'
        job.save(report)
        self.assertEqual(verify(report,[self.run])['inputs_verified'],4)
        legacy = self.root / 'former'
        legacy.mkdir()
        (legacy/'events.jsonl').write_bytes(self.role('events').read_bytes())
        self.assertEqual(ingest.load(legacy).rows, ingest.load(self.role('events')).rows)
        self.role('telemetry').write_bytes(b'')
        with self.assertRaisesRegex(ValueError,'Changed input'):
            verify(report,[self.run])
        with self.assertRaisesRegex(ValueError,'align'):
            ingest.load(self.run)

    def test_ambiguous_and_wrong_identity(self):
        extra = self.run / "events.jsonl"
        extra.write_bytes(self.role('events').read_bytes())
        with self.assertRaises(ValueError):
            ingest.load(self.run)
        extra.unlink()
        self.role('pulses').rename(self.run / ('different_' + self.role('pulses').name))
        with self.assertRaisesRegex(ValueError, 'Multiple Germ identities'):
            ingest.load(self.run)
        self.assertFalse(recordings.inspect_run(self.run)['valid'])

    def test_writer_receipt_finds_torn_journal(self):
        from mirum_analysis._ring_schema import METRICS
        from mirum_analysis.reconcile import journal_checks
        streams = {}
        for name in METRICS:
            if name == 'commands':
                continue
            path = self.role(name)
            if not path.exists():
                self.rows(name,[dict(tick=i) for i in range(3)])
            streams[name] = dict(written=3, published=3, lost=0, bytes=path.stat().st_size)
        status = dict(schema='nexus.journals.v1', streams=streams, complete=True,
                      unclean_exit=False, pending_messages=0, lost=0)
        self.role('journal_status','json').write_text(json.dumps(status))
        used = []
        report = journal_checks(self.run,3,used,None)
        self.assertEqual(report['metrics']['journal_disagreements'],0)
        self.assertIn(self.role('bus'),used)
        self.role('bus').write_bytes(b'')
        broken = journal_checks(self.run,3,[],None)
        failures = [r['signal'] for r in broken['tables']['journal_checks'] if not r['agrees']]
        self.assertEqual(failures,['bus.bytes'])

    def test_zip(self):
        archive = self.root / 'input.zip'
        with zipfile.ZipFile(archive, 'w') as output:
            for item in self.run.iterdir():
                output.write(item, 'session/'+item.name)
        self.assertEqual(ingest.load(archive).rows, ingest.load(self.role('events')).rows)

    def test_native_journal_divergence(self):
        legacy = self.root / 'before'
        folder = legacy/'session-before'
        folder.mkdir(parents=True)
        for src in self.run.iterdir():
            name = nexus_paths.logical(src.name)
            ((legacy if name=='germ.json' else folder)/name).write_bytes(src.read_bytes())
        def metrics():
            return compare(legacy, self.run, only='divergence', strict_germ=True).results['divergence']['metrics']
        initial = metrics()
        self.assertTrue(initial['identical_journals'])
        self.assertFalse(initial['forecast_applicable'])
        self.assertEqual(initial['identical_pulse_records'],3)
        self.assertEqual(initial['pulse_sha256_a'],sha256(self.role('pulses').read_bytes()).hexdigest())
        old = (folder/'pulses.jsonl').read_text().splitlines(keepends=True)
        old[1] = ' ' + old[1]
        (folder/'pulses.jsonl').write_text(''.join(old))
        changed = metrics()
        self.assertFalse(changed['identical_journals'])
        self.assertEqual(changed['first_byte_difference_tick'],1)
        self.assertIsNone(changed['first_firing_set_tick'])

    @unittest.skipUnless(os.environ.get('NEXUS_TEST_RUN'), 'Set NEXUS_TEST_RUN to a closed from-birth Nexus recording')
    def test_closed_recording(self):
        from mirum_analysis import pending, capture, visit_counts
        run = Path(os.environ['NEXUS_TEST_RUN']).resolve()
        view = recordings.inspect_run(run)
        self.assertTrue(view['valid'])
        self.assertGreater(view['embedded_count'],0)
        self.assertFalse(view['warnings'])
        out = self.root / 'report'
        job = analyze(run, null_draws=3)
        self.assertEqual(job.results['clock']['metrics']['clock_samples'],view['ticks'])
        self.assertGreater(job.results['crosscheck']['metrics']['journal_checks'],0)
        self.assertEqual(job.results['crosscheck']['metrics']['disagreements'],0)
        job.save(out)
        self.assertEqual(verify(out,[run])['status'],'verified')
        self.assertEqual(pending.check(run)['status'],'verified')
        self.assertEqual(capture.inspect(run,self.root/'capture')['ticks'],view['ticks'])
        self.assertEqual(len(visit_counts.gather(run)[0]),view['ticks'])


if __name__ == '__main__':
    unittest.main()
