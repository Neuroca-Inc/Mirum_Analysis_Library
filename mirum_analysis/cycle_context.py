"""Separate whole observed cycles by text presence. Never bridge a telemetry hole."""
from pathlib import Path
import numpy as np,pandas as pd,json,argparse
from .rhythm import spans
FIELDS=['firing_var','sie_v2_valence_01','active_synapses','connectome_entropy','vt_entropy']
def split(seconds,valid,period=50.,offset=0.):
    # Require observed samples bracketing both cycle boundaries in one intact interval.
    for start,stop in zip(*spans(valid)):
        ts=seconds[start:stop]
        if not (np.diff(ts)>0).all(): raise ValueError('timestamps must increase')
        for k in range(int(np.ceil((ts[0]-offset)/period)),int(np.floor((ts[-1]-offset)/period))):
            a,b=start+np.searchsorted(ts,offset+period*np.array([k,k+1]))
            yield int(k),int(a),int(b)
def compute(r,offset,period=50.,fields=None):
    if 't' not in r and 'tick' in r:r=r.rename(columns={'tick':'t'})
    if len(r)<2 or not np.all(np.diff(r.t)==1):raise ValueError('retain absent rows')
    if not np.isfinite([period,offset]).all() or period<=0:raise ValueError('invalid period or offset')
    fields=fields or [f for f in FIELDS if f in r]
    if not fields:raise ValueError('select signal columns')
    if not np.isfinite(r.ts.iloc[0]):raise ValueError('first timestamp missing')
    t=r.ts.values-r.ts.iloc[0];x=r[fields].values;text=r.ute_text_count.values
    good=np.isfinite(t)&np.isfinite(x).all(axis=1)&np.isfinite(text)
    rows=[]
    for k,i,j in split(t,good,period=period,offset=offset):
        theta=2*np.pi/period*t[i:j]
        arr=np.column_stack([np.ones(len(theta)),np.sin(theta),np.cos(theta)])
        y=x[i:j];coef,_,rank,_=np.linalg.lstsq(arr,y,rcond=None)
        if rank!=3 or len(theta)<4:raise ValueError('insufficient phase coverage')
        amp=np.hypot(*coef[1:]);fit=1-np.divide(np.var(y-arr@coef,axis=0),np.var(y,axis=0),out=np.full(len(fields),np.nan),where=np.var(y,axis=0)>0)
        n=int((text[i:j]>0).sum())
        kind='zero' if n==0 else ('all' if n==j-i else 'mixed')
        if i==0 and r.t.iloc[0]==0:kind='birth'
        row=dict(cycle=k,first=int(r.t.iloc[i]),last=int(r.t.iloc[j-1]),n=j-i,text_ticks=n,group=kind,offset=offset)
        for z,field in enumerate(fields):
            row[field]=amp[z];row[field+'_fit']=fit[z];row[field+'_mean']=y[:,z].mean()
        rows.append(row)
    if not rows:return {},pd.DataFrame()
    f=pd.DataFrame(rows)
    group={key:dict(count=len(s),median=s[fields].median().to_dict(),
                    minimum=s[fields].min().to_dict(),maximum=s[fields].max().to_dict()) for key,s in f.groupby('group')}
    if 'all' in group and 'zero' in group:
        group['ratio']={k:group['all']['median'][k]/group['zero']['median'][k] if group['zero']['median'][k] else None for k in fields}
    return group,f
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('table');p.add_argument('out',type=Path)
    p.add_argument('--period',type=float,required=True)
    p.add_argument('--signals',nargs='+')
    a=p.parse_args()
    r=pd.read_csv(a.table,float_precision='round_trip',low_memory=False);detail=[];result={}
    for offset in np.arange(4)*a.period/4:
        data,df=compute(r,offset,a.period,a.signals);detail.append(df);result[str(offset)]=data
    if all(df.empty for df in detail):raise ValueError('no complete cycles')
    from .provenance import output_path
    a.out = output_path(a.out)
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/'result.json').write_text(json.dumps(result,allow_nan=False,indent=2)+'\n')
    pd.concat(detail).to_csv(a.out/'cycles.csv',index=False)
if __name__=='__main__':main()
