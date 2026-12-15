"""Isolated Linux launcher for trusted external Mirum installations.

prepare() returns a command line. The child's directory and status are in
driver.json and status.json. Send text or lifecycle commands using the command
ring. No stdin reader, background Python thread, or runtime source changes.
"""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import traceback

if __name__ == "__main__":
    for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS",
                "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[key] = "1"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "mirum_analysis"

from . import mirum_driver as legacy
from .mirum_driver import _checked, _message_size, _status, _write
from .nexus_paths import one, ENGRAM, PREFIXED
from .nexus_tap import Clock, JournalTap


def validate(params):
    if not isinstance(params, dict):
        raise ValueError("Expected a launch configuration")
    raw = dict(params)
    kw = {k: raw.pop(k, default) for k, default in
          dict(clock="native", hz=10, interactive=True, size_mb=48).items()}
    if kw["clock"] not in ("native", "work", "wall"):
        raise ValueError("clock must be native, work or wall")
    if type(kw["interactive"]) is not bool:
        raise ValueError("interactive must be boolean")
    for key, lo, hi in (("hz", 1, 1000000), ("size_mb", 8, 4096)):
        if type(kw[key]) is not int or not lo <= kw[key] <= hi:
            raise ValueError(f"{key} must be an integer in {lo}..{hi}")
    return {**legacy.validate(raw), **kw}


def _runtime(runtime):
    root = _checked(os.path.abspath(runtime), True)
    _checked(root / "vdm_rt" / "nexus.py")
    return root


def _utc():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _new(cfg, stamp, identity):
    from vdm_rt.identity.germ import derive_germ
    from vdm_rt.config import config_str
    return derive_germ(name_prefix=cfg["name"], surname_prefix=cfg["surname"],
        genesis_timestamp_utc=stamp, source_sha256=identity["runtime_sha256"],
        effective_birth_configuration=dict(seed=cfg["seed"], N=cfg["neurons"], k=cfg["k"],
            walkers=cfg["walkers"], hops=cfg["hops"], launch_mode=config_str("scouts.launch_mode", "membrane"),
            runtime=identity))


def _prefix(germ):
    return f"{germ.assigned_name}_{germ.germ_sha256}"


def _argv():
    return [sys.executable, "-B", "-P", "-u", str(Path(__file__).resolve())]


def create_germ(runtime, directory, params, *, spawn=False):
    """Make a Germ with manual settings or a fresh 32-bit OS seed.

    Runtime identity and effective configuration are derived in a separate
    interpreter so selecting a different trusted tree cannot reuse imports.
    """
    cfg = validate(params)
    runtime = _runtime(runtime)
    destination = Path(os.path.abspath(directory))
    if destination.resolve() != destination or destination.is_relative_to(runtime):
        raise ValueError("Germs need an external, unlinked destination")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    if spawn:
        cfg["seed"] = secrets.randbits(32)
    result = subprocess.run(_argv()+["--germ", str(runtime)], input=json.dumps(cfg),
                            text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[-2000:])
    data = json.loads(result.stdout)
    path = destination / (data["assigned_name"]+"_"+data["germ_sha256"]+"_germ_"+
                          data["genesis_timestamp_utc"]+".json")
    if path.parent != destination:
        raise ValueError("Invalid Germ name")
    _write(path, data)
    return path


def _source(path, resume):
    path = Path(os.path.abspath(path))
    if path.is_file():
        return _checked(path)
    root = _checked(path, True)
    if (root/"run").is_dir():
        root = _checked(root/"run", True)
    if not resume:
        return _checked(one(root, "germ.json"))
    base = _checked(root/"engrams", True) if (root/"engrams").is_dir() else root
    candidates = []
    identities = set()
    for f in base.glob("*.h5"):
        name = PREFIXED.fullmatch(f.name)
        if name:
            match = ENGRAM.fullmatch(name["kind"])
            if match and match[2] == "main":
                candidates.append((int(match[4]), int(match[3]), f))
                identities.add((name["name"], name["id"]))
        else:
            match = re.search(r"\.(?:engram|pinned)\.bmain\.s(\d+)\.t(\d+)\.h5$", f.name)
            if match:
                candidates.append((int(match[2]), int(match[1]), f))
                identities.add((f.name[:match.start()], None))
    if not candidates:
        raise ValueError("Select a completed main-branch Engram or a specific HDF5 file")
    candidates.sort()
    if len(identities) > 1 or (len(candidates) > 1 and candidates[-1][:2] == candidates[-2][:2]):
        raise ValueError("Ambiguous latest boundary. Choose one Engram file")
    return _checked(candidates[-1][2])


def prepare(runtime, out, params, resume=None, birth=None, *, directory=None):
    """Stage a new run. The source can be a Germ, Engram or recording directory."""
    if resume is not None and birth is not None:
        raise ValueError("Choose birth replay or continuation")
    cfg = validate(params)
    runtime = _runtime(runtime)
    out = Path(os.path.abspath(out))
    source = None
    if resume is not None or birth is not None:
        source = _source(resume if resume is not None else birth, resume is not None)
    if out.resolve() != out or out.is_relative_to(runtime) or (
            source and out.is_relative_to(source.parent)):
        raise ValueError("Use a fresh unlinked output directory outside the runtime and source")
    out.mkdir(mode=0o700, exist_ok=True, parents=True)
    for item in ("run", "driver.json", "status.json"):
        if os.path.lexists(out / item):
            raise FileExistsError(out / item)
    if directory is None:
        directory = Path("/dev/shm") / ("nexus-" + secrets.token_hex(12))
    directory = Path(os.path.abspath(directory))
    if directory.resolve() != directory or directory.exists():
        raise ValueError("The shared-memory directory must be new")
    _write(out/"driver.json", dict(runtime=str(runtime), params=cfg, directory=str(directory),
           source=str(source) if source else None, resume=resume is not None))
    return _argv() + [str(out)]


class Checkpoints:
    """One copy-on-write snapshot process, at most one pending save.

    The launcher is single-threaded, with BLAS constrained before import.
    fork freezes the native boundary and its pending UTE in memory. The child
    alone serializes, verifies, syncs, publishes and prunes files created by
    this job. An outstanding save is joined at the next save or final close.
    """

    def __init__(self, folder, germ, keep, parent=None, branch="main"):
        self.folder, self.germ, self.keep = folder, germ, keep
        self.parent, self.branch = parent, branch
        self.published = deque()
        self.pid = None

    def join(self, *, wait=True):
        if self.pid is None:
            return
        pid, status = os.waitpid(self.pid, 0 if wait else os.WNOHANG)
        if not pid:
            return
        self.pid = None
        with os.fdopen(self.fd, "rb") as reader:
            raw = reader.read()
        if status or not raw:
            raise RuntimeError("Engram save failed: " + raw.decode(errors="replace"))
        self.parent = self.folder / os.fsdecode(raw)
        if self.superseding:
            self.published.pop()
        elif len(self.published) == self.keep:
            self.published.popleft()
        self.published.append(self.parent)

    def submit(self, nx, clock, *, superseding=False):
        from .nexus_engram import save
        self.join()
        self.superseding = superseding
        old = self.published[-1] if superseding else (
            self.published[0] if len(self.published) == self.keep else None)
        self.fd, writer = os.pipe()
        try:
            self.pid = os.fork()
        except BaseException:
            os.close(self.fd)
            os.close(writer)
            raise
        if self.pid == 0:
            try:
                os.close(self.fd)
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
                signal.signal(signal.SIGINT, signal.SIG_IGN)
                path = save(nx, self.folder, self.germ, clock, parent=self.parent, branch_id=self.branch)
                if old is not None:
                    old.unlink()
                os.write(writer, os.fsencode(path.name))
            except BaseException:
                os.write(writer, traceback.format_exc().encode()[-3000:])
                os._exit(1)
            os._exit(0)
        os.close(writer)


class Session:
    """Boundary controls share the runtime's own pre-ingest stop check.

    This object wraps only the public lifecycle event. It never polls the UTE,
    drains announcement queues, chooses walker paths or samples any model RNG.
    """

    def __init__(self, nx, tx, tap, saves, out, status, cfg):
        from vdm_rt.io.sessions.terminal import TerminalSession
        self.nx, self.tx, self.tap, self.saves = nx, tx, tap, saves
        self.out, self.status, self.cfg = out, status, cfg
        self.terminal = TerminalSession()
        self.clock = tap.clock
        self.paused = cfg["paused"]
        self.stop = nx._stop_requested
        self.sealed = False
        self.schedule = defaultdict(list)
        for event in cfg["schedule"]:
            self.schedule[event["tick"]].append(event["text"])
        self.initial_active = self.clock.state["active_s"]
        self.live = deque()
        self.last_saved = None

    def offer(self, kind, text):
        t = self.terminal
        if not t.submit(text):
            raise RuntimeError("Terminal input unavailable")
        a, r = t.accepted_units, t.rejected_units
        tick = int(self.nx.next_endo_tick)
        t.pump(self.nx, endo_tick=tick)
        self.tx.publish("chat", dict(role="user", tick=tick, kind=kind, text=text,
            accepted=t.accepted_units-a, rejected=t.rejected_units-r))

    def set(self):
        self.stop.set()

    def receive(self, commands):
        for cmd in commands:
            op = cmd.get("op")
            if op == "stop":
                self.set()
            elif op in ("pause", "resume"):
                self.paused = op == "pause"
            elif op == "text" and self.cfg["interactive"]:
                try:
                    _message_size(cmd.get("text"))
                except ValueError as exc:
                    self.tx.publish("chat", dict(role="system", tick=self.nx.next_endo_tick,
                        kind="notice", text=str(exc)))
                else:
                    self.live.append(cmd["text"])
            else:
                self.tx.publish("chat", dict(role="system", tick=self.nx.next_endo_tick,
                    kind="notice", text="Rejected command or live text disabled for this session"))

    def is_set(self):
        # Called before input_source.pump(), and once more after the final save.
        if not self.sealed:
            if self.tx.writer.poll() is not None:
                raise RuntimeError("Nexus journal writer exited during the session")
            self.receive(self.tx.commands())
            if self.paused and not self.stop.is_set():
                self.clock.pause()
                _status(self.out, self.status, state="paused", queued=len(self.live))
                while self.paused and not self.stop.is_set():
                    # The reverse channel is bounded. Preserve text order at a
                    # stopped boundary by delivering to UTE without advancing.
                    self.deliver()
                    time.sleep(.02)
                    self.receive(self.tx.commands())
                    self.saves.join(wait=False)
                if not self.stop.is_set():
                    _status(self.out, self.status, state="running", queued=len(self.live))
                    self.clock.resume()
        return self.stop.is_set()

    def deliver(self):
        while self.live:
            self.offer("live", self.live.popleft())

    def pump(self, nx, *, endo_tick):
        self.clock.begin()
        for text in self.schedule.pop(endo_tick - self.tap.start, ()):
            self.offer("scheduled", text)
        self.deliver()

    def persist(self, *, final=False):
        nx = self.nx
        if final:
            self.sealed = True
            self.receive(self.tx.seal())
            self.deliver()
            self.tap.check()
            # A final hand-off may add text at the same boundary. Even a
            # stopped-at-birth organism can have a nonempty ordered queue.
            if self.last_saved != (nx.next_endo_tick, self.terminal.offered_units):
                same_tick = self.last_saved is not None and self.last_saved[0] == nx.next_endo_tick
                self.saves.submit(nx, self.clock.state, superseding=same_tick)
            return
        sample = self.tap.sample(nx)
        n = nx.next_endo_tick - self.tap.start
        elapsed = sample["active_s"] - self.initial_active
        self.status.update(metrics=sample, clock=self.clock.state.copy(),
                           next_tick=nx.next_endo_tick, completed=n,
                           measured_s=elapsed, mean_tick_s=elapsed/n)
        if n < self.cfg["ticks"] and nx.next_endo_tick % self.cfg["every"] == 0:
            self.saves.submit(nx, self.clock.state)
            self.last_saved = nx.next_endo_tick, self.terminal.offered_units
        else:
            self.saves.join(wait=False)

    def close(self):
        self.terminal.close()


def _run(out, job, cfg, status):
    runtime = _runtime(job["runtime"])
    sys.path.insert(0, str(runtime))
    from vdm_rt.config import config_bool
    from vdm_rt.identity.germ import Germ
    from vdm_rt.nexus import Nexus
    from vdm_rt.version import runtime_identity
    from .nexus_ring import Transport
    from . import nexus_engram

    if any(config_bool(f"{key}.enabled", False) for key in ("status_http", "redis")):
        raise ValueError("Nexus requires a local runtime profile with status_http and redis disabled")
    stamp, identity = _utc(), runtime_identity()
    source = _checked(job["source"]) if job["source"] else None
    if source:
        if job["resume"] or source.suffix.lower() in (".h5", ".hdf5"):
            germ = nexus_engram.read_germ(source)
        else:
            from .nexus_paths import check_identity
            raw_germ = json.loads(source.read_bytes())
            check_identity(source.name,raw_germ)
            germ = Germ.from_dict(raw_germ)
        if germ.source_sha256 != identity["runtime_sha256"]:
            raise ValueError("This Germ requires its original runtime and configuration")
        birth = germ.initial_configuration
        name, surname = germ.assigned_name.split("_")[:2]
        cfg = validate({**cfg, "seed": birth["seed"], "neurons": birth["N"],
                        "name": name, "surname": surname,
                        "k": birth["k"], "walkers": birth["walkers"], "hops": birth["hops"],
                        "hz": birth.get("hz", cfg["hz"])})
    else:
        germ = _new(cfg, stamp, identity)
    root = out / "run"
    root.mkdir(mode=0o700)
    prefix = _prefix(germ)
    _write(root/f"{prefix}_germ_{stamp}.json", germ.to_dict())
    _write(root/f"{prefix}_runtime_identity_{stamp}.json", identity)
    # rc.2 writes its bootstrap receipt before supplying log hooks. Its private
    # startup directory is RAM-backed and contains no permanent session files.
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="nexus-init-") as boot:
        nx = Nexus(run_dir=boot, N=cfg["neurons"], k=cfg["k"], seed=cfg["seed"],
                   walkers=cfg["walkers"], hops=cfg["hops"], hz=cfg["hz"],
                   checkpoint_every=0, log_every=1)
        if nx.runtime_identity != identity or nx.launch_mode != "membrane" or nx.pulse_trace is None or (
                not callable(nx.motor_route) or nx.afference_transducer is None):
            raise ValueError("Expected a membrane runtime with native pulse and sensorimotor logging")
        restored = nexus_engram.restore(nx, source) if job["resume"] else {}
        start = int(nx.start_step)
        if restored:
            from .pending import pending_at
            tick, pending = pending_at(source)
            if tick != start or restored["germ_sha256"] != germ.germ_sha256:
                raise ValueError("Parent identity or start boundary mismatch")
            _write(root/f"{prefix}_parent_{stamp}.json", dict(next_tick=start, pending=pending,
                   engram_sha256=restored["engram_sha256"], germ_sha256=germ.germ_sha256))
            cfg["clock"] = restored["clock"]["mode"]
        status.update(start=start, next_tick=start, assigned_name=germ.assigned_name,
                      germ_sha256=germ.germ_sha256, session=str(root),
                      effective_params={k: v for k,v in cfg.items() if k != "schedule"})
        clock = Clock(cfg["clock"], restored.get("clock"))
        saves = Checkpoints(root/"engrams", germ, cfg["keep"], source if restored else None,
                            restored.get("branch_id", "main"))
        with Transport(Path(job["directory"]), root, prefix, stamp, size_mb=cfg["size_mb"]) as tx:
            tap = JournalTap(tx, clock, start)
            tap.attach(nx)
            bootstrap = Path(boot)/"events.jsonl"
            if tap.sorted:
                import zstandard
                bootstrap = bootstrap.with_suffix(".jsonl.zst")
                opener = zstandard.open
            else:
                opener = open
            if bootstrap.exists():
                with opener(bootstrap, "rb") as log:
                    for line in log:
                        tx.publish("events", line, tick=start)
            session = Session(nx, tx, tap, saves, out, status, cfg)
            nx._stop_requested = session
            nx._persist_full_engram = session.persist
            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, lambda *_: session.set())
            try:
                with clock.route(nx) as field_mode:
                    _status(out, status, state="running", field_mode=field_mode,
                            clock=clock.state.copy())
                    end = nx.run(max_endo_ticks=cfg["ticks"], input_source=session)
                tap.check()
            finally:
                saves.join()
        if end != start + cfg["ticks"] and not session.stop.is_set():
            raise RuntimeError("Native run ended before its horizon")
        p = nx.connectome.pulse
        report = dict(start=start, next_tick=end, total_firings=p.next_id, queued=len(p.queue),
                      active=len(p.flights), seq=p.seq, adc=p.cursors[0], sie=p.cursors[1],
                      runtime=nx.runtime_identity, external_text=bool(session.terminal.offered_units),
                      clock=clock.state, measured_s=status.get("measured_s", 0.),
                      mean_tick_s=status.get("mean_tick_s"), hz=cfg["hz"],
                      parent_sha256=restored.get("engram_sha256"))
        _write(root/f"{prefix}_end_{_utc()}.json", report)
        _status(out, status, state="stopped" if session.stop.is_set() else "completed", queued=0,
                clock=clock.state, latest_engram=str(saves.parent) if saves.parent else None)


def _main(out):
    os.chdir(out)
    if os.path.lexists(out/"status.json"):
        raise FileExistsError("A driver already started here")
    job = json.loads(_checked(out/"driver.json").read_bytes())
    cfg = validate(job["params"])
    status = dict(state="starting", start=0, next_tick=0, completed=0, ticks=cfg["ticks"],
                  assigned_name="", germ_sha256="", directory=job["directory"], metrics={}, queued=0)
    _status(out, status)
    try:
        _run(out, job, cfg, status)
    except BaseException as exc:
        _status(out, status, state="failed", error=f"{type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    if sys.argv[1] == "--germ":
        sys.path.insert(0, str(_runtime(sys.argv[2])))
        from vdm_rt.version import runtime_identity
        print(json.dumps(_new(validate(json.load(sys.stdin)), _utc(), runtime_identity()).to_dict()))
    else:
        _main(_checked(sys.argv[1], True))
