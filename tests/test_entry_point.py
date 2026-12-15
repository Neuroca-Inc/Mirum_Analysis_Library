"""Open the shipped dashboard from an otherwise empty directory."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest


class PortableDashboard(unittest.TestCase):
    def test_workspace_and_charts_without_any_other_files(self):
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            self.skipTest('Install Playwright and Chromium for the offline browser check')
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as driver:
            start = Path(tmp).resolve() / 'START.html'
            shutil.copyfile(Path(__file__).resolve().parents[1] / start.name, start)
            executable = os.getenv('CHROMIUM_BIN')
            try:
                browser = driver.chromium.launch(executable_path=executable, headless=True,
                    args=["--disable-gpu", "--disable-dev-shm-usage"])
            except Error as exc:
                if not executable and "Executable doesn't exist" in str(exc):
                    self.skipTest('Run playwright install chromium or set CHROMIUM_BIN')
                raise
            try:
                page = browser.new_page(offline=True, viewport={'width': 1440, 'height': 950})
                page.set_default_timeout(20000)
                errors, requests = [], []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('request', lambda req: requests.append(req.url))
                page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
                page.goto(start.as_uri(), wait_until='domcontentloaded', timeout=45000)
                self.assertTrue(page.locator('#overview').is_visible())
                self.assertEqual(page.locator('#run-neurons').input_value(), '1000')
                self.assertEqual(page.locator('#run-walkers').input_value(), '1200')
                page.locator('#open-sources').click()
                source = page.frame_locator('iframe[title="Original tools"]')
                entries = source.locator('#rows > details')
                source.locator('#manifest').wait_for()
                self.assertEqual(entries.count(), 0)
                source.locator('#manifest').set_input_files({
                    'name': 'TOOLS.sha256', 'mimeType': 'text/plain',
                    'buffer': b'0' * 64 + b'  example/measure.py\n'})
                entries.first.wait_for()
                self.assertEqual(entries.count(), 1)
                self.assertIn('measure.py', entries.first.inner_text())
                page.locator('#close-sources').click()
                for tab in ('runs', 'germs', 'chat', 'experiments', 'jobs', 'overview', 'analysis', 'charts'):
                    with self.subTest(tab=tab):
                        page.locator('#nav-' + tab).click()
                        self.assertTrue(page.locator('#' + tab).is_visible())
                        if tab == 'analysis':
                            tools = page.locator('#analysis [data-tool]')
                            self.assertEqual(tools.count(), 34)
                            for button in tools.all():
                                button.click()
                                self.assertEqual(button.get_attribute('aria-current'), 'true')
                charts = page.frame_locator('iframe[title="Custom charts"]')
                panels = charts.locator('#grid .panel')
                charts.locator('#browse').wait_for()
                page.wait_for_function(
                    "typeof document.querySelector('#charts iframe').contentDocument"
                    ".querySelector('#files')?.onchange === 'function'")
                self.assertEqual(panels.count(), 0)
                charts.locator('#files').set_input_files({
                    'name': 'signal.csv', 'mimeType': 'text/csv',
                    'buffer': b'tick,x,y\n0,1,0\n1,2,3\n2,4,2\n3,5,1\n'})
                charts.locator('#grid .js-plotly-plot').first.wait_for()
                before = panels.count()
                charts.locator('#new').click()
                self.assertEqual(panels.count(), before + 1)
                page.locator('#nav-overview').click()
                page.locator('#nav-charts').click()
                with page.expect_download() as saved:
                    charts.locator('#save').click()
                layout = json.loads(saved.value.path().read_bytes())
                self.assertEqual(len(layout['panels']), before + 1)
                self.assertEqual(layout['schema'], 'mirum/layout/1')
                self.assertFalse(any(x.startswith(('https:', 'http:')) for x in requests))
                self.assertEqual(errors, [])
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
