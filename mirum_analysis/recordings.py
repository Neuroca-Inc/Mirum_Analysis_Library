"""Read-only native recording directory and immutable Germ inspection.

Use the Germ v1 canonical digest and native Engram-v2 filename grammar.
The IO pair count describes matching filenames. Inspection also verifies the
IO envelope digest and boundary, without loading organism state or a runtime.
"""
from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from itertools import islice
import json
import os
from pathlib import Path
import re
import stat

from . import nexus_paths as paths_io


MAX_DIRS, MAX_DEPTH, MAX_RUNS = 2048, 8, 512
MAX_ENTRIES, MAX_SESSIONS, MAX_SAVES = 4096, 256, 256
MAX_METADATA = 256 * 1024
_GERM_FIELDS = {"schema", "assigned_name", "genesis_timestamp_utc", "source_sha256",
                "initial_configuration", "germ_sha256"}
_SAVE = re.compile(r"(.+)\.(engram|pinned)\.b([A-Za-z0-9_-]+)\.s([0-9]{6,18})\.t([0-9]{12,18})\.h5")
_IO = {"mirum.io.sphere_keyboard_state.v3", "mirum.io.virtual_keyboard_state.v1"}


@contextmanager
def _folder(path):
    """Pin each absolute path component without dereferencing symlinks."""
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Expected a direct recording path")
    if not hasattr(os, "O_NOFOLLOW") or os.scandir not in os.supports_fd:
        raise ValueError("Run inspection requires descriptor-relative directory access")
    mode = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, mode)
    try:
        for name in path.parts[1:]:
            parent, fd = fd, os.open(name, mode, dir_fd=fd)
            os.close(parent)
        yield fd
    finally:
        os.close(fd)


def _entries(path, warnings=None):
    dirs, files = [], {}
    try:
        with _folder(path) as fd, os.scandir(fd) as items:
            for i, entry in enumerate(islice(items, MAX_ENTRIES + 1)):
                if i == MAX_ENTRIES:
                    if warnings is not None:
                        warnings.append(f"Only the first {i} entries of {path.name} were inspected.")
                    break
                if entry.name.startswith("."):
                    continue
                try:
                    entry.name.encode("utf-8")
                    if entry.is_dir(follow_symlinks=False):
                        dirs.append(entry.name)
                    elif entry.is_file(follow_symlinks=False):
                        info = entry.stat(follow_symlinks=False)
                        if stat.S_ISREG(info.st_mode):
                            files[entry.name] = info.st_size
                except (OSError, UnicodeError):
                    continue
    except OSError:
        if warnings is not None:
            warnings.append(f"Cannot inspect {path.name}.")
    return sorted(dirs), files


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def _unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("Duplicate JSON keys")
    return value


def _read(path, limit=MAX_METADATA):
    try:
        with _folder(path.parent) as fd:
            file = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(file, "rb") as handle:
                meta = os.fstat(handle.fileno())
                if not stat.S_ISREG(meta.st_mode) or meta.st_size > limit:
                    raise ValueError
                raw = handle.read(limit + 1)
        if len(raw) > limit:
            raise ValueError
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        if not isinstance(obj, dict):
            raise ValueError
        _canonical(obj)  # Reject nonfinite floats and invalid Unicode at every depth.
        return obj
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        raise ValueError(f"Unreadable, invalid, or oversized {path.name}") from exc


def _birth(germ):
    if set(germ) != _GERM_FIELDS or germ.get("schema") != "vdm.germ.v1":
        raise ValueError("Unsupported or incomplete Germ v1 record")
    for field in ("source_sha256", "germ_sha256"):
        digest = germ[field]
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"Malformed {field}")
    cfg = germ["initial_configuration"]
    if not isinstance(cfg, dict) or not cfg:
        raise ValueError("Missing birth configuration")
    stamp = germ["genesis_timestamp_utc"]
    if not isinstance(stamp, str) or not re.fullmatch("[0-9]{8}T[0-9]{6}Z", stamp):
        raise ValueError("Invalid birth timestamp")
    datetime.strptime(stamp, "%Y%m%dT%H%M%SZ")
    name = germ["assigned_name"]
    tail = sha256(_canonical(cfg)).hexdigest()[:10]
    if not isinstance(name, str) or not re.fullmatch(
            r"[a-z][a-z0-9]*_[a-z][a-z0-9]*_" + tail + "_" + stamp, name):
        raise ValueError("Assigned name, configuration or timestamp disagree")


def _artifacts(path, files):
    return [dict(name=n, path=str(path / n), bytes=files[n]) for n in sorted(files)]


def _sessions(path, names, warnings, detail, flat=False):
    result = []
    names = [n for n in names if n.startswith("session-")]
    if flat:
        names.append("")
    if len(names) > MAX_SESSIONS:
        warnings.append(f"Showing the latest {MAX_SESSIONS} session directories.")
    for name in names[-MAX_SESSIONS:]:
        folder = path / name
        _, files = _entries(folder, warnings)
        start = end = None
        ends = [n for n in files if paths_io.logical(n) == "end.json"]
        if ends:
            try:
                if len(ends) != 1:
                    raise ValueError("Multiple end records")
                record = _read(folder / ends[0])
                a, b = record.get("start"), record.get("next_tick")
                if type(a) is not int or type(b) is not int or not 0 <= a <= b:
                    raise ValueError("Invalid session clock")
                start, end = a, b
            except ValueError as exc:
                warnings.append(f"{name} · {exc}")
        result.append(dict(name=name or path.name, path=str(folder), start=start, next_tick=end,
                           ticks=None if end is None else end - start, closed=end is not None,
                           artifacts=_artifacts(folder, files) if detail else []))
    return result


def _io_matches(path, germ, branch, tick):
    try:
        obj = _read(path, 1024 * 1024)
        p = obj.get("payload")
        return (isinstance(p, dict) and isinstance(p.get("schema"), str) and p["schema"] in _IO
                and p.get("germ_sha256") == germ and p.get("branch_id") == branch
                and type(p.get("next_tick")) is int and p["next_tick"] == tick
                and isinstance(p.get("device"), dict)
                and obj.get("sha256") == sha256(_canonical(p)).hexdigest())
    except ValueError:
        return False


def _saves(folder, germ, warnings, detail):
    dirs, files = _entries(folder, warnings)
    pairs = _entries(folder / "io_device", warnings)[1] if "io_device" in dirs else {}
    result = []
    for name, size in files.items():
        matched = _SAVE.fullmatch(name)
        nexus = paths_io.PREFIXED.fullmatch(name)
        part = nexus and paths_io.ENGRAM.fullmatch(nexus["kind"])
        if matched:
            identity, kind, branch, seq, clock = matched.groups()
        elif part and nexus["extension"] in (".h5", ".hdf5"):
            identity = nexus["name"]
            kind, branch, seq, clock = part.groups()
            if not germ or identity != germ["assigned_name"] or nexus["id"] != germ["germ_sha256"]:
                warnings.append("Skipped an Engram for another Germ.")
                continue
        else:
            continue
        tick = int(clock)
        io = None
        if germ and identity == germ["assigned_name"] and tick > 0:
            branch_sha = sha256(branch.encode()).hexdigest()[:16]
            key = f"{germ['germ_sha256']}.{branch_sha}.t{tick:012d}.json"
            if key in pairs:
                io = str(folder / "io_device" / key)
        result.append(dict(name=name, path=str(folder / name), bytes=size, tick=tick,
                           branch=branch, sequence=int(seq), kind=kind, paired=bool(io), embedded=bool(part),
                           io_path=io, io_verified=None))
    result.sort(key=lambda item: (item["tick"], item["sequence"]), reverse=True)
    if len(result) > MAX_SAVES:
        warnings.append(f"Showing the latest {MAX_SAVES} checkpoint files.")
        result = result[:MAX_SAVES]
    if detail:
        for item in result:
            if item["embedded"]:
                try:
                    from .nexus_engram import describe, read_device
                    meta = describe(item["path"])
                    paths_io.check_identity(item["name"], meta["germ"], meta)
                    item["io_verified"] = isinstance(read_device(item["path"]), dict)
                except (OSError, KeyError, TypeError, ValueError, RuntimeError, ImportError) as exc:
                    item["io_verified"] = False
                    warnings.append(f"Cannot verify embedded device at tick {item['tick']}: {exc}")
            elif item["paired"]:
                item["io_verified"] = _io_matches(Path(item["io_path"]), germ["germ_sha256"],
                                                  item["branch"], item["tick"])
                if not item["io_verified"]:
                    warnings.append(f"IO digest or identity check failed at tick {item['tick']}.")
    return result


def _inspect(path, dirs, files, detail):
    warnings = []
    germ, computed, valid = {}, None, False
    try:
        germs = [n for n in files if paths_io.logical(n) == "germ.json"]
        if len(germs) != 1:
            raise ValueError("Select one Germ record")
        germ = _read(path / germs[0])
        if "assigned_name" in germ and "germ_sha256" in germ:
            for name in files:
                paths_io.check_identity(name, germ)
        computed = sha256(_canonical({k: v for k, v in germ.items() if k != "germ_sha256"})).hexdigest()
        _birth(germ)
        if computed != germ["germ_sha256"]:
            raise ValueError("Germ digest mismatch")
        valid = True
    except ValueError as exc:
        warnings.append(str(exc))
    cfg = germ.get("initial_configuration")
    cfg = cfg if isinstance(cfg, dict) else {}
    runtime = cfg.get("runtime")
    runtime = runtime if isinstance(runtime, dict) else {}
    flat = any(paths_io.logical(n) in ("end.json", "events.jsonl", "pulses.jsonl") for n in files)
    sessions = _sessions(path, dirs, warnings, detail, flat)
    saves = _saves(path / "engrams", germ if valid else {}, warnings, detail) if "engrams" in dirs else []
    intervals = sorted((s["start"], s["next_tick"]) for s in sessions if s["closed"])
    next_tick = None
    ticks = 0
    for start, end in intervals:
        if next_tick is not None and start != next_tick:
            warnings.append(f"Session boundary {next_tick} does not match start {start}.")
        ticks += max(0, end - max(next_tick or 0, start))
        next_tick = max(next_tick or 0, end)
    def text(value):
        return value[:256] if isinstance(value, str) else ""
    def number(key):
        return cfg[key] if type(cfg.get(key)) is int else None
    assigned = text(germ.get("assigned_name"))
    entry = dict(path=str(path), name=assigned if valid else path.name, assigned_name=assigned,
                 germ_sha256=text(germ.get("germ_sha256")), source_sha256=text(germ.get("source_sha256")),
                 genesis_timestamp_utc=text(germ.get("genesis_timestamp_utc")),
                 version=text(runtime.get("version")), seed=number("seed"), neurons=number("N"),
                 walkers=number("walkers"), valid=valid, ticks=ticks, next_tick=next_tick,
                 session_count=len(sessions), engram_count=len(saves), embedded_count=sum(
                     e["embedded"] for e in saves), paired_count=sum(
                     e["paired"] for e in saves), warnings=warnings)
    if detail:
        entry.update(germ=germ, computed_sha256=computed, sessions=sessions, engrams=saves,
                     artifacts=_artifacts(path, files))
    return entry


def inspect_germ(path: Path) -> dict:
    """Validate one standalone identity, including a multi-Germ directory."""
    path = Path(path).expanduser().absolute()
    germ = _read(path)
    _birth(germ)
    paths_io.check_identity(path.name, germ)
    actual = sha256(_canonical({k: v for k, v in germ.items() if k != "germ_sha256"})).hexdigest()
    if actual != germ["germ_sha256"]:
        raise ValueError("Germ digest mismatch")
    return germ


def inspect_run(path: Path) -> dict:
    """Read a run or its germ.json. Count only distinct closed-session ticks."""
    path = Path(path).expanduser().absolute()
    if paths_io.logical(path.name) == "germ.json":
        path = path.parent
    dirs, files = _entries(path)
    if not any(paths_io.logical(n) == "germ.json" for n in files):
        raise ValueError("Choose a recording directory containing a regular germ.json")
    return _inspect(path, dirs, files, True)


def discover(roots: dict[str, Path]) -> list[dict]:
    """Bounded breadth-first search, omitting hidden files and linked trees."""
    pending = deque((label, Path(p).expanduser().absolute(), 0) for label, p in roots.items())
    seen, result = set(), []
    while pending and len(seen) < MAX_DIRS and len(result) < MAX_RUNS:
        label, path, depth = pending.popleft()
        if path in seen:
            continue
        seen.add(path)
        dirs, files = _entries(path)
        if any(paths_io.logical(n) == "germ.json" for n in files):
            result.append(dict(_inspect(path, dirs, files, False), root=label))
            continue
        if depth < MAX_DEPTH:
            for name in dirs:
                if len(pending) >= MAX_DIRS:
                    break
                if name not in {"__pycache__", "node_modules"}:
                    pending.append((label, path / name, depth + 1))
    return sorted(result, key=lambda r: (r["genesis_timestamp_utc"], r["path"]), reverse=True)
