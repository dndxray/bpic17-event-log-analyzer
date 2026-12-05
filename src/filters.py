"""Mesin filter generik untuk event log (tanpa nama aktivitas yang ditanam).

Setiap filter adalah dict (spec) yang dapat disimpan sebagai JSON:
    {"type": "contains", "mode": "keep", "activity": [...], ...}
Semua filter bekerja pada level case: case dipilih/dibuang utuh sehingga
cycle time tidak berubah. Satu-satunya pengecualian adalah filter atribut
dengan level="event", yang memang membuang event (diberi peringatan).
Filter dapat dinonaktifkan sementara dengan {"enabled": false}.

Jenis filter:
    contains, endpoint, occurrence, same_resource, follows, duration,
    time_range, elapsed, variant, calendar, attribute
Filter "attribute" bekerja pada kolom APA SAJA (aktivitas, resource, atau atribut
tambahan dari log) dengan operator in / contains / regex / > >= < <= / between /
empty / notempty, sehingga satu filter ini saja sudah mencakup banyak soal.
"""
import re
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
    "elapsed": "Waktu antar dua aktivitas (elapsed time)",
    "variant": "Varian proses (trace variant)",
    "calendar": "Hari / jam (kalender)",
    "attribute": "Atribut apa saja (kolom, operator, nilai)",
}
OPERATORS = {">=": np.greater_equal, "=": np.equal, "<=": np.less_equal,
             ">": np.greater, "<": np.less, "!=": np.not_equal}
UNIT_DAYS = {"detik": 1 / 86400, "menit": 1 / 1440, "jam": 1 / 24, "hari": 1.0}
WEEKDAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
ATTR_OPS = {
    "in": "bernilai salah satu dari", "contains": "mengandung teks",
    "regex": "cocok regex", ">": "lebih dari (>)", ">=": "minimal (>=)",
    "<": "kurang dari (<)", "<=": "maksimal (<=)", "between": "di antara (min-maks)",
    "empty": "kosong", "notempty": "tidak kosong",
}
_COMPARE = {">": "gt", ">=": "ge", "<": "lt", "<=": "le"}


class FilterError(ValueError):
    """Kesalahan filter; `index` = nomor filter (0-based) yang gagal, bila diketahui."""
    index = None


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


def _no_evidence(df, cm):
    return _evidence(df.iloc[0:0], cm)


def _names(value):
    acts = _list(value)
    return " / ".join(f"'{a}'" for a in acts) if acts else "(semua aktivitas)"


def _lc_text(spec):
    lcs = _list(spec.get("lifecycle"))
    return f"lifecycle {'/'.join(map(str, lcs))}" if lcs else "semua lifecycle"


def _num(value, label):
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        raise FilterError(f"{label} harus berupa angka.")


# --------------------------------------------------------- tiap filter
# Setiap fungsi mengembalikan (case_ids_cocok, notes, evidence_df, rule_text)
def _f_contains(df, cm, s):
    acts = _list(s.get("activity"))
    ev = df[_event_mask(df, cm, acts, s.get("lifecycle"))]
    if s.get("match", "any") == "all" and len(acts) > 1:
        wanted = {str(a).strip().casefold() for a in acts}
        norm = ev[cm.activity].astype(str).str.strip().str.casefold()
        kinds = ev.assign(_n=norm).groupby(cm.case)["_n"].nunique()
        hit = kinds[kinds >= len(wanted)].index
        ev = ev[ev[cm.case].isin(hit)]
        counts = ev.groupby(cm.case).size()
        notes = {c: f"memuat semua {len(wanted)} aktivitas ({n} event)" for c, n in counts.items()}
        rule = f"Contains: SEMUA dari {_names(acts)} ({_lc_text(s)})"
    else:
        counts = ev.groupby(cm.case).size()
        notes = {c: f"{n}x {_names(acts)}" for c, n in counts.items()}
        rule = f"Contains: minimal 1 event {_names(acts)} ({_lc_text(s)})"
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


def _pairs(df, cm, s, directly=False):
    """Pasangan (event pertama, event kedua) per case; kedua setelah pertama."""
    first, second = s.get("first"), s.get("second")
    if not _list(first) or not _list(second):
        raise FilterError("Filter ini butuh aktivitas pertama dan kedua.")
    ordered = order_events(df, cm)
    a = ordered[_event_mask(ordered, cm, first, s.get("first_lifecycle"))]
    b = ordered[_event_mask(ordered, cm, second, s.get("second_lifecycle"))]
    keep = [cm.case, RANK, cm.time, cm.activity]
    pairs = a[keep].merge(b[keep], on=cm.case, suffixes=("_a", "_b"))
    pairs = pairs[pairs[f"{RANK}_b"] > pairs[f"{RANK}_a"]]
    if directly:
        pairs = pairs[pairs[f"{RANK}_b"] == pairs[f"{RANK}_a"] + 1]
    return pairs.assign(
        gap_days=(pairs[f"{cm.time}_b"] - pairs[f"{cm.time}_a"]).dt.total_seconds() / 86400)


def _pair_evidence(pairs, cm):
    ev = pd.concat([
        pd.DataFrame({cm.case: pairs[cm.case], cm.time: pairs[f"{cm.time}_a"],
                      cm.activity: pairs[f"{cm.activity}_a"]}),
        pd.DataFrame({cm.case: pairs[cm.case], cm.time: pairs[f"{cm.time}_b"],
                      cm.activity: pairs[f"{cm.activity}_b"]}),
    ]).sort_values([cm.case, cm.time], kind="mergesort")
    return _evidence(ev, cm)


def _f_follows(df, cm, s):
    directly = bool(s.get("directly", False))
    gap = s.get("max_gap")
    first, second = s.get("first"), s.get("second")
    pairs = _pairs(df, cm, s, directly)
    if gap is not None:
        limit = float(gap) * UNIT_DAYS.get(s.get("gap_unit", "hari"), 1.0)
        pairs = pairs[pairs["gap_days"] <= limit]
    pairs = pairs.sort_values([cm.case, f"{RANK}_a", f"{RANK}_b"], kind="mergesort")
    pairs = pairs.drop_duplicates(cm.case)
    notes = {r[cm.case]: f"pos {r[f'{RANK}_a']} -> {r[f'{RANK}_b']} (jeda {r['gap_days']:.2f} hari)"
             for _, r in pairs.iterrows()}
    kind = "directly follows (bertetangga)" if directly else "eventually follows (i < j)"
    extra = f", jeda <= {gap} {s.get('gap_unit', 'hari')}" if gap is not None else ""
    rule = f"Urutan {kind}: {_names(first)} lalu {_names(second)}{extra}"
    return pd.Index(pairs[cm.case]), notes, _pair_evidence(pairs, cm), rule


def _f_elapsed(df, cm, s):
    """Waktu dari kemunculan pertama A sampai B pertama sesudahnya."""
    unit = s.get("unit", "hari")
    f = UNIT_DAYS.get(unit, 1.0)
    lo, hi = s.get("min"), s.get("max")
    if lo is None and hi is None:
        raise FilterError("Isi batas minimum dan/atau maksimum waktu.")
    pairs = _pairs(df, cm, s)
    pairs = pairs.sort_values([cm.case, f"{RANK}_a", f"{RANK}_b"], kind="mergesort")
    pairs = pairs.drop_duplicates(cm.case)
    ok = pd.Series(True, index=pairs.index)
    if lo is not None:
        ok &= pairs["gap_days"] >= _num(lo, "Minimum") * f
    if hi is not None:
        ok &= pairs["gap_days"] <= _num(hi, "Maksimum") * f
    pairs = pairs[ok]
    notes = {r[cm.case]: f"{r['gap_days'] / f:.2f} {unit} ({r[f'{cm.activity}_a']} -> {r[f'{cm.activity}_b']})"
             for _, r in pairs.iterrows()}
    rule = (f"Elapsed: {_names(s.get('first'))} -> {_names(s.get('second'))} antara "
            f"{lo if lo is not None else '-'} dan {hi if hi is not None else '-'} {unit}")
    return pd.Index(pairs[cm.case]), notes, _pair_evidence(pairs, cm), rule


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
    return pd.Index(days[ok].index), notes, _no_evidence(df, cm), rule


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
    return pd.Index(spans[ok].index), notes, _no_evidence(df, cm), rule


def _weekday_index(value):
    if isinstance(value, (int, np.integer)):
        return int(value)
    text = str(value).strip().casefold()
    for i, name in enumerate(WEEKDAYS):
        if name.casefold() == text:
            return i
    if text.isdigit():
        return int(text)
    raise FilterError(f"Nama hari tidak dikenal: {value}")


def _f_calendar(df, cm, s):
    """Pilih case menurut hari dalam seminggu dan/atau jam (waktu UTC)."""
    days = sorted({_weekday_index(d) for d in _list(s.get("weekdays"))})
    h0, h1 = s.get("hour_from"), s.get("hour_to")
    if not days and h0 is None and h1 is None:
        raise FilterError("Pilih hari dan/atau rentang jam.")
    lo = int(_num(h0, "Jam mulai")) if h0 is not None else 0
    hi = int(_num(h1, "Jam akhir")) if h1 is not None else 23
    if not (0 <= lo <= 23 and 0 <= hi <= 23):
        raise FilterError("Jam harus antara 0 dan 23.")
    anchor = s.get("anchor", "start")

    def ok_ts(ts):
        ok = pd.Series(True, index=ts.index)
        if days:
            ok &= ts.dt.weekday.isin(days)
        if h0 is not None or h1 is not None:
            hour = ts.dt.hour
            ok &= ((hour >= lo) & (hour <= hi)) if lo <= hi else ((hour >= lo) | (hour <= hi))
        return ok

    where = {"start": "awal case", "end": "akhir case", "any": "salah satu event"}.get(anchor)
    if where is None:
        raise FilterError(f"Jangkar kalender tidak dikenal: {anchor}")
    day_txt = "/".join(WEEKDAYS[d] for d in days) if days else "semua hari"
    hour_txt = f"jam {lo:02d}-{hi:02d}" if (h0 is not None or h1 is not None) else "semua jam"
    rule = f"Kalender ({where}, UTC): {day_txt}, {hour_txt}"
    if anchor == "any":
        ev = df[ok_ts(df[cm.time])]
        counts = ev.groupby(cm.case).size()
        notes = {c: f"{n} event pada hari/jam tsb" for c, n in counts.items()}
        return pd.Index(counts.index), notes, _evidence(order_events(ev, cm), cm), rule
    spans = _case_spans(df, cm)[anchor]
    ok = ok_ts(spans)
    notes = {c: f"{anchor} = {t:%a %Y-%m-%d %H:%M}" for c, t in spans[ok].items()}
    return pd.Index(spans[ok].index), notes, _no_evidence(df, cm), rule


def _case_variants(df, cm):
    ordered = order_events(df, cm)
    acts = ordered[cm.activity].astype(str)
    return ordered.assign(_a=acts).groupby(cm.case, sort=False)["_a"].agg(" → ".join)


def _f_variant(df, cm, s):
    seq = _case_variants(df, cm)
    total = len(seq)
    counts = seq.value_counts()
    by = s.get("by", "top_n")
    if by == "top_n":
        n = int(_num(s.get("n", 5), "Jumlah varian"))
        chosen, rule = counts.index[:max(n, 0)], f"{n} varian teratas"
    elif by == "min_cases":
        n = int(_num(s.get("n", 1), "Jumlah case"))
        chosen, rule = counts[counts >= n].index, f"varian dengan minimal {n} case"
    elif by in ("min_percent", "coverage"):
        p = _num(s.get("percent", 80), "Persentase")
        if not 0 <= p <= 100:
            raise FilterError("Persentase harus antara 0 dan 100.")
        if by == "min_percent":
            chosen, rule = counts[counts * 100 / total >= p].index, f"varian dengan minimal {p:g}% case"
        else:
            covered = counts.cumsum() * 100 / total
            chosen = counts.index[: int((covered < p).sum()) + 1]
            rule = f"varian teratas yang menutup minimal {p:g}% case"
    else:
        raise FilterError(f"Mode varian tidak dikenal: {by}")
    rank = {v: i for i, v in enumerate(counts.index, start=1)}
    mask = seq.isin(set(chosen))
    notes = {c: f"varian #{rank[v]} ({counts[v]} case, {counts[v] * 100 / total:.1f}%)"
             for c, v in seq[mask].items()}
    rule = f"Varian: {rule} ({len(chosen)} dari {len(counts)} varian)"
    return pd.Index(seq.index[mask]), notes, _no_evidence(df, cm), rule


def _comparable(ser, col):
    """Kembalikan (seri, fungsi konversi nilai) untuk perbandingan angka/tanggal."""
    if pd.api.types.is_datetime64_any_dtype(ser):
        tz = getattr(ser.dt, "tz", None)

        def to_time(value):
            stamp = pd.Timestamp(str(value))
            return stamp.tz_localize(tz) if tz is not None and stamp.tzinfo is None else stamp
        return ser, to_time
    numeric = pd.to_numeric(ser, errors="coerce")
    if numeric.notna().sum() == 0:
        raise FilterError(f"Kolom '{col}' bukan angka/tanggal sehingga tidak bisa dibandingkan.")
    return numeric, lambda value: float(str(value).replace(",", "."))


def _attr_mask(df, cm, s):
    """Mask event untuk filter atribut (dipakai level case maupun event)."""
    col = s.get("column")
    if col not in df.columns:
        raise FilterError(f"Kolom '{col}' tidak ada pada log.")
    op = s.get("op", "in")
    ser = df[col]
    if op == "in":
        vals = [str(v) for v in _list(s.get("values"))]
        if not vals:
            raise FilterError("Pilih minimal satu nilai atribut.")
        return ser.astype(str).isin(vals)
    if op in ("empty", "notempty"):
        blank = ser.isna() | (ser.astype(str).str.strip() == "")
        return blank if op == "empty" else ~blank
    if op in ("contains", "regex"):
        pattern = str(s.get("value", "")).strip()
        if not pattern:
            raise FilterError("Isi teks/pola yang dicari.")
        try:
            return ser.astype(str).str.contains(pattern, case=False, regex=(op == "regex"), na=False)
        except re.error as exc:
            raise FilterError(f"Regex tidak valid: {exc}")
    if op in _COMPARE or op == "between":
        values, convert = _comparable(ser, col)
        try:
            if op == "between":
                lo, hi = s.get("min"), s.get("max")
                if lo in (None, "") and hi in (None, ""):
                    raise FilterError("Isi nilai minimum dan/atau maksimum.")
                mask = pd.Series(True, index=ser.index)
                if lo not in (None, ""):
                    mask &= values.ge(convert(lo))
                if hi not in (None, ""):
                    mask &= values.le(convert(hi))
                return mask
            if s.get("value") in (None, ""):
                raise FilterError("Isi nilai pembanding.")
            return getattr(values, _COMPARE[op])(convert(s["value"]))
        except (ValueError, TypeError) as exc:
            raise FilterError(f"Nilai pembanding tidak valid untuk kolom '{col}': {exc}")
    raise FilterError(f"Operator atribut tidak dikenal: {op}")


def _attr_text(s):
    op = s.get("op", "in")
    col = s.get("column")
    if op == "in":
        vals = [str(v) for v in _list(s.get("values"))]
        shown = ", ".join(vals[:4]) + (f", ... (+{len(vals) - 4})" if len(vals) > 4 else "")
        return f"{col} {ATTR_OPS[op]} [{shown}]"
    if op in ("contains", "regex") or op in _COMPARE:
        return f"{col} {ATTR_OPS[op]} '{s.get('value')}'"
    if op == "between":
        return f"{col} {ATTR_OPS[op]} {s.get('min', '-')} s/d {s.get('max', '-')}"
    return f"{col} {ATTR_OPS.get(op, op)}"


def _f_attribute(df, cm, s):
    scope = s.get("scope", "any")
    frame = df
    if scope in ("first", "last"):
        frame = order_events(df, cm).drop_duplicates(
            cm.case, keep="first" if scope == "first" else "last")
    mask = _attr_mask(frame, cm, s)
    where = {"any": "ada event yang cocok", "all": "semua event cocok",
             "first": "event pertama cocok", "last": "event terakhir cocok"}.get(scope)
    if where is None:
        raise FilterError(f"Cakupan atribut tidak dikenal: {scope}")
    rule = f"Atribut: {_attr_text(s)} ({where})"
    if scope == "all":
        per_case = pd.Series(mask.to_numpy()).groupby(frame[cm.case].to_numpy()).all()
        hit = per_case[per_case].index
        notes = {c: f"semua event memenuhi {s.get('column')}" for c in hit}
        return pd.Index(hit), notes, _no_evidence(df, cm), rule
    ev = frame[mask]
    counts = ev.groupby(cm.case).size()
    notes = {c: f"{n}x {s.get('column')} cocok" for c, n in counts.items()}
    return pd.Index(counts.index), notes, _evidence(order_events(ev, cm), cm), rule


HANDLERS = {
    "contains": _f_contains, "endpoint": _f_endpoint, "occurrence": _f_occurrence,
    "same_resource": _f_same_resource, "follows": _f_follows,
    "duration": _f_duration, "time_range": _f_time_range, "elapsed": _f_elapsed,
    "variant": _f_variant, "calendar": _f_calendar, "attribute": _f_attribute,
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
        inside = _attr_mask(df, cm, spec)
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


def _skipped_step(df, spec, cm):
    cases = df[cm.case].nunique()
    return StepResult(spec=spec, rule="(NONAKTIF) " + spec_text(spec), matched_cases=cases,
                      cases_before=cases, cases_after=cases, events_after=len(df))


def apply_filters(df, specs, cm=None):
    """Terapkan filter berurutan (AND). Tiap langkah memakai hasil langkah sebelumnya.

    Filter dengan {"enabled": false} dilewati. Bila sebuah filter gagal, FilterError
    dilempar dengan atribut `index` = nomor filter yang bermasalah (0-based).
    """
    cm = cm or ColumnMap()
    run = FilterRun(df=df, steps=[], total_cases=df[cm.case].nunique(), total_events=len(df),
                    case_col=cm.case)
    current = df
    for index, spec in enumerate(specs):
        try:
            if spec.get("enabled", True) is False:
                step = _skipped_step(current, spec, cm)
            else:
                current, step = apply_filter(current, spec, cm)
        except Exception as exc:
            error = exc if isinstance(exc, FilterError) else FilterError(str(exc) or repr(exc))
            error.index = index
            raise error from (None if error is exc else exc)
        run.steps.append(step)
    run.df = current
    return run


def preview_filter(df, prior_specs, spec, cm=None):
    """Pratinjau: berapa case yang cocok bila `spec` dipasang sesudah `prior_specs`."""
    cm = cm or ColumnMap()
    base = apply_filters(df, prior_specs, cm).df if prior_specs else df
    _out, step = apply_filter(base, spec, cm)
    return {"matched": step.matched_cases, "before": step.cases_before,
            "after": step.cases_after, "events": step.events_after, "warning": step.warning}


def spec_text(spec):
    """Teks ringkas sebuah filter sebelum dijalankan."""
    mode = "KEEP" if spec.get("mode", "keep") == "keep" else "REMOVE"
    skip = ("type", "mode", "enabled")
    params = ", ".join(f"{k}={v}" for k, v in spec.items() if k not in skip)
    return f"{mode} {FILTER_TYPES.get(spec.get('type'), spec.get('type'))}: {params}"


def available_options(df, cm=None):
    """Pilihan dropdown dari log yang dimuat (tidak ada nama yang ditanam)."""
    cm = cm or ColumnMap()

    def uniq(col):
        return sorted(df[col].dropna().astype(str).unique().tolist()) if col in df.columns else []

    columns_ok = [c for c in df.columns if not str(c).startswith("_")]
    return {"activities": uniq(cm.activity), "lifecycles": uniq(cm.lifecycle),
            "resources": uniq(cm.resource), "columns": columns_ok,
            "has_resource": cm.resource in df.columns,
            "has_lifecycle": cm.lifecycle in df.columns}


def column_values(df, column, limit=3000):
    """Nilai unik sebuah kolom (untuk pilihan nilai filter atribut)."""
    if column not in df.columns:
        return []
    uniq = pd.Series(df[column].dropna().unique()).astype(str)
    return sorted(uniq.unique().tolist())[:limit]