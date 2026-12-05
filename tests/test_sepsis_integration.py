from pathlib import Path

import pytest

pytest.importorskip("pm4py")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CANDIDATES = sorted(DATA_DIR.glob("*epsis*.xes*")) if DATA_DIR.exists() else []
DATA = CANDIDATES[0] if CANDIDATES else None

pytestmark = pytest.mark.skipif(DATA is None, reason="dataset Sepsis tidak ada di data/")

from discovery import discover_and_evaluate, marking_text  # noqa: E402
from loader import load_cached  # noqa: E402


@pytest.fixture(scope="module")
def log():
    return load_cached(DATA)[0]


def test_sepsis_size(log):
    assert log["case:concept:name"].nunique() == 1050
    assert len(log) == 15214


@pytest.mark.parametrize("algo", ["alpha", "inductive"])
def test_sepsis_discovery_and_quality(log, algo, tmp_path):
    result = discover_and_evaluate(algo, log, tmp_path / "net.png",
                                   params={"soundness_timeout": 900})
    quality = result.quality
    assert result.n_places > 0 and result.n_transitions > 0
    assert result.n_cases == 1050 and result.n_events == 15214
    assert quality.soundness.status in {"Sound", "Not Sound", "N/A"}
    for metric in (quality.fitness, quality.precision, quality.generalization, quality.simplicity):
        assert metric.available or metric.error
    assert marking_text(result.im) != "(kosong)"
    assert marking_text(result.fm) != "(kosong)"