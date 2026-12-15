"""Read-only acquisition of one Mirum/VDM tick axis. Keep event clocks distinct."""
from __future__ import annotations

import csv
import gzip
import io
import json
import math
import re
import zipfile
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from . import nexus_paths as paths_io

CLOCKS = ('tick', 't', 'endo_tick', 'tick_idx')
NAMES = ('events.jsonl', 'ticks.csv', 'tick_table_full.csv', 'tick_table_1k.csv',
         'unified_tick_table.csv', 'tick_table.csv', 'ticks.jsonl')
COMPRESSIONS = ('', '.gz', '.zst')
SAFE_KEY = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_.: /()%-]{0,127}$')


@dataclass
class Recording:
    rows: list[dict]
    inputs: list[Path]
    segments: list[dict]
    warnings: list[str]
    clock: str


def numeric(v):
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v if -(2**63) <= v < 2**63 else None
    if isinstance(v, str):
        v = v.strip()
        if v.lower() in ('true','false'):
            return int(v.lower() == 'true')
        if re.fullmatch(r'[+-]?[0-9]{1,20}', v):
            return numeric(int(v))
    if not isinstance(v, (str,float)):
        return None
    try:
        x = float(v)
    except (ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def unique(pairs):
    d = {}
    for k,v in pairs:
        if k in d:
            raise ValueError(f'Duplicate JSON key {k!r}')
        d[k] = v
    return d


@contextmanager
def stream(source):
    p = Path(source)
    if p.suffix.lower() == '.gz':
        with gzip.open(p, 'rt', encoding='utf-8-sig', newline='') as f:
            yield f
    elif p.suffix.lower() == '.zst':
        try:
            import zstandard
        except ImportError as exc:
            raise ValueError('Reading .zst requires zstandard') from exc
        with zstandard.open(p, 'rt', encoding='utf-8-sig', newline='') as f:
            yield f
    else:
        with p.open('r', encoding='utf-8-sig', newline='') as f:
            yield f


def locate(path):
    """Admit a single recording or an ordered set of fingerprinted sessions."""
    p = Path(path).expanduser().resolve(strict=True)
    if p.is_file():
        return [p]
    direct = paths_io.matches(p, (n+s for n in NAMES for s in COMPRESSIONS))
    sessions = sorted(q for q in p.glob('session-*') if q.is_dir())
    if sessions:
        if direct:
            raise ValueError('Directory mixes session and root tick inputs. Select one recording.')
        files = []
        for q in sessions:
            found = paths_io.streams(q, 'events')
            if len(found) != 1:
                raise ValueError(f'{q.name} needs exactly one events.jsonl stream')
            files.extend(found)
        return files
    if len(direct) != 1:
        raise ValueError(f'Select a single tick file. Found {len(direct)} recognized tick streams in {p.name}.')
    return direct


def _records(f, name):
    if name.lower().removesuffix('.gz').removesuffix('.zst').endswith('.csv'):
        before = csv.field_size_limit()
        try:
            csv.field_size_limit(max(before, 8*1024**2))
            reader = csv.DictReader(f, strict=True)
            if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
                raise ValueError(f'{name} needs a unique CSV header')
            for obj in reader:
                if None in obj or None in obj.values():
                    raise ValueError(f'{name} ragged CSV near line {reader.line_num}')
                yield reader.line_num, obj
        finally:
            csv.field_size_limit(before)
    else:
        for num, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line, object_pairs_hook=unique)
            except ValueError as exc:
                raise ValueError(f'{name} line {num} invalid JSON ({exc})') from exc
            if not isinstance(obj, dict):
                raise ValueError(f'{name} line {num} requires a JSON object')
            if obj.get('msg') not in ('tick',None,''):
                continue
            for key in ('metrics','telemetry'):
                sub = obj.get(key)
                if isinstance(sub,dict):
                    for k,v in sub.items():
                        if k in obj and obj[k] != v:
                            raise ValueError(f'{name} line {num} conflicting {k}')
                        obj[k] = v
            if isinstance(obj.get('utd_spool'),dict):
                for k,v in obj['utd_spool'].items():
                    obj.setdefault('utd_spool_'+k, v)
            yield num, obj


@contextmanager
def _open(p, member):
    if p.suffix.lower() != '.zip':
        if member:
            raise ValueError('Use member only with a ZIP file')
        with stream(p) as f:
            yield f, p.name
        return
    with zipfile.ZipFile(p) as z:
        if not member:
            choices = [i.filename for i in z.infolist() if paths_io.logical(Path(i.filename).name) in
                       {n+s for n in NAMES for s in ('','.gz')}]
            if len(choices) != 1:
                raise ValueError(f'{len(choices)} recognized tick members. Specify --member with an exact internal path.')
            member = choices[0]
        if z.namelist().count(member) != 1:
            raise ValueError('Missing or duplicate ZIP member')
        with z.open(member) as stream0:
            binary = gzip.GzipFile(fileobj=stream0) if member.endswith('.gz') else stream0
            with io.TextIOWrapper(binary, encoding='utf-8-sig', newline='') as f:
                yield f, member


_NEXUS_CLOCKS = ('wall_s', 'active_s', 'tick_s', 'work_phase', 'clock_value',
                 'update_s', 'work_sum_edges', 'work_count', 'work_ratio', 'field_elapsed_s', 'osc_phase_rad')


def _ticks(f, name, source, join_clocks, inputs):
    """Zip the flat session's independent clocks without buffering another history.

    The explicit journal path always reads just that journal. A recording
    directory adds the companion's candidate clocks with strict tick equality.
    """
    ticks = _records(f, name)
    if not join_clocks or not paths_io.PREFIXED.fullmatch(source.name):
        yield from ticks
        return
    clocks = paths_io.streams(source.parent, 'telemetry')
    if not clocks:
        yield from ticks
        return
    if len(clocks) != 1:
        raise ValueError('Ambiguous Nexus telemetry streams')
    inputs.extend(clocks)
    with stream(clocks[0]) as c:
        samples = _records(c, clocks[0].name)
        for line, row in ticks:
            sample = next(samples, None)
            if sample is None or sample[1].get('tick') != row.get('tick'):
                raise ValueError(f'{name} line {line} does not align with Nexus telemetry')
            data = sample[1]
            if data.get('next_tick') != row['tick']+1:
                raise ValueError('Nexus telemetry boundary disagrees with event tick')
            for key in _NEXUS_CLOCKS:
                if key not in data:
                    continue
                value = numeric(data[key])
                if value is None or (key in row and numeric(row[key]) != value):
                    raise ValueError(f'Invalid or conflicting Nexus {key} at tick {row["tick"]}')
                row[key] = value
            yield line, row
        if next(samples, None) is not None:
            raise ValueError('Extra Nexus telemetry after last event tick')


def load(path, *, arm=None, member=None, start=None, stop=None, clock=None, max_rows=250000):
    """Use [start,stop). Refuse ambiguous clocks, overwritten ticks and mixed arms."""
    sources = locate(path)
    paths = []
    parents = {}
    for source in sources:
        rotations=[]
        if Path(path).is_dir() and paths_io.logical(source.name).startswith('events.jsonl'):
            for d in sorted((source.parent/'archived').glob('*')):
                if not d.is_dir():
                    continue
                files=paths_io.streams(d, 'events')
                if len(files)>1:
                    raise ValueError('Conflicting tick rotations')
                rotations.extend(files)
        for piece in rotations+[source]:
            parents[piece]=source
            paths.append(piece)
    if len(paths)>1 and member:
        raise ValueError('Choose a member only for one input ZIP')
    rows, inputs, segments, warnings = [], [], [], []
    identities = []
    arms, seen, missing, invalid = set(), Counter(), Counter(), Counter()
    axis = clock
    previous = None
    for p in paths:
        inputs.append(p)
        directory = parents[p].parent
        native = paths_io.logical(p.name).startswith('events.jsonl')
        signature = paths_io.companion(parents[p], 'runtime_identity.json')
        if native and signature.is_file():
            ident = json.loads(signature.read_text(), object_pairs_hook=unique)
            inputs.append(signature)
            identities.append(ident)
        else:
            identities.append(None)
        first = last = None
        count = 0
        run_id = None
        with _open(p,member) as (f,name):
            for line,obj in _ticks(f, name, p, native and Path(path).is_dir(), inputs):
                tag = str(obj.get('arm',''))
                if 'arm' in obj:
                    arms.add(tag)
                    if arm is None and len(arms)>1:
                        raise ValueError('Multiple experimental arms. Select one with --arm.')
                if arm is not None and tag != str(arm):
                    continue
                if obj.get('run_id') not in (None,''):
                    if run_id is not None and run_id != obj['run_id']:
                        raise ValueError(f'{name} contains multiple run IDs')
                    run_id = obj['run_id']
                if axis is None:
                    axis = next((k for k in CLOCKS if k in obj),None)
                t = numeric(obj.get(axis))
                if t is None or int(t)!=t or abs(t)>2**53-1:
                    raise ValueError(f'{name} line {line} needs a valid integer tick. Use --clock for another axis.')
                t = int(t)
                if not clock and any(numeric(obj[c])!=t for c in CLOCKS[:3] if c in obj and obj[c] not in ('',None)):
                    raise ValueError(f'{name} line {line} has conflicting tick axes. Choose --clock explicitly.')
                if previous is not None and t <= previous:
                    raise ValueError(f'{name} line {line} tick {t} follows {previous}. Split overlapping or unordered records.')
                previous = last = t
                if first is None:
                    first = t
                count += 1
                if (start is not None and t < start) or (stop is not None and t >= stop):
                    continue
                if len(rows) >= max_rows:
                    raise ValueError(f'Exceeded {max_rows} ticks. Select --start/--stop or raise --max-rows explicitly.')
                row = {'tick':t}
                for k,v in obj.items():
                    if k in (axis,'tick','arm','msg','level','source_file') or not SAFE_KEY.fullmatch(k):
                        continue
                    if k in ('t','endo_tick') and numeric(v)==t and axis in CLOCKS[:3]:
                        continue
                    if k.lower() in ('id','run_id','digest','sha','sha256','hash') or k.lower().endswith(('_hash','_sha','_sha256','_digest')):
                        continue
                    x = numeric(v)
                    if x is not None:
                        seen[k]+=1
                        row[k]=x
                    elif v is None or (isinstance(v,str) and v.strip().lower() in ('','nan','null','none','na')):
                        missing[k]+=1
                    else:
                        invalid[k]+=1
                rows.append(row)
        if not count:
            raise ValueError(f'No tick records selected in {p.name}. Check arm or choose events/pulse.')
        end = paths_io.companion(parents[p], 'end.json')
        if native and end.is_file() and p==parents[p] and (Path(path).is_dir() or not (directory/'archived').exists()):
            info = json.loads(end.read_text(),object_pairs_hook=unique)
            inputs.append(end)
            initial=next((s['first_tick'] for s in segments if s['session']==sources.index(parents[p])),first)
            if info.get('start',initial)!=initial or info.get('next_tick',last+1)!=last+1:
                raise ValueError('Tick log disagrees with its session end.json')
            if first is not None and sum(s['rows'] for s in segments if s['session']==sources.index(parents[p]))+count!=last-initial+1:
                raise ValueError('Declared native session contains missing ticks')
            if info.get('runtime') and identities[-1] and info['runtime']!=identities[-1]:
                raise ValueError('Session runtime identity disagrees with end.json')
        segments.append(dict(source=name,session=sources.index(parents[p]),first_tick=first,last_tick=last,rows=count,
                             runtime_sha256=(identities[-1] or {}).get('runtime_sha256')))
    if len(sources)>1 and (not segments[0]['runtime_sha256'] or any(i != identities[0] for i in identities)):
        raise ValueError('Multiple sessions require the same runtime identity. Analyze unrelated sessions separately.')
    if not rows or not seen:
        raise ValueError('No numeric tick signals selected. Check the clock, range and data type.')
    absent = rows[-1]['tick']-rows[0]['tick']+1-len(rows)
    if absent:
        warnings.append(f'{absent} unobserved integer ticks. No interpolation or implicit zero fill.')
    for k in sorted(seen.keys() & invalid.keys()):
        warnings.append(f'{k} has {invalid[k]} nonnumeric or nonfinite cells excluded.')
    if len(sources)>1:
        warnings.append('Session boundaries are excluded from wall-clock intervals. Signal analyses use the recorded endogenous ticks.')
    combined=[]
    for seg in segments:
        if combined and combined[-1]['session']==seg['session']:
            combined[-1]['last_tick']=seg['last_tick']
            combined[-1]['rows']+=seg['rows']
            combined[-1]['parts']+=1
        else:
            combined.append(dict(seg,parts=1))
    return Recording(rows,list(dict.fromkeys(inputs)),combined,warnings,axis)


def read_ticks(path, **options):
    """Convenience API returning numeric records. Use load() for provenance and warnings."""
    return load(path, **options).rows
