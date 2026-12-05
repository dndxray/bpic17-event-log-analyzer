import pandas as pd
import pytest

from filters import FilterError, apply_filter, apply_filters, available_options
from synthetic_log import LogBuilder


def ids(run):
    return sorted(run.df["case:concept:name"].unique())


def run(log, *specs):
    return apply_filters(log, list(specs))


# ---- contains (11.7 C/D)
def test_contains_counts_case_once():
    log = LogBuilder().trace("C1", "X", "X").trace("C2", "Y").build()
    r = run(log, {"type": "contains", "activity": "X"})
    assert ids(r) == ["C1"] and r.steps[0].matched_cases == 1


def test_contains_refused_and_accepted_not_exclusive():
    log = LogBuilder().trace("C1", "A", "R").trace("C2", "A").build()
    a = run(log, {"type": "contains", "activity": "A"})
    r = run(log, {"type": "contains", "activity": "R"})
    assert ids(a) == ["C1", "C2"] and ids(r) == ["C1"]


# ---- endpoint (11.7 E)
def test_endpoint_end_ignores_middle_occurrence():
    log = LogBuilder().trace("C1", "X", "Z").trace("C2", "Z", "X").build()
    r = run(log, {"type": "endpoint", "position": "end", "activity": "X"})
    assert ids(r) == ["C2"]


def test_endpoint_start():
    log = LogBuilder().trace("C1", "X", "Z").trace("C2", "Z", "X").build()
    assert ids(run(log, {"type": "endpoint", "position": "start", "activity": "X"})) == ["C1"]


# ---- occurrence + lifecycle (11.15)
def test_scheduled_twice_complete_once_not_selected():
    log = (LogBuilder().case("C1").event("T", "schedule").event("T", "schedule")
           .event("T", "complete").build())
    r = run(log, {"type": "occurrence", "activity": "T", "lifecycle": "complete",
                  "operator": ">=", "count": 2})
    assert ids(r) == []


def test_two_complete_selected_and_lifecycle_case_insensitive():
    log = LogBuilder().case("C1").event("T", "COMPLETE").event("T", "complete").build()
    r = run(log, {"type": "occurrence", "activity": "T", "lifecycle": "Complete",
                  "operator": ">=", "count": 2})
    assert ids(r) == ["C1"]


def test_occurrence_equals_zero_includes_cases_without_activity():
    log = LogBuilder().trace("C1", "T").trace("C2", "Y").build()
    r = run(log, {"type": "occurrence", "activity": "T", "operator": "=", "count": 0})
    assert ids(r) == ["C2"]


# ---- same resource (11.18)
def test_same_resource_vs_different_resource():
    log = (LogBuilder().case("C1").event("T", resource="u1").event("T", resource="u2")
           .case("C2").event("T", resource="u1").event("T", resource="u1").build())
    r = run(log, {"type": "same_resource", "activity": "T", "lifecycle": "complete", "count": 2})
    assert ids(r) == ["C2"]
    assert "u1" in r.steps[0].notes["C2"]


def test_empty_resource_never_counts_as_same():
    log = (LogBuilder().case("C1").event("T", resource=None).event("T", resource=None)
           .case("C2").event("T", resource="").event("T", resource="").build())
    assert ids(run(log, {"type": "same_resource", "activity": "T", "count": 2})) == []


# ---- follows (11.22)
def test_eventually_follows_not_adjacent():
    log = LogBuilder().trace("C1", "C", "Z", "A").build()
    assert ids(run(log, {"type": "follows", "first": "C", "second": "A"})) == ["C1"]


def test_accepted_before_cancelled_only_not_selected():
    log = LogBuilder().trace("C1", "A", "C").build()
    assert ids(run(log, {"type": "follows", "first": "C", "second": "A"})) == []


def test_directly_follows_requires_adjacent():
    log = LogBuilder().trace("C1", "C", "Z", "A").trace("C2", "C", "A").build()
    r = run(log, {"type": "follows", "first": "C", "second": "A", "directly": True})
    assert ids(r) == ["C2"]


def test_follows_max_gap():
    log = (LogBuilder().case("C1").event("C", at="2024-01-01").event("A", at="2024-01-10")
           .case("C2").event("C", at="2024-01-01").event("A", at="2024-01-02").build())
    r = run(log, {"type": "follows", "first": "C", "second": "A", "max_gap": 2, "gap_unit": "hari"})
    assert ids(r) == ["C2"]


def test_follows_same_timestamp_uses_row_order():
    log = (LogBuilder().case("C1").event("C", at="2024-01-01").event("A", at="2024-01-01").build())
    assert ids(run(log, {"type": "follows", "first": "C", "second": "A"})) == ["C1"]
    assert ids(run(log, {"type": "follows", "first": "A", "second": "C"})) == []


# ---- keep/remove, stacking, duration, time, attribute
def test_remove_mode_is_complement():
    log = LogBuilder().trace("C1", "X").trace("C2", "Y").build()
    assert ids(run(log, {"type": "contains", "activity": "X", "mode": "remove"})) == ["C2"]


def test_stacked_filters_are_and_and_keep_full_cases():
    log = LogBuilder().trace("C1", "X", "Y", "Z").trace("C2", "X", "Z").trace("C3", "Y").build()
    r = run(log, {"type": "contains", "activity": "X"}, {"type": "contains", "activity": "Y"})
    assert ids(r) == ["C1"] and len(r.df) == 3
    assert [s.cases_after for s in r.steps] == [2, 1]


def test_duration_filter_units():
    log = (LogBuilder().case("C1").event("X", at="2024-01-01").event("X", at="2024-01-03")
           .case("C2").event("X", at="2024-01-01").event("X", at="2024-03-01").build())
    r = run(log, {"type": "duration", "min": 45, "unit": "hari"})
    assert ids(r) == ["C2"]
    assert ids(run(log, {"type": "duration", "max": 72, "unit": "jam"})) == ["C1"]


def test_time_range_modes():
    log = (LogBuilder().case("C1").event("X", at="2024-01-01").event("X", at="2024-01-10")
           .case("C2").event("X", at="2024-01-05").event("X", at="2024-02-01").build())
    s = {"type": "time_range", "start": "2024-01-03", "end": "2024-01-31"}
    assert ids(run(log, {**s, "how": "contained"})) == []
    assert ids(run(log, {**s, "how": "intersecting"})) == ["C1", "C2"]
    assert ids(run(log, {**s, "how": "start_in"})) == ["C2"]


def test_attribute_case_level_and_event_level():
    log = LogBuilder().trace("C1", "X", "Y", resource="u1").trace("C2", "X", resource="u2").build()
    r = run(log, {"type": "attribute", "column": "org:resource", "values": ["u1"]})
    assert ids(r) == ["C1"] and len(r.df) == 2
    e = run(log, {"type": "attribute", "column": "concept:name", "values": ["X"], "level": "event"})
    assert len(e.df) == 2 and e.steps[0].warning


def test_errors_and_options():
    log = LogBuilder().trace("C1", "X").build()
    with pytest.raises(FilterError):
        run(log, {"type": "nope"})
    with pytest.raises(FilterError):
        run(log, {"type": "attribute", "column": "tidak_ada", "values": ["x"]})
    assert available_options(log)["activities"] == ["X"]


def test_filter_does_not_mutate_input():
    log = LogBuilder().trace("C1", "X").trace("C2", "Y").build()
    before = log.copy()
    run(log, {"type": "contains", "activity": "X"})
    pd.testing.assert_frame_equal(log, before)
