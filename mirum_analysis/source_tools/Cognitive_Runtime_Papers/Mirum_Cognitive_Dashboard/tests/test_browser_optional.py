"""Optional full-browser smoke test; skips cleanly when Chromium/Playwright are absent."""
import asyncio
from pathlib import Path
import shutil
import pytest

ROOT=Path(__file__).resolve().parents[1]
try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright=None

@pytest.mark.skipif(async_playwright is None or not Path('/usr/bin/chromium').exists(),reason='Local Chromium/Playwright unavailable')
def test_interactive_panels_render_without_js_errors():
    async def check():
        async with async_playwright() as p:
            b=await p.chromium.launch(headless=True,executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=swiftshader','--enable-unsafe-swiftshader'])
            page=await b.new_page(viewport={'width':1280,'height':850})
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            await page.set_content((ROOT/'MIRUM_Dashboard.html').read_text(),wait_until='domcontentloaded',timeout=60000)
            await page.wait_for_timeout(900)
            assert await page.locator('.js-plotly-plot').count()>=3
            for section in ('signals','complexity','coupling','events','geometry','research'):
                await page.locator(f'#navigation button[data-section="{section}"]').click()
                await page.wait_for_timeout(600)
                assert await page.locator('#page-title').inner_text()
                if section=='research':assert await page.locator('.figure-card').count()==9
            assert not errors,errors
            await b.close()
    asyncio.run(check())
