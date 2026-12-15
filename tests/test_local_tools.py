"""The optional tool folder never becomes part of the distributed dashboard."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mirum_analysis import upstream
from mirum_analysis.studio import source_browser, UI


class LocalTools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'plugins'
        self.root.mkdir()
        change = patch.object(upstream, 'ROOT', self.root)
        change.start()
        self.addCleanup(change.stop)
        env = patch.dict('os.environ', {'MIRUM_SOURCE_TOOLS': ''})
        env.start()
        self.addCleanup(env.stop)

    def install(self):
        source = self.root / 'measure.py'
        source.write_text(
            "import argparse\nfrom pathlib import Path\n"
            "p=argparse.ArgumentParser()\np.add_argument('--field')\n"
            "Path('selected').write_text(p.parse_args().field + Path('./inputs/channel').read_text())\n",
            encoding='utf8')
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        (self.root / upstream.MANIFEST).write_text(digest + '  measure.py\n', encoding='utf8')
        return source

    def test_no_installed_files_or_embedded_inventory(self):
        self.assertEqual(upstream.verified()['files'], 0)
        self.assertIn('id="catalog" type="application/json">[]</script>', source_browser())
        self.assertEqual((UI / 'source-tools.html').read_text(encoding='utf8'), source_browser())

    def test_dynamic_options_integrity_and_isolation(self):
        source = self.install()
        self.assertEqual(upstream.verified()['code'], 1)
        with patch.object(upstream, 'catalog', wraps=upstream.catalog) as inventory:
            page = source_browser()
            inventory.assert_called_once_with()
        row, = json.loads(page.split('id="catalog" type="application/json">')[1].split('</script>')[0])
        self.assertEqual(row['flags'], ['--field'])
        self.assertEqual(row['path_bindings'], ['./inputs/channel'])
        self.assertNotIn(str(self.root), page)
        self.assertNotIn('measure.py', (UI / 'source-tools.html').read_text(encoding='utf8'))
        source.write_text('changed', encoding='utf8')
        with self.assertRaises(ValueError):
            upstream.resolve('measure.py')

    def test_controlled_local_script_gets_its_arguments(self):
        self.install()
        job = self.root.parent / 'output'
        channel = self.root.parent / 'channel'
        channel.write_text('1', encoding='utf8')
        with redirect_stdout(io.StringIO()):
            code = upstream.run_tool('measure.py', job, ['./inputs/channel=' + str(channel)],
                                     ['--field', 'signal'], allow_unisolated=True)
        self.assertEqual(code, 0)
        self.assertEqual((job / 'selected').read_text(), 'signal1')
        self.assertEqual(upstream.verified()['files'], 1)

    def test_manifest_rejects_parent_paths(self):
        (self.root / upstream.MANIFEST).write_text('0' * 64 + '  ../bad.py\n', encoding='utf8')
        with self.assertRaises(ValueError):
            upstream.catalog()


if __name__ == '__main__':
    unittest.main()
