"""Editable dashboards. Only generated files receive the selected user's data."""
from __future__ import annotations

import base64
import gzip
import json
from pathlib import Path
import warnings
import zipfile

from .provenance import digest, flat, output_path, relative, verify

UI = Path(__file__).with_name("ui")
SCRIPTS = ("plotly.min.js", "data.js", "plots.js", "board.js")
LIMIT = 128 * 1024 * 1024


def _encoded(data):
    raw = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False,
                     default=flat)
    if len(raw) > 200_000:
        return json.dumps({"gzip": base64.b64encode(
            gzip.compress(raw.encode(), compresslevel=3, mtime=0)).decode()})
    return raw.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")


def template(data=None, *, linked=False):
    """Render one standalone page or a data-free entry point for the source tree."""
    if linked and data:
        raise ValueError("The shared dashboard must be blank")
    page = (UI / "dashboard_template.html").read_text(encoding="utf-8")
    if linked:
        base = "mirum_analysis/ui/"
        style = f'<link rel="stylesheet" href="{base}style.css">'
        scripts = "".join(f'<script src="{base}{name}"></script>\n' for name in SCRIPTS)
    else:
        style = "<style>\n" + (UI/"style.css").read_text(encoding="utf-8") + "</style>"
        scripts = "\n".join("<script>\n" + (UI/name).read_text(encoding="utf-8")
                            + "\n</script>" for name in SCRIPTS)
    return (page.replace("<!--STYLE-->", style).replace("<!--SCRIPTS-->", scripts)
            .replace("<!--BOOT-->", _encoded(data or {})))


def render(meta, results):
    """The sealed report is also a dashboard, with each table independently selectable."""
    tables = []
    for instrument, result in results.items():
        for name, rows in result["tables"].items():
            if rows:
                tables.append(dict(key=instrument + "/" + name,
                                   name=instrument + " / " + name, rows=rows))
    return template({"tables": tables, "meta": meta})


def _read(stream, name):
    if name.lower().endswith(".gz"):
        stream = gzip.GzipFile(fileobj=stream)
        name = name[:-3]
    if Path(name).suffix.lower() not in (".csv", ".tsv", ".json", ".jsonl", ".ndjson"):
        raise ValueError("Choose CSV, TSV, JSON, JSONL or NDJSON, optionally gzip-compressed")
    raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Above 128 MiB per table. Use run with a bounded tick selection.")
    if not raw.strip():
        raise ValueError(f"Empty table {name}")
    return dict(name=Path(name).name, text=raw.decode("utf-8-sig"))


def _raw(path, member):
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            candidates = [e for e in z.infolist() if not e.is_dir() and
                          (e.filename == member if member else
                           e.filename.lower().removesuffix(".gz").endswith(
                               (".csv", ".jsonl", ".ndjson", ".tsv", ".json")))]
            if len(candidates) != 1:
                raise ValueError("Choose one ZIP member with --member")
            with z.open(candidates[0]) as f:
                return _read(f, candidates[0].filename)
    if member:
        raise ValueError("--member requires a ZIP input")
    with path.open("rb") as f:
        return _read(f, path.name)


def dashboard(paths=(), *, out, layout=None, cognitive=False, window=512, stride=64,
              member=None, max_rows=32768, clock=None):
    """Publish a new dashboard. Never write to the tools, an input or a prior report."""
    target = output_path(out)
    if target.suffix.lower() != ".html":
        raise ValueError("Choose a new .html filename")
    if target.exists():
        raise FileExistsError(target)
    paths = [Path(p).expanduser().resolve(strict=True) for p in paths]
    if clock is not None and not cognitive:
        raise ValueError("--clock requires --cognitive")
    if cognitive and not paths:
        raise ValueError("--cognitive requires a recording")
    if member and len(paths) != 1:
        raise ValueError("Choose a single archive for --member")
    tables, notes, inputs = [], [], []
    cfg = {}
    if layout:
        cfg["layout"] = json.loads(Path(layout).read_text(encoding="utf-8"))
        if not isinstance(cfg["layout"], dict) or cfg["layout"].get("schema") != "mirum/layout/1" or not isinstance(cfg["layout"].get("panels"), list):
            raise ValueError("Expected a Mirum layout JSON")
    for slot, path in enumerate(paths):
        if path.is_dir():
            if target.is_relative_to(path) or member or cognitive:
                raise ValueError("Select a report directory and a separate HTML destination")
            verify(path)
            m = json.loads((path/"result.json").read_text(encoding="utf-8"))
            for name, unit in m["analyses"].items():
                notes.extend(unit["warnings"])
                for field, entry in unit["tables"].items():
                    if not entry.get("path"):
                        continue
                    csv = path/relative(entry["path"])
                    if csv.suffix != ".csv" or not csv.is_relative_to(path/"tables"):
                        raise ValueError("Unexpected table reference")
                    item = _raw(csv, None)
                    base = path.parent.name + "/" + path.name if sum(p.name == path.name for p in paths) > 1 else path.name
                    label = base if path.name == name else base + " / " + name
                    item.update(name=f"{label} / {field}.csv",
                                key=f"{slot}/{name}/{field}")
                    tables.append(item)
            inputs.append(dict(name=path.name, manifest_sha256=digest(path/"SHA256SUMS")))
            continue
        initial = digest(path)
        if cognitive:
            from .cognitive import cognitive as measure
            with warnings.catch_warnings(record=True) as log:
                computed = measure(path, window=window, stride=stride, member=member,
                                   max_rows=max_rows, clock=clock)
            notes.extend(str(w.message) for w in log)
            for name, rows in computed.items():
                if rows:
                    tables.append(dict(name=path.name + " / " + name,
                                       key=f"{slot}/cognitive/{name}", rows=rows))
        else:
            tables.append(_raw(path, member))
        if digest(path) != initial:
            raise ValueError("Recording changed during analysis")
        inputs.append(dict(name=path.name, sha256=initial))
    if paths:
        cfg.update(tables=tables, meta=dict(inputs=inputs, warnings=notes))
    page = template(cfg)
    target.parent.mkdir(exist_ok=True, parents=True)
    with target.open("x", encoding="utf-8") as handle:
        handle.write(page)
    return {"dashboard": str(target), "inputs": len(paths), "warnings": notes}

