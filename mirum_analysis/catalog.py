"""Search or restore installed instruments, or an explicitly selected external archive."""
import csv
import hashlib
import json
import os
from pathlib import Path
import zipfile

from .provenance import fresh, relative, seal
from . import upstream


def _archive():
    legacy = os.getenv('MIRUM_LEGACY_ROOT')
    research = os.getenv('MIRUM_RESEARCH')
    if legacy:
        root = Path(legacy).expanduser()
    elif research:
        root = Path(research).expanduser() / 'corpus/analysis-library/legacy'
    else:
        return None
    folder = root.resolve() / 'mirum_analysis/resources'
    if not folder.is_dir():
        raise ValueError('Historical resources are missing. Select an extracted archive or unset MIRUM_RESEARCH and MIRUM_LEGACY_ROOT to use the installed tools.')
    return folder


def _entries(folder):
    if folder is not None:
        yield from json.loads((folder / 'tools.json').read_text(encoding='utf-8'))
        return
    for entry in upstream.catalog()['files']:
        path = entry['file']
        entry, _ = upstream.verified_tool(entry)
        yield {**entry, 'id': path, 'name': Path(path).name, 'family': entry['repo'],
               'role': 'analysis' if entry['kind'] == 'code' else 'support',
               'path': path, 'summary': entry.get('summary', ''),
               'flags': entry.get('flags', []), 'syntax_error': entry.get('syntax_error')}


def search(term='', *, role=None, all_paths=False):
    terms = term.casefold().split()
    seen = set()
    for item in _entries(_archive()):
        if role and item['role'] != role:
            continue
        fields = ('id', 'name', 'family', 'summary', 'path', 'role', 'sha256')
        text = ' '.join([item[k] for k in fields] + item['flags']).casefold()
        if all(word in text for word in terms) and (all_paths or item['sha256'] not in seen):
            seen.add(item['sha256'])
            yield item


def _payloads(folder, prefix):
    if folder is None:
        for item in _entries(None):
            if item['path'].startswith(prefix):
                path = upstream.ROOT / item['path']
                yield item, path.read_bytes()
        return
    with (folder / 'inventory.csv').open(encoding='utf-8', newline='') as stream, \
            zipfile.ZipFile(folder / 'sources.zip') as sources:
        for item in csv.DictReader(stream):
            if item['source'] and item['path'].startswith(prefix):
                yield item, sources.read(item['source'])


def restore(out, prefix=''):
    """Rebuild sources at their relative paths without executing any of them."""
    folder = _archive()
    if folder and Path(out).expanduser().resolve().is_relative_to(folder.parents[1]):
        raise ValueError('Choose a destination outside the historical archive')
    with fresh(out) as stage:
        count = 0
        for row, data in _payloads(folder, prefix):
            path = row['path']
            if hashlib.sha256(data).hexdigest() != row['sha256'] or len(data) != int(row['bytes']):
                raise ValueError(f'Source checksum mismatch at {path}')
            dest = stage / relative(path.replace('!/', '.d/'))
            dest.parent.mkdir(exist_ok=True, parents=True)
            with dest.open('xb') as handle:
                handle.write(data)
            count += 1
        if not count:
            raise ValueError('Prefix did not match a source')
        seal(stage)
    return count
