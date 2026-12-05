"""Ringkasan event log yang bersifat umum (tidak terikat BPIC17 atau Sepsis)."""
from columns import ACTIVITY, CASE, LIFECYCLE, RESOURCE, TIME

MAPPING = [
    ("Case ID", CASE),
    ("Aktivitas", ACTIVITY),
    ("Timestamp", TIME),
]
OPTIONAL = [("Lifecycle", LIFECYCLE), ("Resource", RESOURCE)]


def summarize_log(df):
    """Hitung ringkasan log dari DataFrame yang dimuat lewat GUI."""
    attributes = []
    for column in df.columns:
        filled = int(df[column].notna().sum())
        attributes.append((column, filled, len(df) - filled))
    mapping = [(label, column, column in df.columns) for label, column in MAPPING + OPTIONAL]
    return {
        "cases": int(df[CASE].nunique()),
        "events": len(df),
        "activities": int(df[ACTIVITY].nunique()),
        "first_event": df[TIME].min(),
        "last_event": df[TIME].max(),
        "n_attributes": len(df.columns),
        "attributes": attributes,
        "mapping": mapping,
    }


def format_summary(info, max_attributes=12):
    """Teks ringkas untuk ditampilkan di GUI."""
    def num(value):
        return f"{value:,}".replace(",", ".")

    mapped = ", ".join(
        f"{label}={column}" for label, column, present in info["mapping"] if present)
    names = [name for name, _filled, _empty in info["attributes"]]
    shown = ", ".join(names[:max_attributes])
    if len(names) > max_attributes:
        shown += f", ... (+{len(names) - max_attributes} lainnya)"
    return (
        f"{num(info['cases'])} case · {num(info['events'])} event · "
        f"{num(info['activities'])} aktivitas · {info['n_attributes']} atribut\n"
        f"Pemetaan: {mapped}\n"
        f"Atribut: {shown}"
    )
