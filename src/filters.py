"""Mesin filter generik untuk event log (tanpa nama aktivitas yang ditanam).

Setiap filter adalah dict (spec) yang dapat disimpan sebagai JSON:
    {"type": "contains", "mode": "keep", "activity": [...], ...}
Semua filter bekerja pada level case: case dipilih/dibuang utuh sehingga
cycle time tidak berubah. Satu-satunya pengecualian adalah filter atribut
dengan level="event", yang memang membuang event (diberi peringatan).
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import columns

POS = "_pos"
RANK = "_rank"

FILTER_TYPES = {
    "contains": "Memuat aktivitas (contains)",
    "endpoint": "Aktivitas awal / akhir (endpoint)",
    "occurrence": "Jumlah kemunculan (min/maks occurrence)",
    "same_resource": "Resource sama (same resource)",
    "follows": "Urutan event (eventually / directly follows)",
    "duration": "Durasi case",
    "time_range": "Rentang waktu",
    "attribute": "Nilai atribut",
}
OPERATORS = {">=": np.greater_equal, "=": np.equal, "<=": np.less_equal,
             ">": np.greater, "<": np.less}
UNIT_DAYS = {"detik": 1 / 86400, "menit": 1 / 1440, "jam": 1 / 24, "hari": 1.0}


class FilterError(ValueError):
    pass


@dataclass
class ColumnMap:
    case: str = columns.CASE
    activity: str = columns.ACTIVITY
    time: str = columns.TIME
    lifecycle: str = columns.LIFECYCLE
    resource: str = columns.RESOURCE


@dataclass
class StepResult:
    spec: dict
    rule: str
    matched_cases: int          # case yang memenuhi kondisi (sebelum keep/remove)
    cases_before: int
    cases_after: int
    events_after: int
    notes: dict = field(default_factory=dict)      # case -> keterangan bukti
    evidence: pd.DataFrame = None                  # event bukti
    warning: str = ""


@dataclass
class FilterRun:
    df: pd.DataFrame
    steps: list
    total_cases: int
    total_events: int
    case_col: str = columns.CASE

    @property
    def cases(self):
        return self.df[self.case_col].nunique() if len(self.df) else 0


# ---------------------------------------------------------------- util
def _list(value):
    if value is None or value == "" or value == []:
        return []
    return list(value) if isinstance(value, (list, tuple, set)) else [value]


def order_events(df, cm):
    """Urut per case, lalu timestamp; timestamp sama -> urutan baris asli."""
    ordered = df.assign(**{POS: np.arange(len(df))})
    ordered = ordered.sort_values([cm.case, cm.time, POS], kind="mergesort")
    ordered[RANK] = ordered.groupby(cm.case, sort=False).cumcount()
    return ordered.drop(columns=POS)


def _has(df, col):
    return col in df.columns


def _event_mask(df, cm, activity=None, lifecycle=None):
    mask = pd.Series(True, index=df.index)
    acts = _list(activity)
    if acts:
        wanted = {str(a).strip().casefold() for a in acts}
        mask &= df[cm.activity].astype(str).str.strip().str.casefold().isin(wanted)
    lcs = [str(x).strip().casefold() for x in _list(lifecycle)]
    if lcs:
        if not _has(df, cm.lifecycle):
            raise FilterError("Log tidak punya kolom lifecycle.")
        mask &= df[cm.lifecycle].astype(str).str.strip().str.casefold().isin(lcs)
    return mask


def _evidence(frame, cm):
    cols = [cm.case, cm.time, cm.activity, cm.lifecycle, cm.resource]
    out = pd.DataFrame({c: (frame[c].to_numpy() if c in frame.columns else "-")
                        for c in cols})
    return out.reset_index(drop=True)


def _names(value):
    acts = _list(value)
    return " / ".join(f"'{a}'" for a in acts) if acts else "(semua aktivitas)"


def _lc_text(spec):
    lcs = _list(spec.get("lifecycle"))
    return f"lifecycle {'/'.join(map(str, lcs))}" if lcs else "semua lifecycle"


# --------------------------------------------------------- tiap filter
# Setiap fungsi mengembalikan (case_ids_cocok, notes, evidence_df, rule_text)
def _f_contains(df, cm, s):
    ev = df[_event_mask(df, cm, s.get("activity"), s.get("lifecycle"))]
    counts = ev.groupby(cm.case).size()
    notes = {c: f"{n}x {_names(s.get('activity'))}" for c, n in counts.items()}
    rule = f"Contains: minimal 1 event {_names(s.get('activity'))} ({_lc_text(s)})"
    return pd.Index(counts.index), notes, _evidence(order_events(ev, cm), cm), rule


def _f_endpoint(df, cm, s):
    pos = s.get("position", "end")
    ordered = order_events(df, cm)
    edge = ordered.drop_duplicates(cm.case, keep="last" if pos == "end" else "first")
    ok = edge[_event_mask(edge, cm, s.get("activity"), s.get("lifecycle"))]
    label = "terakhir" if pos == "end" else "pertama"
    notes = {r[cm.case]: f"event {label} = {r[cm.activity]} @ {r[cm.time]:%Y-%m-%d %H:%M:%S}"
             for _, r in ok.iterrows()}
    rule = f"Endpoint: event {label} pada trace = {_names(s.get('activity'))} ({_lc_text(s)})"
    return pd.Index(ok[cm.case]), notes, _evidence(ok, cm), rule


def _f_occurrence(df, cm, s):
    op = s.get("operator", ">=")
    n = int(s.get("count", 1))
    if op not in OPERATORS:
        raise FilterError(f"Operator tidak dikenal: {op}")
    ev = df[_event_mask(df, cm, s.get("activity"), s.get("lifecycle"))]
    counts = ev.groupby(cm.case).size().reindex(df[cm.case].unique(), fill_value=0)
    hit = counts[OPERATORS[op](counts.to_numpy(), n)]
    notes = {c: f"{k}x ({_lc_text(s)})" for c, k in hit.items()}
    hit_ev = ev[ev[cm.case].isin(hit.index)]
    rule = f"Occurrence: {_names(s.get('activity'))} ({_lc_text(s)}) {op} {n}x per case"
    return pd.Index(hit.index), notes, _evidence(order_events(hit_ev, cm), cm), rule


def _f_same_resource(df, cm, s):
    n = int(s.get("count", 2))
    rule = (f"Same resource: {_names(s.get('activity'))} ({_lc_text(s)}) >= {n}x "
            f"oleh resource identik (resource kosong diabaikan)")
    if not _has(df, cm.resource):
        raise FilterError("Log tidak punya kolom resource.")
    ev = df[_event_mask(df, cm, s.get("activity"), s.get("lifecycle"))]
    res = ev[cm.resource]
    ev = ev[res.notna() & (res.astype(str).str.strip() != "")]
    counts = ev.groupby([cm.case, cm.resource]).size().rename("n").reset_index()
    hit = counts[counts["n"] >= n]
    keys = pd.MultiIndex.from_frame(hit[[cm.case, cm.resource]])
    in_hit = pd.MultiIndex.from_frame(ev[[cm.case, cm.resource]]).isin(keys)
    notes = {}
    for _, r in hit.iterrows():
        txt = f"{r['n']}x oleh {r[cm.resource]}"
        notes[r[cm.case]] = f"{notes[r[cm.case]]}; {txt}" if r[cm.case] in notes else txt
    return (pd.Index(hit[cm.case].unique()), notes,
            _evidence(order_events(ev[in_hit], cm), cm), rule)


def _f_follows(df, cm, s):
    directly = bool(s.get("directly", False))
    gap = s.get("max_gap")
    first, second = s.get("first"), s.get("second")
    if not _list(first) or not _list(second):
        raise FilterError("Filter urutan butuh aktivitas pertama dan kedua.")
    ordered = order_events(df, cm)
    a = ordered[_event_mask(ordered, cm, first, s.get("first_lifecycle"))]
    b = ordered[_event_mask(ordered, cm, second, s.get("second_lifecycle"))]
    keep = [cm.case, RANK, cm.time, cm.activity]
    pairs = a[keep].merge(b[keep], on=cm.case, suffixes=("_a", "_b"))
    pairs = pairs[pairs[f"{RANK}_b"] > pairs[f"{RANK}_a"]]
    if directly:
        pairs = pairs[pairs[f"{RANK}_b"] == pairs[f"{RANK}_a"] + 1]
    pairs = pairs.assign(
        gap_days=(pairs[f"{cm.time}_b"] - pairs[f"{cm.time}_a"]).dt.total_seconds() / 86400)
    if gap is not None:
        limit = float(gap) * UNIT_DAYS.get(s.get("gap_unit", "hari"), 1.0)
        pairs = pairs[pairs["gap_days"] <= limit]
    pairs = pairs.sort_values([cm.case, f"{RANK}_a", f"{RANK}_b"], kind="mergesort")
    pairs = pairs.drop_duplicates(cm.case)
    notes = {r[cm.case]: f"pos {r[f'{RANK}_a']} -> {r[f'{RANK}_b']} (jeda {r['gap_days']:.2f} hari)"
             for _, r in pairs.iterrows()}
    ev = pd.concat([
        pd.DataFrame({cm.case: pairs[cm.case], cm.time: pairs[f"{cm.time}_a"],
                      cm.activity: pairs[f"{cm.activity}_a"]}),
        pd.DataFrame({cm.case: pairs[cm.case], cm.time: pairs[f"{cm.time}_b"],
                      cm.activity: pairs[f"{cm.activity}_b"]}),
    ]).sort_values([cm.case, cm.time], kind="mergesort")
    kind = "directly follows (bertetangga)" if directly else "eventually follows (i < j)"
    extra = f", jeda <= {gap} {s.get('gap_unit', 'hari')}" if gap is not None else ""
    rule = f"Urutan {kind}: {_names(first)} lalu {_names(second)}{extra}"
    return pd.Index(pairs[cm.case]), notes, _evidence(ev, cm), rule


def _case_spans(df, cm):
    g = df.groupby(cm.case)[cm.time]
    return pd.DataFrame({"start": g.min(), "end": g.max()})


def _f_duration(df, cm, s):
    spans = _case_spans(df, cm)
    days = (spans["end"] - spans["start"]).dt.total_seconds() / 86400
    f = UNIT_DAYS.get(s.get("unit", "hari"), 1.0)
    lo, hi = s.get("min"), s.get("max")
    ok = pd.Series(True, index=days.index)
    if lo is not None:
        ok &= days >= float(lo) * f
    if hi is not None:
        ok &= days <= float(hi) * f
    unit = s.get("unit", "hari")
    notes = {c: f"{d / f:.2f} {unit}" for c, d in days[ok].items()}
    rule = f"Durasi case antara {lo if lo is not None else '-'} dan {hi if hi is not None else '-'} {unit}"
    return pd.Index(days[ok].index), notes, _evidence(df.iloc[0:0], cm), rule


def _f_time_range(df, cm, s):
    spans = _case_spans(df, cm)
    start = pd.Timestamp(s["start"], tz="UTC") if s.get("start") else None
    end = pd.Timestamp(s["end"], tz="UTC") if s.get("end") else None
    how = s.get("how", "contained")
    ok = pd.Series(True, index=spans.index)
    if how == "contained":
        if start is not None: ok &= spans["start"] >= start
        if end is not None: ok &= spans["end"] <= end
    elif how == "intersecting":
        if start is not None: ok &= spans["end"] >= start
        if end is not None: ok &= spans["start"] <= end
    elif how == "start_in":
        if start is not None: ok &= spans["start"] >= start
        if end is not None: ok &= spans["start"] <= end
    elif how == "end_in":
        if start is not None: ok &= spans["end"] >= start
        if end is not None: ok &= spans["end"] <= end
    else:
        raise FilterError(f"Mode rentang waktu tidak dikenal: {how}")
    notes = {c: f"{r.start:%Y-%m-%d} s/d {r.end:%Y-%m-%d}" for c, r in spans[ok].iterrows()}
    rule = f"Rentang waktu ({how}): {s.get('start') or '-'} s/d {s.get('end') or '-'}"
    return pd.Index(spans[ok].index), notes, _evidence(df.iloc[0:0], cm), rule


def _f_attribute(df, cm, s):
    col = s.get("column")
    if col not in df.columns:
        raise FilterError(f"Kolom '{col}' tidak ada pada log.")
    vals = [str(v) for v in _list(s.get("values"))]
    ev = df[df[col].astype(str).isin(vals)]
    counts = ev.groupby(cm.case).size()
    notes = {c: f"{n}x {col} dalam {vals}" for c, n in counts.items()}
    rule = f"Atribut: {col} bernilai {vals}"
    return pd.Index(counts.index), notes, _evidence(order_events(ev, cm), cm), rule


HANDLERS = {
    "contains": _f_contains, "endpoint": _f_endpoint, "occurrence": _f_occurrence,
    "same_resource": _f_same_resource, "follows": _f_follows,
    "duration": _f_duration, "time_range": _f_time_range, "attribute": _f_attribute,
}


# -------------------------------------------------------- penerapan
def apply_filter(df, spec, cm=None):
    """Terapkan satu filter. Kembalikan (df_hasil, StepResult)."""
    cm = cm or ColumnMap()
    kind = spec.get("type")
    if kind not in HANDLERS:
        raise FilterError(f"Jenis filter tidak dikenal: {kind}")
    mode = spec.get("mode", "keep")
    if mode not in ("keep", "remove"):
        raise FilterError("mode harus 'keep' atau 'remove'")
    before = df[cm.case].nunique()
    hit, notes, evidence, rule = HANDLERS[kind](df, cm, spec)
    hit = pd.Index(hit)
    warning = ""

    if kind == "attribute" and spec.get("level") == "event":
        col, vals = spec["column"], [str(v) for v in _list(spec.get("values"))]
        inside = df[col].astype(str).isin(vals)
        out = df[inside] if mode == "keep" else df[~inside]
        warning = ("Level event membuang event dari trace; durasi case dan urutan "
                   "dapat berubah. Jangan dipakai untuk memilih case.")
        rule += " (level event)"
    else:
        in_hit = df[cm.case].isin(hit)
        out = df[in_hit] if mode == "keep" else df[~in_hit]
    rule = ("KEEP " if mode == "keep" else "REMOVE ") + rule
    step = StepResult(spec=spec, rule=rule, matched_cases=len(hit), cases_before=before,
                      cases_after=out[cm.case].nunique(), events_after=len(out),
                      notes=notes, evidence=evidence, warning=warning)
    return out, step


def apply_filters(df, specs, cm=None):
    """Terapkan filter berurutan (AND). Tiap langkah memakai hasil langkah sebelumnya."""
    cm = cm or ColumnMap()
    run = FilterRun(df=df, steps=[], total_cases=df[cm.case].nunique(), total_events=len(df),
                    case_col=cm.case)
    current = df
    for spec in specs:
        current, step = apply_filter(current, spec, cm)
        run.steps.append(step)
    run.df = current
    return run


def spec_text(spec):
    """Teks ringkas sebuah filter sebelum dijalankan."""
    mode = "KEEP" if spec.get("mode", "keep") == "keep" else "REMOVE"
    params = ", ".join(f"{k}={v}" for k, v in spec.items() if k not in ("type", "mode"))
    return f"{mode} {FILTER_TYPES.get(spec.get('type'), spec.get('type'))}: {params}"


def available_options(df, cm=None):
    """Pilihan dropdown dari log yang dimuat (tidak ada nama yang ditanam)."""
    cm = cm or ColumnMap()

    def uniq(col):
        return sorted(df[col].dropna().astype(str).unique().tolist()) if col in df.columns else []

    columns_ok = [c for c in df.columns
                  if not pd.api.types.is_datetime64_any_dtype(df[c]) and c != cm.time]
    return {"activities": uniq(cm.activity), "lifecycles": uniq(cm.lifecycle),
            "resources": uniq(cm.resource), "columns": columns_ok,
            "has_resource": cm.resource in df.columns,
            "has_lifecycle": cm.lifecycle in df.columns}


def column_values(df, column, limit=500):
    """Nilai unik sebuah kolom (untuk dropdown filter atribut)."""
    if column not in df.columns:
        return []
    return sorted(df[column].dropna().astype(str).unique().tolist())[:limit]
