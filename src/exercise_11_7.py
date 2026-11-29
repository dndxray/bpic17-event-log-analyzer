from dataclasses import dataclass

import numpy as np
import pandas as pd

from columns import ACTIVITY, CASE, LIFECYCLE, RESOURCE, TIME
from overview import case_durations

ACCEPTED = "O_Accepted"
REFUSED = "O_Refused"
CANCELLED = "O_Cancelled"

POS = "_pos"


@dataclass
class GroupResult:
    code: str
    question: str
    rule: str
    count: int
    total_cases: int
    mean_days: float
    cases: pd.DataFrame


def order_events(df):
    ordered = df.assign(**{POS: np.arange(len(df))})
    ordered = ordered.sort_values([CASE, TIME, POS])
    return ordered.drop(columns=POS)


def cases_containing(df, activity):
    return pd.Index(df.loc[df[ACTIVITY] == activity, CASE].unique())


def cases_ending_with(df, activity):
    last = order_events(df).drop_duplicates(CASE, keep="last")
    return pd.Index(last.loc[last[ACTIVITY] == activity, CASE])


def _build(code, question, rule, case_ids, durations, total, evidence):
    cases = durations[durations[CASE].isin(case_ids)].copy()
    cases["bukti"] = cases[CASE].map(evidence).fillna("")
    mean_days = cases["days"].mean() if len(cases) else float("nan")
    return GroupResult(code, question, rule, len(cases), total, mean_days,
                       cases.reset_index(drop=True))


def _contain_evidence(df, activity):
    counts = df.loc[df[ACTIVITY] == activity].groupby(CASE).size()
    return counts.map(lambda n: f"{n}x {activity}")


def _endpoint_evidence(df, activity):
    last = order_events(df).drop_duplicates(CASE, keep="last").set_index(CASE)
    last = last[last[ACTIVITY] == activity]
    return last[TIME].dt.strftime("%Y-%m-%d %H:%M:%S").map(
        lambda t: f"event terakhir = {activity} @ {t}")


def analyze_exercise_11_7(df):
    durations = case_durations(df)
    all_ids = pd.Index(durations[CASE])
    total = len(all_ids)

    return [
        _build("11.7 A", "Jumlah keseluruhan case",
               "Semua case unik pada log aktif",
               all_ids, durations, total, {}),
        _build("11.7 B", "Rata-rata cycle time seluruh case",
               "Semua case; durasi = event terakhir - event pertama",
               all_ids, durations, total, {}),
        _build("11.7 C", "Successful cases",
               f"Contains: minimal satu event {ACCEPTED}",
               cases_containing(df, ACCEPTED), durations, total,
               _contain_evidence(df, ACCEPTED)),
        _build("11.7 D", "Unsuccessful cases",
               f"Contains: minimal satu event {REFUSED}",
               cases_containing(df, REFUSED), durations, total,
               _contain_evidence(df, REFUSED)),
        _build("11.7 E", "Canceled cases",
               f"Endpoint: event TERAKHIR pada trace = {CANCELLED}",
               cases_ending_with(df, CANCELLED), durations, total,
               _endpoint_evidence(df, CANCELLED)),
    ]


def overlap_accepted_refused(df):
    return len(cases_containing(df, ACCEPTED).intersection(cases_containing(df, REFUSED)))


def summary_frame(results):
    return pd.DataFrame([{
        "kode": r.code,
        "pertanyaan": r.question,
        "aturan": r.rule,
        "jumlah_case": r.count,
        "denominator_case": r.total_cases,
        "mean_cycle_time_hari": r.mean_days,
    } for r in results])


def case_list_frame(result):
    return result.cases


def case_events(df, case_id):
    ordered = order_events(df[df[CASE] == case_id])
    cols = [c for c in (TIME, ACTIVITY, LIFECYCLE, RESOURCE) if c in ordered.columns]
    return ordered[cols].reset_index(drop=True)