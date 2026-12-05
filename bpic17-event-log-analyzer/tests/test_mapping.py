import pandas as pd
import pytest

from columns import ACTIVITY, CASE, LIFECYCLE, RESOURCE, TIME
from mapping import apply_mapping, guess_mapping, missing_columns, read_table
from validation import LogError, validate


def raw():
    return pd.DataFrame({
        "Case ID": [1, 1, 2], "Activity": ["a", "b", "a"],
        "Timestamp": ["2024-01-01 10:00", "2024-01-02 10:00", "2024-01-01 09:00"],
        "User": ["u1", "u2", None], "Status": ["complete"] * 3, "Amount": [1, 2, 3]})


def test_guess_finds_common_names():
    m = guess_mapping(raw())
    assert m[CASE] == "Case ID" and m[ACTIVITY] == "Activity" and m[TIME] == "Timestamp"
    assert m[RESOURCE] == "User" and m[LIFECYCLE] == "Status"


def test_apply_mapping_renames_and_validates():
    df, bad = apply_mapping(raw(), guess_mapping(raw()))
    assert bad == 0 and not missing_columns(df)
    assert df[CASE].tolist() == ["1", "1", "2"]
    assert str(df[TIME].dtype).startswith("datetime64") and "Amount" in df.columns
    assert validate(df)["cases"] == 2


def test_invalid_timestamps_are_dropped_and_counted():
    d = raw()
    d.loc[1, "Timestamp"] = "bukan tanggal"
    df, bad = apply_mapping(d, guess_mapping(d))
    assert bad == 1 and len(df) == 2


def test_all_invalid_timestamps_error():
    d = raw()
    d["Timestamp"] = "x"
    with pytest.raises(LogError):
        apply_mapping(d, guess_mapping(d))


def test_duplicate_or_missing_roles_rejected():
    m = guess_mapping(raw())
    with pytest.raises(LogError):
        apply_mapping(raw(), {**m, ACTIVITY: m[CASE]})
    with pytest.raises(LogError):
        apply_mapping(raw(), {**m, TIME: None})


def test_optional_columns_may_be_absent():
    m = {**guess_mapping(raw()), RESOURCE: None, LIFECYCLE: None}
    df, _ = apply_mapping(raw(), m)
    assert RESOURCE not in df.columns


def test_read_table_sniffs_separator(tmp_path):
    path = tmp_path / "log.csv"
    path.write_text("case;act;ts\n1;a;2024-01-01\n1;b;2024-01-02\n", encoding="utf-8")
    df = read_table(path)
    assert list(df.columns) == ["case", "act", "ts"] and len(df) == 2
