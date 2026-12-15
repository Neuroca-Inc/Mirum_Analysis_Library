"""Nexus read-side adapter. Only the launcher owns the model and its input.

Native journal sinks receive exactly the objects given to the rc.2 log
writers. Model state is inspected once per completed update. In particular
the nine surfaces are read via the touched keys in the announcement journal.
"""
from __future__ import annotations

from contextlib import contextmanager
import inspect
import math
import time

from .mirum_driver import _METRICS


class Clock:
    """Monotonic elapsed seconds, active seconds and the Stage 2 work clock.

    Endo time has the units in August's advance_work_clock. F_REF multiplies
    the ratio here, before the field adapter applies its own sine frequency.
    The observational copy for unmodulated rc.2 never enters its dynamics.
    """

    def __init__(self, mode, saved=None, *, now=time.monotonic):
        self.now = now
        self.state = dict(mode=mode, work_phase=0., work_sum_edges=0, work_count=0,
                          active_s=0., wall_s=0., tick_s=0., next_tick=0, clock_value=0.)
        if saved:
            self.state.update(saved)
        self.mode = self.state["mode"]
        self.origin = self.start = self.base = None
        self.offset = self.state["active_s"]
        self.wall_offset = self.state["wall_s"]
        self.frequency = 0.02

    def resume(self):
        if self.base is None:
            self.base = self.now()
            if self.origin is None:
                self.origin = self.base

    def pause(self):
        if self.origin is None:
            self.origin = self.now()
        if self.base is not None:
            self.offset = self.active()
            self.base = None

    def active(self):
        return self.offset if self.base is None else self.offset + (self.now() - self.base)

    def begin(self):
        self.resume()
        self.start = self.active()

    def advance(self, row):
        state = self.state
        stamp = self.now()
        wall = self.wall_offset + (stamp - self.origin)
        active = self.offset + (stamp - self.base)
        if "endo_time" in row:
            state.update(work_sum_edges=int(row["work_sum_edges"]), work_count=int(row["work_count"]),
                         work_phase=float(row["endo_time"]))
        else:
            edges = int(row["active_edges_pre"])
            if state["work_count"] or edges:
                state["work_sum_edges"] += edges
                state["work_count"] += 1
                ratio = edges / (state["work_sum_edges"] / state["work_count"])
                state["work_phase"] += self.frequency * ratio
        tick = int(row["tick"])
        selected = self.mode if self.mode != "native" else state.get("field_mode", "tick")
        value = {"tick": tick + 1, "wall": active, "work": state["work_phase"]}[selected]
        state.update(wall_s=wall, active_s=active, tick_s=active-state["active_s"],
                     update_s=active-self.start,
                     clock_value=value, next_tick=tick + 1)
        # Keep the exact in-step reading as well as the completed boundary.
        for key in ("field_elapsed_s", "osc_phase_rad", "void_modulation"):
            if key in row:
                state[key] = float(row[key])
        return state.copy()

    @contextmanager
    def route(self, nx):
        """Supply the clock at the isolated August stepper's explicit time port.

        Both the logging and pacing clocks keep using real timestamps. No
        change to global time, core source, field equations, or event indices.
        An rc.2 with no such port receives no extra stepper arguments.
        """
        from vdm_rt.runtime.loop import main
        from vdm_rt.runtime import stepper
        from vdm_rt.config import config_str

        previous = main._compute_step_and_metrics
        timed = bool(nx.use_time_dynamics)
        port = "field_elapsed_s" in inspect.signature(previous).parameters
        if timed and port:
            default = config_str("launch.field_clock", "stage2_work")
            default = {"august_elapsed": "wall", "stage2_work": "work"}[default]
            role = default if self.mode == "native" else self.mode
        elif timed and hasattr(nx, "endo_time"):
            role = "work"
            if self.mode == "wall":
                raise ValueError("Wall forcing requires the August field_elapsed_s port")
        elif timed:
            raise ValueError("Unknown runtime time source. Supply the matching clock adapter.")
        else:
            role = "tick"
        if self.state.get("field_mode", role) != role:
            raise ValueError("Saved Engram clock disagrees with the selected runtime")
        self.state.update(field_mode=role)
        self.frequency = float(getattr(stepper, "F_REF", self.frequency))
        if timed and port:
            def select_clock(*args, **kw):
                kw["field_elapsed_s"] = self.active() if role == "wall" else None
                return previous(*args, **kw)
            main._compute_step_and_metrics = select_clock
        try:
            yield role
        finally:
            if timed and port:
                main._compute_step_and_metrics = previous


def map_delta(maps, observations, tick, snapshot):
    """Memory diffusion updates both endpoints. Keep the last value on repeats."""
    if snapshot:
        updates = [[i, node, value, last]
                   for i, store in enumerate(maps.stores) for node, (value, last) in store.items()]
    else:
        touched = {}
        for o in observations:
            surface = o["surface"]
            touched[surface, o["node"]] = None
            if surface == 5 and o["source"] >= 0:
                touched[surface, o["source"]] = None
        updates = [[i, node, *maps.stores[i][node]] for i, node in touched]
    return dict(tick=tick, retention=maps.retention, changes=updates,
                count=len(updates), n=maps.n, snapshot=snapshot)


class JournalTap:
    """Per-process log sinks, with bounded per-update summaries.

    The sink for native traces receives already-produced records, never a
    queue or a poll handle. The original pulse record stays in its original
    insertion order, whitespace and UTF-8 encoding.
    """

    def __init__(self, tx, clock, start):
        self.tx = tx
        self.clock = clock
        self.start = start
        self.pulse = self.error = None
        self.last = start - 1
        self.reset()

    def reset(self):
        self.ute = dict(offered=0, accepted=0, rejected=0, polled=0, applied=0,
                        suppressed=0, external_accepted=0, external_applied=0)
        self.motor = dict(releases=0, keystrokes=0, feedback=0, corrections=0, text="")

    def attach(self, nx):
        from vdm_rt.config import config_str
        self.sorted = config_str("logging.compression", "plain").lower() == "zstd"
        # Attach to this instance only. Avoid duplicate per-tick console IO.
        streams = [h for h in nx.logger.handlers if hasattr(h, "_writer")]
        if len(streams) != 1:
            raise ValueError("Unsupported Mirum event logger")
        nx.logger.handlers[:] = streams
        nx.logger.propagate = False
        streams[0]._writer.write_line = self.event
        nx.sensorimotor_trace._log.write_record = self.trace
        nx.pulse_trace.write_record = self.pulse_record
        # Launch settings are immutable. Never poll phase.json while running.
        nx.phase_file = None

    def event(self, line):
        try:
            self.tx.publish("events", line, tick=self.last+1)
        except Exception as exc:
            self.error = exc
            raise

    def trace(self, rec):
        try:
            self.tx.publish("motor_traces", rec, tick=rec.get("tick", self.last+1))
            self._accumulate(rec)
        except Exception as exc:
            # The native trace logger catches failures. Raise again on the
            # next boundary so an incomplete capture cannot report success.
            self.error = exc
            raise

    def _accumulate(self, rec):
        k = rec["trace_kind"]
        if k in ("receptor_offered", "ute_input", "afferent_reaction", "receptor_rejected",
                 "receptor_polled", "receptor_applied"):
            stage = rec.get("delivery_stage")
            if stage in ("offered", "accepted", "rejected", "polled", "applied", "suppressed"):
                self.ute[stage] += 1
                if rec.get("source") == "terminal_session" and stage in ("accepted", "applied"):
                    self.ute["external_"+stage] += 1
        elif k == "reafference_pair":
            self.motor["feedback"] += rec["reafference_accepted"] + rec.get("somatosensory_accepted", 0)
            text = rec["output_event"]["payload"].get("output_text")
            if text:
                self.motor["keystrokes"] += 1
                self.motor["text"] += text
                self.tx.publish("chat", dict(role="model", tick=rec["tick"], kind="keyboard",
                    text=text, motor_trace_id=rec["motor_trace_id"]))
        elif k == "release_event":
            self.motor["releases"] += 1
        elif k == "motor_correction":
            self.motor["corrections"] += 1

    def check(self):
        if self.error is not None:
            raise RuntimeError("A native journal write failed") from self.error

    def pulse_record(self, rec):
        if self.pulse is not None:
            raise RuntimeError("More than one announcement batch in a tick")
        self.pulse = rec

    def sample(self, nx):
        self.check()
        row = nx.history[-1]
        tick = int(nx.last_completed_endo_tick)
        r, self.pulse = self.pulse, None
        if not (r and r["tick"] == row["tick"] == tick == self.last + 1):
            raise RuntimeError("Incomplete or misaligned native telemetry")
        self.last = tick
        state = self.clock.advance(row)
        observations = r["observations"]
        launch = sum(o["hop"] == 0 for o in observations)
        if r["seq"] != r["adc"] or r["seq"] != r["sie"]:
            raise RuntimeError("Incomplete announcement consumption")
        bus = {k: r[k] for k in ("tick", "seq", "adc", "sie", "surprise", "signal",
                                  "live", "waiting", "observations")}
        self.tx.pulse_batch(r, dict(bus, count=len(observations)), sort_keys=self.sorted,
                            spikes=len(r["spikes"]), launches=launch, hops=len(observations)-launch,
                            edits=len(r["topology_edits"]), tau_changes=len(r["tau_changes"]),
                            threshold_changes=len(r["threshold_changes"]))
        maps = nx.connectome.pulse.maps
        self.tx.publish("maps", map_delta(maps, observations, tick, self.start > 0 and tick == self.start))
        a = nx.sensorimotor_aperture
        self.tx.publish("aperture", dict(tick=tick, width=int(a.width), level=int(a.level),
            occlusion_level=int(a.occlusion_level), closure=int(a.occlusion_level >= a.max_occlusion),
            close_counter=int(a.close_counter)))
        self.tx.publish("motor", dict(tick=tick, **self.motor))
        self.tx.publish("ute", dict(tick=tick, pending=nx.ute.q.qsize(), **self.ute))
        self.reset()
        sample = {k: row[k] for k in (*_METRICS, "wall_time_s", "field_elapsed_s", "osc_phase_rad",
                   "active_edges_pre", "void_modulation", "work_ratio")
                  if isinstance(row.get(k), (int, float)) and math.isfinite(row[k])}
        sample.update(state)
        self.tx.publish("telemetry", sample)
        return sample
