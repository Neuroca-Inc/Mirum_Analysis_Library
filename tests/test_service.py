"""Integration of native-client requests, child runtime, desk reports and register.

Build the native ring and writer first. Point MIRUM_RUNTIME at an external
rc.2 tree, optionally MIRUM_REGISTER at the full CSV, and TMPDIR at a
separate scratch folder on the work volume. The service never writes into
the supplied sources. Execute with python3 -B tests/test_service.py -v.
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mirum_analysis.nexus_service import Nexus


class ServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / 'workspace'
        self.ws = Nexus(self.root, runtime=os.getenv('MIRUM_RUNTIME'))
        self.addCleanup(self.ws.close)

    def request(self, action, **data):
        # Exercise the actual JSON wire contract, including finite values.
        reply = self.ws.dispatch(dict(action=action, **data))
        return json.loads(json.dumps(reply, allow_nan=False))

    def wait(self, jid):
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            row = self.request('detail', id=jid)
            if row['state'] in ('queued', 'running', 'stopping'):
                time.sleep(0.1)
                continue
            self.assertEqual(row['state'], 'completed', (row.get('error'), row.get('stderr')))
            self.assertEqual(self.request('status')['tracking'], {})
            self.assertTrue(row.get('registered'))
            return row
        self.fail('Timed out waiting for ' + jid)

    @unittest.skipUnless(os.getenv('MIRUM_RUNTIME'), 'Set MIRUM_RUNTIME to an external rc.2 tree')
    def test_end_to_end(self):
        init = self.request('init')
        runtime = init['runtimes'][0]
        params = dict(name='test', surname='native', neurons=128, k=8, walkers=180,
                      hz=1000000, ticks=12, every=12, keep=2, seed=317)
        path = self.request('create', params=params, runtime=runtime)['path']
        birth = json.loads(Path(path).read_text())
        gid = birth['germ_sha256']
        self.assertEqual(self.request('germ', id=gid)['run_count'], 0)
        reply = self.request('run', label='Replay', birth=path, runtime=runtime, params=params,
                             metadata={'Goal': 'Read a completed stream'})
        started = self.wait(reply['ids'][0])
        self.assertEqual(started['final_tick'], 12)
        first = self.request('germ', id=gid)
        self.assertEqual(first['run_count'], 1)
        self.assertTrue(Path(first['latest_engram']).is_file())
        analysis = self.request('analysis', tool='run', source=started['run'],
                                params={'only': 'clock,telemetry,pulse'})
        report = self.wait(analysis['ids'][0])
        result = Path(report['folder']) / 'result'
        self.assertTrue((result / 'report.html').is_file())
        detected = json.loads((result / 'result.json').read_text())['analyses']
        self.assertTrue({'clock', 'telemetry', 'crosscheck', 'pulse'}.issubset(detected))
        self.assertEqual(self.request('germ', id=gid)['report_count'], 1)
        filtered = self.request('search', filters=dict(experiment=started['id'], kind='Check'))
        self.assertGreater(filtered['total'], 0)
        checks = self.request('search', filters=dict(record=started['id'], kind='Check'))
        self.assertEqual(checks['total'], filtered['total'])
        replay = self.request('run', label='Continue', runtime=runtime, params=dict(params, ticks=3),
                              resume=first['latest_engram'])
        self.assertEqual(self.wait(replay['ids'][0])['final_tick'], 15)
        planned = dict(label='Paired exposure', params=params, seeds=[318], runtime=runtime,
                       metadata={'Goal': 'Compare matched seeds'}, compare=True,
                       arms=[dict(label='Quiet'), dict(label='Input', schedule=[dict(tick=1, text='a')])])
        plan = self.request('save_plan', plan=planned)
        self.assertEqual(self.request('load_plan', path=plan['path']), planned)
        batch = self.request('experiment', **planned)
        self.assertEqual(len(batch['ids']), 3)
        a, b, comparison = [self.wait(jid) for jid in batch['ids']]
        self.assertEqual(a['live']['germ_sha256'], b['live']['germ_sha256'])
        group = a['experiment']
        self.assertEqual(group, comparison['experiment'])
        paired = self.request('germ', id=a['live']['germ_sha256'])
        self.assertEqual(paired['run_count'], 2)
        self.assertTrue(all(r['reports'] for r in paired['runs']))
        source = Path(comparison['folder']) / 'result'
        checks = json.loads((source / 'result.json').read_text())
        self.assertIn('compare', checks['analyses'])
        self.assertTrue((source / 'report.html').is_file())
        groups = self.request('search', filters=dict(experiment=group))
        self.assertEqual(groups['counts']['Run'], 2)
        self.assertEqual(groups['counts']['Reanalysis'], 1)
        self.assertGreater(groups['counts']['Check'], 0)
        self.request('refresh')
        self.assertEqual(self.request('germ', id=a['live']['germ_sha256'])['report_count'], 1)
        exported = self.request('export')['path']
        self.assertEqual(self.request('import', path=exported)['imported'], 0)

    @unittest.skipUnless(os.getenv('MIRUM_REGISTER'), 'Set MIRUM_REGISTER to an external CSV')
    def test_register_io(self):
        path = Path(os.environ['MIRUM_REGISTER']).resolve()
        imported = self.request('import', path=str(path))
        self.assertEqual(imported['rows'], self.request('search', filters={})['total'])
        self.assertEqual(self.request('import', path=str(path))['imported'], 0)
        exported = Path(self.request('export')['path'])
        self.assertNotEqual(path, exported)
        with exported.open('rb') as f:
            self.assertEqual(hashlib.file_digest(f, 'sha256').hexdigest(), imported['sha256'])
        row = self.request('search', filters=dict(kind='Experiment', limit=1))['items'][0]
        edited = self.request('edit', id=row['id'], changes={'Finding': 'Corrected locally'})
        self.assertEqual(edited['Finding'], 'Corrected locally')
        with path.open('rb') as f:
            self.assertEqual(hashlib.file_digest(f, 'sha256').hexdigest(), imported['sha256'])


if __name__ == '__main__':
    unittest.main()
