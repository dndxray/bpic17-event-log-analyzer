"""Pemetaan kolom: pengguna menentukan kolom Case ID, Activity, Timestamp, dst.

Seluruh aplikasi bekerja dengan nama kolom standar (columns.py). Log dengan
nama kolom lain dipetakan dengan mengganti nama kolomnya saat impor.
"""
import csv
import re

import pandas as pd

from columns import ACTIVITY, CASE, LIFECYCLE, RESOURCE, TIME
from validation import LogError

ROLES = [("Case ID", CASE, True), ("Aktivitas", ACTIVITY, True),
         ("Timestamp", TIME, True), ("Lifecycle", LIFECYCLE, False),
         ("Resource", RESOURCE, False)]
NONE_CHOICE = "(tidak ada)"

_HINTS = {
    CASE: ["caseconceptname", "caseid", "case", "caseidentifier", "trace", "traceid", "idcase"],
    ACTIVITY: ["conceptname", "activity", "activityname", "event", "eventname", "task", "aktivitas"],
    TIME: ["timetimestamp", "timestamp", "time", "datetime", "completetimestamp",
           "starttimestamp", "waktu", "tanggal"],
    LIFECYCLE: ["lifecycletransition", "lifecycle", "transition", "status"],
    RESOURCE: ["orgresource", "resource", "user", "actor", "employee", "agent"],
}


def _norm(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def missing_columns(df):
    return [std for _label, std, required in ROLES if required and std not in df.columns]


def guess_mapping(df):
    """Tebakan {kolom_standar: kolom_sumber atau None} berdasarkan nama kolom."""
    by_norm = {}
    for col in df.columns:
        by_norm.setdefault(_norm(col), col)
    mapping, used = {}, set()
    for _label, std, _required in ROLES:
        if std in df.columns:
            mapping[std] = std
            used.add(std)
            continue
        choice = None
        for hint in _HINTS[std]:
            col = by_norm.get(hint)
            if col is not None and col not in used:
                choice = col
                break
        mapping[std] = choice
        if choice:
            used.add(choice)
    return mapping


def apply_mapping(df, mapping):
    """Kembalikan (df_standar, jumlah_baris_timestamp_tidak_valid)."""
    chosen = {std: src for std, src in mapping.items() if src}
    for _label, std, required in ROLES:
        if required and std not in chosen:
            raise LogError(f"Kolom wajib belum dipilih: {std}")
    sources = list(chosen.values())
    if len(set(sources)) != len(sources):
        raise LogError("Satu kolom tidak boleh dipakai untuk dua peran.")
    for src in sources:
        if src not in df.columns:
            raise LogError(f"Kolom '{src}' tidak ada pada data.")
    out = df.copy()
    # nama kolom standar yang bukan sumber terpilih disingkirkan agar tidak bentrok
    for std in chosen:
        if std in out.columns and chosen[std] != std:
            out = out.rename(columns={std: f"asli:{std}"})
    out = out.rename(columns={src: std for std, src in chosen.items() if src != std})
    out[CASE] = out[CASE].astype(str)
    out[TIME] = pd.to_datetime(out[TIME], utc=True, errors="coerce")
    bad = int(out[TIME].isna().sum())
    if bad == len(out):
        raise LogError("Kolom timestamp tidak dapat dibaca sebagai tanggal/waktu.")
    if bad:
        out = out[out[TIME].notna()]
    return out.reset_index(drop=True), bad


def read_table(path):
    """Baca CSV/TSV (pemisah ditebak) menjadi DataFrame mentah."""
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
            sample = handle.read(8192)
        try:
            sep = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            sep = ","
        return pd.read_csv(path, sep=sep, encoding="utf-8-sig", low_memory=False)
    except Exception as exc:
        raise LogError(f"Gagal membaca tabel: {exc}") from exc
