"""Console interface. Read-only analysis of user-selected inputs."""
import argparse
import csv
import json
from pathlib import Path
import sys
import zipfile

from . import __version__, INSTRUMENTS, analyze, compare, discover, verify
from .catalog import search, restore
from .provenance import json_text


def fields(arg):
    result=[s.strip() for s in arg.split(',')]
    if not all(result):
        raise argparse.ArgumentTypeError('Expected comma-separated names')
    return result


def parser():
    p=argparse.ArgumentParser(prog='mirum-analysis',description='Read-only Mirum / VDM analysis')
    p.add_argument('--version',action='version',version=__version__)
    sp=p.add_subparsers(required=True,dest='command')
    sp.add_parser('studio',help='Open local controls for runs, Germs, live I/O and analysis')
    q=sp.add_parser('dashboard',help='Make a blank, populated or preconfigured interactive HTML dashboard')
    q.add_argument('paths',nargs='*',help='Local tables, ZIP or sealed result directories')
    q.add_argument('-o','--out',required=True,help='Fresh HTML path outside the tools')
    q.add_argument('--layout',help='Saved layout JSON')
    q.add_argument('--member',help='One file inside a ZIP')
    q.add_argument('--cognitive',action='store_true',help='Run original cognitive measurements on each recording')
    q.add_argument('--clock',help='Explicit clock for --cognitive')
    q.add_argument('--window',type=int,default=512)
    q.add_argument('--stride',type=int,default=64)
    q.add_argument('--max-rows',type=int,default=32768,help='Cognitive engine input bound')
    sp.add_parser('list',help='List native instruments')
    sp.add_parser('source',help='Find, verify, and run original VDM and paper tools')
    q=sp.add_parser('inspect',help='Show available routes for a file or recording')
    q.add_argument('path')
    q=sp.add_parser('catalog',help='Search recovered sources by name, family, hash or flag')
    q.add_argument('term',nargs='?',default='')
    q.add_argument('--role',choices=['analysis','runtime','review','test','support','fixture'])
    q.add_argument('--all-paths',action='store_true')
    q.add_argument('--json',action='store_true')
    q=sp.add_parser('restore',help='Extract original code and its aliases without running them')
    q.add_argument('-o','--out',required=True)
    q.add_argument('--prefix',default='',help='Case-sensitive original relative path prefix')
    q=sp.add_parser('verify',help='Check output integrity and optionally source bytes')
    q.add_argument('path')
    q.add_argument('--inputs',nargs='+')
    q=sp.add_parser('divergence',help='Compare two complete pulse histories at the first removal disagreement')
    q.add_argument('path',metavar='A')
    q.add_argument('other',metavar='B')
    q.add_argument('--strict-germ',action='store_true',help='Require equal Germ digests')
    q.add_argument('-o','--out',required=True,help='Fresh report directory')
    for command,desc in [('run','Analyze a file, session or complete run'),('compare','Compare tick series, two trails outputs or two pulse histories')]:
        q=sp.add_parser(command,help=desc)
        q.add_argument('path')
        q.add_argument('--strict-germ',action='store_true',help='Require equal Germ digests for divergence')
        if command=='run':
            q.add_argument('--against',help='Branch B when using --only divergence')
            q.add_argument('--only',type=fields,help='Comma-separated native instruments. Default auto.')
            q.add_argument('--arm',help='Select a single arm in a trial table')
            q.add_argument('--seed',type=int,default=0)
            q.add_argument('--width',type=int,default=8,help='Per-side response window in ticks')
            q.add_argument('--null-draws',type=int,default=499,help='Rotations per flow pair')
        else:
            q.add_argument('other')
            q.add_argument('--only',choices=('ticks','trails','divergence'),help='Default selects trails for two reports, ticks for recordings')
            q.add_argument('--arm-a')
            q.add_argument('--arm-b')
        q.add_argument('-o','--out',required=True,help='New directory outside the recording')
        q.add_argument('--signals',type=fields,help='Exact comma-separated channels for signal analyses')
        q.add_argument('--member',help='Explicit tick member of a ZIP')
        q.add_argument('--clock',help='Explicit integer coordinate, e.g. tick_idx')
        q.add_argument('--start',type=int,help='First included tick')
        q.add_argument('--stop',type=int,help='First excluded tick')
        q.add_argument('--max-rows',type=int,help='Fail above this many selected ticks (default 250000)')
    return p


def main(argv=None):
    argv=list(sys.argv[1:] if argv is None else argv)
    if argv[:1]==['source']:
        from .upstream import main as source
        return source(argv[1:])
    if argv[:1]==['studio']:
        from .studio import main as launch
        return launch(argv[1:])
    opts=vars(parser().parse_args(argv))
    action=opts.pop('command')
    try:
        if action=='dashboard':
            from .report import dashboard
            print(json_text(dashboard(**opts)))
        elif action=='list':
            print('\n'.join(f'{k:<14}{v}' for k,v in INSTRUMENTS.items()))
        elif action=='catalog':
            data=list(search(opts['term'],role=opts['role'],all_paths=opts['all_paths']))
            if opts['json']:
                print(json_text(data))
            else:
                for i in data:
                    print(f"{i['role']:9} {i['family']:<21} {i['path']}"+('  [syntax error]' if i['syntax_error'] else ''))
            return 0 if data else 1
        elif action=='restore':
            print(json_text({'restored':restore(**opts)}))
        elif action=='verify':
            print(json_text(verify(opts['path'],opts['inputs'])))
        elif action=='inspect':
            root=Path(opts['path'])
            from . import nexus_paths, recordings
            root = root.expanduser().resolve(strict=True)
            result=dict(routes=discover(root))
            if root.is_file() and nexus_paths.logical(root.name)=='germ.json':
                result['germ'] = recordings.inspect_germ(root)
            elif root.is_file() and root.suffix.lower() in ('.h5','.hdf5'):
                from .graph_hdf import _open
                with _open(root) as h:
                    native = h.has("entity")
                if native:
                    from .nexus_engram import describe
                    result['engram'] = describe(root)
                    nexus_paths.check_identity(root.name, result['engram']['germ'], result['engram'])
            elif root.is_dir() and nexus_paths.one(root, 'germ.json').is_file():
                result['germ'] = recordings.inspect_germ(nexus_paths.one(root, 'germ.json'))
            if root.is_file() and root.suffix.lower()=='.zip':
                with zipfile.ZipFile(root) as z:
                    result['members']=[n for n in z.namelist() if n.endswith(('.csv','.csv.gz','.jsonl','.jsonl.gz'))]
            print(json_text(result))
        else:
            out=Path(opts.pop('out'))
            a=opts.pop('path')
            if action=='divergence':opts['only']='divergence'
            job=analyze(a,**opts) if action=='run' else compare(a,opts.pop('other'),**opts)
            meta=job.save(out)
            print(json_text(dict(report=str(out/'report.html'),result=str(out/'result.json'),
                                 summaries={k:v['metrics'] for k,v in meta['analyses'].items()},
                                 warnings={k:v['warnings'] for k,v in meta['analyses'].items() if v['warnings']})))
    except (OSError,ValueError,KeyError,ImportError,OverflowError,RuntimeError,zipfile.BadZipFile,
            csv.Error,EOFError) as e:
        print(json.dumps({'error':str(e),'command':action}),file=sys.stderr)
        return 2
    return 0


if __name__=='__main__':
    raise SystemExit(main())
