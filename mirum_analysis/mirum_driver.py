"""Process adapter for an explicitly selected, external Mirum 0.6 runtime.

Launch the result of prepare() with stdin=PIPE, keep it open while running,
and send UTF-8 JSON lines with op pause, resume, stop, or text (plus text).
Only the child imports the selected runtime. It owns one new output tree.
"""
from __future__ import annotations

from collections import defaultdict, deque
from contextlib import closing
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import math
import os
from pathlib import Path
import queue
import re
import signal
import sqlite3
import sys
from tempfile import NamedTemporaryFile
import threading


# Default, minimum, maximum. These are bounds for dashboard submissions.
_BOUNDS = {
    "seed": (0, 0, 2**32 - 1), "neurons": (1000, 16, 1_000_000),
    "k": (12, 1, 1024), "walkers": (27000, 9, 10_000_000),
    "hops": (3, 1, 1024), "ticks": (1000, 1, 10_000_000),
    "every": (100, 1, 10_000_000), "keep": (10, 1, 10000),
}


def _message_size(text):
    if not isinstance(text, str) or not text:
        raise ValueError("Provide nonempty text")
    size = len(text.encode("utf-8"))
    if size > 65536:
        raise ValueError("Text exceeds 65536 UTF-8 bytes")
    return size


def validate(params: dict) -> dict:
    """Return a complete, JSON-serializable launch configuration."""
    if not isinstance(params, dict):
        raise ValueError("Expected a launch parameter object")
    cfg = dict(name="mirum", surname="native", paused=False, schedule=[])
    cfg.update({key: bounds[0] for key, bounds in _BOUNDS.items()})
    extra = params.keys() - cfg.keys()
    if extra:
        raise ValueError(f"Unknown parameters: {sorted(extra)}")
    cfg.update(params)
    for key, (_, lo, hi) in _BOUNDS.items():
        if type(cfg[key]) is not int or not lo <= cfg[key] <= hi:
            raise ValueError(f"{key} must be an integer in {lo}..{hi}")
    if cfg["k"] >= cfg["neurons"]:
        raise ValueError("k must be smaller than neurons")
    for key in ("name", "surname"):
        if not isinstance(cfg[key], str) or not re.fullmatch("[a-z][a-z0-9]{0,31}", cfg[key]):
            raise ValueError(f"{key} must match [a-z][a-z0-9]{{0,31}}")
    if type(cfg["paused"]) is not bool:
        raise ValueError("paused must be boolean")
    events = cfg["schedule"]
    if not isinstance(events, list) or len(events) > 4096:
        raise ValueError("schedule must be a list of up to 4096 messages")
    size = 0
    for event in events:
        if not isinstance(event, dict) or event.keys() != {"tick", "text"}:
            raise ValueError("Expected {tick, text} schedule entry")
        if type(event["tick"]) is not int or not 0 <= event["tick"] < cfg["ticks"]:
            raise ValueError("Scheduled tick must be a zero-based offset inside this run")
        size += _message_size(event["text"])
        if size > 1048576:
            raise ValueError("Schedule exceeds 1 MiB of text")
    cfg["schedule"] = [dict(item) for item in sorted(events, key=lambda event: event["tick"])]
    return cfg


def _checked(path, directory=False):
    path = Path(path).absolute()
    if (path.resolve(strict=True) != path or
            not (path.is_dir() if directory else path.is_file())):
        raise ValueError(f"Expected an ordinary {'directory' if directory else 'file'}: {path}")
    return path


def _write(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def prepare(runtime: Path, out: Path, params: dict, resume: Path | None = None,
            birth: Path | None = None) -> list[str]:
    """Stage a fresh job. resume points to a run folder; birth to a Germ file."""
    cfg = validate(params)
    if resume is not None and birth is not None:
        raise ValueError("Choose either Engram continuation or birth replay")
    runtime = _checked(runtime, True)
    _checked(runtime / "vdm_rt" / "nexus.py")
    source = None
    if resume is not None:
        resume = _checked(resume, True)
        source = _checked(resume / "germ.json")
        _checked(resume / "engrams" / "engram_custody.sqlite3")
    elif birth is not None:
        source = _checked(birth)
    out = Path(out).absolute()
    if out.resolve() != out:
        raise ValueError("Job directory cannot contain symbolic links")
    if out.is_relative_to(runtime) or (source and out.is_relative_to(source.parent)):
        raise ValueError("Use a fresh output directory outside the runtime and source run")
    out.mkdir(mode=0o700, exist_ok=True)
    _checked(out, True)
    for item in ("run", "driver.json", "status.json", "parent.json", "chat.jsonl", "telemetry.jsonl"):
        if os.path.lexists(out / item):
            raise FileExistsError(f"Existing job artifact: {item}")
    _write(out / "driver.json", dict(runtime=str(runtime), params=cfg,
           source=str(source) if source else None, resume=resume is not None))
    return [sys.executable, "-B", "-P", "-u", str(Path(__file__).resolve()), str(out)]


def _check_container(path):
    """The native Engram codec writes self-contained group/byte-array trees."""
    import h5py

    def inspect(group, depth):
        if depth > 3:  # root / entity / owner / arrays
            raise ValueError("Unexpected Engram hierarchy")
        for name in group:
            if not isinstance(group.get(name, getlink=True), h5py.HardLink):
                raise ValueError("Linked Engram contents are unsupported")
            item = group[name]
            if isinstance(item, h5py.Group):
                inspect(item, depth + 1)
            elif (not isinstance(item, h5py.Dataset) or item.is_virtual
                  or item.external or item.dtype != "uint8"):
                raise ValueError("Expected a local byte array inside the Engram")

    with h5py.File(path, "r") as h:
        inspect(h, 0)


def _restore(nx, source, germ, destination, policy):
    """Validate one detached native boundary and IO pair; create new custody.

    Never open the original store for writing or import its retention records.
    The native store only ever prunes files it created in the new tree.
    """
    from vdm_rt.engram.engram_v2_container import EngramStore, read_detached_engram
    from vdm_rt.io.actuators.checkpoint import (
        read_virtual_device_checkpoint, write_virtual_device_checkpoint,
    )

    db = _checked(source / "engram_custody.sqlite3")
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        rows = conn.execute("SELECT file,sha256,sequence,next_tick FROM latest "
                            "WHERE germ_sha256=? AND branch_id='main' LIMIT 2",
                            (germ.germ_sha256,)).fetchall()
    if len(rows) != 1:
        raise ValueError("Expected one main branch for this Germ")
    name, digest, seq, tick = rows[0]
    if type(seq) is not int or type(tick) is not int or seq < 0 or tick < 1:
        raise ValueError("Invalid Engram boundary")
    if name not in {f"{germ.assigned_name}.{label}.bmain.s{seq:06d}.t{tick:012d}.h5"
                    for label in ("pinned", "engram")}:
        raise ValueError("Engram filename disagrees with native custody")
    path = _checked(source / name)
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Engram SHA-256 mismatch")
    _check_container(path)
    identity, boundary, owners = read_detached_engram(
        path, required_source_sha256=germ.source_sha256)
    if (identity != germ or boundary.branch_id != "main" or boundary.sequence != seq
            or boundary.next_tick != tick):
        raise ValueError("Engram identity or boundary mismatch")
    suffix = sha256(b"main").hexdigest()[:16]
    io_path = _checked(source / "io_device" / f"{germ.germ_sha256}.{suffix}.t{tick:012d}.json")
    args = dict(germ_sha256=germ.germ_sha256, branch_id="main", next_tick=tick)
    device = read_virtual_device_checkpoint(source, **args)
    store = EngramStore(destination, policy)
    write_virtual_device_checkpoint(destination, **args, device=device)
    store.commit(germ, boundary, owners, periodic=False)
    del owners
    nx.restore_full_engram(store=store, assigned_name=germ.assigned_name,
                           source_sha256=germ.source_sha256)
    return dict(**args, sequence=seq, engram_sha256=digest,
                device_sha256=sha256(io_path.read_bytes()).hexdigest())


def _status(out, data, **changes):
    data.update(changes)
    with NamedTemporaryFile("w", encoding="utf-8", dir=out, delete=False) as stream:
        json.dump(data, stream, allow_nan=False)
    os.replace(stream.name, out / "status.json")


def _line(stream, item):
    stream.write(json.dumps(item, allow_nan=False, separators=(",", ":")) + "\n")
    stream.flush()


_METRICS = """tick active_synapses complexity_cycles avg_weight b1_z
cohesion_components sie_runtime_valence_01 sie_v2_cached_valence_01
sie_v2_valence_01 sie_valence_01 connectome_entropy firing_var sie_gate
vt_unique pulse_spikes ute_text_count ute_in_count""".split()


class _Session:
    """The native input_source hook is called on the tick thread before ingest."""

    def __init__(self, out, status, cfg, chat, telemetry):
        from vdm_rt.io.sessions.terminal import TerminalSession

        self.terminal = TerminalSession()
        self.out, self.status = out, status
        self.chat, self.telemetry = chat, telemetry
        self.paused = cfg["paused"]
        self.stop = threading.Event()
        self.commands = queue.Queue(maxsize=64)
        self.live = deque()
        self.schedule = defaultdict(list)
        for entry in cfg["schedule"]:
            self.schedule[entry["tick"]].append(entry["text"])

    def listen(self):
        # Raw reads keep the daemon independent of Python's buffered stdin
        # locks at process shutdown. The native runtime is tick-thread only.
        with os.fdopen(os.dup(sys.stdin.fileno()), "rb") as pipe:
            try:
                while not self.stop.is_set():
                    line = pipe.readline(400000)
                    if not line or not line.endswith(b"\n"):
                        break
                    try:
                        cmd = json.loads(line.decode("utf-8"))
                        op = cmd["op"]
                        if op == "stop":
                            break
                        if op == "text":
                            _message_size(cmd["text"])
                        elif op not in ("pause", "resume"):
                            raise ValueError("Unknown control")
                        self.commands.put(cmd)
                    except (KeyError, ValueError, TypeError, RecursionError):
                        self.commands.put({"op": "invalid"})
            finally:
                self.stop.set()

    def record(self, role, tick, kind, text, **fields):
        _line(self.chat, dict(role=role, tick=tick, kind=kind, text=text, **fields))

    def sample(self, nx, tick):
        if tick <= self.status["next_tick"]:
            return
        row = nx.history[-1]
        sample = {k: row[k] for k in _METRICS
                  if isinstance(row.get(k), (int, float)) and math.isfinite(row[k])}
        if sample.get("tick") != tick - 1:
            raise RuntimeError("Missing native telemetry at a completed boundary")
        _line(self.telemetry, sample)
        # The sphere endpoint accepts at most one release per tick. Observe
        # its literal witness after delivery without replacing the route, which
        # also owns the independent keyboard checkpoint and reafference state.
        delivery = getattr(nx.motor_route, "last_delivery", None)
        if delivery and delivery["tick"] == tick - 1:
            payload = delivery["output_event"]["payload"]
            if payload.get("output_text"):
                self.record("model", tick - 1, "keyboard", payload["output_text"],
                            motor_trace_id=delivery["motor_trace_id"])
        self.status.update(metrics=sample, next_tick=tick, completed=tick-self.status["start"])

    def offer(self, nx, tick, kind, text):
        session = self.terminal
        if not session.submit(text):
            raise RuntimeError("Terminal input unavailable")
        a, r = session.accepted_units, session.rejected_units
        session.pump(nx, endo_tick=tick)
        self.record("user", tick, kind, text, accepted=session.accepted_units-a,
                    rejected=session.rejected_units-r)

    def pump(self, nx, *, endo_tick):
        tick = int(endo_tick)
        self.sample(nx, tick)
        while not self.stop.is_set():
            try:
                cmd = self.commands.get_nowait()
            except queue.Empty:
                if not self.paused:
                    break
                if self.status["state"] != "paused" or self.status.get("queued") != len(self.live):
                    _status(self.out, self.status, state="paused", queued=len(self.live))
                self.stop.wait(0.05)
                continue
            if cmd["op"] in ("pause", "resume"):
                self.paused = cmd["op"] == "pause"
            elif cmd["op"] == "text" and len(self.live) < 32:
                self.live.append(cmd["text"])
            else:
                self.record("system", tick, "notice", "Rejected command or full live input queue")
        if self.stop.is_set():
            nx.request_stop()  # Native stop takes effect at the next complete boundary.
            return
        for text in self.schedule.pop(tick - self.status["start"], ()):
            self.offer(nx, tick, "scheduled", text)
        if self.live:
            self.offer(nx, tick, "live", self.live.popleft())
        _status(self.out, self.status, state="running", queued=len(self.live))

    def close(self):
        self.terminal.close()


def _run(out, job, cfg, status):
    runtime = _checked(job["runtime"], True)
    sys.path.insert(0, str(runtime))
    from vdm_rt.nexus import Nexus
    from vdm_rt.version import runtime_identity
    from vdm_rt.identity.germ import Germ, derive_germ
    from vdm_rt.engram.engram_v2_container import EngramPolicy

    key = runtime_identity()["runtime_sha256"]
    germ = None
    if job["source"]:
        source = _checked(job["source"])
        germ = Germ.from_dict(json.loads(source.read_bytes()))
        if germ.source_sha256 != key:
            raise ValueError("This Germ requires its original runtime and configuration")
        original = germ.initial_configuration
        cfg = validate({**cfg, "seed": original["seed"], "neurons": original["N"],
                        "k": original["k"], "walkers": original["walkers"],
                        "hops": original["hops"]})
    root = out / "run"
    root.mkdir(mode=0o700)
    store = root / "engrams"
    now = datetime.now(timezone.utc)
    session = root / now.strftime("session-%Y%m%dT%H%M%S%fZ")
    nx = Nexus(run_dir=str(session), seed=cfg["seed"], N=cfg["neurons"], k=cfg["k"],
               walkers=cfg["walkers"], hops=cfg["hops"], checkpoint_every=0, log_every=1)
    if (nx.launch_mode != "membrane" or nx.pulse_trace is None or
            not callable(nx.motor_route) or nx.afference_transducer is None):
        raise RuntimeError("Mirum requires membrane, pulse trace and native sensorimotor profiles")
    if germ is None:
        germ = derive_germ(name_prefix=cfg["name"], surname_prefix=cfg["surname"],
                           genesis_timestamp_utc=now.strftime("%Y%m%dT%H%M%SZ"),
                           source_sha256=key, effective_birth_configuration=dict(
                               seed=cfg["seed"], N=nx.N, k=nx.k, walkers=nx.walkers,
                               hops=nx.scout_hops, launch_mode=nx.launch_mode, runtime=nx.runtime_identity))
    policy = EngramPolicy(engram_every=cfg["every"], engram_keep=cfg["keep"], structural_history=True)
    if job["resume"]:
        parent = _restore(nx, source.parent / "engrams", germ, store, policy)
        _write(out / "parent.json", dict(mode="resume", **parent))
    else:
        nx.attach_full_engram(germ, directory=store, policy=policy)
        if job["source"]:
            _write(out / "parent.json", dict(mode="birth", germ_sha256=germ.germ_sha256))
    _write(root / "germ.json", germ.to_dict())
    start = int(nx.start_step)
    status.update(start=start, next_tick=start, assigned_name=germ.assigned_name,
                  germ_sha256=germ.germ_sha256, session=session.name)
    with (out / "chat.jsonl").open("x", encoding="utf-8") as chat, \
            (out / "telemetry.jsonl").open("x", encoding="utf-8") as telemetry:
        bridge = _Session(out, status, cfg, chat, telemetry)
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: bridge.stop.set())
        threading.Thread(target=bridge.listen, daemon=True).start()
        end = nx.run(max_endo_ticks=cfg["ticks"], input_source=bridge)
        bridge.sample(nx, end)
        if bridge.live:
            bridge.record("system", end, "notice", f"{len(bridge.live)} live messages undelivered")
    p = nx.connectome.pulse
    report = dict(start=start, next_tick=end, total_firings=p.next_id, queued=len(p.queue),
                  active=len(p.flights), seq=p.seq, adc=p.cursors[0], sie=p.cursors[1],
                  runtime=nx.runtime_identity, external_text=bool(bridge.terminal.offered_units))
    _write(session / "end.json", report)
    if p.cursors != [p.seq, p.seq]:
        raise RuntimeError("Native pulse subscriber mismatch")
    if end != start + cfg["ticks"] and not bridge.stop.is_set():
        raise RuntimeError("Native run ended before its horizon")
    _status(out, status, state="stopped" if bridge.stop.is_set() else "completed",
            queued=len(bridge.live))


def _main(out):
    os.chdir(out)
    if os.path.lexists(out / "status.json"):
        raise FileExistsError("A driver already started here")
    job = json.loads(_checked(out / "driver.json").read_bytes())
    cfg = validate(job["params"])
    status = dict(state="starting", start=0, next_tick=0, completed=0, ticks=cfg["ticks"],
                  assigned_name="", germ_sha256="", metrics={}, queued=0)
    _status(out, status)
    try:
        _run(out, job, cfg, status)
    except BaseException as exc:
        _status(out, status, state="failed", error=f"{type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    _main(_checked(sys.argv[1], True))
