"""Search and restore original instruments without executing their source."""
import csv
import hashlib
import json
import zipfile
from pathlib import Path
from .provenance import fresh, relative, seal

DATA=Path(__file__).with_name('resources')


def search(term='', *, role=None, all_paths=False):
    terms=term.lower().split()
    seen=set()
    for t in json.loads((DATA/'tools.json').read_text(encoding='utf-8')):
        if role and t['role']!=role:
            continue
        haystack=' '.join([t[k] for k in ('id','name','family','summary','path','role','sha256')]+t['flags']).lower()
        if all(q in haystack for q in terms) and (all_paths or t['sha256'] not in seen):
            seen.add(t['sha256'])
            yield t


def restore(out, prefix=''):
    """Rebuild all aliases, preserving modules in the directories they originally used."""
    count=0
    with (DATA/'inventory.csv').open(encoding='utf-8',newline='') as f, \
            zipfile.ZipFile(DATA/'sources.zip') as z, fresh(out) as stage:
        for r in csv.DictReader(f):
            path=r['path']
            if not r['source'] or not path.startswith(prefix):
                continue
            p=stage/relative(path.replace('!/', '.d/'))
            data=z.read(r['source'])
            if hashlib.sha256(data).hexdigest()!=r['sha256'] or len(data)!=int(r['bytes']):
                raise ValueError(f'Source checksum mismatch at {path}')
            p.parent.mkdir(exist_ok=True,parents=True)
            with p.open('xb') as fp:
                fp.write(data)
            count+=1
        if not count:
            raise ValueError('Prefix did not match a bundled source')
        seal(stage)
    return count
