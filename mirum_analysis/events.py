"""Read-only Mirum delivery diagnostics and isolated historical VDM text audit."""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import math
import re
import zipfile
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
from . import nexus_paths as paths_io

from .ingest import unique


_KINDS = frozenset("""
aperture_state tick_completed efferent_dynamics actuator_trace release_event witness_event
utd_actuation keyboard_output_event ute_input reafference_pair receptor_polled receptor_conditioned
receptor_applied stimulation afferent_reaction reafference_complete motor_correction run_completed
receptor_rejected reafference_pending reafference_observation_expired
""".split())


def _integer(value, label="tick"):
    if isinstance(value, str) and re.fullmatch(r"[0-9]+(?:\.0+)?", value):
        value = int(value.split(".")[0])
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError(f"Expected nonnegative integer {label}")
    return value


def _tick(row):
    for key in ("endo_tick", "tick", "t"):
        if row.get(key) not in (None, ""):
            return _integer(row[key])
    return None


def _ratio(n, d):
    return n / d if d else None


def _mean(counts):
    return _ratio(sum(n * f for n, f in counts.items()), sum(counts.values()))


# Archives are streamed directly. Never extract ZIP paths or look up unrelated logs.
_MOTOR = re.compile(r"motor_traces\.jsonl(?:\.(?:gz|zst))?$")
_UTD = re.compile(r"utd_events(?:(?:_|\.jsonl)?\.\d{8}_\d{6})?\.jsonl(?:\.(?:gz|zst))?$")
_ROTATION = re.compile(r"(\d{8}_\d{6})")


def _order(name):
    match = _ROTATION.search(Path(name).name)
    return (0, match.group(1)) if match else (1, "")


def _run_files(directory):
    logs = [p for p in directory.iterdir() if p.is_file()]
    legacy = [p for p in logs if _UTD.fullmatch(p.name) or p.name == "utd_events.zip"]
    motor = [p for p in logs if _MOTOR.fullmatch(paths_io.logical(p.name))]
    segments = sorted((directory / "archived").glob("*")) if (directory / "archived").is_dir() else []
    earlier = []
    for seg in segments:
        if seg.is_dir() and _ROTATION.fullmatch(seg.name):
            found = [p for p in seg.iterdir() if _MOTOR.fullmatch(paths_io.logical(p.name)) and p.is_file()]
            if len(found) > 1:
                raise ValueError("Multiple copies of one motor segment")
            earlier.extend(found)
    if (earlier or motor) and legacy:
        raise ValueError("Select one generation of logs explicitly")
    if len(motor) > 1:
        raise ValueError("Multiple active motor logs, select one file")
    if earlier or motor:
        return earlier + motor
    if legacy:
        archives = [p for p in legacy if p.suffix == ".zip"]
        logs = [p for p in legacy if p.suffix != ".zip"]
        if len({_order(p) for p in logs}) != len(logs) or (archives and any(_order(p)[0] == 0 for p in logs)):
            raise ValueError("Ambiguous legacy rotations, select one source")
        return archives + sorted(logs, key=_order)
    return []


def _groups(path):
    if path.is_file():
        return [([path], None)], []
    if not path.is_dir():
        raise FileNotFoundError(path)
    root = _run_files(path)
    sessions = sorted(p for p in path.glob("session-*") if p.is_dir())
    if root and sessions:
        raise ValueError("Both parent and session logs found, choose one")
    if root:
        if _MOTOR.fullmatch(paths_io.logical(root[0].name)) and paths_io.one(path, "end.json").is_file():
            sessions=[path]
        else:
            return [(root, None)], []
    if not sessions:
        raise ValueError("Expected motor_traces.jsonl, legacy utd_events or one session directory")
    groups, meta = [], []
    signature = previous = None
    for session in sessions:
        logs = _run_files(session)
        if not logs or not _MOTOR.fullmatch(paths_io.logical(logs[0].name)):
            raise ValueError("Each session must have a motor stream")
        span = None
        if len(sessions) > 1 or paths_io.one(session, "end.json").is_file():
            end = paths_io.one(session, "end.json")
            if not end.is_file():
                raise ValueError("Multiple sessions require end.json in each session")
            rec = json.loads(end.read_text(encoding="utf8"), object_pairs_hook=unique)
            if not isinstance(rec, dict) or not isinstance(rec.get("runtime"), dict):
                raise ValueError("Malformed session metadata")
            sig = rec.get("runtime", {}).get("runtime_sha256")
            start, stop = _integer(rec.get("start")), _integer(rec.get("next_tick"))
            paused = (stop == start and len(sessions) == 1 and paths_io.PREFIXED.fullmatch(end.name))
            if (not sig or stop < start or (stop == start and not paused) or
                    (previous is not None and (start != previous or sig != signature))):
                raise ValueError("Session clocks or runtime identities do not match")
            previous, signature = stop, sig
            span = (start, stop)
            meta.append(end)
        groups.append((logs, span))
    return groups, meta


def _rows(raw, name):
    with ExitStack() as stack:
        if name.endswith(".gz"):
            raw = stack.enter_context(gzip.GzipFile(fileobj=raw))
        elif name.endswith(".zst"):
            try:
                import zstandard
            except ImportError as exc:
                raise ValueError("Install zstandard to read .zst logs") from exc
            raw = stack.enter_context(zstandard.ZstdDecompressor().stream_reader(raw, read_across_frames=True))
        stream = stack.enter_context(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))
        if name.removesuffix(".gz").removesuffix(".zst").endswith(".csv"):
            reader = csv.DictReader(stream, strict=True)
            if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
                raise ValueError("Missing or repeated CSV field names")
            for row in reader:
                if None in row or None in row.values():
                    raise ValueError("Malformed CSV row")
                yield row
        else:
            for number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line, object_pairs_hook=unique)
                except ValueError:
                    raise ValueError(f"Invalid JSON at line {number} of {name}") from None
                if not isinstance(row, dict):
                    raise ValueError(f"Expected object at line {number} of {name}")
                yield row


def _records(path):
    if path.suffix != ".zip":
        with path.open("rb") as stream:
            yield from _rows(stream, path.name)
        return
    with zipfile.ZipFile(path) as archive:
        members = [m for m in archive.infolist() if not m.is_dir() and
                   (_MOTOR.fullmatch(paths_io.logical(Path(m.filename).name)) or _UTD.fullmatch(Path(m.filename).name))]
        if (not members or len({bool(_MOTOR.fullmatch(paths_io.logical(Path(m.filename).name))) for m in members}) != 1 or
                len({Path(m.filename).parent for m in members}) != 1 or
                len({_order(m.filename) for m in members}) != len(members)):
            raise ValueError("ZIP must contain one unambiguous event stream")
        for member in sorted(members, key=lambda m: _order(m.filename)):
            with archive.open(member) as stream:
                yield from _rows(stream, member.filename)


def _id(s):
    # Digests are used for internal joins only. Raw payloads and IDs stay out of reports.
    if s is None or s == "":
        return None
    if type(s) not in (str, int):
        raise ValueError("Expected string or integer ID")
    return hashlib.sha256(str(s).encode()).digest()


def _origin(s):
    s = str(s or "").strip().lower()
    known = {"somatosensory", "reafference", "self_consequence", "afferent", "external",
             "operator", "keyboard", "user", "environment", "terminal_session"}
    return s if s in known else ("other" if s else "unspecified")


class _Motor:
    def __init__(self):
        self.kinds = Counter()
        self.receptors = {}
        self.motors = {}
        self.lags = defaultdict(Counter)
        self.sources = defaultdict(Counter)
        self.counts = Counter()
        self.first = self.last = None
        self.windows = defaultdict(Counter)
        self.character_counts = Counter()
        self.previous_character = None

    def add(self, row):
        k = str(row["trace_kind"])
        # Stopping before the first update leaves the pre-ingest boundary
        # at 0. The native close marker's last completed update is -1.
        if (k == "run_completed" and row.get("tick") == row.get("endo_tick") == -1
                and row.get("next_endo_tick") == row.get("completed_updates") == 0):
            if self.first is not None:
                raise ValueError("Birth stop after a completed tick")
            self.kinds[k] += 1
            return
        if row.get("tick") is not None and row.get("endo_tick") is not None:
            if _integer(row["tick"]) != _integer(row["endo_tick"]):
                raise ValueError("Conflicting motor tick coordinates")
        if k not in _KINDS:
            k = "other"
        t = _tick(row)
        p = row.get("payload") or {}
        if not isinstance(p, dict):
            if k == "keyboard_output_event":
                raise ValueError("Malformed keyboard output payload")
            p = {}
        self.kinds[k] += 1
        c = self.counts
        if k == "tick_completed":
            if t is None or (self.last is not None and t <= self.last):
                raise ValueError("Missing, repeated or reversed completed tick")
            if self.first is None:
                self.first = t
            self.last = t
            self.windows[t // 100]["completed"] += 1
        elif k in {"ute_input", "afferent_reaction", "receptor_rejected", "receptor_polled",
                   "receptor_applied", "receptor_conditioned"}:
            source = _origin(row.get("source"))
            stage = row.get("delivery_stage")
            if k in ("ute_input", "afferent_reaction"):
                if stage != "accepted":
                    self.sources[source]["observation_only"] += 1
                    return
                key = "accepted"
            elif k == "receptor_applied":
                key = {"applied": "applied", "suppressed": "suppressed"}.get(stage, "unclassified")
                if row.get("application_completed") is False:
                    key = "incomplete"
            else:
                key = k.removeprefix("receptor_")
            rid = _id(row.get("receptor_event_id"))
            if not rid:
                c["unidentified_receptor_rows"] += 1
                return
            fields = self.receptors.setdefault(rid, {"source": source})
            if fields["source"] == "unspecified":
                fields["source"] = source
            elif source not in (fields["source"], "unspecified"):
                raise ValueError("One receptor ID has conflicting sources")
            if key in fields:
                raise ValueError("Repeated receptor stage for the same ID")
            if k == "receptor_applied" and any(v in fields for v in ("applied", "suppressed", "incomplete", "unclassified")):
                raise ValueError("Conflicting application receipts for one receptor")
            fields[key] = t
        elif k in {"release_event", "witness_event", "utd_actuation", "keyboard_output_event",
                   "reafference_complete", "reafference_pair", "motor_correction"}:
            mid = _id(row.get("motor_trace_id") or p.get("motor_trace_id"))
            if not mid:
                c["unidentified_motor_rows"] += 1
                return
            fields = self.motors.setdefault(mid, {})
            if k in fields:
                raise ValueError("Repeated motor stage for the same ID")
            fields[k] = t
            if k == "utd_actuation" and t is not None:
                self.windows[t // 100]["actuations"] += 1
            if k == "keyboard_output_event":
                if not isinstance(p.get("presses", []), list):
                    raise ValueError("Malformed press log")
                presses = _integer(p.get("press_count", len(p.get("presses", []))), "press_count")
                if "presses" in p and presses != len(p["presses"]):
                    raise ValueError("Declared press count differs from the press log")
                c["keystrokes"] += presses
                text = p.get("output_text")
                n = len(text) if isinstance(text, str) else _integer(p.get("output_len", 0), "output_len")
                fields["nonempty"] = n > 0
                c["nonempty_outputs"] += int(n > 0)
                if isinstance(text, str):
                    for char in text:
                        c["adjacent_repeats"] += int(char == self.previous_character)
                        self.previous_character = char
                        self.character_counts[char] += 1
            elif k == "reafference_complete":
                fields["clean_sequence"] = (row.get("complete") is True and row.get("in_order") is True
                                            and row.get("duplicate_indices") is False)
            elif k == "motor_correction":
                c["reported_mismatches"] += _integer(row.get("mismatch_count", 0), "mismatch_count")

    def finish(self):
        c, kinds = self.counts, self.kinds
        warnings = []
        if kinds["other"]:
            warnings.append("Unknown trace kinds were grouped as other.")
        if kinds["other"] == sum(kinds.values()):
            raise ValueError("No recognized motor trace kinds")

        def lag(fields, a, b, name):
            if fields.get(a) is None or fields.get(b) is None:
                return
            delta = fields[b] - fields[a]
            if delta < 0:
                c["negative_lags"] += 1
            else:
                self.lags[name][delta] += 1

        for fields in self.receptors.values():
            counts = self.sources[fields["source"]]
            for stage in fields:
                if stage != "source":
                    counts[stage] += 1
                    c[stage] += 1
            if "rejected" in fields and {"accepted", "polled", "applied"} & fields.keys():
                raise ValueError("Conflicting rejected and delivered receptor ID")
            if "accepted" in fields and "polled" not in fields:
                c["accepted_without_poll"] += 1
            if "polled" in fields and "accepted" not in fields:
                c["poll_without_acceptance"] += 1
            if "applied" in fields and "polled" not in fields:
                c["applied_without_poll"] += 1
            if {"accepted", "polled", "applied"} <= fields.keys():
                c["linked_applications"] += 1
                counts["linked_applications"] += 1
            lag(fields, "accepted", "polled", "accept_to_poll")
            lag(fields, "polled", "applied", "poll_to_application")
        for fields in self.motors.values():
            if {"release_event", "witness_event", "utd_actuation"} <= fields.keys():
                c["linked_releases"] += 1
            if "utd_actuation" in fields and "keyboard_output_event" in fields:
                c["linked_keyboard_outputs"] += 1
                t = fields["utd_actuation"]
                if t is not None:
                    self.windows[t // 100]["with_output"] += int(fields.get("nonempty", False))
            if fields.get("clean_sequence"):
                c["ordered_completions"] += 1
            if "reafference_complete" in fields and fields.get("nonempty"):
                c["nonempty_with_completion"] += 1
            lag(fields, "utd_actuation", "reafference_complete", "actuation_to_completion")

        n = sum(self.character_counts.values())
        metrics = dict(schema="mirum_motor", records=sum(kinds.values()), first_tick=self.first,
                       last_tick=self.last, completed_ticks=kinds["tick_completed"],
                       native_releases=kinds["release_event"], actuations=kinds["utd_actuation"],
                       keyboard_outputs=kinds["keyboard_output_event"], output_characters=n,
                       distinct_characters=len(self.character_counts),
                       character_entropy_bits=(-sum((v/n)*math.log2(v/n) for v in self.character_counts.values()) if n else None),
                       adjacent_repeat_fraction=_ratio(c["adjacent_repeats"], max(n-1, 0)),
                       reafference_completions=kinds["reafference_complete"],
                       somatosensory_applied=self.sources.get("somatosensory", {}).get("applied", 0),
                       reafference_applied=self.sources.get("reafference", {}).get("applied", 0),
                       mean_accept_to_poll_ticks=_mean(self.lags["accept_to_poll"]),
                       mean_actuation_to_completion_ticks=_mean(self.lags["actuation_to_completion"]))
        metrics.update({key: c[key] for key in (
            "keystrokes", "nonempty_outputs", "linked_releases", "linked_keyboard_outputs",
            "accepted", "rejected", "polled", "conditioned", "applied", "suppressed",
            "linked_applications", "unidentified_receptor_rows", "unidentified_motor_rows",
            "ordered_completions", "nonempty_with_completion", "reported_mismatches",
            "accepted_without_poll", "poll_without_acceptance", "applied_without_poll", "negative_lags")})
        if self.last is None or self.last-self.first+1 != kinds["tick_completed"]:
            warnings.append("Completed-tick coverage is missing or discontinuous.")
        if any(c[k] for k in ("accepted_without_poll", "poll_without_acceptance", "applied_without_poll",
                              "unidentified_receptor_rows", "unidentified_motor_rows", "negative_lags",
                              "unclassified", "incomplete")):
            warnings.append("Some receipts could not be linked or timed. Check run boundaries and stage counts.")
        if not (kinds["release_event"] == c["linked_releases"] == kinds["utd_actuation"] == kinds["witness_event"]):
            warnings.append("Some release, witness or UTD records lack a partner in this input.")
        stages = ("accepted", "rejected", "polled", "conditioned", "applied", "suppressed",
                  "unclassified", "incomplete", "observation_only", "linked_applications")
        tables = dict(
            by_source=[dict(source=s, **{k: x[k] for k in stages}) for s, x in sorted(self.sources.items())],
            latency=[dict(interval=k, ticks=t, count=n) for k, cnt in sorted(self.lags.items()) for t,n in sorted(cnt.items())],
            windows=[dict(start_tick=i*100, completed=x["completed"], actuations=x["actuations"],
                          nonempty_linked=x["with_output"]) for i,x in sorted(self.windows.items())],
            trace_counts=[dict(trace_kind=k, records=n) for k,n in sorted(kinds.items())])
        return metrics, tables, warnings


def _tokens(text):
    # Hash private text in memory. No token, phrase, event text or digest is exported.
    return [_id(x) for x in str(text or "").lower().split()]


def _triples(words):
    return zip(words, words[1:], words[2:])


class _Legacy:
    def __init__(self):
        self.status = self.first = None
        self.pending = []
        self.inputs = defaultdict(list)
        self.say = []
        self.c = Counter()
        self.phases = Counter()

    def add(self, row):
        self.c["records"] += 1
        p = row.get("payload") or {}
        if not isinstance(p, dict):
            p = {}
        kind = row.get("type")
        if kind == "text":
            self.c["text_rows"] += 1
        elif kind == "macro":
            self.c["macro_rows"] += 1
        speaker = str(row.get("speaker", "")).lower()
        if speaker and speaker not in {"aura", "justin", "user", "operator", "assistant"}:
            raise ValueError("Unrecognized historical exchange speaker")
        if (kind == "text" and p.get("type") == "status") or kind == "status":
            t = _tick(p if p else row)
            if t is None or (self.status is not None and t <= self.status):
                raise ValueError("Missing, repeated or reversed VDM status tick")
            if self.first is None:
                self.first = t
            self.status = t
            self.c["status_ticks"] += 1
            if self.pending:
                self.inputs[t].extend(self.pending)
                self.pending.clear()
        elif (kind == "text" and p.get("type") == "text") or speaker in {"justin", "user", "operator"}:
            words = _tokens(p.get("msg") if p else row.get("text"))
            self.c["input_messages"] += 1
            t = _tick(p if p else row)
            if t is None:
                self.pending.append(words)
            else:
                self.inputs[t].append(words)
        elif row.get("macro") == "say" or speaker in {"aura", "assistant"}:
            args = row.get("args") or row
            if not isinstance(args, dict):
                raise ValueError("Malformed historical macro")
            why = args.get("why") or {}
            if not isinstance(why, dict):
                why = {}
            if row.get("why_t") not in (None, ""):
                t = _integer(row["why_t"])
            else:
                t = _tick(why)
                if t is None:
                    t = _tick(args)
            if t is None:
                raise ValueError("Missing tick for historical say")
            self.say.append((t, _tokens(args.get("text"))))
            phase = why.get("phase", row.get("why_phase", row.get("phase")))
            if phase not in (None, ""):
                self.phases[_integer(phase, "phase")] += 1
        elif kind == "macro" and row.get("macro") == "status":
            self.c["macro_status_rows"] += 1
        elif not (kind == "text" and p.get("type") == "tick"):
            self.c["other_rows"] += 1

    def finish(self):
        c = self.c
        if not self.say and not self.inputs and not c["status_ticks"] and not c["macro_status_rows"]:
            raise ValueError("No supported legacy status, exchange or say rows")
        inputs = sorted(self.inputs)
        prior, vocab, trigrams = set(), set(), set()
        i = hits = triples = out_words = 0
        outputs = []
        last = None
        for t, words in sorted(self.say, key=lambda x:x[0]):
            while i < len(inputs) and inputs[i] < t:
                prior.clear()
                for msg in self.inputs[inputs[i]]:
                    trigrams.update(_triples(msg))
                    prior.update(msg)
                vocab.update(prior)
                i += 1
            same = set(w for msg in self.inputs.get(t, []) for w in msg)
            ws = set(words)
            count = max(len(words)-2, 0)
            matched = sum(abc in trigrams for abc in _triples(words))
            if i:
                hits += matched
                triples += count
            out_words += len(words)
            outputs.append(dict(tick=t, tokens=len(words), unique_tokens=len(ws),
                                inter_say_ticks=t-last if last is not None else None,
                                prior_input_lag=t-inputs[i-1] if i else None,
                                same_tick_jaccard=_ratio(len(ws & same), len(ws | same)) if same else None,
                                prior_tick_jaccard=_ratio(len(ws & prior), len(ws | prior)) if i else None,
                                prior_vocabulary_fraction=_ratio(len(ws & vocab), len(ws)) if i else None,
                                prior_trigram_fraction=_ratio(matched, count) if i else None))
            last = t
        metrics = dict(schema="vdm_legacy", input_ticks=len(inputs), say_events=len(outputs),
                       say_ticks=len(set(x["tick"] for x in outputs)), say_tokens=out_words,
                       prior_trigram_fraction=_ratio(hits, triples), eligible_trigrams=triples,
                       first_status_tick=self.first, last_status_tick=self.status,
                       unplaced_inputs=len(self.pending))
        metrics.update({k:c[k] for k in ("records","macro_rows","text_rows","status_ticks","input_messages","other_rows")})
        warnings = ["Historical VDM only. Text without a timestamp uses the next status tick. Same-tick order is unresolved."]
        if self.pending:
            warnings.append("Trailing untimed input has no later status and was excluded from timing.")
        if self.status is not None and self.status-self.first+1 != c["status_ticks"]:
            warnings.append("Status ticks have gaps.")
        if c["other_rows"]:
            warnings.append("Unclassified legacy rows excluded from content measures.")
        return metrics, {"say_overlap":outputs,
                         "say_phases":[dict(phase=k, count=v) for k,v in sorted(self.phases.items())]}, warnings


def analyze(path, *, seed=0):
    """Measure one motor stream, a verified session sequence, or historical VDM text.

    Inputs are read in chronological rotation order. This is deterministic.
    """
    groups, metadata = _groups(Path(path).expanduser())
    audit = None
    inputs = list(metadata)
    run_id = None
    for files, span in groups:
        expected = span[0] if span else None
        for filename in files:
            inputs.append(filename)
            for row in _records(filename):
                if row.get("run_id"):
                    if run_id is not None and row["run_id"] != run_id:
                        raise ValueError("Input contains different run IDs")
                    run_id = row["run_id"]
                if row.get("trace_kind"):
                    cls = _Motor
                elif row.get("type") in {"macro", "text", "status"} or row.get("speaker") or row.get("macro"):
                    cls = _Legacy
                else:
                    raise ValueError("Expected a motor trace or legacy UTD row. Use the tick loader for events.jsonl.")
                if audit is None:
                    audit = cls()
                if not isinstance(audit, cls):
                    raise ValueError("Mixed sensorimotor and historical schemas")
                if span and row.get("trace_kind") == "tick_completed":
                    if _tick(row) != expected:
                        raise ValueError("Unexpected tick within the declared session interval")
                    expected += 1
                audit.add(row)
        if span and expected != span[1]:
            raise ValueError("Completed ticks do not cover the declared session interval")
    if audit is None:
        raise ValueError("No event records")
    metrics, tables, warnings = audit.finish()
    metrics["segments"] = len(inputs)-len(metadata)
    metrics["sessions"] = len(groups)
    return dict(metrics=metrics, tables={k:v for k,v in tables.items() if v}, warnings=warnings,
                inputs=[str(x) for x in inputs])
