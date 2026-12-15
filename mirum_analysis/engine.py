"""One dispatcher for native instruments. Historical sources are data, never plugins."""
from __future__ import annotations
import importlib
import json
import platform
from dataclasses import dataclass
from pathlib import Path
from . import nexus_paths as paths_io
from importlib.metadata import version, PackageNotFoundError
from . import __version__, ingest, scalar
from .provenance import publish, receipts, tracked

# This order is also the order in the report.
INSTRUMENTS = {
    'telemetry': 'Observed ticks, source segments, signal inventory and missing intervals',
    'derive': 'H, topological adjustment, entropy, dissipative fraction and cached SIE gate agreement',
    'clock': 'Positive adjacent wall-time intervals within sessions and state correlations',
    'response': 'UTE episodes and onset contrasts with matched quiet windows',
    'dynamics': 'Complexity, spectra, avalanches, regimes, recurrence and controls',
    'flow': 'Directed lag tests, shift controls and Gaussian information decomposition',
    'periodicity': 'Endogenous and elapsed-time fits under interval controls',
    'events': 'Motor releases and receptor delivery, or separate historical Aura decoding',
    'pulse': 'Pulse propagation, threshold changes, sensitivity and Walker Bus evidence',
    'graph': 'Sparse snapshots, topology, geometry, hubs, territory and interval change',
    'scaling': 'Compare measured variance and firing bursts using both historical spectral estimators',
    'trails': 'Link survival, transfer timing, exposure and traffic after the first decay interval',
    'horizons': 'Walker termination, membrane limits and measured feedback routes',
    'field': 'Reconstruct W, check recorded variances and compare against the local field equation',
    'turnover': 'Tie-invariant degree hubs and returns, active-set departures and firing overlap over 60 ticks',
    'divergence': 'Two branches · exact pulse prefix, removal forecasts and first firing-set difference',
    'crosscheck': 'Automatic agreement checks for overlapping telemetry, pulse, motor and checkpoint observations',
    'compare': 'Paired B minus A differences on ticks or first-zero traffic shares in trails reports'
}
TICK = tuple(INSTRUMENTS)[:7]
EXTRA = ('trails','horizons','field','turnover')
FILES = ('events','pulse','graph') + EXTRA


@dataclass
class Job:
    metadata: dict
    results: dict
    roots: list[Path]

    def save(self, output):
        return publish(self,output)


def _graphpath(path):
    if path.is_dir():
        options=[path/n for n in ('engrams','snapshots') if (path/n).is_dir()]
        if len(options)>1:
            raise ValueError('Select either engrams or snapshots explicitly')
        if options:
            return options[0]
    return path


def _recording(path):
    if paths_io.one(path/'run', 'germ.json').is_file() and not paths_io.one(path, 'germ.json').exists():
        return path/'run'
    return path


def discover(path):
    """Choose by file identity. Ambiguous run contents need explicit selection."""
    p=Path(path).expanduser().resolve(strict=True)
    if p.is_file():
        n=paths_io.logical(p.name).lower()
        if n.startswith(('motor_traces','utd_events','utd_macro_events')):
            return ['events']
        if n.startswith(('pulses.','bus_trace.','presentation.','spike_feedback.','difference.')) or n.endswith('_motion.csv'):
            return ['pulse']
        if n == 'germ.json':
            return []
        if p.suffix.lower() in ('.npz','.json'):
            from .graph import load_snapshot
            load_snapshot(p)
            return ['graph']
        if p.suffix.lower() in ('.h5','.hdf5'):
            return ['graph']
        return list(TICK)
    p=_recording(p)
    candidates=[]
    names={paths_io.logical(f.name) for folder in [p,*p.glob('session-*')] if folder.is_dir()
           for f in folder.iterdir() if f.is_file()}
    if any(n+s in names for n in ingest.NAMES for s in ingest.COMPRESSIONS):
        candidates.extend(TICK)
    if any(n.startswith(('motor_traces.','utd_events.','utd_events_')) for n in names):
        candidates.append('events')
    if any(n.startswith(('pulses.','bus_trace.','spike_feedback.','presentation.json')) for n in names) or (p/'reconstruction').is_dir() or ('swaps.csv' in names and 'comparisons.json' in names):
        candidates.append('pulse')
    if any(f.suffix.lower() in ('.h5','.hdf5','.npz') for f in _graphpath(p).iterdir()):
        candidates.append('graph')
    if 'end.json' in names:
        end = paths_io.one(p, 'end.json')
        if paths_io.PREFIXED.fullmatch(end.name) and end.stat().st_size < 256 * 1024:
            closure = json.loads(end.read_bytes(), object_pairs_hook=ingest.unique)
            if type(closure.get('start')) is int and closure['start'] == closure.get('next_tick'):
                # A boundary stop can save a complete organism before its
                # first update. The queue and graph are still observable.
                if any(f.stat().st_size for role in ('pulses','telemetry') for f in paths_io.streams(p, role)):
                    raise ValueError('Zero-update session contains tick data')
                candidates = [key for key in candidates if key not in TICK + ('pulse',)]
                if 'events' in candidates and not any(f.stat().st_size for f in paths_io.streams(p, 'motor_traces')):
                    candidates.remove('events')
    if 'pulse' in candidates:
        for name in EXTRA:
            module=importlib.import_module('.'+name,__package__)
            if module.supports(p):
                candidates.append(name)
    if not candidates:
        raise ValueError('No recognized inputs. Select an individual file and --only instrument.')
    return candidates


def _dependencies():
    result={'python':platform.python_version()}
    for dep in ['numpy','scipy','zstandard','h5py']:
        try:
            result[dep]=version(dep)
        except PackageNotFoundError:
            continue
    return result


def _metadata(roots,before,used,params):
    return dict(schema='mirum.analysis/1',version=__version__,environment=_dependencies(),
                roots=[p.name for p in roots],inputs=receipts(used,roots,before),
                parameters=params)


def _signals(chosen,rows):
    if chosen is not None:
        if not chosen or len(set(chosen))!=len(chosen) or isinstance(chosen,str):
            raise ValueError('Supply distinct signal names in a list')
        invalid=set(chosen)-set(scalar.columns(rows))
        if invalid:
            raise ValueError(f'Signals not present: {sorted(invalid)}')
    return chosen


def analyze(path, *, only=None, signals=None, seed=0, width=8, null_draws=499, against=None, strict_germ=False, **load_options):
    """Compute in memory. Use job.save('new-directory') for a verified report."""
    p=Path(path).expanduser().resolve(strict=True)
    if isinstance(only,str):
        only=only.split(',')
    selected=discover(p) if only is None else list(only)
    if selected==['divergence']:
        if against is None:
            raise ValueError('Use divergence A B, or run A --only divergence --against B')
        return compare(p,against,only='divergence',strict_germ=strict_germ,signals=signals,**load_options)
    if against is not None or strict_germ:
        raise ValueError('--against and --strict-germ require --only divergence')
    if not selected or set(selected)-set(TICK+FILES+('scaling',)) or len(selected)!=len(set(selected)):
        raise ValueError(f'Choose distinct instruments from {TICK+FILES+("scaling",)}')
    if seed<0:
        raise ValueError('A nonnegative seed is required')
    source=_recording(p)
    before=tracked(p)
    used,results=[],{}
    opts={k:v for k,v in load_options.items() if v is not None}
    if set(TICK+('scaling',)).intersection(selected):
        rec=ingest.load(source,**opts)
        rows=rec.rows
        _signals(signals,rows)
        used.extend(rec.inputs)
        if only is None and signals is None and any("firing_var" in r or "pulse_spikes" in r for r in rows):
            selected.append("scaling")
        if signals and len(signals)==1 and 'flow' in selected:
            if only:
                raise ValueError('Flow requires at least two signals')
            selected.remove('flow')
            rec.warnings.append('Flow skipped because only one signal was chosen.')
    elif opts or signals:
        raise ValueError('Signal and tick options require a tick instrument.')
    if set(FILES).intersection(selected) and any(k in opts for k in ('arm','start','stop','member','clock')):
        raise ValueError('Tick slicing applies to tick instruments only. Use --only to avoid mixed scopes.')
    for name in INSTRUMENTS:
        if name not in selected:
            continue
        if name in FILES:
            mod=importlib.import_module('.'+name,__package__)
            loc=_graphpath(source) if name=='graph' else p if name=='turnover' else source
            packet=mod.analyze(loc,seed=seed)
            used.extend(packet['inputs'])
        elif name=='scaling':
            from . import scaling
            packet=scaling.analyze(rows,seed=seed)
        elif name=='telemetry':
            packet=scalar.telemetry(rec)
        elif name=='derive':
            packet=scalar.derive(rows)
        elif name=='clock':
            packet=scalar.clock(rec)
        elif name=='response':
            packet=scalar.response(rows,seed=seed,signals=signals,width=width)
        elif name=='dynamics':
            from . import dynamics
            packet=dynamics.analyze_signals(rows,signals=signals,seed=seed)
        elif name=='flow':
            from . import flow
            packet=flow.analyze(rows,seed=seed,columns=signals,null_draws=null_draws)
        elif name=='periodicity':
            from . import periodicity
            packet=periodicity.analyze(rows,seed=seed,signals=signals,
                                      boundaries=[x['first_tick'] for x in rec.segments])
        results[name]=packet
    from .reconcile import reconcile, journal_checks
    agreement=reconcile(results)
    if 'telemetry' in results and set(FILES).intersection(results):
        agreement=journal_checks(source, len(rec.rows), used, agreement)
    if agreement:
        results['crosscheck']=agreement
    params=dict(command='run',only=selected,signals=signals,seed=seed,width=width,null_draws=null_draws,**opts)
    meta=_metadata([p],before,used,params)
    if set(TICK+('scaling',)).intersection(selected):
        meta['acquisition']=dict(clock=rec.clock,warnings=rec.warnings,rows=len(rows),
                                 first=rows[0]['tick'],last=rows[-1]['tick'],segments=rec.segments)
    return Job(meta,results,[p])


def _paired(paths,before,inputs,params,results):
    """Keep each branch's receipts separate even when directory names coincide."""
    meta=_metadata(paths,before,inputs[0],params)
    meta['inputs'] += [dict(r,root=1) for r in receipts(inputs[1],[paths[1]],before)]
    return Job(meta,results,paths)


def _report_file(p):
    return p/'result.json' if p.is_dir() else p


def _trail_output(p):
    from .provenance import verify
    f=_report_file(p)
    if not f.is_file():
        raise ValueError('Expected a trails report directory or result.json')
    if p.is_dir() or (f.parent/'SHA256SUMS').is_file() and f.name=='result.json':
        verify(f.parent)
    obj=json.loads(f.read_bytes())
    if not isinstance(obj,dict) or not isinstance(obj.get('analyses'),dict) or 'trails' not in obj['analyses']:
        raise ValueError('The selected result must contain a trails analysis')
    return obj,[f]


def compare(a,b, *, arm_a=None, arm_b=None, signals=None, only=None, strict_germ=False, **load_options):
    """Pair tick series, two completed trails reports or two raw pulse histories."""
    paths=[Path(f).expanduser().resolve(strict=True) for f in (a,b)]
    opts={k:v for k,v in load_options.items() if v is not None}
    if only is None:
        only='trails' if all(_report_file(p).name=='result.json' and _report_file(p).is_file()
                             for p in paths) else 'ticks'
    if only not in ('ticks','trails','divergence'):
        raise ValueError('Choose ticks, trails or divergence for a paired analysis')
    if strict_germ and only!='divergence':
        raise ValueError('Strict Germ matching is a divergence option')
    params=dict(command='compare',only=only,arm_a=arm_a,arm_b=arm_b,signals=signals,**opts)
    if only!='ticks':
        if arm_a is not None or arm_b is not None or signals is not None or opts:
            raise ValueError('Tick and arm selectors cannot be used for whole-branch comparisons')
    before={k:v for root in paths for k,v in tracked(root).items()}
    if only=='divergence':
        from . import divergence
        data=divergence.analyze(*paths,strict_germ=strict_germ)
        params['strict_germ']=strict_germ
        inputs=[[],[]]
        for f in data['inputs']:
            f=Path(f).resolve(strict=True)
            owners=[i for i,root in enumerate(paths) if f.is_relative_to(root)]
            if not owners:
                raise ValueError('Divergence input outside branch directories')
            for i in owners:inputs[i].append(f)
        if not all(inputs):raise ValueError('Both branches need input evidence')
        return _paired(paths,before,inputs,params,{'divergence':data})
    if only=='trails':
        from . import trails
        (left,l_files),(right,r_files)=map(_trail_output,paths)
        data=trails.compare(left,right)
        return _paired(paths,before,[l_files,r_files],params,{'compare':data})
    left,right=[ingest.load(_recording(p),arm=arm,**opts) for p,arm in zip(paths,(arm_a,arm_b))]
    _signals(signals,left.rows)
    data=scalar.compare(left,right,signals)
    return _paired(paths,before,[left.inputs,right.inputs],params,{'compare':data})
