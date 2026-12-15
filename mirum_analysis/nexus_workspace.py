"""Nexus workspace index. Recording sources are opened read-only.

Every entry in the experiment register keeps its original CSV vocabulary.
The SQLite id distinguishes even repeated, identical checks within a recording.
Imports, annotations, and job receipts commit transactionally. Only an explicit
export creates a CSV; re-indexing recordings never rebuilds the register.
"""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

from . import recordings
from .nexus_paths import PREFIXED
from .provenance import output_path, relative

FIELDS = ('Entry type', 'Experiment ID', 'Experiment', 'Record ID', 'Run or scope', 'Record purpose',
 'Status', 'Check or analysis', 'Check status', 'Result', 'Goal', 'Answered', 'Why',
 'Finding', 'Run observation', 'Previous experiment', 'Next experiment', 'Runtime',
 'Runtime version or build', 'Seed', 'Recorded ticks', 'Mean wall ms per tick', 'Package ID',
 'Package filename', 'Package link', 'Archive member path', 'Reasoning', 'Methods',
 'Order basis', 'Source record ID', 'Source or dependency', 'Study date', 'Condition',
 'Input parameters', 'Configuration', 'Changed variable', 'Control', 'Neurons',
 'Planned ticks', 'Recorded lower bound', 'Ticks in analysis', 'Measured seconds',
 'Timing basis', 'Field clock', 'First timestamp UTC', 'Last timestamp UTC',
 'Analyses and tools', 'Check count', 'File count', 'Limitations', 'File role',
 'Evidence location', 'Verification', 'SHA256', 'Related packages',
 'Output names from native receipt', 'Recorded settings JSON', 'Record count',
 'Registry as of UTC')
KINDS = ('Experiment', 'Run', 'Reanalysis', 'Check', 'File', 'Package')
_KEYS = ('Entry type', 'Experiment ID', 'Record ID', 'Package ID')
_SHARED = ('Experiment', 'Goal', 'Answered', 'Why', 'Finding', 'Reasoning', 'Methods',
           'Previous experiment', 'Next experiment', 'Limitations', 'Study date',
           'Order basis', 'Changed variable', 'Control', 'Related packages')
_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, experiment TEXT, record TEXT,
    package TEXT, origin TEXT, data TEXT NOT NULL, searchable TEXT);
CREATE INDEX IF NOT EXISTS register_kind ON entries(kind, id);
CREATE INDEX IF NOT EXISTS register_group ON entries(experiment,kind);
CREATE INDEX IF NOT EXISTS register_record ON entries(record,kind);
CREATE INDEX IF NOT EXISTS register_package ON entries(package,kind);
CREATE INDEX IF NOT EXISTS register_origin ON entries(origin);
CREATE TABLE IF NOT EXISTS reanalysis (
    parent TEXT, child TEXT, PRIMARY KEY(parent,child));
CREATE TABLE IF NOT EXISTS imports (
    digest TEXT PRIMARY KEY, path TEXT, imported TEXT, rows INTEGER);
CREATE TABLE IF NOT EXISTS edits (
    id INTEGER PRIMARY KEY, entry INTEGER, at TEXT, old_data TEXT, changes TEXT);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, output TEXT UNIQUE, entry INTEGER, experiment TEXT, signature TEXT);
CREATE TABLE IF NOT EXISTS locations (
    path TEXT PRIMARY KEY, gid TEXT NOT NULL, name TEXT, stamp TEXT, modified INTEGER,
    recording INTEGER, germ_path TEXT, latest_engram TEXT, tick INTEGER, data TEXT);
CREATE INDEX IF NOT EXISTS germ_places ON locations(gid,recording,modified);
CREATE TABLE IF NOT EXISTS reports (
    path TEXT, source TEXT, name TEXT, PRIMARY KEY(path,source));
CREATE INDEX IF NOT EXISTS report_source ON reports(source);
CREATE TABLE IF NOT EXISTS detached(path TEXT PRIMARY KEY);
"""


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':'), default=str)


def _string(v):
    if isinstance(v, str):
        return v
    return '' if v is None else _json(v)


def _clean(data):
    return {k: _string(v) for k, v in data.items() if v is not None and v != '' and k in FIELDS}


def _terms(fields):
    return '\x1f'.join(fields.values()).casefold()


def _page(offset, limit):
    return max(0, int(offset)), min(200, max(1, int(limit)))


def _emit(db, fields, origin):
    row = _clean(fields)
    values = tuple(row.get(key, '') for key in _KEYS)
    if row['Entry type'] == 'Reanalysis' and row.get('Record ID'):
        db.executemany('INSERT OR IGNORE INTO reanalysis VALUES(?,?)',
                       ((key.strip(), row['Record ID']) for key in row.get('Source record ID', '').split('|')
                        if key.strip()))
    return db.execute('INSERT INTO entries(kind,experiment,record,package,origin,data,searchable) '
                      'VALUES(?,?,?,?,?,?,?)', (*values, origin, _json(row), _terms(row))).lastrowid


def _get(db, key):
    r = db.execute('SELECT data FROM entries WHERE id=?', (int(key),)).fetchone()
    if not r:
        raise ValueError('Register entry not found')
    return json.loads(r[0])


def _patch(db, key, fields, *, manual=False):
    data = _get(db, key)
    if manual:
        db.execute('INSERT INTO edits(entry,at,old_data,changes) VALUES(?,?,?,?)',
                   (key, _now(), _json(data), _json(fields)))
    data.update(fields)
    row = _clean(data)
    db.execute('UPDATE entries SET data=?,searchable=? WHERE id=?', (_json(row), _terms(row), key))


def _digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def _regular(p):
    return not p.is_symlink() and p.is_file()


def _meta(path):
    try:
        return recordings._read(path, limit=4 << 20)
    except ValueError:
        return {}


def _walk(path, errors=None):
    """Keep recursion independent of the total number of indexed recordings."""
    if path.is_symlink():
        return
    for folder, dirs, files in os.walk(path, onerror=errors):
        root = Path(folder)
        dirs[:] = sorted(d for d in dirs if not d.startswith('.')
                         and d not in ('__pycache__', 'node_modules')
                         and not (root / d).is_symlink())
        yield root, dirs, [root / name for name in sorted(files)
                           if not name.startswith('.') and _regular(root / name)]


def _files(path):
    for _, _, files in _walk(path):
        yield from files


def _matches(name, kind, ext='json'):
    return name == kind + '.' + ext or bool(re.search(
        rf'_{kind}_\d{{8}}T\d{{6}}(?:\d{{1,6}})?Z\.{ext}$', name))


def _read_kind(root, kind):
    if root.is_dir():
        for file in root.glob('*.json'):
            if _matches(file.name, kind) and _regular(file):
                return _meta(file)
    return {}


def _validate_germ(germ):
    recordings._birth(germ)
    fields = {k: v for k, v in germ.items() if k != 'germ_sha256'}
    if hashlib.sha256(recordings._canonical(fields)).hexdigest() != germ['germ_sha256']:
        raise ValueError('Germ checksum mismatch')
    return germ


def _save_info(file):
    from .nexus_engram import describe
    meta = describe(file)
    germ = _validate_germ(meta['germ'])
    return germ, dict(path=str(file), name=file.name, bytes=file.stat().st_size,
                      tick=meta['next_tick'], branch=meta['branch_id'], sequence=meta['sequence'],
                      completed_tick=meta['completed_tick'], clock=meta.get('clock', {}),
                      lineage=meta.get('lineage', {}), schema=meta.get('nexus_schema'))


def _sources(job, sources):
    params = job.get('params', {})
    raw = [*sources, job.get('source'), job.get('resume'), job.get('birth'),
           *[params.get(k) for k in ('other', 'input_a', 'input_b', 'against', 'rhythm')]]
    return list(dict.fromkeys(str(Path(p).expanduser().resolve()) for p in raw
                              if p and isinstance(p, (str, Path)) and Path(p).is_absolute()))


def _report_links(db, job, output, sources):
    if job.get('kind') == 'run' or not sources:
        return
    for file in _files(output):
        if file.name in {'report.html', 'result.json', 'receipt.json', 'COMPLETE.json'}:
            if file.suffix == '.json' and _regular(file.with_name('report.html')):
                continue
            db.executemany('INSERT OR REPLACE INTO reports(path,source,name) VALUES(?,?,?)',
                           [(str(file), src, job.get('label') or file.name) for src in sources])


def _link_detached(db, result):
    """Resolve a detached native report using its input receipts, never a bare basename.

    Visit only the listed files for the matching Germ. For large streams use
    their full timestamped physical name and exact size. If possible also
    verify the smallest receipt per root without rescanning large journals.
    Full validation remains available in the separate verify instrument.
    """
    target = result.with_name('report.html')
    if not _regular(target):
        target = result
    if db.execute('SELECT 1 FROM reports WHERE path=?', (str(target),)).fetchone():
        return
    data = _meta(result)
    if data.get('schema') != 'mirum.analysis/1' or not isinstance(data.get('inputs'), list):
        return
    by_root = {}
    for item in data['inputs']:
        if not isinstance(item, dict) or not isinstance(item.get('path'), str):
            return
        try:
            name = relative(item['path'])
        except ValueError:
            return
        match = PREFIXED.fullmatch(name.name)
        if match and type(item.get('root')) is int and type(item.get('bytes')) is int:
            by_root.setdefault((item['root'], match['id']), []).append((name, item))
    for (_, gid), receipts in by_root.items():
        receipts.sort(key=lambda pair: pair[1]['bytes'])
        owners = []
        for path, in db.execute('SELECT path FROM locations WHERE gid=? AND recording', (gid,)):
            folder = Path(path)
            if not folder.is_dir():
                continue
            try:
                for name, info in receipts:
                    file = folder / name
                    if file.resolve() != file or not _regular(file) or file.stat().st_size != info['bytes']:
                        break
                else:
                    first, info = receipts[0]
                    if info['bytes'] <= 8 << 20 and _digest(folder / first) != info.get('sha256'):
                        continue
                    owners.append(path)
            except (OSError, ValueError, RuntimeError):
                continue
        if len(owners) == 1:
            analyses = data.get('analyses')
            title = ', '.join(analyses)[:160] if isinstance(analyses, dict) else result.parent.name
            db.execute('INSERT OR IGNORE INTO reports VALUES(?,?,?)', (str(target), owners[0], title))
            db.execute('INSERT OR IGNORE INTO detached VALUES(?)', (str(target),))


def _summary_checks(data, prefix):
    """Flatten summary objects. Retain arrays of signal samples in the source."""
    if isinstance(data, dict):
        for k, v in data.items():
            if k not in ('inputs', 'environment', 'parameters', 'roots', 'tables'):
                yield from _summary_checks(v, f'{prefix}.{k}')
    elif isinstance(data, list):
        if prefix.rsplit('.', 1)[-1] in ('checks', 'warnings', 'tests', 'verdicts'):
            for i, item in enumerate(data):
                label = f'{prefix}[{i}]'
                status = 'Warning' if prefix.endswith('.warnings') else 'Reported value'
                if isinstance(item, dict):
                    label = item.get('name', item.get('check', label))
                    status = item.get('status', status)
                    if type(item.get('passed')) is bool:
                        status = 'Pass' if item['passed'] else 'Fail'
                yield label, status, _string(item)
        elif len(data) <= 64 and all(not isinstance(x, (list, dict)) for x in data):
            yield prefix, 'Reported value', _json(data)
    else:
        yield prefix, 'Missing' if data is None else 'Reported value', _string(data)


def _checks(file, tool):
    if file.name in ('result.json', 'receipt.json', 'COMPLETE.json'):
        if file.stat().st_size > 32 << 20:
            yield tool, 'See file', 'Summary exceeds 32 MiB. Open the source for individual values.'
            return
        try:
            data = json.loads(file.read_bytes())
        except (ValueError, RecursionError):
            yield tool, 'Unreadable', 'Invalid summary JSON'
            return
        if isinstance(data, dict) and isinstance(data.get('analyses'), dict):
            for name, item in data['analyses'].items():
                yield from _summary_checks(item.get('metrics', {}), name)
                yield from _summary_checks(item.get('warnings', []), name + '.warnings')
            yield from _summary_checks(data.get('acquisition', {}).get('warnings', []),
                                       'acquisition.warnings')
        elif isinstance(data, list):
            for i, item in enumerate(data):
                yield from _summary_checks(item, f'{tool}[{i}]')
        else:
            yield from _summary_checks(data, tool)
    elif file.suffix.lower() == '.csv':
        try:
            with file.open(encoding='utf-8-sig', newline='') as f:
                reader = csv.DictReader(f)
                fields = {k.casefold() for k in reader.fieldnames or []}
                if not fields.intersection({'agrees', 'check', 'verdict', 'passed', 'check status'}):
                    return
                for n, raw in enumerate(reader, 2):
                    row = {k.casefold(): v for k, v in raw.items() if k}
                    name = row.get('check') or row.get('signal') or file.stem
                    status = row.get('verdict') or row.get('check status') or row.get('status', '')
                    flag = str(row.get('agrees', row.get('passed', ''))).lower()
                    if flag in ('true', '1', 'false', '0'):
                        status = 'Pass' if flag in ('true', '1') else 'Fail'
                    yield f'{tool}.{name} (row {n})', status or 'Reported value', _json(raw)
        except (UnicodeError, csv.Error):
            yield tool, 'Unreadable', 'Unable to parse check table'


class WorkspaceIndex:
    """A connection per request permits searches during a long register import."""

    def __init__(self, workspace, inputs=()):
        self.root = output_path(workspace)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.inputs = tuple(Path(i).expanduser().resolve() for i in inputs)
        self.path = self.root / '.nexus-index.sqlite3'
        if self.path.is_symlink():
            raise ValueError('The Nexus index must be a regular file')
        with self._open() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(_SCHEMA)
            if 'searchable' not in {r[1] for r in db.execute('PRAGMA table_info(entries)')}:
                db.execute('ALTER TABLE entries ADD COLUMN searchable TEXT')
                for key, raw in db.execute('SELECT id,data FROM entries'):
                    row = json.loads(raw)
                    db.execute('UPDATE entries SET searchable=? WHERE id=?', (_terms(row), key))
                    if row['Entry type'] == 'Reanalysis' and row.get('Record ID'):
                        db.executemany('INSERT OR IGNORE INTO reanalysis VALUES(?,?)',
                                       ((k.strip(), row['Record ID']) for k in
                                        row.get('Source record ID', '').split('|') if k.strip()))

    @contextmanager
    def _open(self, write=False):
        db = sqlite3.connect(self.path, timeout=60)
        db.row_factory = sqlite3.Row
        try:
            with db:
                if write:
                    db.execute('BEGIN IMMEDIATE')
                yield db
        finally:
            db.close()

    def import_csv(self, path):
        """Keep duplicate checks within one register. Reject partial or conflicting imports."""
        path = Path(path).expanduser().resolve(strict=True)
        before = path.stat()
        if csv.field_size_limit() < (8 << 20):
            csv.field_size_limit(8 << 20)
        digest = _digest(path)
        with self._open(True) as db:
            old = db.execute('SELECT rows FROM imports WHERE digest=?', (digest,)).fetchone()
            if old:
                return dict(rows=old[0], imported=0, sha256=digest, duplicate=True)
            # Cross-import duplicate checks cannot be identified by Record ID alone.
            # Compare full payload multiplicities against the register as it stood on entry.
            existing = db.execute('SELECT 1 FROM entries LIMIT 1').fetchone()
            if existing:
                db.execute('CREATE TEMP TABLE counts(data TEXT PRIMARY KEY,n INTEGER)')
                db.execute('INSERT INTO counts SELECT data,count(*) FROM entries GROUP BY data')
            n = added = 0
            with path.open(encoding='utf-8-sig', newline='') as f:
                reader = csv.DictReader(f, strict=True)
                if not reader.fieldnames or set(reader.fieldnames) != set(FIELDS) or len(reader.fieldnames) != len(FIELDS):
                    raise ValueError('Select the complete 59-column Mirum experiment register')
                for n, raw in enumerate(reader, 1):
                    if None in raw or None in raw.values() or raw['Entry type'] not in KINDS:
                        raise ValueError(f'Invalid register row at line {reader.line_num}')
                    row = {k: raw[k] for k in FIELDS if raw[k]}
                    if existing:
                        if db.execute('UPDATE counts SET n=n-1 WHERE data=? AND n>0',
                                      (_json(row),)).rowcount:
                            continue
                        if row['Entry type'] in ('Experiment', 'Package', 'Run', 'Reanalysis'):
                            key = {'Experiment': 'experiment', 'Package': 'package'}.get(
                                row['Entry type'], 'record')
                            value = raw[{'experiment': 'Experiment ID', 'package': 'Package ID',
                                         'record': 'Record ID'}[key]]
                            if value and db.execute(f'SELECT 1 FROM entries WHERE kind=? AND {key}=?',
                                                    (row['Entry type'], value)).fetchone():
                                raise ValueError(f'Conflicting {key} {value} at line {reader.line_num}. '
                                                 'Use a separate workspace for alternate revisions.')
                    _emit(db, row, digest)
                    added += 1
            after = path.stat()
            if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                raise ValueError('Register changed during import')
            db.execute('INSERT INTO imports VALUES(?,?,?,?)', (digest, str(path), _now(), n))
        return dict(rows=n, imported=added, sha256=digest, duplicate=False)

    def export_csv(self, path):
        """Publish a complete UTF-8 register by exclusive link, preserving the source."""
        target = output_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        n = 0
        with tempfile.TemporaryDirectory(dir=target.parent, prefix='.register-') as d:
            stage = Path(d) / 'register.csv'
            with stage.open('x', encoding='utf-8-sig', newline='') as f, self._open() as db:
                writer = csv.DictWriter(f, fieldnames=FIELDS)
                writer.writeheader()
                for row in db.execute('SELECT data FROM entries ORDER BY id'):
                    writer.writerow(json.loads(row[0]))
                    n += 1
                f.flush()
                os.fsync(f.fileno())
            digest = _digest(stage)
            os.link(stage, target)
        return dict(path=str(target), rows=n, sha256=digest)

    def search(self, query='', kind='', experiment='', record='', offset=0, limit=50, package=''):
        offset, limit = _page(offset, limit)
        conditions, args = [], []
        for key, value in (('kind', kind), ('experiment', experiment),
                           ('record', record), ('package', package)):
            if value and value != 'All':
                if key == 'record' and kind == 'Check':
                    conditions.append('(record=? OR record IN (SELECT child FROM reanalysis WHERE parent=?))')
                    args.extend([value, value])
                    continue
                conditions.append(key + '=?')
                args.append(value)
        if query.strip():
            conditions.append('instr(searchable,?)>0')
            args.append(query.strip().casefold())
        where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
        with self._open() as db:
            db.execute('BEGIN')
            counts = dict(db.execute('SELECT kind,count(*) FROM entries' + where + ' GROUP BY kind', args))
            rows = db.execute('SELECT id,data FROM entries' + where + ' ORDER BY id DESC LIMIT ? OFFSET ?',
                              (*args, limit, offset))
            # Full values stay available through detail(). A large replay schedule
            # should not be copied into every visible row of a result page.
            items = []
            for row in rows:
                item = {k: v if len(v) <= 2048 else v[:2048] + '…'
                        for k, v in json.loads(row['data']).items()}
                items.append(dict(item, id=row['id']))
        return dict(items=items, total=sum(counts.values()), counts=counts, offset=offset, limit=limit)

    def detail(self, id):
        with self._open() as db:
            data = _get(db, id)
            if data.get('Package ID') and not data.get('Package link'):
                parent = db.execute("SELECT data FROM entries WHERE kind='Package' AND package=?",
                                    (data['Package ID'],)).fetchone()
                if parent:
                    package = json.loads(parent[0])
                    for k in ('Package link', 'Package filename'):
                        if k in package:
                            data.setdefault(k, package[k])
            return dict(data, id=int(id))

    def edit(self, id, changes):
        """Annotate a row. Changes to experiment-wide fields reach matching child records."""
        if not isinstance(changes, dict) or not changes or set(changes).difference(FIELDS) or set(changes).intersection(_KEYS):
            raise ValueError('Expected non-identity CSV fields')
        with self._open(True) as db:
            old = _get(db, id)
            updates = {k: _string(v) for k, v in changes.items() if old.get(k, '') != _string(v)}
            if updates:
                updates['Registry as of UTC'] = _now()
                _patch(db, id, updates, manual=True)
                shared = set(updates).intersection(_SHARED)
                if old['Entry type'] == 'Experiment' and shared:
                    for key, raw in db.execute('SELECT id,data FROM entries WHERE experiment=? AND '
                                               "kind IN ('Run','Reanalysis')", (old['Experiment ID'],)):
                        row = json.loads(raw)
                        delta = {k: updates[k] for k in shared if row.get(k, '') == old.get(k, '')}
                        if delta:
                            _patch(db, key, delta, manual=True)
        return self.detail(id)

    def _group(self, db, group, title, start, meta):
        found = db.execute("SELECT id,data FROM entries WHERE kind='Experiment' AND experiment=?",
                           (group,)).fetchone()
        if found:
            return found['id'], json.loads(found['data'])
        row = {'Entry type': 'Experiment', 'Experiment ID': group, 'Experiment': title,
               'Study date': start[:10], 'Order basis': 'First registration in the Nexus queue',
               'Registry as of UTC': _now(), 'Status': 'Queued'}
        row.update({k: meta[k] for k in _SHARED if meta.get(k)})
        previous = db.execute("SELECT id,data FROM entries WHERE kind='Experiment' "
                              "AND origin='nexus-group' ORDER BY id DESC LIMIT 1").fetchone()
        if previous:
            old = json.loads(previous['data'])
            row.setdefault('Previous experiment', old['Experiment ID'] + ' • ' + old['Experiment'])
            if not old.get('Next experiment'):
                nxt = {'Next experiment': group + ' • ' + row['Experiment']}
                _patch(db, previous['id'], nxt)
                for record in db.execute("SELECT id,data FROM entries WHERE experiment=? "
                                         "AND kind IN ('Run','Reanalysis')", (old['Experiment ID'],)):
                    if not json.loads(record['data']).get('Next experiment'):
                        _patch(db, record['id'], nxt)
        return _emit(db, row, 'nexus-group'), row

    def _totals(self, db, group_id, group):
        counts = dict(db.execute('SELECT kind,count(*) FROM entries WHERE experiment=? GROUP BY kind',
                                 (group,)))
        status = Counter()
        tools = {}
        for data, in db.execute("SELECT data FROM entries WHERE experiment=? AND kind IN "
                                "('Run','Reanalysis') ORDER BY id", (group,)):
            record = json.loads(data)
            status[record.get('Status', 'Unknown')] += 1
            for tool in record.get('Analyses and tools', '').split(' | '):
                if tool:
                    tools[tool] = None
        _patch(db, group_id, {'File count': counts.get('File', 0), 'Check count': counts.get('Check', 0),
                              'Record count': sum(status.values()), 'Registry as of UTC': _now(),
                              'Status': ', '.join(f'{n} {k}' for k, n in status.items()),
                              'Analyses and tools': ' | '.join(tools)})

    def track(self, job, output, sources=(), metadata=None):
        """Upsert a queued or completed studio job. Index files after the producer closes.

        Metadata uses CSV names. A new analysis of a known run inherits its experiment.
        Receipt replays leave manual corrections and previous entry ids intact.
        """
        output = Path(output).expanduser().resolve()
        jid = str(job['id'])
        if not jid:
            raise ValueError('Missing job id')
        run = job['kind'] == 'run'
        params = job.get('params') or {}
        state = str(job.get('state') or job.get('status') or 'unknown')
        final = state.lower() not in ('running', 'queued', 'paused', 'starting', 'stopping')
        src = _sources(job, sources)
        start = str(job.get('started') or job.get('created') or _now())
        title = job.get('label') or jid
        provided = metadata if metadata is not None else job.get('metadata') or {}
        meta = {k: v for k, v in provided.items() if k in FIELDS}
        for key in _SHARED:
            if key not in meta and job.get(key.lower().replace(' ', '_')):
                meta[key] = job[key.lower().replace(' ', '_')]
        signature = hashlib.sha256(_json([state, job.get('ended'), job.get('error'), src,
                                         params, meta, str(output)]).encode()).hexdigest()
        with self._open(True) as db:
            existing = db.execute('SELECT * FROM jobs WHERE id=?', (jid,)).fetchone()
            if existing and existing['output'] != str(output):
                raise ValueError('The same job id refers to a different output path')
            if existing and existing['signature'] == signature:
                return dict(id=existing['entry'], **_get(db, existing['entry']))
            origin = 'job/' + jid
            deps = list(job.get('depends') or ())
            groups = set()
            for path in src:
                for parent in (Path(path), *Path(path).parents):
                    found = db.execute('SELECT id,experiment FROM jobs WHERE output=?',
                                       (str(parent),)).fetchone()
                    if found:
                        if found['id'] not in deps:
                            deps.append(found['id'])
                        groups.add(found['experiment'])
                        break
            inherited = next(iter(groups)) if not run and len(groups) == 1 else ''
            group = (existing['experiment'] if existing else
                     str(meta.get('Experiment ID') or job.get('experiment') or inherited or jid))
            group_id, experiment = self._group(db, group, job.get('group_label') or title, start, meta)
            entry = 'Run' if run else 'Reanalysis'
            base = {'Experiment ID': group, 'Experiment': experiment['Experiment'], 'Record ID': jid,
                    'Run or scope': title, 'Record purpose': 'Primary simulation' if run else 'Existing records',
                    'Condition': job.get('arm'), 'Seed': params.get('seed')}
            data = {k: v for k, v in experiment.items() if k in _SHARED}
            data.update(base)
            data.update({'Entry type': entry, 'Status': state.capitalize(), 'Configuration': params,
                         'Recorded settings JSON': params, 'First timestamp UTC': job.get('started'),
                         'Last timestamp UTC': job.get('ended'), 'Registry as of UTC': _now(),
                         'Source record ID': ' | '.join(map(str, deps)),
                         'Source or dependency': ' | '.join(src), 'Evidence location': str(output),
                         'Run observation': job.get('error')})
            if run:
                root = output / 'run' if (output / 'run').is_dir() else output
                germ = _read_kind(root, 'germ')
                cfg = germ.get('initial_configuration', {})
                end = _read_kind(root, 'end')
                status = _meta(output / 'status.json')
                effective = {**params, **(status.get('effective_params') or {})}
                clock_state = end.get('clock') or status.get('clock')
                field_mode = status.get('field_mode')
                if isinstance(clock_state, dict):
                    field_mode = field_mode or clock_state.get('field_mode')
                clock = effective.get('clock') or params.get('clock_mode')
                if not clock and isinstance(status.get('clock'), dict):
                    clock = status['clock'].get('mode')
                timing = {**status, **end}
                runtime = end.get('runtime') or cfg.get('runtime') or _read_kind(root, 'runtime_identity')
                runtime = runtime if isinstance(runtime, dict) else {}
                tick, first = timing.get('next_tick', job.get('final_tick')), timing.get('start', 0)
                measured = timing.get('measured_s')
                mean = timing.get('mean_tick_s')
                count = tick - first if isinstance(tick, int) and isinstance(first, int) and tick >= first else None
                if mean is None and measured is not None and count:
                    mean = measured / count
                data.update({'Runtime': 'Mirum',
                             'Runtime version or build': ' | '.join(str(v) for v in
                                 (runtime.get('version'), runtime.get('runtime_sha256') or germ.get('source_sha256')) if v),
                             'Configuration': cfg or params, 'Seed': cfg.get('seed', params.get('seed')),
                             'Neurons': cfg.get('N', params.get('neurons')), 'Planned ticks': params.get('ticks'),
                             'Input parameters': params.get('schedule', params.get('text', '')),
                             'Field clock': ' | '.join(dict.fromkeys(str(x) for x in (clock, field_mode) if x)),
                             'Recorded ticks': count, 'Measured seconds': measured,
                             'Mean wall ms per tick': None if mean is None else mean * 1000,
                             'Timing basis': 'Active elapsed seconds / completed ticks, excluding pauses'
                             if mean is not None else ''})
                if germ:
                    data['Recorded settings JSON'] = {'params': effective, 'germ': germ, 'field_mode': field_mode,
                        'requested_params': params, 'effective_params': effective, 'clock': clock_state,
                        'parent_sha256': end.get('parent_sha256'), 'runtime': job.get('runtime')}
            else:
                data['Analyses and tools'] = job.get('tool', title)
                data['Input parameters'] = src
                data['Ticks in analysis'] = _meta(output / 'result' / 'result.json').get('acquisition', {}).get('rows')
            data.update({k: v for k, v in meta.items() if k not in _KEYS})
            if existing:
                key = existing['entry']
                db.execute("DELETE FROM entries WHERE origin=? AND kind IN ('File','Check')", (origin,))
                for changes, in db.execute('SELECT changes FROM edits WHERE entry=? ORDER BY id', (key,)):
                    data.update(json.loads(changes))
                _patch(db, key, data)
            else:
                key = _emit(db, data, origin)
            db.execute('INSERT OR REPLACE INTO jobs VALUES(?,?,?,?,?)',
                       (jid, str(output), key, group, signature))
            checks = files = 0
            names = []
            tools = dict.fromkeys([job.get('tool')]) if job.get('tool') else {}
            if final:
                for path in _files(output):
                    rel = path.relative_to(output).as_posix()
                    info = path.stat()
                    # Large native streams remain in place. Avoid an additional full disk pass.
                    hashed = info.st_size <= (32 << 20)
                    row = {**base, 'Entry type': 'File', 'Archive member path': rel,
                           'File role': 'Run output' if run else 'Analysis output',
                           'Evidence location': str(path), 'SHA256': _digest(path) if hashed else '',
                           'Verification': f'{info.st_size} bytes' + (', SHA256 computed' if hashed else ', size only')}
                    _emit(db, row, origin)
                    files += 1
                    if files <= 256:
                        names.append(rel)
                    if run:
                        continue
                    result = _meta(path) if path.name == 'result.json' else {}
                    if isinstance(result.get('analyses'), dict):
                        tools.update(dict.fromkeys(result['analyses']))
                    for label, verdict, value in _checks(path, job.get('tool', title)):
                        _emit(db, {**base, 'Entry type': 'Check', 'Check or analysis': label,
                                   'Check status': verdict, 'Result': value, 'Evidence location': str(path)}, origin)
                        checks += 1
                if job.get('error'):
                    _emit(db, {**base, 'Entry type': 'Check', 'Check or analysis': 'Job execution',
                               'Check status': state, 'Result': job['error'], 'Evidence location': str(output)}, origin)
                    checks += 1
                if run and output.is_dir():
                    self._scan(db, root, [])
                _report_links(db, job, output, src)
            if len(names) < files:
                names.append(f'{files - len(names)} more files in linked File rows')
            _patch(db, key, {'File count': files, 'Check count': checks,
                             'Analyses and tools': ' | '.join(tools),
                             'Output names from native receipt': ' | '.join(names)})
            if not run:
                for dep in deps:
                    parent = db.execute("SELECT id,data FROM entries WHERE kind='Run' AND record=?",
                                        (dep,)).fetchone()
                    if parent:
                        prior = json.loads(parent['data']).get('Analyses and tools', '').split(' | ')
                        names = dict.fromkeys([x for x in prior if x] + list(tools))
                        linked = db.execute("SELECT count(*) FROM entries WHERE kind='Check' AND "
                                            "(record=? OR record IN (SELECT child FROM reanalysis "
                                            "WHERE parent=?))", (dep, dep)).fetchone()[0]
                        _patch(db, parent['id'], {'Analyses and tools': ' | '.join(names),
                                                  'Check count': linked})
            self._totals(db, group_id, group)
        return self.detail(key)

    @staticmethod
    def _save_location(db, path, germ_file, germ, *, recording=False, sessions=None,
                       engrams=None, ticks=0, next_tick=None, warnings=None):
        engrams = sorted(engrams or [], key=lambda e: (e['tick'], e['sequence']), reverse=True)
        # The highest valid boundary is selected, not the most recently copied file.
        latest = next((e for e in engrams if e.get('schema') or e.get('io_verified')), {})
        data = dict(path=str(path), germ_path=str(germ_file or ''), germ=germ,
                    next_tick=next_tick, ticks=ticks, recording=recording,
                    sessions=sessions or [], engrams=engrams, warnings=warnings or [])
        db.execute('INSERT OR REPLACE INTO locations VALUES(?,?,?,?,?,?,?,?,?,?)', (
            str(path), germ['germ_sha256'], germ['assigned_name'], germ['genesis_timestamp_utc'],
            path.stat().st_mtime_ns, int(recording), str(germ_file or ''), latest.get('path', ''),
            latest.get('tick', -1), _json(data)))

    def _index_germ(self, db, file, root, dirs, files, problems):
        germ = _validate_germ(recordings._read(file))
        matches = {f.name for f in files}
        standalone = not (any(d.startswith('session-') or d == 'engrams' for d in dirs)
                          or any(_matches(n, 'end') or _matches(n, 'pulses', 'jsonl')
                                 or _matches(n, 'telemetry', 'jsonl') for n in matches))
        if standalone:
            self._save_location(db, file, file, germ)
            return
        if file.name == 'germ.json' and any(d.startswith('session-') for d in dirs):
            legacy = recordings.inspect_run(root)
            if not legacy['valid']:
                raise ValueError('Invalid legacy recording')
            self._save_location(db, root, file, germ, recording=True,
                                sessions=legacy['sessions'], engrams=legacy['engrams'],
                                ticks=legacy['ticks'], next_tick=legacy['next_tick'],
                                warnings=legacy['warnings'])
            return
        errors = []
        end = _read_kind(root, 'end')
        start, tick = end.get('start'), end.get('next_tick')
        closed = type(start) is int and type(tick) is int and 0 <= start <= tick
        if not closed:
            start = tick = None
            errors.append('Open or incomplete session')
        count = tick - start if closed else 0
        session = dict(name=root.name, path=str(root), start=start, next_tick=tick,
                       ticks=count, closed=closed, clock=end.get('clock', {}))
        saves = []
        for parent in (root, root / 'engrams'):
            if not parent.is_dir() or parent.is_symlink():
                continue
            for save in parent.iterdir():
                if (save.suffix.lower() not in ('.h5', '.hdf5') or not _regular(save)
                        or save.name.startswith('.')):
                    continue
                try:
                    g, info = _save_info(save)
                    if g != germ:
                        raise ValueError('The Engram belongs to another Germ')
                    saves.append(info)
                except (OSError, ImportError, TypeError, ValueError, RuntimeError, KeyError) as exc:
                    errors.append(f'{save.name}: {exc}')
                    if len(problems) < 100:
                        problems.append(f'{save}: {exc}')
        self._save_location(db, root, file, germ, recording=True, sessions=[session],
                            engrams=saves, ticks=count, next_tick=tick, warnings=errors)

    def _scan(self, db, path, problems, *, find_reports=False):
        def warn(message):
            if len(problems) < 100:
                problems.append(str(message))

        def loose(file):
            try:
                if file.suffix.lower() in ('.h5', '.hdf5'):
                    germ, info = _save_info(file)
                    self._save_location(db, file, None, germ, recording=True,
                                        engrams=[info], next_tick=info['tick'])
                else:
                    self._save_location(db, file, file, _validate_germ(recordings._read(file)))
            except (OSError, ImportError, ValueError, RuntimeError, TypeError, KeyError) as exc:
                warn(f'{file}: {exc}')

        if _regular(path):
            loose(path)
            return
        for root, dirs, files in _walk(path, warn):
            registered = False
            for file in files:
                if find_reports and file.name == 'result.json':
                    db.execute('INSERT OR IGNORE INTO candidates VALUES(?)', (str(file),))
                if _matches(file.name, 'germ') or (
                        file.suffix == '.json' and 'germs' in root.parts and _meta(file).get('schema') == 'vdm.germ.v1'):
                    try:
                        self._index_germ(db, file, root, dirs, files, problems)
                        registered = True
                    except (OSError, ImportError, ValueError, RuntimeError, TypeError, KeyError) as exc:
                        warn(f'{file}: {exc}')
                if file.name == 'job.json' and (root / 'files').is_dir():
                    job = _meta(file)
                    if job.get('kind') == 'analysis' and isinstance(job.get('params', {}), dict):
                        _report_links(db, job, root / 'files', _sources(job, ()))
            if registered:
                if 'engrams' in dirs:
                    dirs.remove('engrams')
            else:
                for file in files:
                    if file.suffix.lower() in ('.h5', '.hdf5'):
                        loose(file)
            if 'report.html' in {p.name for p in files}:
                # Nested external reports have a definite owner. Generic sealed results
                # record only a basename, so never guess ownership by name alone.
                for parent in (root, *root.parents):
                    if db.execute('SELECT 1 FROM locations WHERE path=?', (str(parent),)).fetchone():
                        db.execute('INSERT OR IGNORE INTO reports VALUES(?,?,?)',
                                   (str(root / 'report.html'), str(parent), root.name))
                        break

    def refresh(self):
        """Rescan permitted roots without following linked directory trees or reading logs."""
        problems = []
        with self._open(True) as db:
            db.execute('DELETE FROM locations')
            db.execute('DELETE FROM reports WHERE path IN (SELECT path FROM detached)')
            db.execute('DELETE FROM detached')
            db.execute('CREATE TEMP TABLE candidates(path TEXT PRIMARY KEY)')
            for path in dict.fromkeys((self.root, *self.inputs)):
                self._scan(db, path, problems, find_reports=True)
            for result, in db.execute('SELECT path FROM candidates'):
                _link_detached(db, Path(result))
            stale = [row[0] for row in db.execute('SELECT DISTINCT path FROM reports')
                     if not _regular(Path(row[0]))]
            db.executemany('DELETE FROM reports WHERE path=?', ((p,) for p in stale))
            total, runs = db.execute('SELECT COUNT(DISTINCT gid),sum(recording) FROM locations').fetchone()
        return dict(total=total, runs=runs or 0, warnings=problems)

    @staticmethod
    def _overview(db, gid):
        main = db.execute('SELECT * FROM locations WHERE gid=? '
                          "ORDER BY recording DESC, germ_path<>'' DESC, modified DESC, path LIMIT 1",
                          (gid,)).fetchone()
        if not main:
            raise ValueError('Germ not found. Refresh the workspace index.')
        germ = json.loads(main['data'])['germ']
        cfg = germ['initial_configuration']
        latest = db.execute("SELECT latest_engram FROM locations WHERE gid=? AND latest_engram<>'' "
                            "ORDER BY tick DESC,modified DESC,path LIMIT 1", (gid,)).fetchone()
        runs = db.execute('SELECT sum(recording) FROM locations WHERE gid=?', (gid,)).fetchone()[0]
        reports = db.execute(
            'SELECT COUNT(DISTINCT r.path) FROM locations l JOIN reports r ON '
            "(r.source=l.path OR substr(r.source,1,length(l.path)+1)=l.path||'/') WHERE l.gid=?",
            (gid,)).fetchone()[0]
        birth = db.execute("SELECT germ_path FROM locations WHERE gid=? AND germ_path<>'' "
                           "ORDER BY recording ASC,modified DESC LIMIT 1", (gid,)).fetchone()
        rt = cfg.get('runtime')
        return dict(id=gid, name=germ['assigned_name'], source_sha256=germ['source_sha256'],
                    genesis_timestamp_utc=germ['genesis_timestamp_utc'], seed=cfg.get('seed'),
                    neurons=cfg.get('N'), walkers=cfg.get('walkers'),
                    version=rt.get('version', '') if isinstance(rt, dict) else '',
                    path=main['path'], germ_path=birth[0] if birth else '',
                    latest_engram=latest[0] if latest else '', run_count=runs, report_count=reports)

    def germs(self, query='', offset=0, limit=50):
        offset, limit = _page(offset, limit)
        with self._open() as db:
            db.execute('BEGIN')
            if query.strip().isdigit() and len(query.strip()) <= 10:
                where = " WHERE CAST(json_extract(data,'$.germ.initial_configuration.seed') AS TEXT)=?"
                values = (query.strip(),)
            else:
                where = ' WHERE instr(lower(name),lower(?)) OR instr(gid,lower(?)) OR instr(lower(path),lower(?))'
                values = (query.strip(),) * 3
            total = db.execute('SELECT count(DISTINCT gid) FROM locations' + where, values).fetchone()[0]
            ids = db.execute('SELECT gid FROM locations' + where +
                             ' GROUP BY gid ORDER BY max(stamp) DESC, gid LIMIT ? OFFSET ?',
                             (*values, limit, offset))
            items = [self._overview(db, r[0]) for r in ids]
        return dict(items=items, total=total, offset=offset, limit=limit)

    def germ(self, id, offset=0, limit=50):
        offset, limit = _page(offset, limit)
        with self._open() as db:
            db.execute('BEGIN')
            info = self._overview(db, id)
            data = db.execute('SELECT data FROM locations WHERE path=?', (info['path'],)).fetchone()
            germ = json.loads(data[0])['germ']
            runs = []
            for raw, in db.execute('SELECT data FROM locations WHERE recording AND gid=? '
                                   'ORDER BY modified DESC,path LIMIT ? OFFSET ?', (id, limit, offset)):
                row = json.loads(raw)
                row.pop('germ')
                row['reports'] = []
                linked = db.execute(
                    "SELECT path,name,source FROM reports WHERE source=? OR instr(source, ?||'/')=1 "
                    "GROUP BY path ORDER BY path DESC", (row['path'], row['path']))
                for path, name, source in linked:
                    result = Path(path).with_name('result.json')
                    row['reports'].append(dict(path=path, name=name, source=source,
                                               result=str(result) if _regular(result) else ''))
                runs.append(row)
        return dict(info, germ=germ, runs=runs, offset=offset, limit=limit, total=info['run_count'])
