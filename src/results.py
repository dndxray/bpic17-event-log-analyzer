"""Ringkasan, tabel case, bukti, dan ekspor CSV dari hasil filter."""
from pathlib import Path

import pandas as pd

from filters import ColumnMap

CASE_COLS = ["case", "start", "end", "days", "bukti"]


def case_table(run, cm=None):
    cm = cm or ColumnMap()
    df = run.df
    if df.empty:
        return pd.DataFrame(columns=CASE_COLS)
    g = df.groupby(cm.case)[cm.time]
    table = pd.DataFrame({"start": g.min(), "end": g.max()})
    table["days"] = (table["end"] - table["start"]).dt.total_seconds() / 86400
    table = table.reset_index().rename(columns={cm.case: "case"})
    final = set(table["case"])
    notes = {}
    for step in run.steps:
        if step.spec.get("mode", "keep") != "keep":
            continue
        for case_id, text in step.notes.items():
            if case_id in final:
                notes.setdefault(case_id, []).append(text)
    table["bukti"] = table["case"].map(lambda c: " | ".join(notes.get(c, [])))
    return table.sort_values("start", kind="stable").reset_index(drop=True)[CASE_COLS]


def summarize(run, cm=None):
    table = case_table(run, cm)
    total = run.total_cases
    n = len(table)
    return {
        "rules": [s.rule for s in run.steps],
        "matched_cases": n,
        "total_cases": total,
        "percent": (n / total * 100) if total else 0.0,
        "events": len(run.df),
        "total_events": run.total_events,
        "mean_days": float(table["days"].mean()) if n else float("nan"),
        "median_days": float(table["days"].median()) if n else float("nan"),
    }


def evidence_frame(run, cm=None):
    """Event bukti semua langkah keep, dibatasi pada case yang lolos."""
    cm = cm or ColumnMap()
    final = set(run.df[cm.case].unique()) if len(run.df) else set()
    frames = []
    for number, step in enumerate(run.steps, start=1):
        if step.spec.get("mode", "keep") != "keep" or step.evidence is None:
            continue
        ev = step.evidence
        if len(ev) == 0:
            continue
        ev = ev[ev[cm.case].isin(final)].copy()
        ev.insert(0, "langkah", number)
        frames.append(ev)
    if not frames:
        return pd.DataFrame(columns=["langkah", cm.case, cm.time, cm.activity,
                                     cm.lifecycle, cm.resource])
    return pd.concat(frames, ignore_index=True)


def case_evidence(run, case_id, cm=None):
    """Bukti untuk satu case; bila filter tidak punya bukti event, tampilkan seluruh trace."""
    cm = cm or ColumnMap()
    ev = evidence_frame(run, cm)
    sub = ev[ev[cm.case].astype(str) == str(case_id)]
    if len(sub):
        return sub.reset_index(drop=True)
    from filters import order_events
    raw = order_events(run.df[run.df[cm.case].astype(str) == str(case_id)], cm)
    out = pd.DataFrame({"langkah": "-", cm.case: raw[cm.case].to_numpy()})
    for col in (cm.time, cm.activity, cm.lifecycle, cm.resource):
        out[col] = raw[col].to_numpy() if col in raw.columns else "-"
    return out


def steps_frame(run):
    return pd.DataFrame([{
        "langkah": i, "aturan": s.rule, "case_cocok": s.matched_cases,
        "case_sebelum": s.cases_before, "case_sesudah": s.cases_after,
        "event_sesudah": s.events_after, "peringatan": s.warning,
    } for i, s in enumerate(run.steps, start=1)])


def summary_frame(run, cm=None):
    s = summarize(run, cm)
    return pd.DataFrame([{
        "aturan": " && ".join(s["rules"]) or "(tanpa filter: semua case)",
        "jumlah_case": s["matched_cases"],
        "denominator_case": s["total_cases"],
        "persentase": round(s["percent"], 4),
        "jumlah_event": s["events"],
        "mean_cycle_time_hari": s["mean_days"],
        "median_cycle_time_hari": s["median_days"],
    }])


def export_xes(run, path, cm=None):
    """Tulis event log hasil filter ke XES."""
    import pm4py

    cm = cm or ColumnMap()
    if run.df.empty:
        raise ValueError("Hasil filter kosong.")
    names = {cm.case: "case:concept:name", cm.activity: "concept:name",
             cm.time: "time:timestamp", cm.lifecycle: "lifecycle:transition",
             cm.resource: "org:resource"}
    df = run.df.rename(columns=names)
    df["case:concept:name"] = df["case:concept:name"].astype(str)
    pm4py.write_xes(df, str(path), case_id_key="case:concept:name")
    return Path(path)


def export_all(run, base_path, cm=None):
    """Tulis 4 CSV: ringkasan, langkah, daftar case, bukti. Kembalikan daftar path."""
    base = Path(base_path)
    stem = base.with_suffix("") if base.suffix else base
    outputs = {
        "ringkasan": summary_frame(run, cm),
        "langkah": steps_frame(run),
        "case": case_table(run, cm),
        "bukti": evidence_frame(run, cm),
    }
    paths = []
    for name, frame in outputs.items():
        path = stem.with_name(f"{stem.name}_{name}.csv")
        frame.to_csv(path, index=False, encoding="utf-8-sig")
        paths.append(path)
    return paths
