"""Defensive publication of new reports and verification of their contents."""
from __future__ import annotations
import csv
import hashlib
import io
import json
import math
import os
import re
import tempfile
from pathlib import Path, PurePosixPath
if __package__:
    from . import nexus_paths as paths_io
else:
    import nexus_paths as paths_io
from contextlib import contextmanager

NAME = re.compile(r'^[a-zA-Z][a-zA-Z0-9_-]*$')


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def file_state(p):
    s=Path(p).stat()
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def tracked(root):
    """Collect file metadata without traversing unrelated run hierarchies."""
    root=Path(root).resolve(strict=True)
    if root.is_file():
        return {root:file_state(root),**{p.resolve():file_state(p) for name in
                ('end.json','runtime_identity.json') if (p:=paths_io.companion(root, name)).is_file()}}
    dirs = [root,*root.glob('session-*'),root/'reconstruction',root/'snapshots',root/'engrams',root/'engrams'/'io_device',root/'results']
    if paths_io.one(root/'run', 'germ.json').is_file():
        run=root/'run'
        dirs.extend([run,*run.glob('session-*'),run/'engrams',run/'engrams'/'io_device'])
    dirs.extend(sub for d in tuple(dirs) for sub in (d/'archived').glob('*') if sub.is_dir())
    return {f.resolve():file_state(f) for d in dirs
            if d.is_dir() for f in d.iterdir() if f.is_file()}


def receipts(used,roots,before):
    result=[]
    for p in sorted(set(Path(q).resolve(strict=True) for q in used)):
        if p not in before or before[p]!=file_state(p):
            raise ValueError(f'Untracked or changed source {p.name}. Analyze a stable closed recording.')
        sha=digest(p)
        if before[p]!=file_state(p):
            raise ValueError(f'{p.name} changed during hashing')
        for i,root in enumerate(roots):
            base=root if root.is_dir() else root.parent
            if p.is_relative_to(base):
                result.append(dict(root=i,path=p.relative_to(base).as_posix(),bytes=p.stat().st_size,sha256=sha))
                break
        else:
            raise ValueError(f'Input outside source tree {p.name}')
    return result


def json_text(v):
    return json.dumps(v,ensure_ascii=False,allow_nan=False,indent=2,sort_keys=True)+'\n'


def relative(key):
    p=PurePosixPath(key)
    if p.is_absolute() or '..' in p.parts or '\\' in key or ':' in key or str(p)!=key or not p.parts:
        raise ValueError('Unsafe file name in manifest')
    return p


def output_path(target):
    """Keep results out of the installed module or unpacked source tree.

    File writers still need exclusive creation. Resolve parent links before
    checking the boundary, and reject a final link even when it is dangling.
    """
    path = Path(target).expanduser()
    if path.is_symlink():
        raise FileExistsError(f'Output points to a symlink: {path}')
    path = path.resolve()
    package = Path(__file__).resolve().parent
    if path.is_relative_to(package):
        raise ValueError(f'Choose an output outside the Mirum analysis package ({package})')
    # Installed and source copies can coexist. Check for a project enclosing
    # the destination even when Python imported a different copy.
    for source in path.parents:
        marker = source / 'pyproject.toml'
        if not marker.is_file() or not (source/'mirum_analysis'/'__init__.py').is_file():
            continue
        import tomllib
        try:
            project = tomllib.loads(marker.read_text(encoding='utf-8')).get('project', {})
        except (OSError, ValueError) as error:
            raise ValueError('Cannot determine Mirum source boundary') from error
        if project.get('name', '').replace('_', '-').lower() == 'mirum-analysis':
            raise ValueError(f'Choose an output outside the Mirum analysis package ({source})')
    return path


@contextmanager
def fresh(target):
    target=output_path(target)
    if target.exists() or target.is_symlink():
        raise FileExistsError(f'Output already exists. Choose a fresh location: {target}')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.mirum-',dir=target.parent) as tmp:
        stage=Path(tmp)
        yield stage
        # Exclusive creation precedes every move. The manifest is the commit marker.
        target.mkdir(mode=0o700)
        for p in sorted(stage.iterdir(),key=lambda x:x.name=='SHA256SUMS'):
            p.rename(target/p.name)


def seal(root):
    paths=sorted(p for p in root.rglob('*') if p.is_file() and p!=root/'SHA256SUMS')
    (root/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.relative_to(root).as_posix()}\n'
                                            for p in paths),encoding='utf-8')


def verify(path, roots=None):
    root=Path(path).resolve(strict=True)
    if not root.is_dir() or any(p.is_symlink() for p in root.rglob('*')):
        raise ValueError('Expected a regular, self-contained report directory')
    seen=set()
    for line in (root/'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        sha,key=line.split('  ',1)
        p=root/relative(key)
        if key in seen or not p.is_file() or digest(p)!=sha:
            raise ValueError(f'Integrity mismatch at {key}')
        seen.add(key)
    found={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p!=root/'SHA256SUMS'}
    if not seen or seen!=found:
        raise ValueError('Missing or unlisted files')
    checked=0
    if roots:
        meta=json.loads((root/'result.json').read_text(encoding='utf-8'))
        if len(roots)!=len(meta['roots']):
            raise ValueError('Provide the original inputs in their original order')
        if set(range(len(roots)))!={r['root'] for r in meta['inputs']}:
            raise ValueError('Missing input receipt')
        for index,loc in enumerate(roots):
            q=Path(loc).resolve(strict=True)
            if q.is_file() and not any(r['path']==q.name and r['root']==index for r in meta['inputs']):
                raise ValueError('Input is not bound to the specified root')
        for r in meta['inputs']:
            loc=Path(roots[r['root']]).resolve(strict=True)
            base=loc if loc.is_dir() else loc.parent
            f=(base/relative(r['path'])).resolve(strict=True)
            if not f.is_relative_to(base) or digest(f)!=r['sha256']:
                raise ValueError(f'Changed input {f.name}')
            if loc.is_file() and meta['roots'][r['root']]!=loc.name:
                raise ValueError('Input filename differs')
            checked+=1
    return dict(files=len(seen),inputs_verified=checked,status='verified')


def flat(v):
    if v is None or isinstance(v,(bool,int,str)):
        return v
    if isinstance(v,float) and math.isfinite(v):
        return v
    if hasattr(v,'item'):
        return flat(v.item())
    raise ValueError(f'Expected finite scalar or null in table. Got {type(v)}')


def cell(v):
    v=flat(v)
    if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')):
        return "'"+v
    return v


def table_csv(p,rows):
    if not rows:
        return []
    fields=list(dict.fromkeys(k for r in rows for k in r))
    if any(not isinstance(k,str) or not k or k!=cell(k) for k in fields):
        raise ValueError('Unsafe CSV header')
    with p.open('x',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=fields,lineterminator='\n')
        writer.writeheader()
        for r in rows:
            writer.writerow({k:cell(v) for k,v in r.items()})
    return fields


def publish(job,out):
    from .report import render
    if any(Path(out).resolve().is_relative_to(r) for r in job.roots if r.is_dir()):
        raise ValueError('Choose an output directory outside the input recording')
    meta={**job.metadata,'analyses':{}}
    with fresh(out) as stage:
        for name,r in job.results.items():
            if not NAME.fullmatch(name):
                raise ValueError('Invalid instrument name')
            directory=stage/'tables'/name
            directory.mkdir(parents=True)
            tables={}
            for k,rows in r['tables'].items():
                if not NAME.fullmatch(k):
                    raise ValueError('Invalid table name')
                file=directory/(k+'.csv')
                fields=table_csv(file,rows)
                tables[k]=dict(rows=len(rows),columns=fields,
                               path=file.relative_to(stage).as_posix() if rows else None)
            meta['analyses'][name]=dict(metrics={k:flat(v) for k,v in r['metrics'].items()},
                                        warnings=r['warnings'],tables=tables)
        (stage/'result.json').write_text(json_text(meta),encoding='utf-8')
        (stage/'report.html').write_text(render(meta,job.results),encoding='utf-8')
        seal(stage)
        verify(stage)
    return meta
