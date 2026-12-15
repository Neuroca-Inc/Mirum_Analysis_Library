"""Nexus boundary files for an external Mirum v2 runtime.

The ten registered v2 owners retain their storage paths for existing readers.
The human-readable tree is hard-linked *inside* that file. We save two distinct
event reducers (the engine and loop each own one), pending UTE values, the
device, and the stopped clock. There is no per-tick history or dependency on an
index. The file scales with current state, including rc.2's editable keyboard
text and any backlog. We never truncate device contents to hit a size target.

describe and read_device run without Mirum. capture/restore run only in the
launcher, with the selected trusted runtime on sys.path. Keep an unsuccessful
restore isolated and discard that fresh candidate. Never restore over a run.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256, file_digest
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

from .graph_hdf import BOUNDARY, _bytes, _canonical, _digest, _open

NEXUS_SCHEMA = "mirum.nexus.engram.v1"
NATIVE_SCHEMA = "vdm.full_entity_engram.v2"
GROUPS = {
    "neural_substrate": "neural_substrate",
    "connectome": "sparse_topology",
    "intrinsic_dynamics": "intrinsic_dynamics",
    "walkers": "scout_population",
    "maps": "cortical_maps",
    "territories_and_announcements": "adc_and_announcements",
    "sensory_input": "sensory_afference",
    "motor": "motor_preparation",
    "reafference": "intrinsic_reafference",
    "runtime": "endogenous_runtime",
}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _hash(path):
    with Path(path).open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _clock(clock, tick):
    _require(isinstance(clock, dict) and clock.get("mode") in ("native", "work", "wall")
             and type(clock.get("next_tick")) is int and clock["next_tick"] == tick,
             "Clock does not match the Engram boundary")
    for key in ("wall_s", "active_s", "work_phase", "tick_s", "clock_value"):
        val = clock.get(key)
        _require(type(val) in (float, int) and math.isfinite(val) and val >= 0,
                 f"Invalid clock field {key}")
    for key in ("work_sum_edges", "work_count", "legacy_origin_tick"):
        if key in clock:
            _require(type(clock[key]) is int and clock[key] >= 0, f"Invalid clock field {key}")
    return clock


def _checked_json(h, key):
    data = _bytes(h, key)
    _require(_digest(data) == h.attr(key, "sha256"), f"Bad {key} checksum")
    return json.loads(data)


def describe(path):
    """Read and check the indexed header only. restore also checks every owner."""
    with _open(Path(path)) as h:
        _require(h.attr("", "schema") == NATIVE_SCHEMA and h.attr("", "boundary") == BOUNDARY,
                 "Expected a Mirum v2 Engram")
        germ = json.loads(_bytes(h, "germ_json"))
        gid = germ["germ_sha256"]
        _require(gid == h.attr("", "germ_sha256") == _digest(_canonical(
            {k: v for k, v in germ.items() if k != "germ_sha256"})), "Germ digest mismatch")
        b = json.loads(_bytes(h, "boundary_json"))
        _require(set(b) == {"next_tick", "completed_tick", "boundary", "branch_id", "sequence"}
                 and all(type(b[k]) is int for k in ("next_tick", "completed_tick", "sequence"))
                 and b["next_tick"] == b["completed_tick"] + 1 and b["next_tick"] >= 0
                 and b["sequence"] >= 0 and b["boundary"] == BOUNDARY
                 and re.fullmatch("[a-zA-Z0-9_-]+", b["branch_id"]), "Invalid Engram boundary")
        from .nexus_paths import check_identity
        check_identity(Path(path).name,germ,b)
        schema = h.attr("", "nexus_schema")
        clock, lineage = {}, {}
        if schema is None:
            _require(not any(h.has(p) for p in ("state", "germ", "lineage")),
                     "Missing Nexus schema on extended Engram")
        else:
            _require(schema == NEXUS_SCHEMA and h.attr("", "germ_name") == germ["assigned_name"]
                     and h.attr("", "germ_id") == gid and h.attr("", "runtime_id") == germ["source_sha256"]
                     and h.attr("", "boundary_tick") == b["completed_tick"]
                     and h.attr("", "next_tick") == b["next_tick"], "Inconsistent Nexus header")
            _require(_checked_json(h, "germ/json") == germ and _checked_json(h, "boundary/json") == b,
                     "Inconsistent Nexus Germ or boundary")
            clock = _clock(_checked_json(h, "state/runtime/clock"), b["next_tick"])
            lineage = _checked_json(h, "lineage/json")
            _require(isinstance(lineage, dict) and (not lineage or (
                re.fullmatch("[a-f0-9]{64}", lineage["parent_sha256"])
                and lineage["parent_sequence"] < b["sequence"]
                and lineage["parent_next_tick"] <= b["next_tick"])), "Invalid Engram lineage")
        return dict(**b, germ=germ, germ_sha256=gid, clock=clock, lineage=lineage, nexus_schema=schema)


def read_device(path):
    """Read the embedded device without importing runtime code."""
    with _open(Path(path)) as h:
        _require(h.attr("", "nexus_schema") == NEXUS_SCHEMA, "No embedded Nexus device")
        return _checked_json(h, "state/device/json")


def read_germ(path):
    from vdm_rt.identity.germ import Germ
    return Germ.from_dict(describe(path)["germ"])


def _extras(nx):
    # The native codec serializes engine._evt_metrics, not nx._evt_metrics.
    # The latter has an independent sketch and B1 state. Pulse.export also
    # omits signal and the last received charges. Preserve these at the cut.
    from vdm_rt.engram.engram_v2_causal_owners import export_event_reducer
    c = nx.connectome
    pulse = c.pulse
    return {
        "loop": export_event_reducer(getattr(nx, "_evt_metrics", None)),
        "last_sie2_reward": getattr(c, "_last_sie2_reward", None),
        "pulse": {k: deepcopy(getattr(pulse, k)) for k in
                  ("signal", "received", "error") if hasattr(pulse, k)},
    }


def capture(nx, germ, clock, *, branch_id="main", sequence=1):
    """Take a detached copy while the tick thread owns the pre-ingest boundary."""
    from vdm_rt.engram.engram_v2_contract import EntityBoundary
    from vdm_rt.engram.engram_v2_native_capture import capture_native_entity
    from vdm_rt.engram.lifecycle import validate_birth_configuration
    from vdm_rt.io.actuators.checkpoint import capture_virtual_device
    _require(germ.source_sha256 == nx.runtime_identity["runtime_sha256"], "Germ runtime mismatch")
    validate_birth_configuration(nx, germ)
    with nx.ute._push_lock:
        _require(nx._run_active and not nx.ute._stop.is_set() and nx.last_completed_endo_tick >= -1,
                 "Engram capture requires a live boundary before the UTE closes")
        boundary = EntityBoundary(int(nx.last_completed_endo_tick), int(nx.next_endo_tick),
                                  branch_id, sequence)
        barrier = SimpleNamespace(covers_runtime_and_receptor_producers=True, next_tick=boundary.next_tick)
        state = capture_native_entity(nx, nx._engine, boundary, barrier)
        device = deepcopy(capture_virtual_device(nx))
        extra = _extras(nx)
        clock = deepcopy(_clock(clock, boundary.next_tick))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return germ.to_dict(), boundary, state, device, clock, extra, stamp


def _json(group, key, value):
    import numpy as np
    raw = json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ds = group.create_dataset(key, data=np.frombuffer(raw, dtype="uint8"), compression="gzip")
    ds.attrs["sha256"] = _digest(raw)


def _seal(h):
    """Bind all component digests to this one boundary, including device and clock."""
    names = ["germ_json", "boundary_json", "state/runtime/clock", "state/device/json", "lineage/json"]
    hashes = {k: h[k].attrs["sha256"] for k in names}
    for name in [f"entity/{x}" for x in GROUPS.values()] + ["state/event_reducer"]:
        hashes[name] = h[name].attrs["descriptor_sha256"]
    return _digest(_canonical(hashes))


def _extend(path, germ, b, device, clock, extra, lineage):
    import h5py
    import numpy as np
    from vdm_rt.engram.engram_v2_container import StateCodec
    with h5py.File(path, "r+") as h:
        h.attrs.update(nexus_schema=NEXUS_SCHEMA, germ_name=germ.assigned_name,
                       germ_id=germ.germ_sha256, runtime_id=germ.source_sha256,
                       boundary_tick=b.completed_tick, next_tick=b.next_tick)
        for key in ("germ", "boundary"):
            ds = h[f"{key}_json"]
            ds.attrs["sha256"] = _digest(ds[...].tobytes())
            h.create_group(key)["json"] = ds
        _json(h.create_group("lineage"), "json", lineage)
        state = h.create_group("state")
        for name, native in GROUPS.items():
            state[name] = h[f"entity/{native}"]
        _json(state["runtime"], "clock", clock)
        _json(state.create_group("device"), "json", device)
        reducer = state.create_group("event_reducer")
        reducer["engine_owner"] = state["maps"]
        codec = StateCodec(reducer.create_group("arrays"))
        raw = _canonical(codec.encode(extra))
        reducer.create_dataset("descriptor", data=np.frombuffer(raw, dtype="uint8"), compression="gzip")
        reducer.attrs["descriptor_sha256"] = _digest(raw)
        h.attrs["snapshot_sha256"] = _seal(h)


def _preflight(h):
    """Reject virtual storage, external links and filters before reading raw values."""
    import h5py
    seen = set()

    def walk(group, depth):
        _require(depth <= 5, "Unexpected Engram nesting")
        for name in group:
            _require(isinstance(group.get(name, getlink=True), h5py.HardLink),
                     "Engrams must be self-contained")
            node = group[name]
            if isinstance(node, h5py.Group):
                if node.id not in seen:
                    seen.add(node.id)
                    walk(node, depth + 1)
                continue
            _require(isinstance(node, h5py.Dataset) and not node.is_virtual and not node.external
                     and node.ndim == 1 and node.dtype == "uint8", "Invalid Engram dataset")
            plist = node.id.get_create_plist()
            _require(all(plist.get_filter(i)[0] in range(1, 7) for i in range(plist.get_nfilters())),
                     "Unsupported Engram filter")

    walk(h, 0)


def _load(path, runtime_id):
    import h5py
    from vdm_rt.engram.engram_v2_container import StateCodec, read_detached_engram
    extra = device = None
    with h5py.File(path, "r") as h:
        _preflight(h)
        if h.attrs.get("nexus_schema") is not None:
            _require(h.attrs.get("snapshot_sha256") == _seal(h), "Engram component mismatch")
            _require(h["germ/json"] == h["germ_json"] and h["boundary/json"] == h["boundary_json"]
                     and all(h["state"][key] == h["entity"][native] for key, native in GROUPS.items())
                     and h["state/event_reducer/engine_owner"] == h["state/maps"],
                     "Bad internal Engram links")
            group = h["state/event_reducer"]
            raw = group["descriptor"][...].tobytes()
            _require(_digest(raw) == group.attrs["descriptor_sha256"], "Bad event reducer digest")
            extra = StateCodec(group["arrays"]).decode(json.loads(raw))
            _require(set(extra) == {"loop", "pulse", "last_sie2_reward"} and
                     set(extra["pulse"]) <= {"received", "signal", "error"} and "signal" in extra["pulse"],
                     "Invalid auxiliary state")
    info = describe(path)
    germ, b, owners = read_detached_engram(path, required_source_sha256=runtime_id)
    _require(b.to_dict().items() <= info.items() and germ.to_dict() == info["germ"],
             "Engram identity changed while reading")
    _require(owners["sparse_topology"]["tick"] == b.next_tick and
             owners["endogenous_runtime"]["next_tick"] == b.next_tick, "Owner tick mismatch")
    if info["nexus_schema"]:
        device = read_device(path)
    else:
        from vdm_rt.io.actuators.checkpoint import read_virtual_device_checkpoint
        _check_legacy_custody(path, info)
        device = read_virtual_device_checkpoint(path.parent, germ_sha256=germ.germ_sha256,
                                                next_tick=b.next_tick, branch_id=b.branch_id)
        fields = owners["endogenous_runtime"]["carried_fields"]
        def carry(key):
            return fields.get(key, {}).get("state") or 0
        info["clock"] = dict(mode="native", next_tick=b.next_tick, legacy_origin_tick=b.next_tick,
                             work_phase=carry("endo_time"), work_count=carry("work_count"),
                             work_sum_edges=carry("work_sum_edges"), wall_s=0.0, active_s=0.0,
                             tick_s=0.0, clock_value=carry("endo_time") or b.next_tick)
    return info, germ, b, owners, device, extra


def _check_legacy_custody(path, info):
    db = path.parent / "engram_custody.sqlite3"
    if db.exists():
        _require(db.is_file() and not db.is_symlink(), "Invalid legacy custody path")
        conn = sqlite3.connect(db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            conn.execute("PRAGMA trusted_schema=OFF")
            row = conn.execute("SELECT sha256 FROM snapshots WHERE file=? AND germ_sha256=? AND "
                               "branch_id=? AND sequence=? AND next_tick=?",
                               (path.name, info["germ_sha256"], info["branch_id"],
                                info["sequence"], info["next_tick"])).fetchone()
            _require(row and row[0] == _hash(path), "Legacy custody mismatch")
        finally:
            conn.close()
    sibling = path.parent / "io_device"
    _require(sibling.resolve() == sibling.absolute() and sibling.is_dir(), "Missing legacy IO device")
    suffix = sha256(info["branch_id"].encode()).hexdigest()[:16]
    name = f'{info["germ_sha256"]}.{suffix}.t{info["next_tick"]:012d}.json'
    _require(not (sibling / name).is_symlink(), "Invalid legacy device link")


def publish(directory, snapshot, parent=None):
    """Write, read back, compare exact values, fsync and atomically publish once."""
    from vdm_rt.engram.engram_v2_container import (write_detached_engram, state_payloads_equal,
                                                    _flush_dir)
    from vdm_rt.identity.germ import Germ
    data, boundary, owners, device, clock, extra, stamp = snapshot
    germ = Germ.from_dict(data)
    lineage = {}
    if parent is not None:
        hdr = describe(parent)
        _require(hdr["germ_sha256"] == germ.germ_sha256 and hdr["sequence"] < boundary.sequence
                 and hdr["next_tick"] <= boundary.next_tick, "Parent Germ or boundary mismatch")
        lineage = dict(parent_sha256=_hash(parent), parent_branch_id=hdr["branch_id"],
                       parent_sequence=hdr["sequence"], parent_next_tick=hdr["next_tick"])
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    name = (f"{germ.assigned_name}_{germ.germ_sha256}_engram_b{boundary.branch_id}"
            f"_s{boundary.sequence:06d}_t{boundary.next_tick:012d}_{stamp}.h5")
    _require(len(os.fsencode(name)) <= 255, "Engram name exceeds the filesystem component limit")
    final = directory / name
    temp = directory / f".{uuid4().hex}.pending"
    try:
        write_detached_engram(temp, germ, boundary, owners)
        _extend(temp, germ, boundary, device, clock, extra, lineage)
        meta, g, b, state, dev, aux = _load(temp, germ.source_sha256)
        _require(g == germ and b == boundary and state_payloads_equal(owners, state)
                 and state_payloads_equal(extra, aux) and state_payloads_equal(device, dev)
                 and state_payloads_equal(clock, meta["clock"]) and lineage == meta["lineage"],
                 "Engram readback differs from captured state")
        with temp.open("rb") as stream:
            os.fsync(stream.fileno())
        os.link(temp, final)
        temp.unlink()
        _flush_dir(directory)
        return final
    finally:
        temp.unlink(missing_ok=True)


def save(nx, directory, germ, clock, parent=None, *, branch_id="main", sequence=None):
    if sequence is None:
        sequence = describe(parent)["sequence"] + 1 if parent is not None else 1
    return publish(directory, capture(nx, germ, clock, branch_id=branch_id, sequence=sequence), parent)


def restore(nx, path):
    """Restore into a fresh isolated candidate. The launcher adopts the returned clock."""
    from vdm_rt.core.engine.core_engine import CoreEngine
    from vdm_rt.engram.engram_v2_native_capture import restore_native_entity
    from vdm_rt.engram.engram_v2_causal_owners import restore_event_reducer
    from vdm_rt.engram.lifecycle import validate_birth_configuration
    from vdm_rt.io.actuators.checkpoint import restore_virtual_device, validate_virtual_device
    path = Path(path).absolute()
    _require(not getattr(nx, "_run_active", False) and nx.next_endo_tick == 0 and
             not nx.ute._stop.is_set() and getattr(nx, "_full_engram", None) is None
             and getattr(nx, "_engine", None) is None, "Continuation requires a fresh candidate")
    _require(path.resolve(strict=True) == path and path.is_file(), "Invalid Engram path")
    digest = _hash(path)
    info, germ, boundary, state, device, extra = _load(path, nx.runtime_identity["runtime_sha256"])
    _require(digest == _hash(path), "Engram changed during restore")
    validate_birth_configuration(nx, germ)
    validate_virtual_device(nx, device)
    engine = CoreEngine(nx)
    restore_native_entity(nx, engine, boundary, state, detached_candidate=True)
    restore_virtual_device(nx, device)
    if extra is not None:
        nx._evt_metrics = restore_event_reducer(extra["loop"])
        if extra["last_sie2_reward"] is None:
            # At birth the native restorer materializes an otherwise absent field.
            if hasattr(nx.connectome, "_last_sie2_reward"):
                del nx.connectome._last_sie2_reward
        else:
            nx.connectome._last_sie2_reward = extra["last_sie2_reward"]
        for key, val in extra["pulse"].items():
            setattr(nx.connectome.pulse, key, val)
    nx._engine = engine
    nx.start_step = nx.next_endo_tick = boundary.next_tick
    nx.last_completed_endo_tick = boundary.completed_tick
    return dict(info, engram_sha256=digest)
