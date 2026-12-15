"""Read-only offline analysis of Mirum/VDM cognitive telemetry.

Historical methods reproduce the source paper's instrument definitions.
No runtime module is imported. No input file is written or mutated.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable
import gzip
import hashlib
import io
import json
import math
import warnings
import zipfile

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from scipy.signal import welch
from scipy.spatial.distance import pdist
from statsmodels.tsa.stattools import grangercausalitytests

WINDOW_N = 512
WINDOW_STRIDE = 64
PE_DIM = 5
PE_DELAY = 1
GRANGER_LAG = 5
GRANGER_ALPHA = 0.01
EPCI_N = 256
EPCI_Z = 2.0
EPCI_TEXT_THRESHOLD = 20
EPCI_MIN_SEP = 128
EPCI_BASELINE_SEED = 0
EPCI_BASELINE_MAX = 200
PLOT_MAX = 3000
REQUIRED_GRANGER = ('connectome_entropy', 'complexity_cycles', 'firing_var', 'vt_unique')
DASHBOARD_MEASURES = ('perm_entropy_norm', 'lz_fv_z0_norm', 'connectome_entropy', 'complexity_cycles', 'vt_unique', 'firing_var')
EPCI_CHANNELS = ('connectome_entropy', 'complexity_cycles', 'firing_var', 'active_synapses', 'vt_unique', 'sie_v2_reward_mean', 'sie_novelty')
PLOT_CHANNELS = ('connectome_entropy','complexity_cycles','firing_var','vt_unique','vt_visits','vt_walkers','active_edges','active_synapses','sie_v2_reward_mean','sie_novelty','sie_td_error','omega_mean','text_emissions')
ALIASES = {
    'endo_tick': ('endo_tick','tick_idx','tick','step','update_index'),
    'phase': ('phase','regime','regime_mode'),
    'connectome_entropy': ('connectome_entropy','entropy','conn_entropy'),
    'complexity_cycles': ('complexity_cycles','complexity','cycle_count'),
    'firing_var': ('firing_var','firing_variance'),
    'vt_unique': ('vt_unique','void_unique','unique_visits'),
    'vt_visits': ('vt_visits','void_visits','visits'),
    'vt_walkers': ('vt_walkers','void_walkers','total_walkers','walker_population'),
    'active_edges': ('active_edges','nnz','edge_count'),
    'active_synapses': ('active_synapses','synapse_count'),
    'sie_v2_reward_mean': ('sie_v2_reward_mean','reward_mean'),
    'sie_novelty': ('sie_novelty','novelty'),
    'sie_td_error': ('sie_td_error','td_error'),
    'omega_mean': ('omega_mean',),
    'text_emissions': ('text_emissions','text_emission_count','utd_text_count'),
    'exo_timestamp_utc': ('exo_timestamp_utc','ts','timestamp_utc'),
}


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def plain_number(value: Any) -> int | float | str | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        v = float(value)
        return v if math.isfinite(v) else None
    return str(value)


def safe_series(series: pd.Series, dec: int = 8) -> list[int | float | None]:
    v = pd.to_numeric(series, errors='coerce')
    out: list[int | float | None] = []
    for x in v.to_numpy():
        if not np.isfinite(x):
            out.append(None)
        else:
            out.append(round(float(x), dec))
    return out


def lz_complexity_binary(bits: Iterable[int]) -> int:
    """Exact LZ76-style parser used by the February 2026 reproduction script."""
    s = ''.join('1' if int(b) else '0' for b in bits)
    n = len(s)
    if n == 0:
        return 0
    i = 0
    c = 1
    l = 1
    k = 1
    k_max = 1
    while True:
        if l + k > n:
            c += 1
            break
        if s[i+k-1] == s[l+k-1]:
            k += 1
            if l+k > n:
                c += 1
                break
        else:
            if k > k_max:
                k_max = k
            i += 1
            if i == l:
                c += 1
                l += k_max
                if l >= n:
                    break
                i = 0
                k = 1
                k_max = 1
            else:
                k = 1
    return c


def lz_norm(bits: Iterable[int]) -> float:
    b = list(bits)
    n = len(b)
    return lz_complexity_binary(b) * math.log2(n) / n if n > 1 else 0.0


def permutation_entropy(x: np.ndarray, m: int = PE_DIM, delay: int = PE_DELAY) -> float | None:
    """Normalized Bandt-Pompe ordinal-pattern entropy, stable sort for tied samples."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    length = 1 + (m-1)*delay
    if x.size < length + 1:
        return None
    patterns = sliding_window_view(x, length)[:, ::delay]
    order = np.argsort(patterns, axis=1, kind='stable')
    _, counts = np.unique(order, axis=0, return_counts=True)
    p = counts / counts.sum()
    return float(-np.sum(p * np.log(p)) / math.log(math.factorial(m)))


def zscore(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    mu = np.nanmean(x)
    sd = np.nanstd(x)
    if not np.isfinite(sd) or sd <= 0:
        return np.zeros_like(x)
    return (x-mu)/sd


def normalize_schema(df: pd.DataFrame, mapping: dict[str,str] | None = None) -> pd.DataFrame:
    df = df.copy()
    mapping = mapping or {}
    rename: dict[str,str] = {}
    for canonical, possible in ALIASES.items():
        if canonical in df.columns:
            continue
        chosen = mapping.get(canonical) or next((p for p in possible if p in df.columns), None)
        if chosen and chosen in df.columns and chosen != canonical:
            rename[chosen] = canonical
    df = df.rename(columns=rename)
    if 'endo_tick' not in df:
        raise ValueError('No endogenous tick field found. Supply --mapping with an explicit endo_tick mapping.')
    df['endo_tick'] = pd.to_numeric(df['endo_tick'], errors='coerce')
    df = df.dropna(subset=['endo_tick'])
    df['endo_tick'] = df['endo_tick'].astype(np.int64)
    df = df.sort_values('endo_tick', kind='stable').drop_duplicates(subset=['endo_tick'], keep='last').reset_index(drop=True)
    for name in (*PLOT_CHANNELS, 'phase'):
        if name in df:
            df[name] = pd.to_numeric(df[name], errors='coerce')
    return df


def jsonl_rows(data: Any, max_rows: int) -> pd.DataFrame:
    """Accept explicit per-tick records, including a single `metrics` or `telemetry` nesting."""
    records = deque(maxlen=max_rows)
    for raw in data:
        if not raw.strip():
            continue
        obj = json.loads(raw)
        if not isinstance(obj, dict):
            continue
        for key in ('metrics','telemetry'):
            nested = obj.get(key)
            if isinstance(nested, dict):
                obj = {**obj, **nested}
                break
        records.append(obj)
    return pd.DataFrame(records)


def read_external(path: str | Path, max_rows: int = 32768, member: str | None = None) -> tuple[pd.DataFrame, dict]:
    """Explicit input only. Bounded-memory CSV/JSONL read; ZIP requires unambiguous target."""
    p = Path(path).expanduser().resolve(strict=True)
    if not p.is_file():
        raise ValueError('Source must name one file, not a directory.')
    ext = p.name.lower()
    meta: dict = {'source_name':p.name,'source_size_bytes':p.stat().st_size,'sha256':file_sha256(p),'input_member':member}
    if ext.endswith('.zip'):
        with zipfile.ZipFile(p) as z:
            names = [n for n in z.namelist() if not n.endswith('/') and n.lower().endswith(('.csv','.jsonl','.csv.gz','.jsonl.gz'))]
            if member:
                if member not in names:
                    raise ValueError(f'ZIP member not found: {member!r}. Available members: {names[:30]}')
                selected = member
            else:
                candidates=[]
                for name in names:
                    with z.open(name) as raw:
                        try:
                            sample = (gzip.GzipFile(fileobj=raw).read(32768) if name.endswith('.gz') else raw.read(32768)).decode('utf-8-sig','replace')
                            header = sample.splitlines()[0].strip()
                        except Exception:
                            continue
                    fields = set(header.split(','))
                    if header.startswith('{'):
                        score = 0
                    else:
                        score = sum(any(a in fields for a in ALIASES[k]) for k in REQUIRED_GRANGER)
                    candidates.append((score,name))
                candidates.sort(reverse=True)
                if not candidates or candidates[0][0] == 0:
                    raise ValueError('No scalar per-tick CSV detected in ZIP. Specify --member with an explicit telemetry file.')
                best = [n for score,n in candidates if score == candidates[0][0]]
                if len(best) != 1:
                    raise ValueError('Multiple plausible CSVs in ZIP. Specify --member: '+', '.join(best[:12]))
                selected=best[0]
            with z.open(selected) as raw:
                payload=raw.read()
        meta['input_member'] = selected
        stream=io.BytesIO(payload)
        if selected.lower().endswith('.gz'):
            stream=io.BytesIO(gzip.decompress(payload))
        if selected.lower().endswith(('.jsonl','.jsonl.gz')):
            df=jsonl_rows(io.TextIOWrapper(stream, encoding='utf-8'),max_rows)
        else:
            chunks=pd.read_csv(stream, chunksize=8192, low_memory=False)
            tail=deque(maxlen=max_rows)
            for chunk in chunks:
                for record in chunk.to_dict('records'):
                    tail.append(record)
            df=pd.DataFrame(tail)
    elif ext.endswith('.csv') or ext.endswith('.csv.gz'):
        tail=deque(maxlen=max_rows)
        for chunk in pd.read_csv(p, chunksize=8192, low_memory=False):
            for record in chunk.to_dict('records'):
                tail.append(record)
        df=pd.DataFrame(tail)
    elif ext.endswith('.jsonl') or ext.endswith('.jsonl.gz'):
        op=gzip.open if ext.endswith('.gz') else open
        with op(p,'rt', encoding='utf-8') as f:
            df=jsonl_rows(f,max_rows)
    else:
        raise ValueError('Supported inputs: CSV, CSV.GZ, JSONL, JSONL.GZ and ZIP with scalar CSV.')
    if df.empty:
        raise ValueError('Source contains no per-tick observations.')
    meta['bounded_rows_loaded'] = int(len(df))
    return df, meta


def sample_indices(values: np.ndarray, limit: int = PLOT_MAX) -> np.ndarray:
    n=len(values)
    if n <= limit:
        return np.arange(n)
    # Retain extrema within each bucket as well as the first and last observations.
    points={0,n-1}
    bins=np.linspace(0,n,max(2,limit//2 + 1),dtype=int)
    for a,b in zip(bins[:-1],bins[1:]):
        if b<=a:
            continue
        v=np.asarray(values[a:b],dtype=float)
        valid=np.flatnonzero(np.isfinite(v))
        if valid.size:
            points.add(a+int(valid[np.argmin(v[valid])]))
            points.add(a+int(valid[np.argmax(v[valid])]))
    return np.array(sorted(points),dtype=int)


def records_from_df(df: pd.DataFrame) -> list[dict]:
    return [{k:plain_number(v) for k,v in row.items()} for row in df.to_dict('records')]


def window_metrics(df: pd.DataFrame, *, historical_plane: pd.DataFrame | None = None, size: int = WINDOW_N, stride: int = WINDOW_STRIDE) -> pd.DataFrame:
    if historical_plane is not None:
        if 't' not in df:
            raise ValueError('Historical plane alignment requires legacy t.')
        legacy_to_row = {}
        for i,value in enumerate(df['t']):
            legacy_to_row.setdefault(int(value),i)
        pairs=[]
        for r in historical_plane.itertuples():
            a=legacy_to_row.get(int(r.t_start));b=legacy_to_row.get(int(r.t_end))
            if a is not None and b is not None and b>=a:
                pairs.append((a,b+1,float(r.perm_entropy_norm)))
    else:
        pairs=[(a,a+size,None) for a in range(0,max(0,len(df)-size+1),stride)]
    out=[]
    for a,b,pe in pairs:
        w=df.iloc[a:b]
        if len(w) < (128 if historical_plane is not None else size) or (w['endo_tick'].iloc[-1] - w['endo_tick'].iloc[0]) != len(w)-1:
            continue
        d={'start_tick':int(w['endo_tick'].iloc[0]),'end_tick':int(w['endo_tick'].iloc[-1]),'n':len(w)}
        if 'phase' in w and w['phase'].notna().any():
            d['regime_mode']=int(w['phase'].dropna().mode().iloc[0])
        else:
            d['regime_mode']=None
        for name in (*DASHBOARD_MEASURES[2:], 'vt_walkers','vt_visits','active_edges','sie_v2_reward_mean','sie_novelty'):
            if name in w and w[name].notna().any():
                d[name]=float(w[name].mean())
        if 'firing_var' in w and w['firing_var'].notna().all():
            fv=w['firing_var'].to_numpy(dtype=float)
            d['perm_entropy_norm']=pe if pe is not None else permutation_entropy(fv)
            d['lz_fv_z0_norm']=lz_norm((zscore(fv)>0).astype(int))
        else:
            d['perm_entropy_norm']=pe
            d['lz_fv_z0_norm']=None
        if 'vt_unique' in d and d.get('vt_walkers',0)>0:
            d['unique_per_walker']=d['vt_unique']/d['vt_walkers']
        out.append(d)
    return pd.DataFrame(out)


def granger_results(df: pd.DataFrame, historic: pd.DataFrame | None = None) -> tuple[list[dict],list[dict]]:
    if historic is not None:
        links=records_from_df(historic)
    else:
        links=[]
        if not all(k in df for k in REQUIRED_GRANGER):
            return [],[]
        regimes=[(str(int(reg)), sdf) for reg,sdf in df.groupby('phase')] if 'phase' in df and df['phase'].notna().any() else [('all',df)]
        for regime,sdf in regimes:
            valid=sdf[list(REQUIRED_GRANGER)].dropna()
            if len(valid)<max(80,15*GRANGER_LAG):
                continue
            if any(float(valid[c].std())==0 for c in REQUIRED_GRANGER):
                continue
            scaled=(valid-valid.mean())/valid.std(ddof=0)
            for cause in REQUIRED_GRANGER:
                for effect in REQUIRED_GRANGER:
                    if cause==effect:
                        continue
                    with warnings.catch_warnings():
                        warnings.simplefilter('ignore')
                        try:
                            fit=grangercausalitytests(scaled[[effect,cause]].to_numpy(), maxlag=GRANGER_LAG,verbose=False)
                            F,p,_,_=fit[GRANGER_LAG][0]['ssr_ftest']
                        except (ValueError, np.linalg.LinAlgError, ZeroDivisionError):
                            F,p=np.nan,np.nan
                    links.append({'regime':regime,'cause':cause,'effect':effect,'p_value':plain_number(p),'f_stat':plain_number(F),'significant_p<0.01': bool(p<GRANGER_ALPHA) if np.isfinite(p) else None})
    summary=[]
    for regime in sorted({str(v['regime']) for v in links}):
        subset=[r for r in links if str(r['regime'])==regime]
        tested=sum(r['p_value'] is not None for r in subset)
        significant=sum(r['p_value'] is not None and r['p_value']<GRANGER_ALPHA for r in subset)
        summary.append({'regime':regime,'density':significant/tested if tested == 12 else None,'significant':significant,'tested':tested})
    return links,summary


def epci_results(df: pd.DataFrame, *, event_column: str | None = None, max_baselines: int = EPCI_BASELINE_MAX) -> dict:
    missing=[k for k in EPCI_CHANNELS if k not in df]
    chosen=event_column or ('text_emissions' if 'text_emissions' in df else None)
    if missing or not chosen or chosen not in df:
        return {'available':False,'missing_fields':missing+([] if chosen else ['text_emissions (or --event-column)']), 'basis':chosen}
    x=df[list(EPCI_CHANNELS)].apply(pd.to_numeric,errors='coerce')
    valid=(~x.isna().any(axis=1)).to_numpy()
    v=x.to_numpy(dtype=float)
    mean=np.nanmean(v,axis=0)
    std=np.nanstd(v,axis=0)
    std[std<=0]=1.0
    z=(v-mean)/std
    ticks=df['endo_tick'].to_numpy(dtype=np.int64)
    events=(pd.to_numeric(df[chosen],errors='coerce').fillna(0).to_numpy() >= (EPCI_TEXT_THRESHOLD if chosen=='text_emissions' else 1))
    event_rows=[]
    last=-10**18
    for pos in np.flatnonzero(events):
        et=int(ticks[pos])
        if et-last >= EPCI_MIN_SEP and pos + EPCI_N <= len(df) and ticks[pos+EPCI_N-1]-et==EPCI_N-1 and valid[pos:pos+EPCI_N].all():
            event_rows.append(pos)
            last=et
    def evaluate(rows:list[int]) -> tuple[list[float],list[int]]:
        vs=[];ts=[]
        for pos in rows:
            chunk=z[pos:pos+EPCI_N]
            if len(chunk)!=EPCI_N:
                continue
            bits=(chunk>EPCI_Z).astype(np.uint8).flatten(order='C')
            vs.append(lz_norm(bits))
            ts.append(int(ticks[pos]))
        return vs,ts
    vals,evt_ticks=evaluate(event_rows)
    baseline_rows=[]
    evt_arr=np.asarray(evt_ticks,dtype=np.int64)
    for pos in range(EPCI_N, max(EPCI_N,len(df)-EPCI_N)):
        if not valid[pos:pos+EPCI_N].all():
            continue
        if ticks[pos+EPCI_N-1]-ticks[pos]!=EPCI_N-1:
            continue
        if float(df[chosen].iloc[pos])!=0:
            continue
        if evt_arr.size and np.any(np.abs(evt_arr-ticks[pos])<EPCI_N):
            continue
        baseline_rows.append(pos)
    rng=np.random.default_rng(EPCI_BASELINE_SEED)
    if baseline_rows:
        take=min(max_baselines,len(baseline_rows))
        selected=rng.choice(np.asarray(baseline_rows),size=take,replace=False).astype(int).tolist()
    else:
        selected=[]
    baselines,base_ticks=evaluate(selected)
    return {'available':bool(vals), 'basis':chosen, 'z_threshold':EPCI_Z,'window_ticks':EPCI_N,'min_separation_ticks':EPCI_MIN_SEP,'event_trigger_threshold':EPCI_TEXT_THRESHOLD if chosen=='text_emissions' else 1,
            'events':vals,'event_ticks':evt_ticks,'baselines':baselines,'baseline_ticks':base_ticks,
            'event_mean':float(np.mean(vals)) if vals else None,'baseline_mean':float(np.mean(baselines)) if baselines else None,
            'n_events':len(vals),'n_baseline':len(baselines),'calibration':'retrospective full-observation z-score (same as paper)',
            'missing_fields':[],}


def psd_summary(df:pd.DataFrame)->list[dict]:
    result=[]
    keys={'connectome_entropy':'entropy','complexity_cycles':'complexity','firing_var':'firing_var','sie_v2_reward_mean':'reward_mean','sie_novelty':'novelty'}
    for key,name in keys.items():
        if key not in df:
            continue
        values=df[key].dropna().to_numpy(dtype=float)
        if len(values)<256 or np.std(values)==0:
            continue
        freq,power=welch(values,fs=1.0,nperseg=min(2048,len(values)))
        mask=(freq>0)&(freq>=0.00146484375)&(freq<=0.19970703125)&(power>0)
        if mask.sum()<5:
            continue
        x=np.log10(freq[mask]); y=np.log10(power[mask]);sl,inter=np.polyfit(x,y,1)
        yhat=sl*x+inter
        r2=1-float(np.sum((y-yhat)**2)/np.sum((y-y.mean())**2)) if np.sum((y-y.mean())**2)>0 else None
        result.append({'signal':name,'slope_loglog':float(sl),'intercept':float(inter),'r2':r2,'fit_f_min':float(freq[mask][0]),'fit_f_max':float(freq[mask][-1])})
    return result



def psd_curves(df:pd.DataFrame)->dict:
    """Display-only Welch curves; published historical fit values remain archived."""
    out={}
    keys={'connectome_entropy':'entropy','complexity_cycles':'complexity','firing_var':'firing_var','sie_v2_reward_mean':'reward_mean','sie_novelty':'novelty'}
    for col,name in keys.items():
        if col not in df:continue
        x=df[col].dropna().to_numpy(dtype=float)
        if len(x)<256 or np.std(x)==0:continue
        freq,power=welch(x,fs=1.0,nperseg=min(2048,len(x)))
        good=np.flatnonzero((freq>0)&(power>0))
        # Deterministic thinning to keep a compact, browser-friendly display.
        ix=good[::max(1,math.ceil(len(good)/700))]
        out[name]={'frequency_per_endo_tick':[float(v) for v in freq[ix]],'power':[float(v) for v in power[ix]]}
    return out


def dfa_alpha(x:np.ndarray)->float|None:
    x=np.asarray(x,dtype=float)
    x=x[np.isfinite(x)]
    n=x.size
    if n<128 or np.std(x)==0:
        return None
    y=np.cumsum(x-x.mean())
    scales=np.unique(np.round(np.geomspace(7,min(2048,n//4),17)).astype(int))
    points=[]
    for size in scales:
        blocks=n//size
        if blocks<3:
            continue
        segments=y[:blocks*size].reshape(blocks,size)
        t=np.arange(size,dtype=float)
        centered=t-t.mean()
        sl=(segments @ centered)/(centered@centered)
        intercept=segments.mean(axis=1)
        residual=segments-(intercept[:,None]+sl[:,None]*centered[None,:])
        fluct=float(np.sqrt(np.mean(residual**2)))
        if fluct>0:
            points.append((int(size),fluct))
    if len(points)<5:return None
    ab=np.asarray(points)
    return float(np.polyfit(np.log(ab[:,0]),np.log(ab[:,1]),1)[0])


def dfa_summary(df:pd.DataFrame)->list[dict]:
    out=[]
    for k in ('connectome_entropy','vt_unique','firing_var','sie_v2_reward_mean','complexity_cycles','sie_novelty'):
        if k in df:
            v=df[k].to_numpy(dtype=float)
            alpha=dfa_alpha(v)
            if alpha is not None:out.append({'signal':k,'dfa_alpha':alpha,'min_scale':7,'max_scale':min(2048,len(v)//4)})
    return out


def mpe_summary(df:pd.DataFrame)->list[dict]:
    if 'firing_var' not in df:return []
    fv=df['firing_var'].to_numpy(dtype=float)
    vpw=None
    if all(k in df for k in ('vt_visits','vt_walkers')):
        walkers=df['vt_walkers'].to_numpy(dtype=float)
        vpw=np.divide(df['vt_visits'].to_numpy(dtype=float),walkers,where=walkers>0,out=np.full(len(df),np.nan))
    rows=[]
    for scale in range(1,31):
        def at(x):
            if x is None:return None
            usable=len(x)//scale
            if usable<30:return None
            coarse=np.nanmean(x[:usable*scale].reshape(usable,scale),axis=1)
            return permutation_entropy(coarse)
        rows.append({'scale':scale,'perm_entropy_d_visits_pw':at(vpw),'perm_entropy_firing_var':at(fv)})
    return rows


def state_space(df:pd.DataFrame, archived:pd.DataFrame|None=None, archive_recurrence:pd.DataFrame|None=None)->tuple[dict,list[dict]]:
    if archived is not None:
        x=pd.DataFrame({'endo_tick':df['endo_tick'].to_numpy(), 'PC1':archived['PC1'].to_numpy(),'PC2':archived['PC2'].to_numpy(),'PC3':archived['PC3'].to_numpy()})
        if 'regime' in archived:x['phase']=archived['regime'].to_numpy()
        evr=[]
    else:
        keys=[k for k in ('connectome_entropy','complexity_cycles','firing_var','vt_unique','active_edges','sie_v2_reward_mean') if k in df]
        if len(keys)<3 or len(df)<20:return {'available':False},[]
        v=df[keys].to_numpy(dtype=float)
        for col in range(v.shape[1]):
            missing=~np.isfinite(v[:,col])
            if missing.any():
                good=v[~missing,col]
                v[missing,col]=float(np.median(good)) if good.size else 0
        v=(v-v.mean(axis=0))/(v.std(axis=0)+1e-12)
        u,s,vt=np.linalg.svd(v,full_matrices=False)
        pcs=u[:,:3]*s[:3]
        evr=(s[:3]**2/(s**2).sum()).tolist()
        x=pd.DataFrame({'endo_tick':df['endo_tick'], 'PC1':pcs[:,0],'PC2':pcs[:,1],'PC3':pcs[:,2]})
        if 'phase' in df:x['phase']=df['phase'].to_numpy()
    si=sample_indices(x['PC1'].to_numpy(),limit=2000)
    sample=x.iloc[si]
    res={'available':True,'explained_variance_ratio_3':evr,'n_observations':len(x),'source':'archived PCA (3 scalar channels)' if archived is not None else 'computed PCA (available scalar channels)',
         'tick':safe_series(sample['endo_tick'],dec=0),'pc1':safe_series(sample['PC1']),'pc2':safe_series(sample['PC2']),'pc3':safe_series(sample['PC3']),
         'phase':safe_series(sample['phase'],dec=0) if 'phase' in sample else None}
    if archive_recurrence is not None:
        recurrence=records_from_df(archive_recurrence)
    else:
        v=x[['PC1','PC2','PC3']].to_numpy()
        # Fixed descriptive distance threshold; not used to declare a 'cognitive' state.
        cutoff=0.5
        lags=np.unique(np.geomspace(1,max(2,min(512,len(v)//3)),60).astype(int))
        recurrence=[]
        for lag in lags:
            diff=v[lag:]-v[:-lag]
            if diff.size:
                recurrence.append({'lag':int(lag),'recurrence_rate':float(np.mean(np.linalg.norm(diff,axis=1)<cutoff))})
    return res,recurrence


def correlation_dim_proxy(df:pd.DataFrame, historical_curve:pd.DataFrame|None=None, historic_summary:dict|None=None)->dict:
    if historical_curve is not None:
        return {'available':True,'source':'historical bus-faithful companion dataset','D2':plain_number(historic_summary.get('corr_dimension_D2_proxy')) if historic_summary else None,
                'curve':records_from_df(historical_curve)}
    if not all(k in df for k in REQUIRED_GRANGER[:3]) or len(df)<100:return {'available':False}
    v=df[list(REQUIRED_GRANGER[:3])].apply(pd.to_numeric,errors='coerce').dropna().to_numpy()
    if len(v)<100:return {'available':False}
    picks=np.linspace(0,len(v)-1,min(700,len(v)),dtype=int)
    v=v[picks]
    v=(v-v.mean(axis=0))/(v.std(axis=0)+1e-12)
    distances=pdist(v,'euclidean')
    positive=distances[distances>0]
    if len(positive)<100:return {'available':False}
    radii=np.geomspace(np.quantile(positive,0.02),np.quantile(positive,0.75),24)
    dsort=np.sort(distances)
    frac=np.searchsorted(dsort,radii,side='right')/len(dsort)
    valid=(frac>0.005)&(frac<0.7)
    slope=float(np.polyfit(np.log(radii[valid]),np.log(frac[valid]),1)[0]) if sum(valid)>=5 else None
    return {'available':True,'source':'new scalar-observable embedding; not directly comparable to historical bus metric',
            'D2':slope,'curve':[{'epsilon':float(a),'correlation_integral':float(b)} for a,b in zip(radii,frac)]}


def resource_segments(df:pd.DataFrame)->list[dict]:
    if 'vt_walkers' not in df:return []
    rows=[]
    walkers=df['vt_walkers'].to_numpy()
    boundaries=np.flatnonzero(np.r_[True,walkers[1:]!=walkers[:-1],True])
    for a,b in zip(boundaries[:-1],boundaries[1:]):
        if b<=a:continue
        chunk=df.iloc[a:b]
        count=plain_number(walkers[a])
        rows.append({'start_tick':int(chunk['endo_tick'].iloc[0]),'end_tick':int(chunk['endo_tick'].iloc[-1]),
                     'n_ticks':int(len(chunk)),'walkers':count,
                     'visits_per_walker':float((chunk['vt_visits']/chunk['vt_walkers']).mean()) if 'vt_visits' in chunk and chunk['vt_walkers'].gt(0).all() else None,
                     'unique_per_walker':float((chunk['vt_unique']/chunk['vt_walkers']).mean()) if 'vt_unique' in chunk and chunk['vt_walkers'].gt(0).all() else None})
    return rows


def historical_tables(path:Path)->dict[str,pd.DataFrame]:
    with zipfile.ZipFile(path) as z:
        files={'trace':'data/timeseries_core.csv','plane':'data/complexity_entropy_plane_firing_var.csv','pca':'data/pca_state_space.csv',
               'recurrence':'data/recurrence_vs_lag.csv','corr_curve':'data/correlation_dimension_curve.csv',
               **{f'table{i}':f'tables/table{i}_{name}.csv' for i,name in [(1,'regime_metrics'),(2,'granger_links'),(3,'epci_summary'),(4,'bus_faithful_summary'),(5,'dfa_alpha_summary'),(6,'psd_slopes'),(7,'multiscale_perm_entropy')]}}
        return {key:pd.read_csv(io.BytesIO(z.read(name))) for key,name in files.items()}


def summary_by_regime(df:pd.DataFrame, win:pd.DataFrame)->list[dict]:
    if 'phase' not in df or df['phase'].isna().all():
        groups=[('all',df)]
    else:
        groups=[(str(int(v)), g) for v,g in df.groupby('phase')]
    rows=[]
    for reg,g in groups:
        w=win[win['regime_mode'].astype(str)==reg] if 'regime_mode' in win else pd.DataFrame()
        row={'regime':reg,'n_ticks':len(g),'n_windows':len(w)}
        for k,out_name in [('perm_entropy_norm','perm_entropy_mean'),('lz_fv_z0_norm','lz_fv_mean'),('connectome_entropy','connectome_entropy_mean'),('complexity_cycles','complexity_cycles_mean'),('firing_var','firing_var_mean'),('vt_unique','vt_unique_mean'),('unique_per_walker','unique_per_walker_mean')]:
            if k in w and not w.empty:row[out_name]=plain_number(w[k].mean())
        rows.append(row)
    return rows


def build_dataset(raw:pd.DataFrame, meta:dict, *, label:str, historical:dict|None=None, mapping:dict|None=None, window:int=WINDOW_N, stride:int=WINDOW_STRIDE, event_column:str|None=None, max_baselines:int=200)->dict:
    df=normalize_schema(raw,mapping)
    if len(df)<window:
        raise ValueError(f'Need at least {window} per-tick rows for dashboard analysis; received {len(df)}.')
    hist=historical is not None
    plane=historical['plane'] if hist else None
    windows=window_metrics(df,historical_plane=plane,size=window,stride=stride)
    if windows.empty:raise ValueError('No continuous endogenous-tick windows of requested size are available; inspect tick gaps and --window.')
    if hist:
        reg=records_from_df(historical['table1'])
        for r in reg:r['regime']=str(r['regime'])
    else:
        reg=summary_by_regime(df,windows)
    glinks,gsum=granger_results(df,historical['table2'] if hist else None)
    if hist:
        for r in reg:
            g=next((g for g in gsum if str(r['regime'])==str(g['regime'])),None)
            if g:r['granger_density']=g['density']
    else:
        for r in reg:
            g=next((g for g in gsum if str(r['regime'])==str(g['regime'])),None)
            r['granger_density']=g['density'] if g else None
    evt=epci_results(df,event_column=event_column,max_baselines=max_baselines)
    if hist:
        report=records_from_df(historical['table3'])[0]
        evt['paper_reference_summary']=report
        evt['paper_reference_note']='Original archived EPCI summary controls the publication headline; event arrays are independently reconstructed from the included tick table.'
    psd=records_from_df(historical['table6']) if hist else psd_summary(df)
    dfa=records_from_df(historical['table5']) if hist else dfa_summary(df)
    mpe=records_from_df(historical['table7']) if hist else mpe_summary(df)
    corr=correlation_dim_proxy(df,historical['corr_curve'] if hist else None,
                               records_from_df(historical['table4'])[0] if hist else None)
    state,recurrence=state_space(df,historical['pca'] if hist else None,historical['recurrence'] if hist else None)
    tick_start=int(df['endo_tick'].iloc[0]);tick_end=int(df['endo_tick'].iloc[-1])
    overview=meta.copy()
    overview.update({'label':label,'historical':hist,'n_ticks':len(df),'tick_start':tick_start,'tick_end':tick_end,
                     'n_windows':len(windows),'window_ticks':window,'window_stride':stride,'perm_entropy_dimension':PE_DIM,'perm_entropy_delay':PE_DELAY,
                     'granger_lag':GRANGER_LAG,'granger_alpha':GRANGER_ALPHA,'epci_window_ticks':EPCI_N,
                     'missing_paper_channels':[c for c in REQUIRED_GRANGER if c not in df],
                     'available_channels':[k for k in PLOT_CHANNELS if k in df]})
    choices=[k for k in ('firing_var','connectome_entropy','vt_unique') if k in df]
    plot_ref=df[choices[0]].to_numpy(dtype=float) if choices else np.arange(len(df))
    i=sample_indices(plot_ref)
    sampling={'plotted':len(i),'total':len(df),'strategy':'min/max preserving buckets on '+(choices[0] if choices else 'endo_tick')}
    ticks={'endo_tick':safe_series(df['endo_tick'].iloc[i],dec=0),'phase':safe_series(df['phase'].iloc[i],dec=0) if 'phase' in df else None}
    for k in PLOT_CHANNELS:
        if k in df:ticks[k]=safe_series(df[k].iloc[i])
    return {'meta':overview,'sampling':sampling,'signals':ticks,
            'windows':records_from_df(windows),'regimes':reg,
            'granger_links':glinks,'granger_density':gsum,'epci':evt,
            'psd':psd,'psd_curves':psd_curves(df),'dfa':dfa,'mpe':mpe,'state':state,'recurrence':recurrence,'corr_dim':corr,
            'resource_segments':resource_segments(df),
            'metric_provenance': {'pe':'Bandt-Pompe, dimension 5, lag 1, normalized by log(5!)',
                 'lz':'Legacy LZ76 parser, firing variance binarized by within-window z > 0; c(n)log2(n)/n',
                 'granger':'Pairwise SSR F test, four channels, lag 5, significance threshold 0.01',
                 'epci':'Seven-channel thresholded z > 2, post event 256 ticks, LZnorm; 128-tick event separation',
                 'psd':'Welch spectral-slope regression over declared frequency range in cycles per endogenous tick',
                 'dfa':'Detrended fluctuation analysis; power-law fluctuation slope',
                 'corr_dim':'Grassberger-Procaccia-style correlation integral proxy, not a consciousness scalar',
                 'state':'PCA on observed scalar channels; regime labels annotations, not ground truth',
                 'source':'February 2026 Complexity Metric Dashboards for Artificial Consciousness'}}
