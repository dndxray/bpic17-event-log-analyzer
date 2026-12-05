"""Regresi pada BPIC17 asli. Dilewati otomatis bila data/BPI Challenge 2017.xes.gz tidak ada.

Angka acuan dihitung ulang secara independen (tanpa modul filters) dari berkas XES.
"""
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "data" / "BPI Challenge 2017.xes.gz"
pytest.importorskip("pm4py")

import presets  # noqa: E402
import results  # noqa: E402
from filters import apply_filters  # noqa: E402

EXPECTED = {"11.7A": 31509, "11.7C": 17228, "11.7D": 3720, "11.7E": 4436,
            "11.15": 13, "11.18": 3, "11.22": 902}


@pytest.fixture(scope="module")
def log():
    from loader import load_cached
    return load_cached(DATA)[0]


@pytest.mark.skipif(not DATA.exists(), reason="dataset BPIC17 tidak ada di data/")
def test_bpic17_size(log):
    assert log["case:concept:name"].nunique() == 31509 and len(log) == 1202267


@pytest.mark.skipif(not DATA.exists(), reason="dataset BPIC17 tidak ada di data/")
@pytest.mark.parametrize("pid,expected", EXPECTED.items())
def test_bpic17_presets(log, pid, expected):
    preset = {p["id"]: p for p in presets.load_presets()}[pid]
    summary = results.summarize(apply_filters(log, preset["filters"]))
    assert summary["matched_cases"] == expected
    assert summary["total_cases"] == 31509


@pytest.mark.skipif(not DATA.exists(), reason="dataset BPIC17 tidak ada di data/")
def test_bpic17_fast_plus_slow_is_all_cases(log):
    by_id = {p["id"]: p for p in presets.load_presets()}
    slow = results.summarize(apply_filters(log, by_id["11.10-slow"]["filters"]))
    fast = results.summarize(apply_filters(log, by_id["11.10-fast"]["filters"]))
    assert slow["matched_cases"] + fast["matched_cases"] == 31509
