"""Catalog and explicit local execution for pinned historical analysis tools."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

ROOT=Path(__file__).with_name('source_tools')

def catalog():
    return json.loads((ROOT/'catalog.json').read_bytes())

def resolve(name):
    rows=[r for r in catalog()['files'] if r['file']==name]
    if not rows and '/' not in name:
        rows=[r for r in catalog()['files'] if Path(r['file']).name==name]
    if len(rows)!=1:
        raise ValueError('Choose an exact catalog ID: '+(', '.join(r['file'] for r in rows) if rows else 'no match'))
    r=rows[0]
    f=(ROOT/r['file']).resolve(strict=True)
    if not f.is_relative_to(ROOT.resolve()) or hashlib.sha256(f.read_bytes()).hexdigest()!=r['sha256']:
        raise ValueError('Source integrity check failed')
    return r,f

def verified():
    m=catalog()
    for r in m['files']:
        p=(ROOT/r['file']).resolve(strict=True)
        if not p.is_relative_to(ROOT.resolve()) or p.stat().st_size!=r['bytes'] or hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:
            raise ValueError('Source mismatch: '+r['file'])
    expected={r['file'] for r in m['files']}
    observed={p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file()
              and not (p.suffix=='.pyc' and p.parent.name=='__pycache__')}-{'catalog.json'}
    if observed!=expected:
        raise ValueError('Unindexed or missing source files')
    return dict(files=len(expected),code=sum(r['kind']=='code' for r in m['files']),
                archives=len(m['archives']),repositories=m['repositories'])

def _parser():
    p=argparse.ArgumentParser(prog='mirum-analysis source',description=__doc__)
    s=p.add_subparsers(dest='operation',required=True)
    a=s.add_parser('list',help='Search names, originating paths, and descriptions')
    a.add_argument('query',nargs='?',default='')
    a.add_argument('--repo',choices=('VDM','vdm_rt','Cognitive_Runtime_Papers','repairs'))
    a.add_argument('--all',action='store_true',help='Include instructions, templates and support files')
    a.add_argument('--json',action='store_true')
    s.add_parser('verify',help='Check every bundled historical source byte')
    a=s.add_parser('info',help='Show pinned path, requirements, flags and original path literals')
    a.add_argument('tool')
    a=s.add_parser('run',help='Explicitly run one pinned tool against supplied files')
    a.add_argument('tool')
    a.add_argument('--work',required=True,help='New output directory outside the library')
    a.add_argument('--map',action='append',default=[],metavar='OLD=NEW',help='Bind an exact historical Python path literal')
    a.add_argument('--allow-unisolated',action='store_true',help='Explicit opt-in for trusted code when bubblewrap is unavailable')
    return p

def _maps(values,work):
    result={}
    for x in values:
        old,sep,new=x.partition('=')
        if not sep or not old.startswith('/') or not new or old in result:
            raise ValueError('Provide distinct absolute historical paths as OLD=NEW')
        newpath=Path(new).expanduser()
        result[old]=str((newpath if newpath.is_absolute() else work/newpath).resolve())
    return result

def run_tool(tool,work,mapping,args,allow_unisolated):
    row,p=resolve(tool)
    work=Path(work).expanduser().resolve()
    if work.is_relative_to(ROOT.parent.parent.resolve()) or work.exists():
        raise ValueError('Choose a new working directory outside the library folder')
    maps=_maps(mapping,work)
    if p.suffix.lower() not in {'.py','.sh','.r','.jl','.pl','.js'}:
        raise ValueError('This source is not a command-line script; see its original package instructions')
    if row.get('syntax_error'):
        raise ValueError('Unmodified original does not compile: '+row['syntax_error']+'; use a cataloged repair if available')
    if p.suffix.lower()=='.py':
        bridge=Path(__file__).with_name('_source_exec.py')
        argv=[sys.executable,'-B',str(bridge),str(p),str(work),json.dumps(maps),*args]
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
            print(json.dumps(rows,indent=2))
        else:
            for r in rows: print(r['file']+('  [original syntax error]' if 'syntax_error' in r else ''))
            print(f'{len(rows)} catalog entries',file=sys.stderr)
        return 0
    except (OSError,ValueError,RuntimeError) as e:
        print(str(e),file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())
