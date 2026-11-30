from dataclasses import dataclass

import pandas as pd

from columns import ACTIVITY, CASE, LIFECYCLE, RESOURCE, TIME
from exercise_11_7 import order_events
from overview import case_durations

FILTER_MODES = [
    "Semua Case",
    "Memuat Aktivitas (Contains)",
    "Aktivitas Awal / Akhir (Endpoint)",
    "Pengulangan / Rework",
    "Urutan Event (Eventually Follows)",
]

EVIDENCE_COLS = [CASE, TIME, ACTIVITY, LIFECYCLE, RESOURCE]


@dataclass
class FilterOutcome:
    mode: str
    rule: str
    matched_cases: int
    total_cases: int
    percent: float
    mean_days: float
    cases: pd.DataFrame
    evidence: pd.DataFrame


def extract_options(df):
    activities = sorted(df[ACTIVITY].dropna().astype(str).unique().tolist())
    lifecycles = (
        sorted(df[LIFECYCLE].dropna().astype(str).unique().tolist())
        if LIFECYCLE in df.columns
        else []
    )
    has_resource = RESOURCE in df.columns
    return {
        "activities": activities,
        "lifecycles": lifecycles,
        "has_resource": has_resource,
    }


def _default_activity(activities, preferred):
    for name in preferred:
        if name in activities:
            return name
    return activities[0] if activities else ""


def default_selections(activities, lifecycles):
    second_default = _default_activity(activities, ["O_Accepted"])
    if second_default == _default_activity(activities, ["O_Cancelled"]) and len(activities) > 1:
        second_default = activities[1]

    return {
        "contains_act": _default_activity(activities, ["O_Accepted", "O_Refused"]),
        "endpoint_act": _default_activity(activities, ["O_Cancelled"]),
        "rework_act": _default_activity(activities, ["W_Assess potential fraud"]),
        "rework_lifecycle": "complete" if "complete" in lifecycles else "Semua lifecycle",
        "seq_first": _default_activity(activities, ["O_Cancelled"]),
        "seq_second": second_default,
    }


def _select_evidence_cols(frame):
    cols = [c for c in EVIDENCE_COLS if c in frame.columns]
    out = frame[cols].copy()
    for col in EVIDENCE_COLS:
        if col not in out.columns:
            out[col] = "-"
    return out[EVIDENCE_COLS].reset_index(drop=True)


def run_case_filter(
    df,
    mode,
    activity="",
    position="Akhir",
    lifecycle="Semua lifecycle",
    min_count=2,
    same_resource=False,
    first_activity="",
    second_activity="",
):
    durations = case_durations(df)
    total_cases = len(durations)

    if mode == "Semua Case":
        cases = durations.copy()
        cases["bukti"] = f"Total {total_cases} case"
        mean_days = cases["days"].mean() if len(cases) else float("nan")
        return FilterOutcome(
            mode=mode,
            rule="Semua case unik pada event log aktif",
            matched_cases=len(cases),
            total_cases=total_cases,
            percent=100.0 if total_cases else 0.0,
            mean_days=mean_days,
            cases=cases.reset_index(drop=True),
            evidence=pd.DataFrame(columns=EVIDENCE_COLS),
        )

    if mode == "Memuat Aktivitas (Contains)":
        mask = df[ACTIVITY].astype(str) == activity
        matched_events = order_events(df.loc[mask])
        counts = matched_events.groupby(CASE, sort=False).size()
        hit_ids = counts.index
        cases = durations[durations[CASE].isin(hit_ids)].copy()
        cases["bukti"] = cases[CASE].map(lambda cid: f"{counts[cid]}x {activity}")
        mean_days = cases["days"].mean() if len(cases) else float("nan")
        return FilterOutcome(
            mode=mode,
            rule=f"Contains: minimal 1 event '{activity}' dalam satu case",
            matched_cases=len(cases),
            total_cases=total_cases,
            percent=(len(cases) / total_cases * 100) if total_cases else 0.0,
            mean_days=mean_days,
            cases=cases.reset_index(drop=True),
            evidence=_select_evidence_cols(matched_events),
        )

    if mode == "Aktivitas Awal / Akhir (Endpoint)":
        ordered = order_events(df)
        keep = "last" if position == "Akhir" else "first"
        label = "terakhir" if position == "Akhir" else "pertama"
        endpoints = ordered.drop_duplicates(CASE, keep=keep)
        matched = endpoints[endpoints[ACTIVITY].astype(str) == activity].copy()
        hit_ids = pd.Index(matched[CASE])
        time_map = matched.set_index(CASE)[TIME].dt.strftime("%Y-%m-%d %H:%M:%S")
        cases = durations[durations[CASE].isin(hit_ids)].copy()
        cases["bukti"] = cases[CASE].map(
            lambda cid: f"event {label} = {activity} @ {time_map.get(cid, '')}"
        )
        mean_days = cases["days"].mean() if len(cases) else float("nan")
        return FilterOutcome(
            mode=mode,
            rule=f"Endpoint: event {label} pada trace adalah '{activity}'",
            matched_cases=len(cases),
            total_cases=total_cases,
            percent=(len(cases) / total_cases * 100) if total_cases else 0.0,
            mean_days=mean_days,
            cases=cases.reset_index(drop=True),
            evidence=_select_evidence_cols(matched),
        )

    if mode == "Pengulangan / Rework":
        mask = df[ACTIVITY].astype(str) == activity
        lc_desc = "semua lifecycle"
        if lifecycle != "Semua lifecycle" and LIFECYCLE in df.columns:
            mask = mask & (
                df[LIFECYCLE].astype(str).str.strip().str.casefold()
                == lifecycle.strip().casefold()
            )
            lc_desc = f"lifecycle '{lifecycle}'"

        events = order_events(df.loc[mask])

        if not same_resource:
            counts = events.groupby(CASE, sort=False).size()
            hit = counts[counts >= min_count]
            cases = durations[durations[CASE].isin(hit.index)].copy()
            cases["bukti"] = cases[CASE].map(lambda cid: f"{hit[cid]}x ({lc_desc})")
            ev_filtered = events[events[CASE].isin(hit.index)]
            mean_days = cases["days"].mean() if len(cases) else float("nan")
            return FilterOutcome(
                mode=mode,
                rule=f"Rework: '{activity}' ({lc_desc}) muncul >= {min_count}x dalam satu case",
                matched_cases=len(cases),
                total_cases=total_cases,
                percent=(len(cases) / total_cases * 100) if total_cases else 0.0,
                mean_days=mean_days,
                cases=cases.reset_index(drop=True),
                evidence=_select_evidence_cols(ev_filtered),
            )

        if RESOURCE not in events.columns:
            empty_cases = pd.DataFrame(columns=[CASE, "start", "end", "days", "bukti"])
            return FilterOutcome(
                mode=mode,
                rule=f"Rework resource sama: kolom resource tidak tersedia pada log",
                matched_cases=0,
                total_cases=total_cases,
                percent=0.0,
                mean_days=float("nan"),
                cases=empty_cases,
                evidence=pd.DataFrame(columns=EVIDENCE_COLS),
            )

        named = events[
            events[RESOURCE].notna() & (events[RESOURCE].astype(str).str.strip() != "")
        ]
        counts = named.groupby([CASE, RESOURCE], sort=False).size()
        hit = counts[counts >= min_count].rename("n_res").reset_index()
        keys = set(zip(hit[CASE], hit[RESOURCE]))
        in_hit = [(c, r) in keys for c, r in zip(named[CASE], named[RESOURCE])]
        ev_filtered = named[in_hit]

        merged = hit.merge(durations, on=CASE, how="left")
        merged["bukti"] = [
            f"{n}x oleh {res}" for n, res in zip(merged["n_res"], merged[RESOURCE])
        ]
        cases = merged[[CASE, "start", "end", "days", "bukti"]].copy()
        unique_matched = cases[CASE].nunique()
        unique_durations = durations[durations[CASE].isin(cases[CASE])]
        mean_days = unique_durations["days"].mean() if len(unique_durations) else float("nan")
        return FilterOutcome(
            mode=mode,
            rule=(
                f"Rework resource sama: '{activity}' ({lc_desc}) >= {min_count}x "
                f"oleh resource identik (resource kosong diabaikan)"
            ),
            matched_cases=unique_matched,
            total_cases=total_cases,
            percent=(unique_matched / total_cases * 100) if total_cases else 0.0,
            mean_days=mean_days,
            cases=cases.reset_index(drop=True),
            evidence=_select_evidence_cols(ev_filtered),
        )

    ordered = order_events(df)
    grouped = ordered.groupby(CASE, sort=False)
    rows = []
    ev_frames = []

    for case_id, group in grouped:
        acts = group[ACTIVITY].astype(str).tolist()
        found = None
        for i in range(len(acts)):
            if acts[i] != first_activity:
                continue
            for j in range(i + 1, len(acts)):
                if acts[j] == second_activity:
                    found = (i, j)
                    break
            if found is not None:
                break

        if found is None:
            continue

        i, j = found
        t_first = group[TIME].iloc[i]
        t_second = group[TIME].iloc[j]
        gap_days = (t_second - t_first).total_seconds() / 86400
        rows.append(
            {
                CASE: case_id,
                "bukti": f"pos {i} -> {j} (jeda {gap_days:.2f} hari)",
            }
        )
        ev_frames.append(group.iloc[[i, j]])

    if not rows:
        empty_cases = pd.DataFrame(columns=[CASE, "start", "end", "days", "bukti"])
        return FilterOutcome(
            mode=mode,
            rule=f"Eventually follows (i < j): '{first_activity}' diikuti '{second_activity}'",
            matched_cases=0,
            total_cases=total_cases,
            percent=0.0,
            mean_days=float("nan"),
            cases=empty_cases,
            evidence=pd.DataFrame(columns=EVIDENCE_COLS),
        )

    hit_df = pd.DataFrame(rows)
    cases = durations.merge(hit_df, on=CASE, how="inner")
    ev_all = pd.concat(ev_frames, ignore_index=True)
    mean_days = cases["days"].mean() if len(cases) else float("nan")
    return FilterOutcome(
        mode=mode,
        rule=f"Eventually follows (i < j): '{first_activity}' diikuti '{second_activity}'",
        matched_cases=len(cases),
        total_cases=total_cases,
        percent=(len(cases) / total_cases * 100) if total_cases else 0.0,
        mean_days=mean_days,
        cases=cases.reset_index(drop=True),
        evidence=_select_evidence_cols(ev_all),
    )