"""Local process ownership and durable, external job directories for Mirum."""
from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
from importlib.util import find_spec
import json
import os
from pathlib import Path
from queue import Empty, Full, Queue
import re
import secrets
import shutil
import subprocess
import sys
import threading

from . import instruments, recordings
from .provenance import output_path

PACKAGE = Path(__file__).resolve().parent
# Only auto-detect the unmodified sibling runtime. Other installations require --runtime.
_RC2 = "dd7d3dbf9f5c6f5be33c28082db071ae668362be4304c207e432cda8c2d9d0d9"
_TERMINAL = {"completed", "stopped", "failed", "cancelled", "interrupted", "blocked"}
_ID = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{10}")


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def uid():
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(5)


def title(value, fallback):
    if not isinstance(value, str) or len(value) > 120:
        raise ValueError("Use a label up to 120 characters")
    return " ".join(value.split()) or fallback


def regular(path):
    return not path.is_symlink() and path.is_file()


def json_file(path, default=None, *, limit=2_000_000):
    try:
        if regular(path) and path.stat().st_size <= limit:
            data = json.loads(path.read_bytes())
            if isinstance(data, dict):
                return data
    except (OSError, ValueError, RecursionError):
        pass
    return {} if default is None else default


def tail(path, size=4096):
    if not regular(path):
        return ""
    with path.open('rb') as f:
        start = max(0, os.fstat(f.fileno()).st_size-size)
        f.seek(start)
        return f.read(size).decode("utf8","replace")


def journal(path, cursor=0, limit=256):
    if not regular(path):
        return [], 0
    rows = []
    with path.open('rb') as f:
        end = os.fstat(f.fileno()).st_size
        if cursor < 0 or cursor > end:
            # Work backwards from the last newline in a bounded snapshot. A
            # partial append belongs to the next request, even on a tail read.
            start = end
            chunks = []
            count = 0
            while start > 0 and count <= limit and end-start < 1_048_576:
                n = min(start, 65536)
                start -= n
                f.seek(start)
                chunk = f.read(n)
                chunks.append(chunk)
                count += chunk.count(b'\n')
            data = b''.join(reversed(chunks))
            committed, sep, partial = data.rpartition(b'\n')
            if not sep:
                return [], start
            pos = end - len(partial)
            if start:
                committed = committed.partition(b'\n')[2]
            for line in reversed(committed.split(b'\n')):
                try:
                    rows.append(json.loads(line))
                except (ValueError, RecursionError):
                    continue
                if len(rows) >= limit:
                    break
            return rows[::-1], pos
        f.seek(cursor)
        pos = f.tell()
        while len(rows) < limit and pos-cursor < 1_048_576:
            line = f.readline(1048576)
            if not line.endswith(b'\n'):
                break
            pos = f.tell()
            try:
                rows.append(json.loads(line))
            except (ValueError, RecursionError):
                continue
    return rows, pos


def auto_runtime():
    runtime = PACKAGE.parent.parent / "Mirum_v0.6.0-rc.2"
    code = runtime / "vdm_rt"
    if not code.is_dir() or runtime.is_symlink() or code.is_symlink():
        return None
    h = hashlib.sha256()
    for f in sorted(code.rglob("*")):
        if f.is_symlink():
            return None
        if not f.is_file() or "__pycache__" in f.parts:
            continue
        h.update(f.relative_to(runtime).as_posix().encode()+b"\0"+hashlib.sha256(f.read_bytes()).digest())
    return runtime if h.hexdigest() == _RC2 else None


class Workspace:
    def __init__(self, path, runtime=None, inputs=(), *, allow_unisolated_source_tools=False):
        self.allow_unisolated_source_tools = bool(allow_unisolated_source_tools)
        self.root = output_path(path)
        # Check the actual destination too, including when --workspace names
        # the root of the unpacked project itself.
        self.jobs = self.root/'mirum-jobs'
        if self.jobs.is_symlink():
            raise ValueError("Use a workspace without a linked jobs directory")
        output_path(self.jobs)
        self.runtime = Path(runtime).expanduser().resolve(strict=True) if runtime else auto_runtime()
        if self.runtime and self.runtime.name == 'vdm_rt':
            self.runtime = self.runtime.parent
        if self.runtime and not (self.runtime/'vdm_rt'/'nexus.py').is_file():
            raise ValueError("--runtime should contain vdm_rt/nexus.py")
        if self.runtime and self.root.is_relative_to(self.runtime):
            raise ValueError("Keep --workspace outside your Mirum source")
        for parent in (self.root, *self.root.parents):
            if parent.name == 'mirum-jobs' or (parent/'germ.json').exists() or (parent/'SHA256SUMS').exists():
                raise ValueError("Select a separate workspace. Use --input for a recording or result.")
        self.roots = {"Workspace":self.root}
        for n, item in enumerate(inputs, 1):
            p = Path(item).expanduser().resolve(strict=True)
            if not p.is_dir():
                raise ValueError("--input must name a directory")
            if self.jobs.is_relative_to(p):
                raise ValueError("Choose a workspace outside the read-only input root")
            self.roots[f"Input {n} · {p.name}"] = p
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.jobs.mkdir(mode=0o700, exist_ok=True)
        self.owner = (self.jobs/'.owner')
        if self.owner.is_symlink() or (self.owner.exists() and not regular(self.owner)):
            raise ValueError("Unexpected workspace lock file")
        import fcntl
        self.lock_file = self.owner.open('a+b')
        try:
            fcntl.flock(self.lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self.lock_file.close()
            raise ValueError("Another dashboard owns this workspace") from exc
        self.guard = threading.RLock()
        self.pending = Queue()
        self.records = {}
        self.process = None
        self.current = None
        self.closing = False
        self.inbox = None
        for d in sorted(self.jobs.iterdir()):
            if not _ID.fullmatch(d.name) or d.is_symlink() or not d.is_dir():
                continue
            # A schedule can contain up to 1 MiB of raw text before JSON escaping.
            j = json_file(d/'job.json', limit=12*1024*1024)
            if (j.get('id') != d.name or j.get('kind') not in ('run','analysis')
                    or not isinstance(j.get('state'), str)
                    or j['state'] not in _TERMINAL | {'queued', 'running', 'paused', 'stopping'}
                    or not isinstance(j.get('created',''), str)
                    or not isinstance(j.get('params',{}), dict)):
                continue
            try:
                self._work(d.name)
                json.dumps(j, ensure_ascii=False, allow_nan=False).encode('utf-8')
            except (ValueError, OSError, RecursionError):
                continue
            if j['state'] not in _TERMINAL:
                j.update(state="interrupted", ended=utc(),
                         error="The previous local service closed before completion")
                self._persist(j)
            self.records[d.name] = j
        self.records = dict(sorted(self.records.items(), key=lambda pair: pair[1].get('created','')))
        self.thread = threading.Thread(target=self._worker, name='Mirum job queue',daemon=True)
        self.thread.start()

    def resolve(self, value):
        if not isinstance(value,str) or not value.strip() or '\x00' in value:
            raise ValueError("Choose an input file or folder")
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = self.root / path
        p = path.resolve(strict=True)
        if not any(p.is_relative_to(r) for r in self.roots.values()):
            raise ValueError("Path outside the workspace. Supply another recording directory with --input.")
        if not (p.is_file() or p.is_dir()):
            raise ValueError("Select a regular input file or directory")
        return p

    def source(self, value):
        p = self.resolve(value)
        if self.jobs.is_relative_to(p):
            raise ValueError("Select one run or table inside the workspace")
        if p.is_dir():
            for d, sub, files in os.walk(p):
                for name in sub+files:
                    q = Path(d)/name
                    if q.is_symlink():
                        raise ValueError(f"Select a self-contained input without symbolic links ({q.name})")
        return p

    def browse(self, path):
        if not path:
            return dict(path="", parent="", items=[dict(name=k,path=str(p),directory=True) for k,p in self.roots.items()])
        d = self.resolve(path)
        if d.is_file():
            d = d.parent
        items=[]
        for f in d.iterdir():
            if f.name.startswith('.') or f.is_symlink() or not (f.is_dir() or f.is_file()):
                continue
            items.append(dict(name=f.name,path=str(f),directory=f.is_dir()))
        items.sort(key=lambda f:(not f['directory'],f['name'].casefold()))
        return dict(path=str(d),parent="" if d in self.roots.values() else str(d.parent),items=items[:1000],total=len(items))

    def _work(self, jid):
        if not _ID.fullmatch(jid):
            raise ValueError("Invalid job ID")
        p = self.jobs / jid / "files"
        if p.parent.is_symlink() or p.is_symlink() or p.resolve() != p:
            raise ValueError("Invalid job location")
        return p

    def _save(self, job):
        p = self._work(job['id']).parent
        tmp = p / (".meta-"+secrets.token_hex(8))
        with tmp.open('x',encoding='utf8') as f:
            json.dump(job, f, ensure_ascii=False, allow_nan=False, indent=2)
        os.replace(tmp,p/'job.json')

    def _persist(self, job):
        """Keep the queue alive if an already accepted job loses its output path."""
        try:
            self._save(job)
        except (OSError, ValueError) as exc:
            job['error'] = f"{job.get('error') or ''} Could not save status: {exc}".strip()

    def _enqueue(self, jobs):
        with self.guard:
            if self.closing:
                raise ValueError("Dashboard is shutting down")
            if self.pending.qsize()+len(jobs) > 128:
                raise ValueError("Queue full. Wait for earlier jobs to finish.")
            for job in jobs:
                folder = self._work(job['id']).parent
                folder.mkdir(mode=0o700)
                self._save(job)
            for job in jobs:
                self.records[job['id']] = job
                self.pending.put(job['id'])
        return dict(ids=[j['id'] for j in jobs])

    def _new(self, kind, label, **kw):
        return dict(id=uid(), kind=kind, label=title(label,kind.title()), state="queued",
                    created=utc(), started=None, ended=None, **kw)

    def _runtime_for(self, job):
        return self.runtime

    def _model(self):
        if not self.runtime:
            raise ValueError("Connect a trusted Mirum installation with --runtime")
        if not find_spec('h5py'):
            raise ValueError("Install h5py into the launcher's Python environment")
        from . import mirum_driver
        return mirum_driver

    def run(self, data):
        model = self._model()
        params = model.validate(data.get('params',{}))
        resume = str(self.source(data['resume'])) if data.get('resume') else None
        birth = str(self.source(data['birth'])) if data.get('birth') else None
        if resume and birth:
            raise ValueError("Pick either continuation or birth replay")
        if resume or birth:
            src = Path(resume or birth)
            if src.is_file() and src.name=='germ.json':
                src=src.parent
            view=recordings.inspect_run(src)
            if not view['valid']:
                raise ValueError("Germ failed validation")
            if resume:
                if not view['paired_count']:
                    raise ValueError("No paired Engram and I/O state")
                for j in self.records.copy().values():
                    if j['kind']=='run' and j['state'] not in _TERMINAL and self._work(j['id'])/'run'==src:
                        raise ValueError("Stop the source before continuing from its last checkpoint")
                resume = str(src)
            else:
                birth = str(src/'germ.json')
        return self._enqueue([self._new('run',data.get('label','') or 'Mirum',params=params,resume=resume,birth=birth)])

    def analysis(self, data):
        tool = data['tool']
        spec = next((s for s in instruments.catalog() if s['id']==tool), None)
        if not spec:
            raise ValueError('Unknown analysis')
        src = self.source(data['source'])
        params = data.get('params',{})
        if not isinstance(params,dict):
            raise ValueError('Expected instrument parameters')
        j = self._new('analysis',spec['label'],tool=tool,source=str(src),params=params)
        return self._enqueue([j])

    def source_tool(self, data):
        from .upstream import resolve
        entry, file = resolve(data['tool'])
        if data['tool'] != entry['file'] or entry.get('syntax_error') or file.suffix.lower() not in {'.py','.sh','.r','.jl','.pl','.js'}:
            raise ValueError('Select an executable, exact catalog ID')
        args = data.get('arguments', [])
        bindings = data.get('bindings', {})
        if not isinstance(args,list) or len(args)>160 or not isinstance(bindings,dict) or len(bindings)>40:
            raise ValueError('Expected a JSON argument array and a JSON path-binding object')
        def checked(value):
            if not isinstance(value,str) or len(value)>8192 or '\x00' in value:
                raise ValueError('Each argument must be a short string')
            if value.startswith(('/', '~/')):
                return str(self.source(value))
            if '..' in Path(value).parts:
                raise ValueError('Supply an absolute registered input or a path relative to the new result folder')
            return value
        selected=[]
        for value in args:
            if isinstance(value,str) and value.startswith('--') and '=' in value:
                flag,arg=value.split('=',1)
                selected.append(flag+'='+checked(arg))
            else:
                selected.append(checked(value))
        mapped=[]
        for old,value in bindings.items():
            if old not in entry.get('path_bindings',[]):
                raise ValueError('The historical path is not a listed literal: '+str(old))
            mapped.extend(['--map',old+'='+checked(value)])
        job=self._new('analysis','Original · '+file.name,tool='source-tool',
                      source=entry['file'],params={'arguments':selected,'bindings':mapped})
        return self._enqueue([job])

    def experiment(self, data):
        model = self._model()
        seeds,arms = data['seeds'], data['arms']
        if not isinstance(seeds,list) or not isinstance(arms,list) or not seeds or not 1<=len(arms)<=8 or len(arms)*len(seeds)>32:
            raise ValueError("Choose 1–8 conditions and at most 32 runs")
        if any(type(s)!=int or s<0 for s in seeds) or len(set(seeds))!=len(seeds):
            raise ValueError("Choose distinct nonnegative integer seeds")
        group, label = uid(), title(data.get('label',''),'Experiment')
        jobs=[]
        for seed in seeds:
            batch=[]
            for i,arm in enumerate(arms):
                params=model.validate({**data.get('params',{}),'seed':seed,'paused':False,'schedule':arm.get('schedule',[])})
                name=title(arm['label'],f'Condition {i+1}')
                if any(j['arm']==name for j in batch):
                    raise ValueError("Condition names must be distinct")
                j=self._new('run',f"{name} · {seed}",params=params,experiment=group,group_label=label,arm=name)
                if batch:
                    j['depends']=[batch[0]['id']]
                    j['birth']=str(self._work(batch[0]['id'])/'run'/'germ.json')
                batch.append(j)
            jobs.extend(batch)
            if data.get('compare'):
                a=batch[0]
                for b in batch[1:]:
                    jobs.append(self._new('analysis',f"{b['arm']} − {a['arm']} · {seed}",tool='compare',experiment=group,
                        group_label=label, depends=[a['id'],b['id']], source=str(self._work(a['id'])/'run'),
                        params=dict(other=str(self._work(b['id'])/'run'),only='ticks')))
        return self._enqueue(jobs)

    def _snapshot(self, job, detail=False):
        j = job.copy()
        folder=self._work(j['id'])
        j['folder']=str(folder)
        if not detail:
            j.pop("params",None)
        if j['kind']=='run':
            j['run']=str(folder/'run')
            j['ticks']=job.get('params',{}).get('ticks')
            if j['state'] in {'running','stopping'} or detail:
                j['live']=json_file(folder/'status.json')
                if j['live'].get('state')=='paused' and j['state']=='running':
                    j['state']='paused'
        return j

    def status(self):
        with self.guard:
            return dict(workspace=str(self.root),runtime=str(self.runtime) if self.runtime else None,
                hdf5=bool(find_spec('h5py')),free=shutil.disk_usage(self.root).free,
                active=self.current, jobs=[self._snapshot(j) for j in reversed(list(self.records.values()))])

    def detail(self,jid):
        with self.guard:
            j=self._snapshot(self.records[jid],True)
        d=self._work(jid)
        j['stdout']=tail(d/'stdout.txt',7000)
        j['stderr']=tail(d/'stderr.txt',4000)
        j['files']=[]
        if j['kind']=='analysis' and j['state'] in _TERMINAL and d.is_dir():
            for p in sorted(d.rglob('*')):
                if regular(p) and p.resolve().is_relative_to(d):
                    j['files'].append(dict(name=p.relative_to(d).as_posix(),size=p.stat().st_size))
        return j

    def sample(self,jid,cursor):
        j=self.records[jid]
        if j['kind']!='run':
            raise ValueError('Choose a model run')
        d=self._work(jid)
        chat,pos=journal(d/'chat.jsonl',int(cursor))
        signals,_=journal(d/'telemetry.jsonl',-1,240)
        return dict(chat=chat,cursor=pos,signals=signals,status=json_file(d/'status.json'))

    def artifact(self,jid,name):
        if self.records[jid]['kind']!='analysis':
            raise ValueError("Choose an analysis job")
        root=self._work(jid)
        p=(root/name).resolve(strict=True)
        if not p.is_relative_to(root) or not regular(p):
            raise ValueError("Unknown result")
        return p

    def control(self,data):
        with self.guard:
            jid,op=data['id'],data['op']
            j=self.records[jid]
            if op=='cancel' and j['state']=='queued':
                j.update(state='cancelled',ended=utc())
                self._persist(j)
                return {}
            if self.current!=jid or not self.process or self.process.poll() is not None:
                raise ValueError('This process is not active')
            if j['state']=='stopping':
                if op=='stop':
                    return dict(queued=True)
                raise ValueError('This process is stopping')
            if j['kind']=='analysis':
                if op!='stop':
                    raise ValueError('Only Stop is available for a running analysis')
                self.process.terminate()
            else:
                if op not in {'pause','resume','stop','text'}:
                    raise ValueError('Invalid run control')
                msg={'op':op}
                if op=='text':
                    if j.get('experiment'):
                        raise ValueError('Scheduled experiments use only their planned inputs')
                    value=data.get('text')
                    if not isinstance(value,str) or not value or len(value.encode())>65536:
                        raise ValueError('Enter 1–65,536 UTF-8 bytes')
                    msg['text']=value
                if op=='stop':
                    self._priority(msg)
                else:
                    try:
                        self.inbox.put_nowait(msg)
                    except Full:
                        raise ValueError('The live input queue is full. Wait before sending more.') from None
            if op=='stop':
                j['state']='stopping'
            return dict(queued=True)

    def _priority(self, msg):
        """Stop and exit must not wait behind undelivered text after a pipe closes."""
        # All producers run under self.guard. The sender can only remove items.
        try:
            while True:
                self.inbox.get_nowait()
        except Empty:
            self.inbox.put_nowait(msg)

    @staticmethod
    def _send(process,inbox):
        try:
            while (msg:=inbox.get()) is not None:
                process.stdin.write((json.dumps(msg,ensure_ascii=False)+'\n').encode())
                process.stdin.flush()
        except (BrokenPipeError,ValueError,OSError):
            pass

    def _worker(self):
        while (jid:=self.pending.get()) is not None:
            with self.guard:
                j=self.records[jid]
                if self.closing:
                    return
                if j['state']!='queued':
                    continue
                if any(self.records[i]['state']!='completed' for i in j.get('depends',[])):
                    j.update(state='blocked',error='A required run did not complete',ended=utc())
                    self._persist(j)
                    continue
                j.update(state='running',started=utc())
                self.current=jid
            state,error='failed',None
            try:
                self._save(j)
                d=self._work(jid)
                d.mkdir(mode=0o700)
                if j['kind']=='run':
                    model=self._model()
                    argv=model.prepare(self._runtime_for(j),d,j['params'],
                        resume=self.source(j['resume']) if j.get('resume') else None,
                        birth=self.source(j['birth']) if j.get('birth') else None)
                elif j['tool']=='source-tool':
                    argv=[sys.executable,'-B','-m','mirum_analysis','source','run',j['source'],
                          '--work',str(d/'original-tool-results'),*j['params']['bindings']]
                    if self.allow_unisolated_source_tools:
                        argv.append('--allow-unisolated')
                    argv.extend(['--',*j['params']['arguments']])
                else:
                    argv=instruments.command(j['tool'],self.source(j['source']),j['params'],d,self.source)
                env=os.environ.copy()
                search=[str(PACKAGE.parent)]+[str(Path(x).resolve()) for x in env.get('PYTHONPATH','').split(os.pathsep) if x]
                env.update(PYTHONPATH=os.pathsep.join(search),PYTHONSAFEPATH='1',PYTHONDONTWRITEBYTECODE='1',
                           PYTHONHASHSEED='0',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
                stdout = nullcontext(subprocess.DEVNULL) if j['kind']=='run' else (d/'stdout.txt').open('xb')
                with stdout as out, (d/'stderr.txt').open('xb') as err:
                    with self.guard:
                        if self.closing:
                            raise RuntimeError('Dashboard shutting down')
                        proc=self.process=subprocess.Popen(argv,cwd=d,env=env,stdin=subprocess.PIPE if j['kind']=='run' and not j.get('nexus') else subprocess.DEVNULL,stdout=out,stderr=err)
                        if proc.stdin:
                            self.inbox=Queue(maxsize=64)
                            threading.Thread(target=self._send,args=(proc,self.inbox),daemon=True).start()
                    code=proc.wait()
                    if proc.stdin:
                        with self.guard:
                            self._priority(None)
                        try:
                            proc.stdin.close()
                        except BrokenPipeError:
                            pass
                live=json_file(d/'status.json')
                if (j['state']=='stopping' or live.get('state')=='stopped') and (code==0 or not j.get('nexus')):
                    state='stopped'
                elif code==0:
                    state='completed'
                else:
                    error=live.get("error") or tail(d/'stderr.txt',1400).strip() or f"Exit code {code}"
                if live:
                    j['final_tick']=live.get('next_tick')
            except Exception as e:
                error=str(e) or type(e).__name__
            with self.guard:
                self.process=self.current=self.inbox=None
                j.update(state=state,error=error,ended=utc())
                self._persist(j)

    def close(self):
        with self.guard:
            self.closing=True
            for j in self.records.values():
                if j['state']=='queued':
                    j.update(state='cancelled',ended=utc(),error="Dashboard closed before start")
                    self._persist(j)
            proc = self.process
            if proc and proc.poll() is None:
                try:
                    self.control(dict(id=self.current,op='stop'))
                except (ValueError, ProcessLookupError):
                    pass  # The process may already have finished after poll().
            self.pending.put(None)
        if proc and self.current and self.records[self.current].get("nexus") and self.records[self.current]["kind"]=="run":
            self.thread.join()  # let the last atomic save and journal drain finish
        self.thread.join(12)
        if proc and proc.poll() is None:
            proc.terminate()
            self.thread.join(4)
        if proc and proc.poll() is None:
            proc.kill()
        # Do not allow another dashboard to take ownership during final writes.
        self.thread.join()
        self.lock_file.close()

