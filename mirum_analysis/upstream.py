"""Catalog and explicit local execution for installed analysis tools."""
from __future__ import annotations
import argparse
import ast
import re
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

PACKAGE = Path(__file__).resolve().parent.parent
ROOT = Path(os.environ.get('MIRUM_SOURCE_TOOLS') or PACKAGE.parent / 'Nexus_Tools').expanduser().resolve()

MANIFEST = 'TOOLS.sha256'
CODE = {'.py', '.sh', '.ipynb', '.js', '.r', '.jl', '.pl'}


def catalog():
    """The installed checksums are the only inventory. Read options from code."""
    if not (ROOT / MANIFEST).is_file():
        if os.environ.get('MIRUM_SOURCE_TOOLS'):
            raise ValueError('MIRUM_SOURCE_TOOLS must contain TOOLS.sha256')
        return {'files': []}
    rows = []
    seen = set()
    for line in (ROOT / MANIFEST).read_text(encoding='utf8').splitlines():
        digest, name = line.split('  ', 1)
        if (not re.fullmatch('[0-9a-f]{64}', digest) or not name or name in seen or
                Path(name).is_absolute() or '..' in Path(name).parts):
            raise ValueError('Invalid tool manifest entry')
        if not (ROOT / name).resolve().is_relative_to(ROOT.resolve()):
            raise ValueError('Tool must be inside its installation directory')
        seen.add(name)
        f = ROOT / name
        kind = 'code' if f.suffix.lower() in CODE else 'template' if f.suffix == '.html' else 'documentation'
        group = Path(name).parts[0] if '/' in name else 'Local'
        rows.append(dict(file=name, kind=kind, repo=group, sha256=digest,
                         summary=f.stem.replace('_', ' ')))
    return {'files': rows}


def describe(row, raw):
    """Describe only local CLI options. Never render literals from a study archive."""
    item = {**row, 'bytes': len(raw)}
    path = Path(row['file'])
    if path.suffix == '.py':
        try:
            tree = ast.parse(raw, filename=str(path))
        except SyntaxError as exc:
            item['syntax_error'] = f'{exc.msg} on line {exc.lineno}'
            return item
        nodes = list(ast.walk(tree))
        item['imports'] = sorted({a.name.split('.')[0] for n in nodes
                                  if isinstance(n, ast.Import) for a in n.names} |
                                 {n.module.split('.')[0] for n in nodes
                                  if isinstance(n, ast.ImportFrom) and n.module})
        item['flags'] = sorted({arg.value for n in nodes if isinstance(n, ast.Call)
                                and isinstance(n.func, ast.Attribute) and n.func.attr == 'add_argument'
                                for arg in n.args if isinstance(arg, ast.Constant)
                                and isinstance(arg.value, str) and re.fullmatch(r'--?[a-zA-Z0-9_-]+', arg.value)})
        item['path_bindings'] = sorted({n.value for n in nodes if isinstance(n, ast.Constant)
                                       and isinstance(n.value, str)
                                       and re.fullmatch(r'\./(?:inputs|outputs)(?:/[a-zA-Z0-9_./-]*)?', n.value)
                                       and '..' not in Path(n.value).parts})
    return item


def resolve(name):
    inventory=catalog()['files']
    rows=[r for r in inventory if r['file']==name]
    if not rows and '/' not in name:
        rows=[r for r in inventory if Path(r['file']).name==name]
    if len(rows)!=1:
        raise ValueError('Choose an exact catalog ID: '+(', '.join(r['file'] for r in rows) if rows else 'no match'))
    return verified_tool(rows[0])


def verified_tool(r):
    """Verify a single entry from the already parsed manifest."""
    f=(ROOT/r['file']).resolve(strict=True)
    if not f.is_relative_to(ROOT.resolve()):
        raise ValueError('Tool must be installed under the source root')
    raw=f.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=r['sha256']:
        raise ValueError('Source integrity check failed')
    return describe(r,raw),f

def verified():
    m=catalog()
    if not m['files']:
        return dict(files=0, code=0, installed=False)
    for r in m['files']:
        p=(ROOT/r['file']).resolve(strict=True)
        if not p.is_relative_to(ROOT.resolve()) or hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:
            raise ValueError('Source mismatch: '+r['file'])
    expected={r['file'] for r in m['files']}
    observed={p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file()
              and not (p.suffix=='.pyc' and p.parent.name=='__pycache__')}-{MANIFEST}
    if observed!=expected:
        raise ValueError('Unindexed or missing source files')
    return dict(files=len(expected),code=sum(r['kind']=='code' for r in m['files']))

def _parser():
    p=argparse.ArgumentParser(prog='mirum-analysis source',description=__doc__)
    s=p.add_subparsers(dest='operation',required=True)
    a=s.add_parser('list',help='Search names, originating paths, and descriptions')
    a.add_argument('query',nargs='?',default='')
    a.add_argument('--repo',help='Filter by the installed tool group')
    a.add_argument('--all',action='store_true',help='Include instructions, templates and support files')
    a.add_argument('--json',action='store_true')
    s.add_parser('verify',help='Check every installed external tool')
    a=s.add_parser('info',help='Show pinned path, requirements, flags and supported local path bindings')
    a.add_argument('tool')
    a=s.add_parser('run',help='Explicitly run one pinned tool against supplied files')
    a.add_argument('tool')
    a.add_argument('--work',required=True,help='New output directory outside the library')
    a.add_argument('--map',action='append',default=[],metavar='OLD=NEW',help='Bind a local Python file or directory')
    a.add_argument('--allow-unisolated',action='store_true',help='Explicit opt-in for trusted code when bubblewrap is unavailable')
    return p

def _maps(values,work):
    result={}
    for x in values:
        old,sep,new=x.partition('=')
        if not sep or not old.startswith(('/', './inputs', './outputs')) or not new or old in result:
            raise ValueError('Provide distinct input or output paths as OLD=NEW')
        newpath=Path(new).expanduser()
        result[old]=str((newpath if newpath.is_absolute() else work/newpath).resolve())
    return result

def run_tool(tool,work,mapping,args,allow_unisolated):
    row,p=resolve(tool)
    work=Path(work).expanduser().resolve()
    if work.is_relative_to(ROOT) or work.is_relative_to(PACKAGE) or work.exists():
        raise ValueError('Choose a new working directory outside the library folder')
    maps=_maps(mapping,work)
    if any(k.startswith('./') and k not in row.get('path_bindings', []) for k in maps):
        raise ValueError('Choose a listed local input or output path')
    if p.suffix.lower() not in {'.py','.sh','.r','.jl','.pl','.js'}:
        raise ValueError('This source is not a command-line script; see its original package instructions')
    if row.get('syntax_error'):
        raise ValueError('Installed script does not compile: '+row['syntax_error']+'; use the repaired version if available')
    if p.suffix.lower()=='.py':
        bridge=Path(__file__).with_name('_source_exec.py')
        argv=[sys.executable,'-B',str(bridge),str(p),str(work),json.dumps(maps),str(ROOT),*args]
    else:
        if maps: raise ValueError('Literal path bindings are only supported for Python')
        lang={'.sh':'bash','.r':'Rscript','.jl':'julia','.pl':'perl','.js':'node'}[p.suffix.lower()]
        exe=shutil.which(lang)
        if not exe:raise ValueError('Install '+lang+' before running this tool')
        argv=[exe,str(p),*args]
    bwrap=shutil.which('bwrap')
    # Do not fall back silently when the runtime container blocks namespaces.
    if bwrap and not allow_unisolated:
        argv=[bwrap,'--die-with-parent','--unshare-net','--ro-bind','/','/',
              '--dev','/dev','--proc','/proc','--bind',str(work),str(work),
              '--chdir',str(work),'--',*argv]
    elif not allow_unisolated:
        raise ValueError('Linux bubblewrap is unavailable. For trusted source, explicitly use --allow-unisolated or run in your own isolated environment.')
    work.mkdir(mode=0o700,parents=True)
    for folder in ('cache','tmp','matplotlib'):
        (work/folder).mkdir()
    env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL','TZ','SYSTEMROOT','WINDIR','LD_LIBRARY_PATH')}
    env.update(HOME=str(work),XDG_CACHE_HOME=str(work/'cache'),TMPDIR=str(work/'tmp'),
               MPLCONFIGDIR=str(work/'matplotlib'),MPLBACKEND='Agg',PYTHONDONTWRITEBYTECODE='1',
               PYTHONHASHSEED='0',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    receipt=dict(tool=row['file'],source_sha256=row['sha256'],source_commit=row.get('commit'),
        arguments=args,path_bindings=maps,isolated=not allow_unisolated,returncode=None)
    record=work/'mirum-source-receipt.json'
    record.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8')
    with (work/'stdout.log').open('wb') as out,(work/'stderr.log').open('wb') as err:
        proc=subprocess.Popen(argv,cwd=work,env=env,stdin=subprocess.DEVNULL,
                              stdout=out,stderr=err,start_new_session=True)
        def stop(signum, unused):
            try:
                os.killpg(proc.pid,signum)
            except ProcessLookupError:
                pass
        previous={s:signal.signal(s,stop) for s in (signal.SIGTERM,signal.SIGINT)}
        try:
            status=proc.wait()
        finally:
            for sig, handler in previous.items():
                signal.signal(sig,handler)
    receipt['returncode']=status
    record.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'work':str(work),'returncode':status,'receipt':str(record)},indent=2))
    if status:
        with (work/'stderr.log').open('rb') as e:
            e.seek(max(0,e.seek(0,2)-5000)); sys.stderr.write(e.read().decode(errors='replace'))
    return status

def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    tail=[]
    if '--' in argv:
        i=argv.index('--'); argv,tail=argv[:i],argv[i+1:]
    a=_parser().parse_args(argv)
    try:
        if a.operation=='verify':
            print(json.dumps(verified(),indent=2));return 0
        if a.operation=='info':
            print(json.dumps(resolve(a.tool)[0],indent=2));return 0
        if a.operation=='run':
            return run_tool(a.tool,a.work,a.map,tail,a.allow_unisolated)
        rows=[r for r in catalog()['files'] if (a.all or r['kind']=='code') and
              (not a.repo or r['repo']==a.repo) and a.query.casefold() in (r['file']+' '+r.get('summary','')).casefold()]
        if a.json:
            print(json.dumps([verified_tool(r)[0] for r in rows],indent=2))
        else:
            for r in rows: print(r['file'])
            print(f'{len(rows)} catalog entries',file=sys.stderr)
        return 0
    except (OSError,ValueError,RuntimeError) as e:
        print(str(e),file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())
