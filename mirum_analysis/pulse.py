"""Read-only pulse reconstruction and detached walker diagnostics. See docs/pulse.md."""
from collections import Counter, deque
import csv
import gzip
import io
import hashlib
import json
import math
from pathlib import Path
from . import nexus_paths as paths_io

import numpy as np


SURFACES = ("heat", "cold", "excitation", "inhibition", "void_ray", "memory_ray",
            "frontier", "cycle", "sentinel")
WIDTH = len(SURFACES)
NAMES = ("pulses.jsonl", "pulses.jsonl.gz", "pulses.jsonl.zst")
BUS = ("bus_trace.json", "presentation.json", "spike_feedback.json")


def _require(condition, why):
    if not condition:
        raise ValueError(why)


def _number(x):
    _require(type(x) in (float, int) and math.isfinite(x), "expected finite number")
    return x


def _count(x):
    _require(type(x) is int and x >= 0, "expected nonnegative integer")
    return x


def _report(metrics, tables, warnings, inputs):
    return {"metrics": metrics, "tables": tables, "warnings": warnings,
            "inputs": [str(f.resolve()) for f in inputs]}


def critical_drive(theta, tau, fraction=0.5, gap=24):
    """Total drive at the first threshold crossing for two deliveries at rest."""
    _count(gap)
    _require(0 <= _number(fraction) <= 1, "first fraction outside [0,1]")
    t, v = np.asarray(tau, dtype=float), np.asarray(theta, dtype=float)
    _require(np.all(np.isfinite(t) & (t >= 1)) and np.all(np.isfinite(v) & (v > 0)),
             "require finite tau >= 1 and threshold > 0")
    return v / np.maximum(fraction, (1 - fraction) + fraction * (1 - 1 / t) ** gap)


def responsivity(initial_threshold, initial_tau, threshold, tau):
    """Compare the same ordered cells under frozen parameters at two boundaries."""
    arrays = [np.asarray(x, dtype=float) for x in (initial_threshold, initial_tau, threshold, tau)]
    _require(all(a.ndim == 1 and a.size and a.shape == arrays[0].shape for a in arrays),
             "require aligned nonempty 1-D cell vectors")
    rows = []
    for d in (0, 1, 6, 24, 120):
        def evaluate(p):
            return [critical_drive(v, t, p, d) for v, t in (arrays[:2], arrays[2:])]
        a, b = evaluate(0.5 if d else 1.)
        shared = float(np.median(a))
        low, high = evaluate(1/3), evaluate(2/3)
        old, new = [(lo <= shared) & (shared < hi) for lo, hi in zip(low, high)]
        rows.append(dict(gap=d, cells=len(a), shared_total=shared,
                         median_abs_pct=float(np.median(np.abs(b / a - 1) * 100)),
                         easier=int((b < a).sum()), harder=int((b > a).sum()),
                         order_cells_before=int(old.sum()), order_cells_after=int(new.sum()),
                         order_gained=int((~old & new).sum()), order_lost=int((old & ~new).sum())))
    return rows


def _segments(folder):
    parts = []
    for d in [*sorted((folder / "archived").glob("*")), folder]:
        if not d.is_dir():
            continue
        options = paths_io.matches(d, NAMES)
        _require(len(options) <= 1, f"ambiguous pulse log in {d}")
        parts.extend(options)
    return parts


def _read(path):
    if path.suffix == ".gz":
        return gzip.open(path, "rb")
    if path.suffix == ".zst":
        try:
            import zstandard
        except ImportError as exc:
            raise ValueError("Install zstandard to read .zst pulses") from exc
        return io.BufferedReader(zstandard.open(path, "rb"))
    return path.open("rb")


def _groups(path, files):
    if path.is_file():
        return [([path], None)]
    direct = _segments(path)
    children = sorted(p for p in path.glob("session-*") if p.is_dir())
    _require(not (children and direct), "select direct pulse logs or a session directory")
    groups = []
    identities = []
    for d in children or [path]:
        parts = _segments(d) if children else direct
        _require(parts, f"no pulse stream in {d}")
        summary = None
        end = paths_io.one(d, "end.json")
        if end.is_file():
            summary = json.loads(end.read_bytes())
            files.append(end)
        if len(children) > 1:
            _require(summary and summary.get("runtime", {}).get("runtime_sha256"),
                     "joining sessions requires end.json with runtime identity")
            identities.append(summary["runtime"])
        groups.append((parts, summary))
    _require(all(x == identities[0] for x in identities), "incompatible session identities")
    return sorted(groups, key=lambda g: g[1]["start"] if g[1] else 0)


def _observations(r, native):
    if native:
        for o in r["observations"]:
            yield (o["surface"], o["seq"], o["walker"], o["previous"], o["born"],
                   o["hop"], o["origin"], o["source"], o["node"], o["flux"])
    else:
        for seq, wid, prev, born, h, origin, src, node, _, flux, *_ in r["rows"]:
            yield wid % WIDTH, seq, wid, prev, born, h, origin, src, node, flux


def _records(path, files, digest, sessions, *, allow_minimal=False):
    next_firing = None
    for parts, end in _groups(path, files):
        first = None
        files.extend(parts)
        for part in parts:
            with _read(part) as f:
                for line in f:
                    digest.update(line)
                    row = json.loads(line)
                    native = "schema" in row
                    if native:
                        _require(row["schema"] == "mirum.pulses.v1", "unknown pulse schema")
                    tick = _count(row["tick" if native else "t"])
                    if first is None:
                        first = tick
                        if tick == 0:
                            next_firing = 0
                    if row["spikes"]:
                        next_firing = _count(row["spikes"][-1][0]) + 1
                    yield tick, native, row
        _require(first is not None, "empty pulse stream")
        if end is not None:
            if next_firing is not None and "total_firings" in end:
                _require(end["total_firings"] == next_firing, "session firing count mismatch")
            _require((first, tick + 1) == (end["start"], end["next_tick"]),
                     "session tick boundary disagrees with end.json")
            state_keys = {"active", "queued", "seq", "adc", "sie"}
            if not allow_minimal or state_keys.intersection(end):
                _require(state_keys.issubset(end) and end["active"] == row["live"]
                         and end["queued"] == row["waiting"]
                         and row["seq"] == end["seq"] == end["adc"] == end["sie"],
                         "session state disagrees with end.json")
        sessions.append(dict(start_tick=first, end_tick=tick, updates=tick + 1 - first,
                             segments=len(parts)))


def _sequence(seq):
    _require(len(seq) == WIDTH, "expected nine surface cursors")
    return [_count(i) for i in seq]


def _update(records, values, bounds):
    ids = []
    for row in records:
        i = _count(row[0])
        old, new = map(_number, row[-2:])
        _require(bounds[0] <= min(old, new) <= max(old, new) <= bounds[1],
                 "pulse response parameter out of range")
        start, prior = values.get(i, (old, old))
        _require(old == prior, "discontinuous response parameter")
        values[i] = start, new
        ids.append(i)
    _require(len(set(ids)) == len(ids), "duplicate cell update")
    return ids


def _stream(path):
    files, sessions, warnings = [], [], []
    digest = hashlib.sha256()
    visits, fluxes, moved = Counter(), Counter(), Counter()
    delay, innovation, counts = Counter(), Counter(), Counter()
    live, neurons, queued = {}, set(), deque()
    tau, threshold = {}, {}
    charges, deposits = {}, {}
    gain = None
    start = last = first_firing = next_id = eligible = None
    initial_waiting = None
    for tick, native, row in _records(path, files, digest, sessions):
        seq = _sequence(row["seq"])
        readers = (row["adc"], row["sie"]) if native else row["readers"]
        _require(len(readers) == 2 and all(_sequence(c) == seq for c in readers),
                 f"subscriber cursor mismatch at tick {tick}")
        if start is None:
            start, schema = tick, native
            cursor = seq.copy()
            for surface, *_ in _observations(row, native):
                cursor[_count(surface)] -= 1
            _require(min(cursor) >= 0 and (start or not any(cursor)), "invalid initial cursors")
            if not start:
                next_id, eligible = 0, []
            else:
                warnings.append("Partial trace. Pre-window origins, response history and "
                                "incoming predecessor links cannot all be checked.")
        _require(last is None or tick == last + 1, f"gap or overlapping tick {tick}")
        _require(schema == native, "mixed pulse schemas")
        last = tick
        changes = row["tau_changes" if native else "changes"]
        adjusted = _update(changes, tau, (15, 25))
        _require(eligible is None or adjusted == eligible, f"eligibility mismatch at {tick}")
        if native or "intrinsic" in row:
            intrinsic = row["threshold_changes" if native else "intrinsic"]
            _require(_update(intrinsic, threshold, (.018, .045)) == adjusted,
                     "threshold changes disagree with tau eligibility")
            counts["threshold"] += sum(a != b for _, a, b in intrinsic)
        counts["tau"] += sum(r[-2] != r[-1] for r in changes)
        signal = row.get("surprise" if native else "innovation")
        if signal is not None:
            _number(signal)
            innovation["positive" if signal > 0 else "negative" if signal < 0 else "zero"] += 1
        eligible = []
        for sid, node, voltage, charge, e, arrival in row["spikes"]:
            _count(sid)
            _count(node)
            _require(next_id is None or sid == next_id, f"firing ID gap at {tick}")
            next_id = sid + 1
            for value in (voltage, charge, e, arrival):
                _number(value)
            _require(charge != 0, "missing signed charge")
            _require(charge == charges.setdefault(node, charge), "signed charge changed within a cell")
            if tick > start or start == 0:
                _require(arrival == deposits.get(node, 0.0), f"arrival mismatch at {tick}")
                counts["arrivals_checked"] += 1
            if first_firing is None:
                first_firing = tick
            neurons.add(node)
            eligible.append(node)
            queued.append((sid, node, tick))
            counts["positive" if charge > 0 else "negative"] += 1
            counts["firings"] += 1
        _require(len(eligible) == len(set(eligible)), "duplicate firing by one cell")
        born_now, seen = {}, set()
        deposits.clear()
        for k, q, wid, prev, born, h, origin, src, node, flux in _observations(row, native):
            _require(_count(k) == _count(wid) % WIDTH and _count(q) == cursor[k],
                     f"surface sequence mismatch at {tick}")
            _require(_count(born) + _count(h) <= tick and wid not in seen,
                     f"invalid age or duplicate walker at {tick}")
            _count(origin)
            _count(node)
            _number(flux)
            seen.add(wid)
            cursor[k] += 1
            visits[k] += 1
            if h == 0:
                _require(wid not in live and origin == node and src == prev == -1 and flux == 0,
                         f"invalid pulse origin at {tick}")
                family = wid // WIDTH
                stem = born_now.setdefault(family, (origin, born, set()))
                _require(stem[:2] == (origin, born), "sibling origins disagree")
                stem[2].add(k)
            else:
                if tick == start and start:
                    _require(0 <= prev < q and src >= 0, "invalid prior link")
                    counts["boundary_hops"] += 1
                else:
                    _require(live.get(wid) == (prev, src, h - 1, origin, born),
                             f"path discontinuity for walker {wid} at {tick}")
                deposits[node] = deposits.get(node, 0.0) + flux
                if born >= start and origin in charges:
                    # A control can set gain to zero. The first known hop fixes
                    # the observed scale, which all subsequent hops must share.
                    charge = charges[origin]
                    if gain is None and h <= 100:
                        gain = math.ldexp(flux * WIDTH / charge, h)
                        _require(gain >= 0 and math.isfinite(gain), "invalid inferred gain")
                    if gain is not None:
                        expected = gain * charge * math.ldexp(1., -h) / WIDTH
                        _require(math.isclose(flux, expected, rel_tol=1e-12),
                                 f"inconsistent signed flux at {tick}")
                        counts["flux_checked"] += 1
                moved[k] += 1
                fluxes[k] += abs(flux)
            live[wid] = (q, node, h, origin, born)
        for family, (origin, born, siblings) in born_now.items():
            _require(len(siblings) == WIDTH, f"partial family {family} at {tick}")
            if born >= start:
                _require(queued and queued.popleft() == (family, origin, born),
                         f"launch does not match queued firing at {tick}")
            else:
                counts["pre_window"] += 1
            delay[tick - born] += 1
        for wid, reason in row["closed"]:
            _count(wid)
            if tick == start and start and reason == "no_edge" and wid not in live:
                counts["boundary_closures"] += 1
                continue
            _require(wid in live, f"unknown walker closure at {tick}")
            del live[wid]
        _require(len(live) == _count(row["live"]) and live.keys() <= seen and cursor == seq,
                 f"unaccounted walker or cursor at tick {tick}")
        waiting = _count(row["waiting" if native else "queued"])
        if initial_waiting is None:
            initial_waiting = waiting - len(queued) + counts["pre_window"]
            _require(start or initial_waiting == 0, "unexpected backlog at birth")
        _require(initial_waiting >= counts["pre_window"]
                 and waiting == len(queued) + initial_waiting - counts["pre_window"],
                 f"queue mismatch at tick {tick}")
        counts["peak_live"] = max(counts["peak_live"], len(live))
        counts["peak_waiting"] = max(counts["peak_waiting"], waiting)
    _require(start is not None, "missing pulse stream")
    summary = dict(updates=last - start + 1, start_tick=start, end_tick=last,
                   first_firing_tick=first_firing, firings=counts["firings"],
                   positive_charges=counts["positive"], negative_charges=counts["negative"],
                   cells_fired=len(neurons), tau_changes=counts["tau"],
                   threshold_changes=counts["threshold"], launches=WIDTH * sum(delay.values()),
                   delayed_families=sum(delay.values()) - delay[0], max_delay=max(delay, default=None),
                   announcements=sum(visits.values()), peak_live=counts["peak_live"],
                   final_live=len(live), peak_waiting=counts["peak_waiting"], waiting=waiting,
                   pre_window_launches=counts["pre_window"] * WIDTH,
                   boundary_hops=counts["boundary_hops"], boundary_closures=counts["boundary_closures"],
                   inferred_gain=gain, flux_checked=counts["flux_checked"],
                   firing_arrivals_checked=counts["arrivals_checked"], adc_and_sie_match=True,
                   pulse_log_sha256=digest.hexdigest())
    if initial_waiting:
        summary["opening_queue"] = initial_waiting
    if innovation:
        summary.update({f"innovation_{name}": innovation[name] for name in ("positive", "negative", "zero")})
    tables = dict(pulse_sessions=sessions,
                  pulse_surfaces=[dict(surface=name, visits=visits[k], traversals=moved[k],
                                       absolute_flux=fluxes[k]) for k, name in enumerate(SURFACES)],
                  launch_delay=[dict(delay_ticks=d, families=n) for d, n in sorted(delay.items())])
    ids = sorted(tau.keys() & threshold.keys())
    if ids:
        tables["responsivity"] = responsivity(*[[values[i][index] for i in ids]
                                                for index in (0, 1) for values in (threshold, tau)])
        warnings.append("Responsivity covers cells with paired parameter records only, "
                        "from first observed pre-update to last observed post-update.")
    return _report(summary, tables, warnings, files)


def _trajectory(path):
    cells, totals, peaks = set(), Counter(), Counter()
    first = prev = first_firing = None
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            tick = _count(int(row["t"]))
            if first is None:
                first = tick
            _require(prev is None or tick == prev + 1, f"tick gap at {tick}")
            prev = tick
            ids = [_count(int(site)) for site in row["sites"].split()]
            _require(len(ids) == len(set(ids)) == int(row["bursts"]), "spike count disagrees with sites")
            if ids and first_firing is None:
                first_firing = tick
            cells.update(ids)
            for key in ("bursts", "families", "announcements", "flux_effect", "fixed_effect", "one_tick"):
                totals[key] += _count(int(row[key]))
            waiting, active = _count(int(row["waiting"])), _count(int(row["active"]))
            _require(int(row["announcements"]) >= WIDTH * int(row["families"]),
                     "more launches than visits")
            if first == 0:
                _require(totals["bursts"] - totals["families"] == waiting, "family count mismatch")
            peaks["active"] = max(peaks["active"], active)
            peaks["waiting"] = max(peaks["waiting"], waiting)
    _require(first is not None, "empty trajectory")
    return dict(arm=path.stem, start_tick=first, end_tick=prev, updates=prev - first + 1,
                firings=totals["bursts"], first_firing_tick=first_firing, cells_fired=len(cells),
                launches=WIDTH * totals["families"], announcements=totals["announcements"],
                peak_live=peaks["active"], peak_waiting=peaks["waiting"], final_live=active,
                waiting=waiting, arrival_immediate_decisions=totals["flux_effect"],
                timing_immediate_decisions=totals["one_tick"],
                fixed_identity_same_drive_decisions=totals["fixed_effect"])


def compare_trajectories(path_a, path_b):
    """Compare recorded histories on identical tick support with bounded memory."""
    from itertools import zip_longest

    fields = ("firing", "bursts", "tau", "v", "W", "adj", "routes", "gate", "scale", "threshold")
    counts, first = Counter(), {}
    prev = None
    with Path(path_a).open(encoding="utf-8-sig", newline="") as a, \
         Path(path_b).open(encoding="utf-8-sig", newline="") as b:
        for left, right in zip_longest(csv.DictReader(a), csv.DictReader(b)):
            _require(left and right and left["t"] == right["t"], "mismatched trajectory ticks")
            tick = int(left["t"])
            _require(prev is None or tick == prev + 1, "trajectory tick gap")
            prev = tick
            for name in fields:
                if left[name] != right[name]:
                    counts[name] += 1
                    first.setdefault(name, tick)
            counts["firing_xor"] += len(set(left["sites"].split()) ^ set(right["sites"].split()))
    _require(prev is not None, "empty comparison")
    return dict(firing_xor=counts["firing_xor"],
                changes=[dict(field=k, changed_ticks=counts[k], first_tick=first.get(k)) for k in fields])


def _table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        names = set(reader.fieldnames or ())
        if {"sites", "families", "bursts", "flux_effect"} <= names:
            metrics = _trajectory(path)
        elif {"sent", "applied", "w_changes", "receptor"} <= names:
            delayed, ids, changed = Counter(), set(), 0
            for row in reader:
                _require(row["receptor"] and row["receptor"] not in ids, "duplicate or missing receipt")
                ids.add(row["receptor"])
                delayed[_count(int(row["applied"]) - int(row["sent"]))] += 1
                changed += _count(int(row["w_changes"])) > 0
            _require(ids, "no applied receipts")
            return _report(dict(applied=len(ids), changed_w_units=changed),
                           {"motion_delay": [dict(ticks=d, receipts=n) for d, n in sorted(delayed.items())]},
                           ["Applied receipts only. Pending units are outside this table."], [path])
        elif {"visit_positions_compared", "visit_positions_different", "dropped"} <= names:
            prev, start = None, None
            metrics = Counter()
            for row in reader:
                t = _count(int(row["t"]))
                _require(prev is None or t == prev + 1, "gap in withdrawal records")
                prev = t
                drop = _count(int(row["dropped"]))
                metrics["withdrawn_scout_spikes"] += drop
                if drop and start is None:
                    start = t
                if start is not None and t > start:
                    for k in ("visit_positions_compared", "visit_positions_different", "visit_unpaired",
                              "W_values_different", "adj_different"):
                        metrics[k] += _count(int(row[k]))
                    _require(int(row["visit_positions_different"]) <= int(row["visit_positions_compared"]),
                             "invalid visit comparison")
            _require(start is not None and prev > start, "need observations following withdrawal")
            metrics = dict(metrics, withdrawal_tick=start, comparison_start=start + 1, end_tick=prev)
        else:
            raise ValueError("expected reconstructed trajectory, motion receipt or stock difference CSV")
    return _report(metrics, {}, ["Computed from a derived CSV. Raw routes and membrane states unavailable."],
                   [path])


def _flag(x):
    _require(type(x) is bool, "invalid boolean observation")
    return x


def _bus(files):
    metrics, tables, warnings = {}, {}, ["Detached walker study. Scout spikes are visit-derived records. "
                                        "These summaries do not measure membrane firings."]
    for f in files:
        data = json.loads(f.read_bytes())
        _require(isinstance(data, list) and data, "expected walker report list")
        table = []
        if "published" in data[0]:
            for r in data:
                distinct, unique = _count(r["distinct"]), _count(r["motor_unique"])
                sent, rx, pending = map(_count, (r["published"], r["received"], r["pending"]))
                _require(distinct <= _count(r["touches"]) and unique <= _count(r["motor_entries"]),
                         "inconsistent visit counts")
                table.append(dict(graph=r["input"], touches=r["touches"], distinct=distinct,
                                  scout_spikes=_count(r["spikes"]), published=sent, received=rx, pending=pending,
                                  packet_residual=sent - rx - pending, motor_unique=unique,
                                  regional_share=_count(r["regional_ids"]) / distinct if distinct else None))
            tables["walker_bus"] = table
            metrics.update(published=sum(i["published"] for i in table),
                           received=sum(i["received"] for i in table),
                           packets_balanced=all(i["packet_residual"] == 0 for i in table))
            if not metrics["packets_balanced"]:
                warnings.append("Sent, received and pending packet counts disagree.")
        elif "batches" in data[0]:
            for r in data:
                for b in r["batches"]:
                    row = dict(graph=r["graph"], batch=b["batch"],
                               stock_changed=_flag(b["changed_stock_on_reversal"]),
                               interleaved_changed=_flag(b["changed_candidate_on_reversal"]),
                               same_adc=_flag(b["same_adc_metrics"]),
                               contributing_sources=sum(_count(v) > 0 for v in b["sources"].values()))
                    for name in ("observed", "representative", "all_distinct_diagnostic"):
                        receiver = b[name]
                        row[name + "_ops_and_lanes"] = (_count(receiver["active_ops"]) > 0
                                                       and _count(receiver["active_lanes"]) > 0)
                    table.append(row)
            _require(table, "no batches")
            metrics.update(batches=len(table), stock_reversal_changes=sum(b["stock_changed"] for b in table),
                           interleaved_reversal_changes=sum(b["interleaved_changed"] for b in table))
            tables["walker_order"] = table
        elif "next_changed" in data[0]:
            for r in data:
                n, changed = _count(r["next_visits"]), _count(r["next_changed"])
                _require(0 <= changed <= n and sum(map(_count, r["next_changes_by_specialization"].values()))
                         == changed, "position differences not reconciled")
                table.append(dict(graph=r["graph"], compared=n, changed=changed,
                                  share_changed=changed / n if n else None,
                                  repeat_exact=_flag(r["same_map_repeat_exact"])))
            metrics.update(next_positions_changed=sum(r["changed"] for r in table),
                           next_positions_compared=sum(r["compared"] for r in table),
                           same_map_repeat_exact=all(r["repeat_exact"] for r in table))
            if not metrics["same_map_repeat_exact"]:
                warnings.append("Same-map control diverged. The intervention is not isolated.")
            tables["walker_feedback"] = table
        elif "paired" in data[0]:
            for r in data:
                for condition, p in r["paired"].items():
                    n, hits = _count(p["pairs"]), _count(p["complete_pairs"])
                    _require(hits <= n, "invalid pair counts")
                    table.append(dict(graph=r["graph"], condition=condition, pairs=n, complete=hits,
                                      complete_share=hits / n if n else None))
            metrics["origin_graphs"] = len(data)
            tables["walker_origin_pairs"] = table
        else:
            raise ValueError("unsupported walker report")
    return _report(metrics, tables, warnings, files)


def analyze(path, *, seed=0):
    """Analyze one pulse log, session chain, reconstruction or walker study."""
    path = Path(path).resolve(strict=True)
    try:
        if path.is_file():
            if path.suffix.lower() in (".h5", ".hdf5"):
                from .pulse_engram import read_checkpoints
                return read_checkpoints([path])
            if path.suffix.lower() == ".json":
                return _bus([path])
            if path.suffix.lower() == ".csv":
                return _table(path)
            return _stream(path)
        files = [path / name for name in BUS if (path / name).is_file()]
        reconstruction = path / "reconstruction" if (path / "reconstruction").is_dir() else path
        csvs = sorted(f for f in reconstruction.glob("*.csv")
                      if not f.stem.endswith("_motion") and f.stem != "swaps")
        is_study = any((reconstruction / f).exists() for f in ("swaps.csv", "comparisons.json"))
        direct = _segments(path) or list(path.glob("session-*"))
        _require(sum(map(bool, (files, direct, is_study and csvs))) <= 1,
                 "multiple pulse sources. Select one distinct study or log")
        if files:
            return _bus(files)
        if is_study and csvs:
            rows = [_trajectory(f) for f in csvs]
            return _report({"arms": len(rows), "arm_updates": sum(a["updates"] for a in rows)},
                           {"pulse_arms": rows},
                           ["Each arm is summarized separately. Raw routes are unavailable in these CSVs."],
                           csvs)
        if not direct:
            checkpoints = sorted([*path.glob("*.h5"), *path.glob("*.hdf5")])
            if checkpoints:
                from .pulse_engram import read_checkpoints
                return read_checkpoints(checkpoints)
        return _stream(path)
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError(f"Malformed pulse record in {path.name}: {exc}") from exc
