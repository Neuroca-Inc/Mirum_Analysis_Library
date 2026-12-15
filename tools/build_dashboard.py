"""Build both data-free Nexus entry points from the same workspace UI."""
import argparse
import html
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mirum_analysis.report import UI, template
from mirum_analysis.studio import homepage


def standalone(source_page):
    """Keep charts and the source browser usable when only START.html is saved."""
    page = homepage()
    # A standalone file has no local server. It only loads inline assets.
    policy = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
              "img-src data: blob:; worker-src blob:; frame-src 'self' blob:; "
              "connect-src 'none'; base-uri 'none'; form-action 'none'")
    page = re.sub(r'(<meta http-equiv="Content-Security-Policy" content=")[^"]*', r'\g<1>' + policy, page)

    def embed(match):
        asset = UI / match[1]
        body = asset.read_text(encoding='utf-8')
        tag = 'style' if asset.suffix == '.css' else 'script'
        if f'</{tag}' in body.lower():
            raise ValueError(f'Unexpected closing tag in {asset.name}')
        return f'<{tag}>\n{body}\n</{tag}>'

    def inline(source):
        source = re.sub(r'<link rel="stylesheet" href="mirum_analysis/ui/([\w.-]+\.css)">', embed, source)
        return re.sub(r'<script src="mirum_analysis/ui/([\w.-]+\.js)"(?: defer)?></script>', embed, source)

    # Leave the chart editor inert until selected. No user data is baked in.
    def panel(key, content):
        escaped = html.escape(content, quote=False)
        # Encode trailing spaces in the embedded vendor bundle without changing its bytes.
        escaped = re.sub(r" +$", lambda m: "&#32;" * len(m[0]), escaped, flags=re.M)
        return f'<template id="portable-{key}"><textarea>{escaped}</textarea></template>'

    sources = inline(source_page)
    sources = sources.replace("script-src 'self' file:", "script-src 'unsafe-inline'")
    sources = sources.replace('<a href="index.html">Mirum dashboard</a>', '')
    button = '<button id="open-sources" class="sp-link">Original tools</button>'
    page = page.replace('<a href="source-tools.html">Original tools</a>', button)
    popover = """<dialog id="portable-tools" style="width:94vw;max-width:1200px">
<button class="sp-link" id="close-sources">Back to Nexus</button>
<iframe title="Original tools" style="display:block;width:100%;height:76vh;border:none"></iframe></dialog>
<script>
(() => {
  const pop = document.getElementById('portable-tools');
  document.getElementById('close-sources').onclick = () => pop.close();
  document.getElementById('open-sources').onclick = () => {
    const frame = pop.querySelector('iframe');
    if (!frame.srcdoc) frame.srcdoc = document.getElementById('portable-sources').content.querySelector('textarea').value;
    pop.showModal();
  };
})();
</script>"""
    parts = panel('charts', template()) + panel('sources', sources) + popover
    return inline(page).replace('</body>', parts + '</body>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    page = (UI / 'source-tools.html').read_text(encoding='utf8')
    if '<script id="catalog" type="application/json">[]</script>' not in page:
        raise ValueError('External tool data must be loaded at runtime')
    files = {'index.html': homepage(), 'START.html': standalone(page),
             'charts.html': template(linked=True),
             'source-tools.html': page}
    for name, source in files.items():
        path = ROOT / name
        if args.check:
            if path.read_bytes() != source.encode():
                raise SystemExit(f'Stale dashboard file: {name}')
        else:
            path.write_bytes(source.encode())


if __name__ == '__main__':
    main()
