"""Regresi: preset soal 11.7 / 11.15 / 11.18 / 11.22 harus memberi jawaban yang benar
pada skenario edge case di instruksi Tahap 1 (log sintetis)."""
import json
from pathlib import Path

import pandas as pd
import pytest

import presets
import results
from filters import FilterError, apply_filters
from synthetic_log import LogBuilder

CASE = "case:concept:name"
FRAUD = "W_Assess potential fraud"
BY_ID = {p["id"]: p for p in presets.load_presets()}


def run_preset(log, pid):
    return apply_filters(log, BY_ID[pid]["filters"])


def ids(run):
    return sorted(run.df[CASE].unique()) if len(run.df) else []


def test_all_expected_presets_exist():
    for pid in ["11.7A", "11.7B", "11.7C", "11.7D", "11.7E", "11.15", "11.18", "11.22"]:
        assert pid in BY_ID


# ---- 11.7
def test_accepted_twice_counts_case_once():
    log = LogBuilder().trace("C1", "O_Accepted", "O_Accepted").trace("C2", "X").build()
    r = run_preset(log, "11.7C")
    assert results.summarize(r)["matched_cases"] == 1


def test_cancelled_in_middle_is_not_canceled_case():
    log = LogBuilder().trace("C1", "O_Cancelled", "X").trace("C2", "X", "O_Cancelled").build()
    assert ids(run_preset(log, "11.7E")) == ["C2"]


def test_refused_and_accepted_pass_both_contains():
    log = LogBuilder().trace("C1", "O_Accepted", "O_Refused").build()
    assert ids(run_preset(log, "11.7C")) == ["C1"] and ids(run_preset(log, "11.7D")) == ["C1"]


def test_a_and_b_use_all_cases_and_mean():
    log = (LogBuilder().case("C1").event("X", at="2024-01-01").event("X", at="2024-01-03")
           .case("C2").event("X", at="2024-01-01").event("X", at="2024-01-05").build())
    s = results.summarize(run_preset(log, "11.7A"))
    assert s["matched_cases"] == 2 and s["total_cases"] == 2 and s["mean_days"] == 3


def test_cycle_time_keeps_whole_case_not_only_matching_event():
    log = (LogBuilder().case("C1").event("A", at="2024-01-01")
           .event("O_Accepted", at="2024-01-02").event("Z", at="2024-01-11").build())
    assert results.summarize(run_preset(log, "11.7C"))["mean_days"] == 10


def test_empty_group_has_nan_mean_and_zero_count():
    log = LogBuilder().trace("C1", "X").build()
    s = results.summarize(run_preset(log, "11.7D"))
    assert s["matched_cases"] == 0 and s["mean_days"] != s["mean_days"]


def test_endpoint_uses_timestamp_not_row_order():
    log = (LogBuilder().case("C1").event("O_Cancelled", at="2024-01-05")
           .event("X", at="2024-01-01").build())
    assert ids(run_preset(log, "11.7E")) == ["C1"]


# ---- 11.15 / 11.18
def test_scheduled_twice_complete_once_not_in_1115():
    log = (LogBuilder().case("C1").event(FRAUD, "schedule").event(FRAUD, "schedule")
           .event(FRAUD, "complete").build())
    assert ids(run_preset(log, "11.15")) == []


def test_different_resource_passes_1115_not_1118():
    log = LogBuilder().case("C1").event(FRAUD, resource="u1").event(FRAUD, resource="u2").build()
    assert ids(run_preset(log, "11.15")) == ["C1"] and ids(run_preset(log, "11.18")) == []


def test_same_resource_passes_both_and_1118_subset_of_1115():
    log = (LogBuilder().case("C1").event(FRAUD, resource="u1").event(FRAUD, resource="u1")
           .case("C2").event(FRAUD, resource="u1").event(FRAUD, resource="u2").build())
    r15, r18 = run_preset(log, "11.15"), run_preset(log, "11.18")
    assert ids(r15) == ["C1", "C2"] and ids(r18) == ["C1"]
    assert set(ids(r18)) <= set(ids(r15))


def test_missing_resource_is_not_same_resource():
    log = LogBuilder().case("C1").event(FRAUD, resource=None).event(FRAUD, resource=None).build()
    assert ids(run_preset(log, "11.15")) == ["C1"] and ids(run_preset(log, "11.18")) == []


def test_three_complete_counts_once_and_abort_start_ignored():
    log = (LogBuilder().case("C1").event(FRAUD).event(FRAUD).event(FRAUD)
           .case("C2").event(FRAUD, "complete").event(FRAUD, "ate_abort")
           .event(FRAUD, "start").build())
    r = run_preset(log, "11.15")
    assert ids(r) == ["C1"] and results.summarize(r)["matched_cases"] == 1


def test_activity_name_match_ignores_letter_case():
    log = LogBuilder().case("C1").event("w_assess POTENTIAL fraud").event(
        "W_Assess Potential Fraud").build()
    assert ids(run_preset(log, "11.15")) == ["C1"]


def test_1118_evidence_names_resource():
    log = LogBuilder().case("C1").event(FRAUD, resource="u7").event(FRAUD, resource="u7").build()
    table = results.case_table(run_preset(log, "11.18"))
    assert "u7" in table["bukti"].iloc[0]


# ---- 11.22
def test_cancelled_then_other_then_accepted_passes():
    log = LogBuilder().trace("C1", "O_Cancelled", "X", "O_Accepted").build()
    assert ids(run_preset(log, "11.22")) == ["C1"]


def test_accepted_then_cancelled_does_not_pass():
    log = LogBuilder().trace("C1", "O_Accepted", "O_Cancelled").build()
    assert ids(run_preset(log, "11.22")) == []


def test_pattern_twice_counts_once_and_denominator_is_all_cases():
    log = (LogBuilder().trace("C1", "O_Cancelled", "O_Accepted", "O_Cancelled", "O_Accepted")
           .trace("C2", "X").trace("C3", "X").trace("C4", "X").build())
    s = results.summarize(run_preset(log, "11.22"))
    assert s["matched_cases"] == 1 and s["total_cases"] == 4 and s["percent"] == 25.0


def test_events_in_different_cases_do_not_match():
    log = LogBuilder().trace("C1", "O_Cancelled").trace("C2", "O_Accepted").build()
    assert ids(run_preset(log, "11.22")) == []


def test_order_uses_timestamp_not_row_order():
    log = (LogBuilder().case("C1").event("O_Accepted", at="2024-01-05")
           .event("O_Cancelled", at="2024-01-01").build())
    assert ids(run_preset(log, "11.22")) == ["C1"]


def test_evidence_pair_is_ordered_in_time():
    log = LogBuilder().trace("C1", "O_Cancelled", "X", "O_Accepted").build()
    ev = results.evidence_frame(run_preset(log, "11.22"))
    assert list(ev["concept:name"]) == ["O_Cancelled", "O_Accepted"]
    assert ev["time:timestamp"].is_monotonic_increasing


def test_empty_log_zero_percent():
    log = LogBuilder().build()
    s = results.summarize(apply_filters(log, BY_ID["11.22"]["filters"]))
    assert s["percent"] == 0.0 and s["matched_cases"] == 0


# ---- soal BARU yang tidak ada di preset: bukti aplikasi dinamis
def test_new_question_without_code_change():
    """'Case yang memuat A, tidak memuat B, dan berakhir di C' dirakit hanya dari spec."""
    log = (LogBuilder().trace("C1", "A", "X", "C").trace("C2", "A", "B", "C")
           .trace("C3", "X", "C").build())
    specs = [{"type": "contains", "activity": "A"},
             {"type": "contains", "activity": "B", "mode": "remove"},
             {"type": "endpoint", "position": "end", "activity": "C"}]
    assert ids(apply_filters(log, specs)) == ["C1"]


# ---- penyimpanan JSON
def test_save_and_load_roundtrip(tmp_path):
    specs = BY_ID["11.18"]["filters"]
    path = tmp_path / "f.json"
    presets.save_filters(path, specs, name="uji")
    loaded, name = presets.load_filters(path)
    assert loaded == specs and name == "uji"


def test_load_rejects_invalid_filter(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps([{"type": "tidak_ada"}]), encoding="utf-8")
    with pytest.raises(FilterError):
        presets.load_filters(path)


def test_export_all_writes_four_csv(tmp_path):
    log = LogBuilder().trace("C1", "O_Cancelled", "O_Accepted").trace("C2", "X").build()
    run = run_preset(log, "11.22")
    paths = results.export_all(run, tmp_path / "hasil.csv")
    assert [p.name for p in paths] == ["hasil_ringkasan.csv", "hasil_langkah.csv",
                                       "hasil_case.csv", "hasil_bukti.csv"]
    summary = pd.read_csv(paths[0], encoding="utf-8-sig")
    assert summary["jumlah_case"].iloc[0] == 1 and summary["denominator_case"].iloc[0] == 2
