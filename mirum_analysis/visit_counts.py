"""Read native journals without changing them. Separate hop-zero from physical arrivals."""
import csv, hashlib, io, json, math
from pathlib import Path
from . import nexus_paths as paths_io
from collections import Counter
import numpy as np
from scipy.signal import welch
from .capture import rows,require

def entropy(visits):
    c=Counter(visits);n=len(visits)
    return math.log(n)-sum(x*math.log(x) for x in c.values())/n if n else 0.

def summarize(obs):
    visits=[r['node'] for r in obs]
    arrived=[r['node'] for r in obs if r['hop']>0]
    launched=[r['node'] for r in obs if r['hop']==0]
    return dict(observations=len(visits),launches=len(launched),arrivals=len(arrived),
                sites=len(set(visits)),arrival_sites=len(set(arrived)),native_entropy=entropy(visits),
                arrival_entropy=entropy(arrived),launch_entropy=entropy(launched),
                arrival_collisions=math.log(max(1,len(arrived)))-entropy(arrived))

def gather(root):
    sess,=paths_io.sessions(Path(root))
    ledger={};events={}
    for _,_,_,r in rows(sess,'events',ledger):
        if r['msg']=='tick':
            require(r['tick'] not in events,'duplicate tick')
            events[r['tick']]={k:r[k] for k in ('vt_entropy','vt_coverage','vt_visits','vt_edges','vt_walkers','active_edges_pre','active_edges','pulse_spikes','sie_v2_valence_01','firing_var','connectome_entropy')}
    N=json.loads(paths_io.one(Path(root), 'germ.json').read_text())['initial_configuration']['N']
    path=[];obs_by_tick=[]
    for _,_,_,r in rows(sess,'pulses',ledger):
        t=r['tick'];require(t==len(path),'requires consecutive recording from birth')
        obs=r['observations'];e=events[t];d=summarize(obs)
        require(d['observations']==e['vt_visits'] and d['launches']==e['vt_walkers'] and d['arrivals']==e['vt_edges'],t)
        require(abs(d['native_entropy']-e['vt_entropy'])<1e-10 and d['sites']/N==e['vt_coverage'],t)
        d['arrival_coverage']=d['arrival_sites']/N
        path.append(dict(tick=t,**d,**e))
        obs_by_tick.append([(o['surface'],o['hop'],o['node']) for o in obs if o['hop']>0])
    require(len(path)==len(events),'missing pulse or event row')
    return path,obs_by_tick,ledger

def slope(y):
    f,p=welch(y,nperseg=min(len(y),1024));mask=(f>=.005)&(f<=.15)&(p>0)
    if mask.sum()<10:raise ValueError('too few positive frequencies')
    return float(-np.polyfit(np.log10(f[mask]),np.log10(p[mask]),1)[0])

def shuffle_control(ticks,seed=0,draws=99):
    """Keep each tick's exact (surface,hop) counts and pooled node counts per stratum."""
    groups={}
    for i,observations in enumerate(ticks):
        for s,h,n in observations:
            ts,nodes=groups.setdefault((s,h),([],[]));ts.append(i);nodes.append(n)
    if not groups: raise ValueError('no arrivals')
    N=max(max(x[1]) for x in groups.values())+1
    rng=np.random.default_rng(seed);size=len(ticks)
    tot=np.array([len(v) for v in ticks],float)
    def calc(shuffle):
        ids=np.concatenate([np.asarray(t)*N+(rng.permutation(n) if shuffle else np.asarray(n)) for t,n in groups.values()])
        idx,c=np.unique(ids,return_counts=True)
        return np.log(tot.clip(min=1))-np.bincount(idx//N,weights=c*np.log(c),minlength=size)/tot.clip(min=1)
    actual=calc(False);beta=slope(actual)
    dist=[];loss=[]
    log_count=np.log(tot.clip(min=1)); loss_obs=slope(log_count-actual)
    for _ in range(draws):
        perm=calc(True);dist.append(slope(perm));loss.append(slope(log_count-perm))
    dist=np.array(dist);loss=np.array(loss)
    return dict(shuffles=draws,seed=seed,arrival_beta=beta,
      concentration_beta=loss_obs,concentration_p_ge=(1+int(sum(loss>=loss_obs)))/(draws+1),
      concentration_null_q025_q50_q975=np.quantile(loss,[.025,.5,.975]).tolist(),
      concentration_null=loss.tolist(),conditional_p_ge=(1+int(sum(dist>=beta)))/(draws+1),
      shuffled_beta_q025_q50_q975=np.quantile(dist,[.025,.5,.975]).tolist(),shuffled_betas=dist.tolist())

def analyze(root,out,start=0,end=None,*,seed=0,draws=99):
    from .provenance import output_path
    out = output_path(out)
    require(not out.is_relative_to(Path(root).resolve()), 'Choose output outside the recording')
    path,arrivals,ledger=gather(root)
    if end is None:end=len(path)
    require(draws>0 and seed>=0,"invalid shuffle parameters")
    require(0<=start<end<=len(path),'invalid window')
    x={k:np.array([r[k] for r in path[start:end]]) for k in path[0]}
    report=dict(start=start,end_exclusive=end,validated_ticks=len(path),inputs=ledger,
        **shuffle_control(arrivals[start:end],seed,draws),arrival_empty=int(sum(x['arrivals']==0)),
        mean_arrivals=float(np.mean(x['arrivals'])),mean_launches=float(np.mean(x['launches'])),
        arrival_log_count_correlation=float(np.corrcoef(x['arrival_entropy'],np.log(x['arrivals'].clip(min=1)))[0,1]),
        mean_arrival_coverage=float(np.mean(x['arrival_coverage'])),
        mean_native_coverage=float(np.mean(x['vt_coverage'])),native_beta=slope(x['vt_entropy']),
        collision_beta=slope(x['arrival_collisions']),count_beta=slope(np.log(x['arrivals'].clip(min=1))))
    require(abs(slope(x['arrival_entropy'])-report['arrival_beta'])<1e-10,'entropy implementation mismatch')
    from .provenance import fresh
    with fresh(out) as stage:
        with (stage/'traffic.csv').open('w', newline='') as f:
            w=csv.DictWriter(f,fieldnames=path[0]);w.writeheader();w.writerows(path)
        (stage/'result.json').write_text(json.dumps(report,allow_nan=False,indent=2)+'\n')
    return report
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run');p.add_argument('out');p.add_argument('--start',type=int,default=0);p.add_argument('--end',type=int)
    p.add_argument('--seed',type=int,default=0);p.add_argument('--draws',type=int,default=99)
    a=p.parse_args();m=analyze(a.run,a.out,a.start,a.end,seed=a.seed,draws=a.draws)
    print({k:v for k,v in m.items() if k not in ['inputs','shuffled_betas','concentration_null']})
