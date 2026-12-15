"""An analysis should produce a portable, editable dashboard from its own inputs."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from mirum_analysis import analyze, verify


class ReportDashboardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.recording = self.root / 'generated.csv'
        self.recording.write_text(
            'tick,signal_a,signal_b\n' + ''.join(f'{i},{i*i},{i%3}\n' for i in range(12)),
            encoding='utf-8')
        self.out = self.root / 'analysis'
        analyze(self.recording, only='telemetry').save(self.out)
        self.page = self.out / 'report.html'

    def test_generated_dashboard_uses_supplied_rows(self):
        self.assertEqual(verify(self.out, [self.recording])['inputs_verified'], 1)
        html = self.page.read_text(encoding='utf-8')
        for ident in ('grid', 'embedded', 'new', 'save', 'undo'):
            self.assertTrue(f'id="{ident}"' in html, ident)
        self.assertTrue('<!--BOOT-->' not in html)
        self.assertNotRegex(html, r'(?i)<script\s+src=')
        source = html.split('<script id="embedded" type="application/json">', 1)
        self.assertEqual(len(source), 2)
        payload = json.loads(source[1].split('</script>', 1)[0])
        ticks = next(t for t in payload['tables'] if t['key'] == 'telemetry/ticks')
        self.assertEqual([r['signal_a'] for r in ticks['rows']], [i*i for i in range(12)])

    def test_copied_dashboard_is_interactive_offline(self):
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            self.skipTest('Install Playwright and Chromium for the offline browser check')
        # Loading just the copied file catches any dependencies on the source checkout.
        copy = self.root / 'standalone.html'
        shutil.copyfile(self.page, copy)
        with sync_playwright() as driver:
            executable = os.getenv('CHROMIUM_BIN')
            try:
                browser = driver.chromium.launch(executable_path=executable, headless=True)
            except Error as exc:
                if not executable and "Executable doesn't exist" in str(exc):
                    self.skipTest('Run playwright install chromium or set CHROMIUM_BIN')
                raise
            try:
                page = browser.new_page(offline=True, viewport={'width': 1440, 'height': 950})
                errors, requests = [], []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('request', lambda req: requests.append(req.url))
                page.set_default_timeout(12000)
                page.goto(copy.as_uri(), wait_until='domcontentloaded', timeout=45000)
                page.locator('#grid .js-plotly-plot').first.wait_for()
                panels = page.locator('#grid .panel')
                before = panels.count()
                self.assertGreaterEqual(before, 1)
                page.locator('#new').click()
                self.assertEqual(panels.count(), before+1)
                page.locator('#undo').click()
                self.assertEqual(panels.count(), before)
                with page.expect_download() as saved:
                    page.locator('#save').click()
                layout = json.loads(saved.value.path().read_bytes())
                self.assertEqual(len(layout['panels']), before)
                self.assertEqual(layout['schema'], 'mirum/layout/1')
                self.assertFalse(any(url.startswith(('https:', 'http:')) for url in requests))
                self.assertEqual(errors, [])
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
