"""Read-only capture check for one closed, full-journal Mirum rc.2 session."""
import argparse, collections, hashlib, io, json, math
from pathlib import Path
if __package__:
    from . import nexus_paths as paths_io
else:
    import nexus_paths as paths_io

def require(cond,msg):
    if not cond: raise ValueError(str(msg))

def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def rows(session,stream,ledger):
    parts=sorted(p for p in (session/'archived').glob('*') if p.is_dir())+[session]
    for folder in parts:
        matches=paths_io.streams(folder, stream)
        if not matches and folder!=session:continue
        require(len(matches)==1,(folder,stream,'expected one journal part'))
        p=matches[0]; key=str(p.relative_to(session.parent))
        digest=sha(p)
        if p.suffix=='.zst':
            import zstandard
            f=io.BufferedReader(zstandard.open(p,'rb'))
        elif p.suffix=='.gz':
            import gzip
            f=gzip.open(p,'rb')
        else:f=p.open('rb')
        h=hashlib.sha256();size=count=0
        with f:
            for i,line in enumerate(f,1):
                h.update(line);size+=len(line);count+=1
                yield key,i,line,json.loads(line)
        require(digest==sha(p),f'{key} changed while reading')
        ledger[key]=dict(bytes=p.stat().st_size,sha256=digest,original_bytes=size,
                         original_sha256=h.hexdigest(),rows=count)

def check(rows_by_kind):
    kinds=('release_event','witness_event','utd_actuation','keyboard_output_event','reafference_pair')
    base=rows_by_kind.get(kinds[2],{})
    for kind in kinds:
        require(rows_by_kind.get(kind,{}).keys()==base.keys(),f'Unmatched {kind} motor_trace_id')
    def stable(a):
        return {k:v for k,v in a.items() if k not in {'wall_time_s','ts','run_elapsed_s','trace_kind'}}
    for mid,a in base.items():
        for kind in kinds[:2]:
            require(stable(rows_by_kind[kind][mid])==stable(a),(kind,mid))
        pair=rows_by_kind[kinds[4]][mid]
        require(pair['tick']==a['tick'] and pair['witness']==a['witness'],mid)
        payload=rows_by_kind[kinds[3]][mid]['payload']
        require(payload==pair['output_event']['payload'] and payload['witness']==a['witness']
            and payload['trace_content_hash']==a['trace_content_hash'],mid)
    return len(base)

def inspect(root,out):
    if __package__:
        from .provenance import output_path
    else:
        from provenance import output_path
    root=Path(root).resolve(strict=True)
    out=output_path(out)
    require(not out.is_relative_to(root),'Use a separate output directory')
    sess,=paths_io.sessions(root)
    end=json.loads(paths_io.one(sess, 'end.json').read_bytes())
    start,stop=end['start'],end['next_tick']
    require(stop>start,'empty recording')
    out.mkdir(parents=True,exist_ok=False)
    ledger={}; expected=range(start,stop); counts=collections.Counter()
    tick_counts=[]; actions=collections.defaultdict(dict); keypress=0; matched=0
    for _,_,_,row in rows(sess,'events',ledger):
        if row['msg']!='tick':continue
        require(row['tick']==start+len(tick_counts) and math.isfinite(row['firing_var']),('event tick or field variance',row['tick']))
        tick_counts.append(row['pulse_spikes'])
    require(len(tick_counts)==len(expected),'truncated tick record')
    n=0
    for _,_,_,row in rows(sess,'pulses',ledger):
        require(row['tick']==start+n and n<len(expected) and len(row['spikes'])==tick_counts[n],('pulse',n))
        n+=1
    require(n==len(expected),'truncated pulse recording')
    with (out/'utd_events.jsonl').open('xb') as f,(out/'source_rows.jsonl').open('x') as ix:
        for key,i,raw,a in rows(sess,'motor_traces',ledger):
            kind=a['trace_kind']
            if kind in ('aperture_state','tick_completed'):
                require(a['tick']==start+counts[kind],(kind,a['tick']))
            counts[kind]+=1
            if kind in ('utd_actuation','release_event','witness_event','keyboard_output_event','reafference_pair'):
                block=a['payload'] if kind=='keyboard_output_event' else a
                mid=block['motor_trace_id']
                require(mid not in actions[kind],('duplicate',kind,mid))
                actions[kind][mid]=a
                if kind=='keyboard_output_event':keypress+=block['press_count']
                if kind=='utd_actuation':
                    require(a['tick'] in expected,mid)
                    f.write(raw)
                    ix.write(json.dumps(dict(source=key,line=i,sha256=hashlib.sha256(raw).hexdigest(),tick=a['tick'],motor_trace_id=mid))+'\n')
    require(counts['aperture_state']==counts['tick_completed']==n and counts['run_completed']==1,'incomplete motor clock')
    matched=check(actions)
    receipt=dict(first=start,last=stop-1,ticks=n,spikes=sum(tick_counts),firing_var=n,
        motor_rows=sum(counts.values()),trace_kinds=dict(counts),utd_linked=matched,
        presses=keypress,streams=ledger,utd_sha256=sha(out/'utd_events.jsonl'),
        line_index_sha256=sha(out/'source_rows.jsonl'),runtime=end['runtime'])
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
    return receipt

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run');p.add_argument('output')
    a=p.parse_args();r=inspect(a.run,a.output)
    print(a.run,r['ticks'],r['motor_rows'],r['utd_linked'],r['presses'])
