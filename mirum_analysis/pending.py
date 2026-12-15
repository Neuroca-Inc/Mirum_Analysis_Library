"""Verify native UTE pending queues at every saved boundary against motor journals.

Usage: python -B -m mirum_analysis.pending data/*/run
Use Nexus run folders or session-*/end.json and engrams/*.h5.
A continuation uses its starting checkpoint or the local pending input receipt.
No files referenced by a parent receipt are opened. Output includes exact pending
receptor IDs, in delivery order. Files are opened read-only.
"""
import argparse
import hashlib
import json
from pathlib import Path
if __package__:
    from . import nexus_paths as paths_io
else:
    import nexus_paths as paths_io



def require(cond, detail):
    if not cond:
        raise ValueError(detail)


def unpack(node):
    if not isinstance(node, dict):
        return node
    kind = node['type']
    if kind == 'dict':
        result = {k: unpack(v) for k, v in node['items']}
        require(len(result) == len(node['items']), 'Duplicate key in queue descriptor')
        return result
    if kind in ('list', 'tuple'):
        return [unpack(x) for x in node['items']]
    if kind == 'f64':
        return float.fromhex(node['hex'])
    raise ValueError('Unexpected pending value type ' + kind)


def pending_at(path):
    import h5py
    with h5py.File(path, 'r') as f:
        boundary = json.loads(f['boundary_json'][:].tobytes())
        tick = boundary['next_tick']
        require(tick == boundary['completed_tick'] + 1, f'{path}: checkpoint tick mismatch')
        group = f['entity/sensory_afference']
        raw = group['descriptor'][:].tobytes()
        require(hashlib.sha256(raw).hexdigest() == group.attrs['descriptor_sha256'],
                f'{path}: invalid sensory descriptor digest')
        ute = dict(json.loads(raw)['items'])['UTE']
        pending = unpack(dict(ute['items'])['pending'])
    return tick, pending


def motor_rows(session):
    directories = sorted(p for p in (session/'archived').glob('*') if p.is_dir()) + [session]
    found = False
    for folder in directories:
        files = paths_io.streams(folder, 'motor_traces')
        require(len(files) <= 1, f'{folder}: ambiguous motor streams')
        if not files:
            continue
        found = True
        path = files[0]
        if path.suffix == '.zst':
            import zstandard
            opener = zstandard.open
        elif path.suffix == '.gz':
            import gzip
            opener = gzip.open
        else:
            opener = open
        with opener(path, 'rb') as stream:
            for line in stream:
                # Other record kinds are large. Full parsing belongs to the events panel.
                if any(label in line for label in
                       (b'ute_input', b'afferent_reaction', b'receptor_polled', b'tick_completed')):
                    yield json.loads(line)
    require(found, f'{session}: missing motor stream')


def match(expected, saved, at):
    require(list(expected) == [r['receptor_event_id'] for r in saved],
            f'{at}: pending IDs or order differ')
    for row in saved:
        original = expected[row['receptor_event_id']]
        require(row == original, f'{at}: pending payload differs for {row["receptor_event_id"]}')


def check(root):
    root = Path(root)
    sessions = paths_io.sessions(root)
    require(bool(sessions), f'{root}: no sessions')
    snapshots = {}
    snapshot_germ = None
    for path in sorted((root/'engrams').glob('*.h5')):
        tick, queue = pending_at(path)
        advertised = paths_io.PREFIXED.fullmatch(path.name)
        if advertised:
            require(snapshot_germ in (None, advertised['id']), f'{root}: mixed Engram identities')
            snapshot_germ = advertised['id']
        require(tick not in snapshots, f'{root}: ambiguous boundary {tick}')
        snapshots[tick] = queue
    checks = []
    seen = set()
    pending = {}
    start = at = None
    accepted = polled = 0
    for session in sessions:
        closure = json.loads(paths_io.one(session, 'end.json').read_text())
        if at is None:
            start = at = closure['start']
            if start or closure.get('parent_sha256'):
                if not closure.get('parent_sha256') and start in snapshots:
                    initial = snapshots[start]
                else:
                    receipt = paths_io.one(root, 'parent.json')
                    require(receipt.is_file(), f'{root}: starting Engram or parent receipt required')
                    prior = json.loads(receipt.read_text())
                    initial = prior.get('pending')
                    require(snapshot_germ and prior.get('germ_sha256') == snapshot_germ
                            and prior.get('next_tick') == start
                            and bool(closure.get('parent_sha256'))
                            and prior.get('engram_sha256') == closure['parent_sha256']
                            and isinstance(initial, list), 'Parent receipt disagrees with continuation')
                pending = {row['receptor_event_id']: row for row in initial}
                match(pending, initial, start)
                seen.update(pending)
        require(closure['start'] == at, f'{session}: session gap')
        for row in motor_rows(session):
            kind = row['trace_kind']
            if kind in ('ute_input', 'afferent_reaction') and row.get('delivery_stage') == 'accepted':
                rid = row['receptor_event_id']
                require(rid and rid not in seen, f'{session}: duplicate or missing acceptance ID')
                seen.add(rid)
                pending[rid] = {k: v for k,v in row.items() if k not in
                                ('trace_kind','delivery_stage','endo_tick','run_elapsed_s','ts','wall_time_s')}
                accepted += 1
            elif kind == 'receptor_polled':
                rid = row['receptor_event_id']
                require(rid in pending, f'{session}: unpaired poll {rid}')
                del pending[rid]
                polled += 1
            elif kind == 'tick_completed':
                require(row['tick'] == at and row['next_endo_tick'] == at + 1,
                        f'{session}: expected tick {at}')
                at += 1
                if at in snapshots and at != closure['next_tick']:
                    match(pending, snapshots[at], at)
                    checks.append({'next_tick': at, 'pending_ids': list(pending)})
        require(closure['next_tick'] == at, f'{session}: completion mismatch')
        # Stop may accept additional text after tick_completed and before save.
        if at in snapshots:
            match(pending, snapshots[at], at)
            checks.append({'next_tick': at, 'pending_ids': list(pending)})
    require(bool(checks) and checks[-1]['next_tick'] == at, f'{root}: final checkpoint missing')
    return dict(run=root.parent.name + '/' + root.name, start=start, next_tick=at,
                accepted=accepted, polled=polled, pending_ids=list(pending),
                checkpoints=checks, status='verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', type=Path, nargs='+')
    args = parser.parse_args()
    print(json.dumps([check(root) for root in args.runs], indent=2))
