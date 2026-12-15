"""Run with python3 -B tests/test_workspace.py.

Set MIRUM_REGISTER for a full byte-for-byte CSV round trip. MIRUM_RUNTIME
may point to an unmodified rc.2 tree containing verification/reference.
"""
from pathlib import Path
from hashlib import sha256
import csv
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mirum_analysis.nexus_workspace import WorkspaceIndex, FIELDS


def _germ():
    cfg = dict(seed=0, N=128, walkers=159, runtime={'version': 'test'})
    def digest(data):
        return sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    row = dict(schema='vdm.germ.v1', source_sha256='1' * 64,
               assigned_name='alpha_test_' + digest(cfg)[:10] + '_20261215T212000Z',
               genesis_timestamp_utc='20261215T212000Z', initial_configuration=cfg)
    return dict(row, germ_sha256=digest(row))


class RegisterTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.ws = WorkspaceIndex(self.root / 'ws')

    def make_csv(self, rows):
        path = self.root / 'source.csv'
        with path.open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_import_edit_export(self):
        label = {'Experiment ID': 'EXP-100', 'Experiment': 'Signal “A”, then B'}
        record = {**label, 'Record ID': 'EXP-100-1', 'Package ID': 'PKG-1'}
        link = 'https://chatgpt.com/library?file_id=example'
        rows = [{**label, 'Entry type': 'Experiment', 'Goal': 'A\nB'},
                {**record, 'Entry type': 'Run', 'Goal': 'A\nB'},
                *[{**record, 'Entry type': 'Check', 'Check or analysis': 'SIE', 'Result': '0'}] * 2,
                {'Entry type': 'Package', 'Package ID': 'PKG-1', 'Package link': link}]
        path = self.make_csv(rows)
        imported = self.ws.import_csv(path)
        self.assertEqual(imported['imported'], 5)
        self.assertEqual(self.ws.import_csv(path)['imported'], 0)
        target = self.root / 'out.csv'
        self.assertEqual(self.ws.export_csv(target)['sha256'], imported['sha256'])
        with self.assertRaises(FileExistsError):
            self.ws.export_csv(path)
        checks = self.ws.search('sie', record='EXP-100-1', limit=1)
        self.assertEqual(checks['total'], 2)
        other = self.ws.search(package='PKG-1', kind='Check', limit=1, offset=1)['items'][0]
        self.assertNotEqual(checks['items'][0]['id'], other['id'])
        self.assertEqual(self.ws.detail(other['id'])['Package link'], link)
        eid = self.ws.search(kind='Experiment')['items'][0]['id']
        self.ws.edit(eid, {'Goal': 'Changed', 'Why': 'Additional evidence'})
        self.assertEqual(self.ws.search(kind='Run')['items'][0]['Goal'], 'Changed')
        with self.assertRaises(ValueError):
            self.ws.edit(eid, {'Experiment ID': 'new'})
        self.assertEqual(self.ws.import_csv(path)['imported'], 0)
        self.assertEqual(self.ws.detail(eid)['Goal'], 'Changed')
        self.assertEqual(path.read_bytes(), target.read_bytes())

    def test_import_rollback(self):
        path = self.make_csv([{'Entry type': 'Run'}, {'Entry type': 'invalid'}])
        with self.assertRaises(ValueError):
            self.ws.import_csv(path)
        self.assertEqual(self.ws.search()['total'], 0)

    def test_tracking_and_index(self):
        g = _germ()
        prefix = g['assigned_name'] + '_' + g['germ_sha256'] + '_'
        germ_file = prefix + 'germ_20261215T212000Z.json'
        standalone = self.ws.root / 'germs' / 'abc' / germ_file
        standalone.parent.mkdir(parents=True)
        standalone.write_text(json.dumps(g))
        self.ws.refresh()
        self.assertEqual(self.ws.germs()['items'][0]['run_count'], 0)
        self.assertEqual(self.ws.germs('0')['total'], 1)
        self.assertEqual(self.ws.germs('317')['total'], 0)
        out = self.ws.root / 'mirum-jobs' / 'r' / 'files'
        rec = out / 'run'
        rec.mkdir(parents=True)
        (rec / germ_file).write_text(json.dumps(g))
        (rec / (prefix + 'end_20261215T212015Z.json')).write_text(json.dumps(
            dict(start=200, next_tick=240, measured_s=1, mean_tick_s=0.025)))
        (out / 'status.json').write_text(json.dumps(
            dict(effective_params={'clock': 'native'}, field_mode='tick')))
        (rec / (prefix + 'pulses_20261215T212015Z.jsonl')).write_text('{}\n')
        (rec / 'skip').symlink_to(standalone)
        job = dict(kind='run', id='r', label='Run A', state='completed', metadata={'Goal': 'question'},
                   params=dict(ticks=40, seed=0, clock='work', schedule=[{'tick': 2, 'text': 'hey'}]))
        row = self.ws.track(job, out)
        self.assertEqual(row['File count'], '4')
        self.assertEqual(row['Field clock'], 'native | tick')
        settings = json.loads(row['Recorded settings JSON'])
        self.assertEqual(settings['requested_params']['clock'], 'work')
        self.assertEqual(settings['params']['clock'], 'native')
        self.assertEqual(settings['effective_params']['schedule'], job['params']['schedule'])
        self.assertEqual(row['Seed'], '0')
        self.assertEqual(row['Mean wall ms per tick'], '25.0')
        self.assertEqual(row['Recorded ticks'], '40')
        self.ws.edit(row['id'], {'Finding': 'Updated'})
        self.assertEqual(self.ws.track(job, out)['Finding'], 'Updated')
        work = self.ws.root / 'mirum-jobs' / 'a' / 'files'
        result = work / 'result'
        result.mkdir(parents=True)
        meta = {'analyses': {'clock': {'metrics': {'elapsed': 1.0}, 'warnings': ['missing interval']}}}
        (result / 'result.json').write_text(json.dumps(meta))
        (result / 'comparisons.csv').write_text('signal,agrees\na,true\nb,false\n')
        (result / 'report.html').write_text('<h1>Test</h1>')
        analysis = dict(kind='analysis', id='a', label='Clock', tool='clock', source=str(rec),
                        state='completed', params={})
        (work.parent / 'job.json').write_text(json.dumps(analysis))
        check = self.ws.track(analysis, work)
        self.assertEqual(check['Experiment ID'], row['Experiment ID'])
        self.assertEqual(check['Source record ID'], 'r')
        self.assertEqual(check['Goal'], 'question')
        self.assertEqual(check['Check count'], '4')
        checks = self.ws.search(kind='Check', experiment='r')
        self.assertEqual({r['Check status'] for r in checks['items']},
                         {'Reported value', 'Warning', 'Pass', 'Fail'})
        self.assertEqual(self.ws.search(kind='Check', record='r')['total'], 4)
        self.assertEqual(self.ws.detail(row['id'])['Analyses and tools'], 'clock')
        self.assertEqual(self.ws.detail(row['id'])['Check count'], '4')
        self.ws.refresh()
        self.assertEqual(self.ws.germs('alpha')['total'], 1)
        info = self.ws.germ(g['germ_sha256'])
        self.assertEqual(info['germ'], g)
        self.assertEqual(info['run_count'], 1)
        self.assertEqual(info['report_count'], 1)
        self.assertEqual(info['runs'][0]['reports'][0]['path'], str(result / 'report.html'))
        self.assertEqual(info['runs'][0]['ticks'], 40)
        self.assertEqual(info['germ_path'], str(standalone))
        self.assertEqual(info['path'], str(rec))
        detached = self.ws.root / 'detached'
        detached.mkdir()
        stream = next(rec.glob('*.jsonl'))
        receipt = dict(root=0, path=stream.name, bytes=stream.stat().st_size,
                       sha256=sha256(stream.read_bytes()).hexdigest())
        (detached / 'result.json').write_text(json.dumps(
            dict(meta, schema='mirum.analysis/1', inputs=[receipt])))
        self.ws.refresh()
        self.assertEqual(self.ws.germ(g['germ_sha256'])['report_count'], 2)
        stream.write_text('[]\n')  # same name and byte count, different digest
        self.ws.refresh()
        self.assertEqual(self.ws.germ(g['germ_sha256'])['report_count'], 1)
        later = self.ws.track(dict(job, state='failed', id='r2', label='Other', error='failure'),
                              self.ws.root / 'other')
        self.assertIn('Run A', later['Previous experiment'])
        self.assertIn('Other', self.ws.detail(row['id'])['Next experiment'])
        exported = self.ws.root / 'fresh.csv'
        self.ws.export_csv(exported)
        self.assertEqual(self.ws.import_csv(exported)['imported'], 0)

    @unittest.skipUnless(os.environ.get('MIRUM_REGISTER'), 'Set MIRUM_REGISTER to a 59-column register')
    def test_full_register(self):
        path = Path(os.environ['MIRUM_REGISTER'])
        target = self.root / 'roundtrip.csv'
        first = self.ws.import_csv(path)
        self.assertGreater(first['rows'], 0)
        self.assertEqual(first['rows'], self.ws.search()['total'])
        self.assertEqual(self.ws.import_csv(path)['imported'], 0)
        self.assertEqual(first['sha256'], self.ws.export_csv(target)['sha256'])
        for kind, count in self.ws.search()['counts'].items():
            self.assertEqual(self.ws.search(kind=kind, offset=count-1)['items'][0]['Entry type'], kind)

    @unittest.skipUnless(os.environ.get('MIRUM_RUNTIME'), 'Set MIRUM_RUNTIME for the native reference')
    def test_legacy(self):
        root = Path(os.environ['MIRUM_RUNTIME']) / 'verification/reference'
        if not root.is_dir():
            self.skipTest('Reference tree missing from this runtime')
        ws = WorkspaceIndex(self.root / 'reference-index', inputs=[root])
        self.assertEqual(ws.refresh()['total'], 1)
        gid = json.loads((root / 'germ.json').read_text())['germ_sha256']
        info = ws.germ(gid)
        self.assertGreater(len(info['runs'][0]['sessions']), 0)
        self.assertGreater(len(info['runs'][0]['engrams']), 0)
        single = next(root.glob('engrams/*.h5'))
        isolated = WorkspaceIndex(self.root / 'single-index', inputs=[single])
        self.assertEqual(isolated.refresh()['total'], 1)
        self.assertEqual(isolated.germ(gid)['path'], str(single.resolve()))


if __name__ == '__main__':
    unittest.main()
