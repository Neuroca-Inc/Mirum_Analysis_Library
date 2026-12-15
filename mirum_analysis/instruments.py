"""Dashboard instrument registry and checked argument builder.

Each action is a local, separate Python process. Only explicitly registered
programs and typed settings can pass through the dashboard. The server owns
the input root, the output directory, process limits and log capture.
"""
from __future__ import annotations

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import math
from pathlib import Path
import runpy
import sys

from .engine import FILES, TICK, INSTRUMENTS
from .provenance import output_path


def _field(key, label, kind="text", default=None, hint="", *, required=False, options=None):
    item = dict(key=key, label=label, type=kind)
    if default is not None:
        item["default"] = default
    if hint:
        item["hint"] = hint
    if required:
        item["required"] = True
    if options is not None:
        item["options"] = options
    return item


def _number(key, label, default=None, **kwargs):
    item = _field(key, label, "number", default, **kwargs)
    decimal = {"period", "origin", "beta", "domain", "sensitivity", "alpha",
               "frequency", "amplitude", "noise_half_width"}
    item["step"] = "any" if key in decimal else 1
    if key in {"seed", "shift_count", "min_lag", "bridge", "warmup", "amplitude", "noise_half_width"}:
        item["min"] = 0
    elif key in {"max_rows", "width", "null_draws", "draws", "replicas", "stride", "quiet_rows", "context"}:
        item["min"] = 1
    elif key in {"window", "population"}:
        item["min"] = 6 if key == "window" else 2
    if key in {"null_draws", "amplitude"}:
        item["max"] = 9999 if key == "null_draws" else 1
    return item


def _path(key, label, required=False):
    return _field(key, label, "path", required=required)


def _entry(name, label, group, description, source, *fields):
    return dict(id=name, label=label, group=group, description=description,
                input_label=source, fields=list(fields),
                accepts_run=source != _CSV and name not in {"verify", "dashboard", "cognitive"})


_RUN = "Closed run or session"
_TICKS = "Recording or scalar table"
_CSV = "Tick CSV or CSV.gz"
_SEED = _number("seed", "Random seed", 0)
_SIGNALS = _field("signals", "Signal columns", hint="Comma-separated column names")
_REQUIRED_SIGNALS = dict(_SIGNALS, required=True)
_WIDTH = _number("width", "Response window per side", 8)
_NULL = _number("null_draws", "Rotations per pair", 499)
_MEMBER = _field("member", "File within ZIP")
_STRICT = _field("strict_germ", "Require identical Germ digests", "checkbox")
_ARM = _field("arm", "Trial arm")
_CLOCK = _field("clock", "Clock column")
_SLICE = (_number("start", "First tick"), _number("stop", "Stop before tick"),
          _CLOCK, _MEMBER, _number("max_rows", "Row limit", hint="Default 250000"))
_TIME = (_number("period", "Period in coordinate units", required=True),
         _REQUIRED_SIGNALS, _field("tick_column", "Tick column", default="tick", hint="Use t for legacy tables"),
         _field("time_column", "Time column", default="ts"),
         _number("first", "First tick, inclusive"), _number("last", "Last tick, inclusive"),
         _number("origin", "Cycle origin"))
_LAYOUT = _path("layout", "Saved layout JSON")
_OTHER = _path("other", "Second input (B)", True)
_PRIMARY = [*TICK, "scaling", *FILES]
_LABELS = {
    "telemetry": "Telemetry", "derive": "Derived signals", "clock": "Clock agreement",
    "response": "UTE response", "dynamics": "Signal dynamics", "flow": "Information flow",
    "periodicity": "Periodicity", "scaling": "Scaling", "events": "Motor and sensory events",
    "pulse": "Pulse propagation", "graph": "Graph geometry", "trails": "Trail lifetimes",
    "horizons": "Walker horizons", "field": "Field reconstruction", "turnover": "Hub turnover",
}
_INPUTS = {
    "events": "Run, motor journal or legacy exchange",
    "pulse": "Run, pulse log or Engram folder",
    "graph": "Recording, snapshot folder or snapshot",
    "turnover": "Run with birth graph or its parent",
    "horizons": "Run with pulse, motor and Engram logs",
    "trails": "Run from birth with pulse logs",
    "field": "Run from birth with field checkpoints",
}


def _registry():
    yield _entry("run", "Analyze recording", "Overview",
                 "Detect available instruments or choose a subset. Limit tick ranges only on scalar inputs.",
                 _TICKS, dict(_field("only", "Instrument IDs", hint="Leave blank for automatic selection"), choices=_PRIMARY),
                 _SIGNALS, _ARM, *_SLICE, _SEED, _WIDTH, _NULL)
    yield _entry("inspect", "Inspect input", "Overview",
                 "List compatible analysis routes and candidate tables inside a ZIP.", _TICKS)
    yield _entry("complete", "Complete panel", "Overview",
                 "Run all compatible instruments, verify source receipts and check coverage.", _RUN,
                 dict(_field("require", "Required coverage", hint="Report missing requirements after analysis"),
                      choices=[*_PRIMARY, "crosscheck"]),
                 _field("cells", "Also inspect cells across Engrams", "checkbox"))
    for name in _PRIMARY:
        fields = []
        if name not in FILES:
            if name in ("dynamics", "flow", "periodicity", "response"):
                fields.append(_SIGNALS)
            fields.extend((_ARM, *_SLICE))
        if name in ("dynamics", "flow", "response", "scaling", "periodicity", "graph"):
            fields.append(_SEED)
        if name == "response":
            fields.append(_WIDTH)
        if name == "flow":
            fields.append(_NULL)
        group = "Structure and traffic" if name in FILES else "Signals"
        yield _entry(name, _LABELS[name], group, INSTRUMENTS[name],
                     _INPUTS.get(name, _TICKS), *fields)
    yield _entry("crosscheck", "Cross-check streams", "Validation",
                 "Compare telemetry with overlapping pulses, motor records and Engrams.", _RUN)
    yield _entry("compare", "Compare recordings", "Paired", INSTRUMENTS["compare"],
                 "First recording or trails report (A)", _OTHER,
                 _field("only", "Comparison", "select", "auto", options=["auto", "ticks", "trails"]),
                 _field("arm_a", "Arm in A"), _field("arm_b", "Arm in B"), _SIGNALS, *_SLICE)
    yield _entry("divergence", "Find first divergence", "Paired", INSTRUMENTS["divergence"],
                 "First pulse history (A)", _OTHER, _STRICT)
    yield _entry("cognitive", "Cognitive dynamics", "Signals",
                 "Build the available entropy, complexity, PCA, spectral, EPCI and predictive association tables.",
                 "Contiguous CSV or JSONL", _number("window", "Window length", 512),
                 _number("stride", "Window stride", 64), _number("max_rows", "Retained tail", 32768),
                 _CLOCK, _MEMBER, _LAYOUT, _path("other", "Additional recording"))
    yield _entry("dashboard", "Portable dashboard", "Overview",
                 "Build an editable offline HTML file from tables or sealed analysis directories.",
                 "Table or sealed report directory", _path("other", "Additional table or report"),
                 _LAYOUT, _MEMBER)
    yield _entry("verify", "Verify integrity", "Validation",
                 "Check a report manifest and optionally recheck its original inputs in order.",
                 "Sealed report directory", _path("input_a", "Original input A"), _path("input_b", "Original input B"))
    yield _entry("capture", "Journal coverage", "Validation",
                 "Check tick, pulse and motor coverage and extract linked UTD rows.", "Single-session recording")
    yield _entry("pending", "Sensory queue", "Validation",
                 "Compare pending input queues with saved sensory checkpoints.", "Run with sensory checkpoints")
    yield _entry("field_clock", "Field clock", "Time and phase",
                 "Compare clock coordinates using observed mean decay.", _CSV,
                 _number("period", "Period", 50), _number("beta", "Decay coefficient", 0.1),
                 _field("tick", "Tick column"), _field("time", "Time column", default="ts"),
                 _number("quiet_rows", "Consecutive quiet rows", 5), _number("domain", "Domain"),
                 _number("sensitivity", "Sensitivity"), _number("alpha", "Growth coefficient", 0.25),
                 _field("memory_factors", "Memory factors", hint="Comma-separated numbers"),
                 _number("population", "Population"), _number("noise_half_width", "Noise half-width"))
    yield _entry("phase_lock", "Phase locking", "Time and phase",
                 "Compare equal-cycle phase using a reference followed by one or more target signals.", _CSV,
                 *_TIME, _SEED, _number("draws", "Control draws", 4999),
                 _number("shift_count", "Shift count", 0, hint="Zero uses every nonzero row rotation"))
    yield _entry("transition", "Step and harmonic", "Time and phase",
                 "Choose an explicit step tick or columns that must share their largest one-tick drop.", _CSV,
                 *_TIME, _number("at", "Step tick"), _field("drop", "Drop columns", hint="Comma-separated"),
                 _number("context", "Context per side", 1))
    yield _entry("cycle_context", "Text across cycles", "Time and phase",
                 "Compare bracketed complete cycles under zero, mixed and continuous text activity.", _CSV,
                 _number("period", "Period", required=True), _SIGNALS)
    yield _entry("rhythm", "Field variance", "Time and phase",
                 "Calibrate on an earlier interval and predict variance on a later one.", _CSV,
                 *[_number(k, v, required=True) for k, v in (
                     ("fit_start", "First calibration tick"), ("fit_stop", "Stop calibration before"),
                     ("evaluate_start", "First evaluation tick"), ("evaluate_stop", "Stop evaluation before"))],
                 _number("warmup", "Warmup rows", 0), _number("frequency", "Frequency", 0.02),
                 _number("domain", "Domain", 1.15625), _number("amplitude", "Amplitude", 0.5),
                 _number("population", "Population", 1000), _number("replicas", "Replicas", 256), _SEED)
    yield _entry("pace", "Timing controls", "Time and phase",
                 "Compare timing conventions using a saved field variance calibration on the same observations.",
                 _CSV, _path("rhythm", "Field variance result.json", True),
                 _number("replicas", "Replicas", 128), _SEED)
    yield _entry("returns", "Recurring hubs", "Structure and traffic",
                 "Compare one-step changes and hub overlap around text boundaries.", _CSV,
                 _path("snapshot", "Hub snapshots CSV", True), _number("min_lag", "Minimum lag", 0),
                 _number("bridge", "Quiet gap bound", 2),
                 _field("offsets", "Boundary offsets", default="-1,0,1"), _SIGNALS)
    yield _entry("visit_counts", "Walker arrivals", "Structure and traffic",
                 "Measure arrival counts, coverage and entropy against a shuffle control.",
                 "Continuous recording from birth", _number("start", "First tick", 0),
                 _number("end", "Stop before tick"), _SEED, _number("draws", "Shuffles", 99))


_REGISTRY = {item["id"]: item for item in _registry()}


def catalog():
    """Return JSON-safe control descriptions without exposing shared mutable state."""
    return deepcopy(list(_REGISTRY.values()))


_STDOUT = {"inspect", "verify", "pending", "field_clock", "phase_lock", "transition", "pace"}
_WRITERS = {"returns", "rhythm", "cycle_context", "visit_counts", "capture"}
_MULTIPLE = {"signals", "drop", "memory_factors", "offsets"}


def _numeric(value, field):
    label, key = field["label"], field["key"]
    try:
        num = float(value)
        if isinstance(value, bool) or not math.isfinite(num):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{label} requires a finite number.") from None
    if field.get("step") == 1:
        if not num.is_integer() or abs(num) > 2**53 - 1:
            raise ValueError(f"{label} requires a safe integer.")
        num = int(num)
    if num < field.get("min", -math.inf) or num > field.get("max", math.inf):
        raise ValueError(f"{label} is outside the allowed range.")
    if key in {"frequency", "period", "domain", "beta"} and num <= 0:
        raise ValueError(f"{label} must be positive.")
    return num


def _values(tool, params, resolve, result):
    fields = {field["key"]: field for field in _REGISTRY[tool]["fields"]}
    if not isinstance(params, dict) or set(params) - fields.keys():
        raise ValueError(f"Unrecognized settings for {tool}.")
    clean = {}
    for key, field in fields.items():
        value = params.get(key, field.get("default"))
        label = field["label"]
        if isinstance(value, str):
            value = value.strip()
            if len(value) > 4096 or "\0" in value:
                raise ValueError(f"Invalid {label}.")
        if value is None or value == "":
            if field.get("required"):
                raise ValueError(f"{label} is required.")
            continue
        if field["type"] == "checkbox":
            if type(value) is not bool:
                raise ValueError(f"{label} must be true or false.")
            if value:
                clean[key] = True
            continue
        if field["type"] == "number":
            clean[key] = _numeric(value, field)
            continue
        if not isinstance(value, str):
            raise ValueError(f"{label} must be text.")
        if field["type"] == "path":
            path = Path(resolve(value)).resolve(strict=True)
            if result.is_relative_to(path):
                raise ValueError("Choose an input outside the job directory and its ancestors.")
            clean[key] = str(path)
            continue
        if field["type"] == "select":
            if value not in field["options"]:
                raise ValueError(f"Unknown choice for {label}.")
            if value != "auto":
                clean[key] = value
            continue
        if key in _MULTIPLE or key in {"require", "only"}:
            names = [part.strip() for part in value.split(",")]
            if not all(names):
                raise ValueError(f"Empty entry in {label}.")
            if key in ("offsets", "memory_factors"):
                spec = dict(field, step=1 if key == "offsets" else "any")
                names = [str(_numeric(part, spec)) for part in names]
            elif any(part.startswith("-") for part in names):
                raise ValueError(f"Invalid entry in {label}.")
            if key in {"require", "only"}:
                available = _PRIMARY if key == "only" else [*_PRIMARY, "crosscheck"]
                if set(names) - set(available) or len(set(names)) != len(names):
                    raise ValueError(f"Choose distinct instruments from {', '.join(available)}.")
            if key in _MULTIPLE and tool in (_STDOUT | _WRITERS):
                clean[key] = names
                continue
            value = ",".join(names)
        clean[key] = value
    if tool == "field_clock" and ("domain" in clean) != ("sensitivity" in clean):
        raise ValueError("Provide both domain and sensitivity or leave both blank.")
    if tool == "phase_lock" and len(set(clean["signals"])) < 2:
        raise ValueError("Phase locking needs a reference and at least one distinct target.")
    return clean


def command(tool: str, source: Path, params: dict, out: Path, resolve) -> list[str]:
    """Build an argv vector. The caller validates source and runs with cwd=out."""
    if not isinstance(tool, str) or tool not in _REGISTRY:
        raise ValueError("Unknown instrument.")
    path = Path(source).resolve(strict=True)
    result = output_path(Path(out) / "result")
    if result.exists() or result.is_relative_to(path):
        raise ValueError("Choose a fresh output directory outside the input.")
    values = _values(tool, params, resolve, result)
    python = [sys.executable, "-B", "-P", "-m"]
    inputs = [str(path)]
    if "other" in values:
        if tool in ("dashboard", "cognitive") and "member" in values:
            raise ValueError("ZIP member selection requires a single input.")
        inputs.append(values.pop("other"))
    if tool in _PRIMARY or tool in {"run", "compare", "divergence"}:
        if tool in _PRIMARY:
            values["only"] = tool
        action = "run" if tool in _PRIMARY else tool
        argv = [*python, "mirum_analysis", action, *inputs, "-o", str(result)]
    elif tool == "complete":
        argv = [*python, "mirum_analysis.complete", *inputs, "-o", str(result)]
    elif tool in ("dashboard", "cognitive"):
        argv = [*python, "mirum_analysis", "dashboard", *inputs, "-o", str(result / "report.html")]
        if tool == "cognitive":
            argv.append("--cognitive")
    else:
        argv = [*python, "mirum_analysis.instruments", tool, str(result), *inputs]
        if tool == "verify":
            if "input_b" in values and "input_a" not in values:
                raise ValueError("Original input A is required before B.")
            if "input_a" in values:
                argv.extend(["--inputs", values.pop("input_a")])
            if "input_b" in values:
                argv.append(values.pop("input_b"))
        if tool == "transition" and ("at" in values) == ("drop" in values):
            raise ValueError("Specify one step tick or a list of drop columns.")
        if tool == "returns":
            argv.append(values.pop("snapshot"))
        if tool == "pace":
            argv.append(values.pop("rhythm"))
        if tool in _WRITERS:
            argv.append(str(result))
        if tool == "rhythm":
            fit = (values.pop("fit_start"), values.pop("fit_stop"))
            evaluate = (values.pop("evaluate_start"), values.pop("evaluate_stop"))
            if not fit[0] < fit[1] <= evaluate[0] < evaluate[1]:
                raise ValueError("Choose ordered, non-overlapping calibration and evaluation intervals.")
            argv.extend(["--fit", *map(str, fit), "--evaluate", *map(str, evaluate)])
    for key, value in values.items():
        flag = "--" + key.replace("_", "-")
        if value is True:
            argv.append(flag)
        elif isinstance(value, list):
            argv.extend([flag, *value])
        else:
            argv.append(f"{flag}={value}")
    return argv



def _crosscheck(source, result):
    from .engine import analyze, discover
    routes = discover(source)
    chosen = [key for key in ("telemetry", "pulse", "events", "graph") if key in routes]
    if "telemetry" not in chosen or len(chosen) < 2:
        raise ValueError("Cross-check needs telemetry with pulse, motor or snapshot observations.")
    job = analyze(source, only=chosen)
    if "crosscheck" not in job.results:
        raise ValueError("These observations have no common measures for cross-checking.")
    job.save(result)
    print(json.dumps(job.results["crosscheck"]["metrics"], indent=2))


def _numbers(data, prefix=""):
    """Preserve names and units when exposing nested summary metrics to the table picker."""
    for key, value in data.items():
        name = prefix + key
        if isinstance(value, dict):
            yield from _numbers(value, name + ".")
        elif type(value) in (int, float):
            yield name, value


def _report(tool, source, result, data):
    """Make supplemental measures usable on the same board as native reports."""
    from .report import template, LIMIT
    tables = []
    warnings = []

    def add(key, rows):
        if rows:
            tables.append(dict(key=f"{tool}/{key}", name=f"{tool} / {key}", rows=rows))

    for path in sorted(result.glob("*.csv")):
        if path.stat().st_size > LIMIT:
            warnings.append(f"{path.name} is too large to embed. Open its CSV separately.")
            continue
        tables.append(dict(key=f"{tool}/{path.stem}", name=path.name, text=path.read_text(encoding="utf-8-sig")))
    if tool == "capture":
        add("trace counts", [dict(signal=key, count=value) for key, value in data["trace_kinds"].items()])
    if tool == "phase_lock":
        for i, signal in enumerate(data["signals"]):
            add(signal + " cycles", [
                dict(first_tick=c["first_tick"], amplitude=c["amplitude"][i], phase_deg=c["phase_deg"][i],
                     fit_r2=c["fit_r2"][i], last_tick=c["last_tick"], number=c["number"], n=c["n"])
                for c in data["cycles"]
            ])
        add("phase lock", [dict(signal=signal, **dict(_numbers(pair))) for signal, pair in data["pairs"].items()])
    if tool == "transition":
        for model, estimates in data["models"].items():
            add(model, [dict(signal=name, **{k: v[i] for k, v in estimates.items() if isinstance(v, list)})
                        for i, name in enumerate(data["model_signal_order"])])
    if tool == "pending":
        data = data[0]
        add("checkpoints", [dict(next_tick=row["next_tick"], pending=len(row["pending_ids"]))
                            for row in data["checkpoints"]])
    if tool == "field_clock":
        add("fits", [dict(signal=f"{ref} / {clock}", **fit)
                     for ref, fits in data["fits"].items() for clock, fit in fits.items() if fit])
    if tool == "pace":
        add("cases", [dict(signal=k, **dict(_numbers(v))) for k, v in data["cases"].items()])
        add("conditional controls", [
            dict(signal=k, quantile=q, **{key: a[j] for key, a in v["conditional"].items() if a})
            for k, v in data["cases"].items() for j, q in enumerate(data["quantiles"])
        ])
    add("metrics", [dict(metric=name, value=value) for name, value in _numbers(data)])
    if tables:
        page = template(dict(tables=tables, meta=dict(inputs=[dict(name=source.name)], warnings=warnings)))
        with (result / "report.html").open("x", encoding="utf-8") as file:
            file.write(page)


def _worker(tool, target, *args):
    """Adapt CLIs that print JSON or publish CSV. Never append to a sealed report."""
    result = output_path(target)
    source = Path(args[0])
    if result.exists() or result.is_relative_to(source.resolve()):
        raise ValueError("Expected a fresh output directory outside the source.")
    if tool == "crosscheck":
        return _crosscheck(source, result)
    if tool not in _STDOUT | _WRITERS:
        raise ValueError("Unknown analysis adapter.")
    with redirect_stdout(StringIO()) as stream:
        if tool in {"inspect", "verify"}:
            from .__main__ import main
            status = main([tool, *args])
            if status:
                return status
        else:
            sys.argv = [tool, *args]
            runpy.run_module("mirum_analysis." + tool, run_name="__main__")
    printed = stream.getvalue()
    print(printed, end="")
    if tool in _STDOUT:
        data = json.loads(printed)
        result.mkdir(mode=0o700)
        with (result / "result.json").open("x", encoding="utf-8") as file:
            file.write(printed)
    else:
        filename = "receipt.json" if tool == "capture" else "result.json"
        data = json.loads((result / filename).read_text(encoding="utf-8"))
    if tool not in {"inspect", "verify"}:
        _report(tool, source, result, data)


if __name__ == "__main__":
    try:
        raise SystemExit(_worker(*sys.argv[1:]))
    except (OSError, ImportError, ValueError, KeyError, RuntimeError, OverflowError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)

