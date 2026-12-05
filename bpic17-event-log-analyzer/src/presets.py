"""Preset = daftar filter siap pakai (data JSON). Soal baru cukup ditambah sebagai JSON."""
import json
from pathlib import Path

from filters import FILTER_TYPES, FilterError

PRESET_DIR = Path(__file__).resolve().parent.parent / "presets"


def validate_specs(specs):
    if not isinstance(specs, list):
        raise FilterError("Daftar filter harus berupa list.")
    for spec in specs:
        if not isinstance(spec, dict) or spec.get("type") not in FILTER_TYPES:
            raise FilterError(f"Filter tidak valid: {spec!r}")
        if spec.get("mode", "keep") not in ("keep", "remove"):
            raise FilterError(f"Mode filter tidak valid: {spec!r}")
    return specs


def load_presets(directory=PRESET_DIR):
    """Baca semua *.json di folder preset; kembalikan list preset."""
    found = []
    for path in sorted(Path(directory).glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            for item in data.get("presets", []):
                validate_specs(item.get("filters", []))
                found.append({"id": item.get("id", item["name"]), "name": item["name"],
                              "description": item.get("description", ""),
                              "filters": item.get("filters", [])})
        except (OSError, ValueError, KeyError, FilterError):
            continue
    return found


def save_filters(path, specs, name="Filter kustom", description=""):
    validate_specs(specs)
    data = {"format": "filter-preset-v1",
            "presets": [{"id": name, "name": name, "description": description,
                         "filters": specs}]}
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_filters(path):
    """Baca berkas JSON; ambil preset pertama (atau list filter polos)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FilterError(f"Gagal membaca berkas filter: {exc}") from exc
    if isinstance(data, list):
        return validate_specs(data), Path(path).stem
    items = data.get("presets") or []
    if not items:
        raise FilterError("Berkas tidak berisi preset.")
    return validate_specs(items[0].get("filters", [])), items[0].get("name", Path(path).stem)
