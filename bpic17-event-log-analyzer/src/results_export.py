"""Catatan hasil eksperimen per model (konfigurasi + metrik) ke CSV."""
import csv
from datetime import datetime
from pathlib import Path

FIELDS = [
    "waktu_catat", "label_log", "algoritma", "parameter", "versi_pm4py",
    "jumlah_case", "jumlah_event", "waktu_discovery_detik", "place", "transition",
    "soundness", "alasan_soundness", "fitness", "precision", "generalization",
    "simplicity", "keterangan_metrik_gagal",
]


def result_row(result, log_label=""):
    q = result.quality
    failed = []
    if q is not None:
        for name in ("fitness", "precision", "generalization", "simplicity"):
            metric = getattr(q, name)
            if not metric.available:
                failed.append(f"{name}: {metric.error}")
    params = "; ".join(f"{k}={v}" for k, v in (result.parameters or {}).items()) or "default"
    return {
        "waktu_catat": datetime.now().isoformat(timespec="seconds"),
        "label_log": log_label,
        "algoritma": result.algorithm,
        "parameter": params,
        "versi_pm4py": result.pm4py_version,
        "jumlah_case": result.n_cases,
        "jumlah_event": result.n_events,
        "waktu_discovery_detik": f"{result.elapsed_seconds:.3f}",
        "place": result.n_places,
        "transition": result.n_transitions,
        "soundness": q.soundness.status if q else "N/A",
        "alasan_soundness": q.soundness.reason if q else "",
        "fitness": q.fitness.text() if q else "N/A",
        "precision": q.precision.text() if q else "N/A",
        "generalization": q.generalization.text() if q else "N/A",
        "simplicity": q.simplicity.text() if q else "N/A",
        "keterangan_metrik_gagal": " | ".join(failed),
    }


def append_result(path, result, log_label=""):
    """Tambahkan satu baris; header ditulis bila file belum ada."""
    path = Path(path)
    new_file = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(result_row(result, log_label))
    return path
