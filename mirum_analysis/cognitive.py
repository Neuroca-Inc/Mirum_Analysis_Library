"""Numeric tables for the original Mirum cognitive dashboard instruments.

All records come from the supplied observation file. The engine's own readers,
parameters and scientific functions are reused without its historical inputs.
"""
from __future__ import annotations

from pathlib import Path
from warnings import warn

import numpy as np


def _recording(engine, path, member, limit, clock):
    import pandas as pd

    if member is not None and Path(path).suffix.lower() != ".zip":
        raise ValueError("member requires a ZIP input.")
    raw, _ = engine.read_external(path, max_rows=limit + 1, member=member)
    if len(raw) > limit:
        warn(f"Analyzing only the final {limit} records (max_rows).", stacklevel=3)
        raw = raw.tail(limit)

    # Enforce a regular clock before the historical reader can sort or deduplicate it.
    key = clock or next((c for c in engine.ALIASES["endo_tick"] if c in raw), None)
    if key not in raw:
        raise ValueError("Choose an available clock column.")
    if clock is None:
        for k in ("endo_tick", "tick", "t"):
            if k in raw and not np.array_equal(raw[key].values, raw[k].values):
                raise ValueError("Conflicting measured clocks. Choose one with --clock.")
        if key in ("tick_idx", "step", "update_index"):
            warn(f"Using {key} as a row clock.", stacklevel=3)
    t = pd.to_numeric(raw[key], errors="coerce")
    if (not np.isfinite(t).all() or (t.abs() > 2**53 - 1).any()
            or (t % 1 != 0).any() or not (np.diff(t.astype("int64")) == 1).all()):
        raise ValueError("Use one contiguous recording with consecutive integer ticks in source order.")

    # A missing value must never silently close a gap in a time series. Exclude
    # incomplete channels, while preserving other complete channels.
    columns = {"endo_tick": t}
    excluded = []
    for field in (*engine.PLOT_CHANNELS, "phase"):
        src = next((c for c in engine.ALIASES[field] if c in raw), None)
        if src is None:
            continue
        values = pd.to_numeric(raw[src], errors="coerce")
        if not np.isfinite(values).all() or (field == "phase" and (values % 1 != 0).any()):
            excluded.append(src)
            continue
        columns[field] = values
    if excluded:
        warn("Incomplete or invalid channels omitted: " + ", ".join(excluded), stacklevel=3)
    if not set(engine.PLOT_CHANNELS).intersection(columns):
        raise ValueError("No complete, recognized cognitive telemetry channels.")
    return pd.DataFrame(columns).reset_index(drop=True)


def cognitive(path, window=512, stride=64, member=None, max_rows=32768, clock=None) -> dict[str, list[dict]]:
    """Read one detached recording and return available row tables in memory."""
    for name, x, minimum in (("window", window, 6), ("stride", stride, 1),
                             ("max_rows", max_rows, 1)):
        if type(x) is not int or x < minimum:
            raise ValueError(f"{name} must be an integer >= {minimum}.")
    if max_rows < window:
        raise ValueError("max_rows must be at least window.")
    try:
        from . import dashboard_engine as engine
    except ModuleNotFoundError as exc:
        raise ImportError("Cognitive analysis needs pandas>=2, NumPy and SciPy.") from exc

    df = _recording(engine, path, member, max_rows, clock)
    if len(df) < window:
        raise ValueError(f"Need at least {window} records for a window, received {len(df)}.")

    frames = engine.window_metrics(df, size=window, stride=stride)
    tables = {"signals": engine.records_from_df(df),
              "windows": engine.records_from_df(frames)}
    if "firing_var" in df:
        tables["complexity_entropy"] = engine.records_from_df(
            frames[["perm_entropy_norm", "lz_fv_z0_norm", "start_tick", "end_tick"]])
        mpe = df
        if "vt_walkers" in df and "vt_visits" in df and (df.vt_walkers <= 0).any():
            mpe = df.drop(columns=["vt_visits"])
            warn("Non-positive walker count. Visits per walker omitted from multiscale.", stacklevel=2)
        tables["multiscale"] = [r for r in engine.mpe_summary(mpe)
                                if r["perm_entropy_firing_var"] is not None]
    tables["dfa"] = engine.dfa_summary(df)
    tables["psd"] = engine.psd_summary(df)
    tables["psd_curves"] = [
        {"frequency_per_endo_tick": f, "power": p, "signal": signal}
        for signal, curve in engine.psd_curves(df).items()
        for f, p in zip(curve["frequency_per_endo_tick"], curve["power"], strict=True)]
    tables["resource_segments"] = engine.resource_segments(df)

    # Only a contiguous phase can supply consecutive endogenous lags.
    if "phase" in df:
        tables["regimes"] = engine.summary_by_regime(df, frames)
    if all(k in df for k in engine.REQUIRED_GRANGER):
        if "phase" in df and df.phase[df.phase.ne(df.phase.shift())].duplicated().any():
            warn("Granger tables omitted. A phase occupies disjoint tick intervals.", stacklevel=2)
        else:
            links, density = engine.granger_results(df)
            tables["granger_links"] = [
                {"cause": r["cause"], "effect": r["effect"], "p_value": r["p_value"],
                 "f_stat": r["f_stat"], "regime": r["regime"]} for r in links]
            tables["granger_density"] = density

    if "text_emissions" in df and (df.text_emissions >= engine.EPCI_TEXT_THRESHOLD).any():
        ev = engine.epci_results(df)
        if ev["available"]:
            tables["epci"] = sorted(
                ({"tick": tick, "epci": value, "kind": kind}
                 for kind in ("event", "baseline")
                 for tick, value in zip(ev[kind + "_ticks"], ev[kind + "s"], strict=True)),
                key=lambda r: r["tick"])

    keys = ("connectome_entropy", "complexity_cycles", "firing_var",
            "vt_unique", "active_edges", "sie_v2_reward_mean")
    if any(df[k].nunique() > 1 for k in keys if k in df):
        state, rec = engine.state_space(df)
        if state["available"]:
            tables["pca"] = [
                {"tick": int(t), "pc1": a, "pc2": b, "pc3": c}
                for t, a, b, c in zip(state["tick"], state["pc1"], state["pc2"],
                                     state["pc3"], strict=True)]
            tables["pca_variance"] = [
                {"component": i, "explained_fraction": ratio}
                for i, ratio in enumerate(state["explained_variance_ratio_3"], 1)]
            tables["recurrence"] = rec
        corr = engine.correlation_dim_proxy(df)
        if corr["available"]:
            tables["correlation_integral"] = [
                {**r, "d2_proxy": corr["D2"]} for r in corr["curve"]]
    return {name: rows for name, rows in tables.items() if rows}
