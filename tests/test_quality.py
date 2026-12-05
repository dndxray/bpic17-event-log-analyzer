import pandas as pd
import pytest

import pm4py

from columns import ACTIVITY, CASE, TIME
from discovery import discover_and_evaluate, export_svg, prepare_log
from log_summary import format_summary, summarize_log
from quality import MetricValue, check_soundness, evaluate_model
from results_export import FIELDS, append_result, result_row
from synthetic_log import LogBuilder


def sample_log():
    builder = LogBuilder()
    for i in range(3):
        builder.trace(f"a{i}", "register", "check", "decide", "close")
    for i in range(2):
        builder.trace(f"b{i}", "register", "decide", "check", "close")
    builder.trace("c0", "register", "check", "check", "decide", "close")
    return builder.build()


def test_summary_counts_come_from_data():
    info = summarize_log(sample_log())
    assert info["cases"] == 6
    assert info["events"] == 3 * 4 + 2 * 4 + 5
    assert info["activities"] == 4
    assert "case:concept:name" in format_summary(info)


def test_prepare_log_is_stable_and_sorted():
    df = sample_log().sample(frac=1, random_state=1)
    ordered = prepare_log(df)
    for _, group in ordered.groupby(CASE):
        assert group[TIME].is_monotonic_increasing


@pytest.mark.parametrize("algo", ["alpha", "inductive", "heuristics"])
def test_discover_and_evaluate_returns_all_metrics(algo, tmp_path):
    result = discover_and_evaluate(algo, sample_log(), tmp_path / "net.png")
    q = result.quality
    assert q.soundness.status in {"Sound", "Not Sound", "N/A"}
    for metric in (q.fitness, q.precision, q.generalization, q.simplicity):
        assert metric.available, metric.error
        assert 0.0 <= metric.value <= 1.0
    assert result.n_cases == 6 and result.n_events == 25
    assert (tmp_path / "net.png").exists()


def test_inductive_zero_noise_is_perfectly_fit_and_sound(tmp_path):
    q = discover_and_evaluate("inductive", sample_log(), tmp_path / "n.png").quality
    assert q.soundness.status == "Sound"
    assert q.fitness.value == pytest.approx(1.0)


def test_soundness_tuple_is_not_read_as_true(monkeypatch):
    monkeypatch.setattr(pm4py, "check_soundness", lambda *a, **k: (False, {"x": [1]}))
    assert check_soundness(None, None, None).status == "Not Sound"
    monkeypatch.setattr(pm4py, "check_soundness", lambda *a, **k: (True, {}))
    assert check_soundness(None, None, None).status == "Sound"


def test_soundness_failure_is_na(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("gagal")
    monkeypatch.setattr(pm4py, "check_soundness", boom)
    result = check_soundness(None, None, None)
    assert result.status == "N/A" and "gagal" in result.reason


def test_failed_metric_is_na_not_zero(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise RuntimeError("tidak bisa dihitung")
    monkeypatch.setattr(pm4py, "precision_token_based_replay", boom)
    q = discover_and_evaluate("inductive", sample_log(), tmp_path / "n.png").quality
    assert not q.precision.available
    assert q.precision.value is None and q.precision.text() == "N/A"
    assert "tidak bisa dihitung" in q.precision.error
    assert q.fitness.available


def test_nan_metric_becomes_na(monkeypatch):
    monkeypatch.setattr(pm4py, "generalization_tbr", lambda *a, **k: float("nan"))
    df = sample_log()
    net, im, fm = pm4py.discover_petri_net_inductive(df)
    assert not evaluate_model(df, net, im, fm).generalization.available


def test_svg_and_csv_export(tmp_path):
    result = discover_and_evaluate("alpha", sample_log(), tmp_path / "n.png")
    export_svg(result, tmp_path / "n.svg")
    assert "<svg" in (tmp_path / "n.svg").read_text(encoding="utf-8")
    csv_path = tmp_path / "hasil.csv"
    append_result(csv_path, result, "log-uji")
    discover_and_evaluate("inductive", sample_log(), tmp_path / "m.png")
    append_result(csv_path, result, "log-uji")
    frame = pd.read_csv(csv_path, encoding="utf-8-sig")
    assert list(frame.columns) == FIELDS and len(frame) == 2
    assert result_row(result)["versi_pm4py"] == pm4py.__version__


def _sleepy(conn, *_args):
    import time
    time.sleep(30)


def test_soundness_timeout_gives_na_with_reason(monkeypatch):
    import quality
    monkeypatch.setattr(quality, "_soundness_worker", _sleepy)
    result = quality._soundness_with_timeout(None, None, None, 1)
    assert result.status == "N/A" and "melebihi batas" in result.reason


def test_soundness_with_timeout_runs_in_subprocess(tmp_path):
    df = sample_log()
    net, im, fm = pm4py.discover_petri_net_inductive(df)
    assert check_soundness(net, im, fm, timeout=120).status == "Sound"


def test_inplace_merging_is_restored_and_gives_same_result():
    from pm4py.util import nx_utils
    from quality import _inplace_node_merging
    before = nx_utils.contracted_nodes
    df = sample_log()
    for net, im, fm in (pm4py.discover_petri_net_inductive(df),
                        pm4py.discover_petri_net_alpha(df)):
        expected = pm4py.check_soundness(net, im, fm)[0]
        assert check_soundness(net, im, fm).status == ("Sound" if expected else "Not Sound")
    with _inplace_node_merging():
        assert nx_utils.contracted_nodes is not before
    assert nx_utils.contracted_nodes is before
