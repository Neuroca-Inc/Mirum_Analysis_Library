"""Local controller for the native client. No network listener or shell commands."""
from __future__ import annotations
import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
from . import __version__, instruments, upstream
from .studio_jobs import Workspace, uid, title, utc, json_file, _TERMINAL, regular, tail
from .nexus_workspace import WorkspaceIndex

BASE = Path(__file__).resolve().parents[1]


def compact(value, maxchars=300):
    if isinstance(value, str) and len(value)>maxchars:
        return value[:maxchars]+'…'
    return value


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')


class Nexus(Workspace):
    """One owner of the workspace. Only the launch subprocess loads the model."""
    def __init__(self, path, runtime=None, inputs=(), *, register=None, branches=(), **kw):
        self.track_errors = {}
        self.tracker_lock = threading.RLock()
        self.branches = {}
        self.index = None
        super().__init__(path,runtime,inputs,**kw)
        try:
            for folder in ([self.runtime] if self.runtime else [])+list(branches):
                folder=Path(folder).expanduser().resolve(strict=True)
                if not (folder/'vdm_rt'/'nexus.py').is_file() or self.root.is_relative_to(folder):
                    raise ValueError("Choose a trusted runtime root outside the workspace")
                self.branches[str(folder)] = folder
            self.runtime = next(iter(self.branches.values()),None)
            self.index=WorkspaceIndex(self.root, list(self.roots.values())[1:])
            if register:
                self.index.import_csv(Path(register).expanduser().resolve(strict=True))
            self.index.refresh()
            for job in self.records.values():
                if job.get('nexus') and job['state'] in _TERMINAL and not job.get('registered'):
                    self.track(job)
        except BaseException:
            super().close()
            raise

    def _model(self):
        if self.runtime is None:
            raise ValueError('Start Nexus with --runtime /path/to/Mirum')
        from . import nexus_driver
        return nexus_driver

    def _runtime_for(self,j):
        return self.branches[j['runtime']]

    def _enqueue(self,jobs):
        for job in jobs:
            job['nexus']=True
            if job['kind']=='run':
                job.setdefault('runtime',str(self.runtime))
                if job['runtime'] not in self.branches:
                    raise ValueError("Select one of the configured runtimes")
        return super()._enqueue(jobs)

    def _persist(self, job):
        super()._persist(job)
        if self.index and job.get('nexus') and job['state'] in _TERMINAL:
            self.track(job)

    def track(self,j):
        with self.tracker_lock:
            try:
                sources=[Path(j[k]) for k in ('source','birth','resume') if j.get(k) and j.get('tool')!='source-tool']
                if j['kind']=='analysis' and j['params'].get('other'):
                    sources.append(Path(j['params']['other']))
                meta=dict(j.get('metadata',{}))
                if j.get('experiment'):
                    meta.update({'Experiment ID':j['experiment'],'Experiment':j['group_label']})
                elif j['kind']=='analysis':
                    for parent in reversed(list(self.records.values())):
                        if parent['kind']=='run' and any(p.is_relative_to(self._work(parent['id'])/'run') for p in sources):
                            meta.setdefault('Experiment ID',parent.get('experiment') or parent['id'])
                            meta.setdefault('Experiment',parent.get('group_label') or parent['label'])
                            break
                tracked=self.index.track(dict(j,status=j['state']),self._work(j['id']),sources=sources,metadata=meta)
                j['register_id']=tracked['Experiment ID']
                j['registered']=True
                super()._persist(j)
                self.track_errors.pop(j['id'],None)
            except Exception as e:
                self.track_errors[j['id']]=str(e)

    def run(self,data):
        p=self._model().validate(data.get('params',{}))
        paths={k:str(self.source(data[k])) if data.get(k) else None for k in ('birth','resume')}
        if all(paths.values()):
            raise ValueError('Choose a birth or a continuation')
        for j in list(self.records.values()):
            if j['kind']=='run' and j['state'] not in _TERMINAL:
                for path in paths.values():
                    if path and Path(path).is_relative_to(self._work(j['id'])/'run'):
                        raise ValueError('Wait for the source to close')
        job=self._new('run',data.get('label') or p['name'],params=p,
                      runtime=data.get('runtime') or str(self.runtime),metadata=data.get('metadata',{}),**paths)
        return self._enqueue([job])

    def experiment(self,data):
        model=self._model()
        seeds,arms=data['seeds'],data['arms']
        if not seeds or not 1<=len(arms)<=8 or len(seeds)*len(arms)>32:
            raise ValueError('Use 1–8 conditions and up to 32 total runs')
        if any(type(s)!=int or s<0 for s in seeds) or len(set(seeds))!=len(seeds):
            raise ValueError('Seeds must be distinct nonnegative integers')
        group=uid()
        jobs=[]
        common=dict(experiment=group,group_label=title(data.get('label',''),'Experiment'))
        for seed in seeds:
            batch=[]
            births={}
            for i,arm in enumerate(arms):
                params=model.validate({**data.get('params',{}),**arm.get('settings',{}),
                    'seed':seed,'interactive':False,'paused':False,'schedule':arm.get('schedule',[])})
                label=title(arm['label'],f'Condition {i+1}')
                if any(j['arm']==label for j in batch):
                    raise ValueError('Use unique condition names')
                runtime=arm.get('runtime') or data.get('runtime') or str(self.runtime)
                meta={**data.get('metadata',{}),'Condition':label}
                if not meta.get('Control'): meta['Control']=arms[0]['label']
                j=self._new('run',f'{label} · {seed}',params=params,runtime=runtime,arm=label,metadata=meta,**common)
                identity=(runtime,)+tuple(params[k] for k in ('name','surname','seed','neurons','k','walkers','hops'))
                if identity in births:
                    parent=births[identity]
                    j.update(depends=[parent],birth=str(self._work(parent)/'run'))
                else:
                    births[identity]=j['id']
                batch.append(j)
            jobs.extend(batch)
            if data.get('compare'):
                a=batch[0]
                for b in batch[1:]:
                    jobs.append(self._new('analysis',f"{b['arm']} vs {a['arm']} · {seed}",tool='compare',
                        depends=[a['id'],b['id']],source=str(self._work(a['id'])/'run'),
                        params=dict(other=str(self._work(b['id'])/'run'),only='ticks'),metadata=b['metadata'],**common))
        return self._enqueue(jobs)

    def control(self,data):
        with self.guard:
            j=self.records[data['id']]
            if j['kind']!='run' or data['op']=='cancel':
                return super().control(data)
            if self.current!=j['id'] or not self.process or self.process.poll() is not None:
                raise ValueError('Run is inactive')
            op=data['op']
            if op not in {'text','pause','resume','stop'}:
                raise ValueError('Invalid command')
            if j['state']=='stopping':
                if op=='stop': return {}
                raise ValueError('The boundary is closing')
            msg={'op':op}
            if op=='text':
                if j.get('experiment'): raise ValueError('This run uses scheduled input')
                msg['text']=data['text']
            from .nexus_ring import send
            live=json_file(self._work(j['id'])/'status.json')
            try:
                if not live.get('directory'):
                    raise ValueError('Preparing the run. Retry after startup.')
                if send(Path(live['directory']),msg) is False:
                    raise ValueError('The channel is full')
            except Exception:
                if op!='stop': raise
                self.process.terminate()
            if op=='stop': j['state']='stopping'
            return {'queued':True}

    def summary(self,offset=0,query=''):
        with self.guard:
            matches=[j for j in reversed(self.records.values()) if not query or
                     query.casefold() in (j['label']+' '+j['id']+' '+j['state']).casefold()]
            active=self._snapshot(self.records[self.current]) if self.current else {}
            return dict(free=shutil.disk_usage(self.root).free,active=active,queued=self.pending.qsize(),
                        jobs=[self._snapshot(j) for j in matches[offset:offset+40]],
                        offset=offset,total=len(matches),tracking=dict(self.track_errors))

    def preview(self,path,x='',y='',width=950,offset=0):
        p=self.resolve(path)
        if p.is_dir():
            for f in ('result.json','stdout.txt','report.html'):
                if regular(p/f):
                    p=p/f
                    break
            else: return self.browse(str(p))
        if p.suffix.lower() in ('.h5','.hdf5'):
            import h5py
            vals={}
            with h5py.File(p,'r') as h:
                def visit(k,v):
                    if len(vals)>=300: return True
                    vals[k]=str(v.shape)+' '+str(v.dtype) if hasattr(v,'shape') else 'group'
                h.visititems(visit)
                return dict(path=str(p),text=json.dumps({'attributes':{k:str(v) for k,v in h.attrs.items()},'tree':vals},indent=2))
        if p.suffix.lower() not in ('.csv','.tsv'):
            if p.suffix.lower() in ('.htm','.html'):
                return dict(path=str(p),text='Open the interactive report in your local browser. Select an accompanying table to plot it here.')
            with p.open('rb') as f:
                f.seek(offset)
                buf=f.read(65536)
                return dict(path=str(p),text=buf.decode('utf8','replace').replace('\0',' '),offset=offset,size=p.stat().st_size)
        width=min(4096,max(64,int(width)))
        def rows():
            with p.open(encoding='utf-8-sig',errors='replace',newline='') as f:
                table = csv.DictReader(f,delimiter='\t' if p.suffix.lower()=='.tsv' else ',')
                if len(set(table.fieldnames or ()))!=len(table.fieldnames or ()): raise ValueError('Duplicate table headings')
                yield from table
        sample=[]
        lo=math.inf
        hi=-math.inf
        n=0
        fields=[]
        def number(s):
            try: return math.isfinite(float(s))
            except (TypeError,ValueError): return False
        for n,row in enumerate(rows(),1):
            if None in row: raise ValueError(f'Extra values on data row {n}. Check the CSV delimiter and quoting.')
            if n==1:
                fields=list(row)[:128]
                nums=[k for k in fields if number(row[k])]
                x=x or next((k for k in ('tick','t','time','ts') if k in nums),'#')
                y=y or next((k for k in nums if k!=x),'')
            if offset<n<=offset+50:
                sample.append([compact(row.get(k),140) for k in fields[:40]])
            a=n if x=='#' else row.get(x)
            if number(a) and number(row.get(y)):
                lo=min(lo,float(a));hi=max(hi,float(a))
        buckets={}
        if hi>=lo:
            for i,row in enumerate(rows(),1):
                a=i if x=='#' else row.get(x)
                if not number(a) or not number(row.get(y)): continue
                pt=(float(a),float(row[y]))
                b=int((pt[0]-lo)/max(hi-lo,1e-300)*(width-1))
                mi,ma=buckets.get(b,(pt,pt))
                buckets[b]=(min(mi,pt,key=lambda v:v[1]),max(ma,pt,key=lambda v:v[1]))
        points=[list(pt) for b in sorted(buckets) for pt in sorted(set(buckets[b]))]
        return dict(path=str(p),fields=fields,x=x,y=y,points=points,rows=sample,total=n,offset=offset)

    def dispatch(self,m):
        op=m['action']
        if op=='init':
            return dict(workspace=str(self.root),runtimes=list(self.branches),tools=instruments.catalog(),
                        charts=str(BASE/'charts.html'),version=__version__,inputs=[str(p) for p in self.roots.values()])
        if op=='status': return self.summary(m.get('offset',0),m.get('query',''))
        if op=='browse': return self.browse(m.get('path',''))
        if op=='transcript':
            from .nexus_paths import one
            key=m['id']
            folder=self._work(key)
            path=one(folder/'run','chat.jsonl') if (folder/'run').is_dir() else None
            if path is None or not regular(path): path=folder/'chat.jsonl'
            start=max(0,int(m.get('offset',0)))
            rows=[]
            n=0
            if regular(path):
                with path.open('rb') as f:
                    for line in f:
                        if not line.endswith(b'\n'): break
                        if start<=n<start+50: rows.append(json.loads(line))
                        n+=1
            return dict(id=key,offset=start,total=n,rows=rows)
        if op=='detail': return self.detail(m['id'])
        if op=='run': return self.run(m)
        if op=='analysis': return self.analysis(m)
        if op=='control': return self.control(m)
        if op=='experiment': return self.experiment(m)
        if op=='source_tool': return self.source_tool(m)
        if op=='sources':
            q=m.get('query','').casefold();start=m.get('offset',0)
            rows=[e for e in upstream.catalog()['files'] if q in e['file'].casefold()]
            return dict(items=rows[start:start+40],offset=start,total=len(rows))
        if op=='source_read':
            row,p=upstream.resolve(m['tool'])
            with p.open('rb') as f:
                return dict(info=row,text=f.read(65536).decode('utf8','replace'))
        if op=='preview':
            return self.preview(m['path'],m.get('x',''),m.get('y',''),m.get('width',950),m.get('offset',0))
        if op=='load_plan':
            return json_file(self.source(m['path']),limit=12*1024*1024)
        if op=='save_plan':
            folder=self.root/'plans';folder.mkdir(exist_ok=True)
            if folder.is_symlink(): raise ValueError('Linked plans directory')
            p=folder/('experiment_'+stamp()+'.json')
            with p.open('x',encoding='utf8') as f: json.dump(m['plan'],f,indent=2,ensure_ascii=False)
            return dict(path=str(p))
        if op=='create':
            folder=self.root/'germs'
            if folder.is_symlink(): raise ValueError('Linked Germ directory')
            p=self._model().create_germ(self.branches[m['runtime']],folder/uid(),m['params'],spawn=m.get('spawn',False))
            self.index.refresh()
            return dict(path=str(p))
        if op=='refresh':
            for i in list(self.track_errors): self.track(self.records[i])
            self.index.refresh()
            return {}
        if op=='import':
            f=Path(m['path']).expanduser()
            return self.index.import_csv((self.root/f).resolve(strict=True))
        if op=='export':
            p=self.root/('Mirum_Experiment_Register_'+stamp()+'.csv')
            self.index.export_csv(p)
            return dict(path=str(p))
        if op=='search':
            return self.index.search(**m['filters'])
        if op=='row': return self.index.detail(m['id'])
        if op=='edit': return self.index.edit(m['id'],m['changes'])
        if op=='germs': return self.index.germs(**m['filters'])
        if op=='germ': return self.index.germ(m['id'],offset=m.get('offset',0))
        if op=='open':
            url=m['path']
            if url==str(BASE/'charts.html') or re.match(r'^https://chatgpt\.com/library\?',url):
                target=url
            else:
                p=self.resolve(url)
                if p.is_file() and p.suffix.lower() not in {'.html','.htm','.pdf','.png','.csv','.md','.txt','.json'}:
                    raise ValueError('Open this file through the containing directory')
                target=str(p)
            subprocess.Popen(['xdg-open',target],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            return {}
        raise ValueError('Unknown command')


def serve(ws, client):
    """Request/reply over inherited pipes. The UI never waits on an analysis."""
    try:
        for line in client.stdout:
            tag=''
            try:
                q=json.loads(line)
                tag=q['action']
                result=ws.dispatch(q)
                reply=json.dumps({'action':tag,'data':result},default=str,allow_nan=False)
            except Exception as exc:
                reply=json.dumps({'action':tag,'error':str(exc) or type(exc).__name__})
            client.stdin.write((reply+'\n').encode())
            client.stdin.flush()
    except BrokenPipeError:
        pass
    finally:
        client.stdin.close()
        client.stdout.close()
