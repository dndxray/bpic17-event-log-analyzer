"""Soundness dan empat dimensi kualitas model lewat fungsi bawaan PM4Py.

Tidak ada rumus yang diimplementasikan sendiri. Setiap nilai berasal dari
pemanggilan PM4Py; jika gagal, hasilnya N/A beserta penyebabnya (bukan 0).
"""
import math
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Optional

import pm4py


@dataclass
class MetricValue:
    value: Optional[float] = None
    error: Optional[str] = None

    @property
    def available(self):
        return self.value is not None

    def text(self, digits=4):
        return f"{self.value:.{digits}f}" if self.available else "N/A"


@dataclass
class Soundness:
    status: str = "N/A"          # "Sound", "Not Sound", atau "N/A"
    reason: str = ""
    diagnostics: dict = field(default_factory=dict)


@dataclass
class QualityReport:
    soundness: Soundness = field(default_factory=Soundness)
    fitness: MetricValue = field(default_factory=MetricValue)
    precision: MetricValue = field(default_factory=MetricValue)
    generalization: MetricValue = field(default_factory=MetricValue)
    simplicity: MetricValue = field(default_factory=MetricValue)
    timings: dict = field(default_factory=dict)


def _to_float(raw):
    value = float(raw)
    if math.isnan(value) or math.isinf(value):
        raise ValueError(f"PM4Py mengembalikan nilai tidak valid ({value})")
    return value


def _safe(func, *args, **kwargs):
    try:
        return MetricValue(value=_to_float(func(*args, **kwargs)))
    except Exception as exc:  # kegagalan dilaporkan sebagai N/A + alasan
        return MetricValue(error=f"{type(exc).__name__}: {exc}")


def _label(item):
    label = getattr(item, "label", None)
    return str(label if label is not None else getattr(item, "name", item))


def _summarize_diagnostics(diagnostics):
    """Ringkas diagnostik Woflan (pesan, dead task, place tak tercakup) jadi teks pendek."""
    if not isinstance(diagnostics, dict) or not diagnostics:
        return ""
    parts = []
    try:
        for key, value in diagnostics.items():
            name = str(getattr(key, "value", key))
            if name == "diagnostic_messages" and isinstance(value, (list, tuple)):
                parts.extend(str(message) for message in value[:3])
            elif name == "dead_tasks" and isinstance(value, (list, tuple, set)) and value:
                shown = ", ".join(_label(t) for t in list(value)[:5])
                parts.append(f"{len(value)} dead transition ({shown})")
            elif name == "uncovered_places_s_component" and isinstance(value, (list, tuple, set)) and value:
                parts.append(f"{len(value)} place tidak tercakup S-component")
    except Exception:
        return ""
    return "; ".join(parts)


@contextmanager
def _inplace_node_merging():
    """Percepat Woflan tanpa mengubah hasilnya (aktif hanya selama pemeriksaan).

    Dua perubahan, keduanya dipasang sementara lalu dikembalikan:
    1. Pembangunan minimal coverability tree (``fast_mct``): logika identik dengan
       PM4Py, tetapi pencarian marking memakai hash/bitmap, bukan scan linear ke
       semua node tiap iterasi. Ini penyebab utama lambatnya Woflan pada net
       dengan banyak loop paralel (mis. hasil Inductive Miner pada Sepsis).
    2. Penggabungan node (``contracted_nodes``) di tempat (copy=False), karena
       graf asal tidak dipakai lagi setelah digabung.
    """
    try:
        from pm4py.util import nx_utils
        import pm4py.algo.analysis.woflan.graphs.minimal_coverability_graph.minimal_coverability_graph as mcg_module
        try:
            from . import fast_mct
        except ImportError:
            import fast_mct
        original_merge = nx_utils.contracted_nodes
        original_tree = mcg_module.minimal_coverability_tree
    except Exception:  # struktur PM4Py berbeda: jalankan apa adanya
        yield
        return

    def merged(graph, node_u, node_v, *args, **kwargs):
        kwargs.setdefault("copy", False)
        return original_merge(graph, node_u, node_v, *args, **kwargs)

    nx_utils.contracted_nodes = merged
    mcg_module.minimal_coverability_tree = fast_mct.minimal_coverability_tree
    try:
        yield
    finally:
        nx_utils.contracted_nodes = original_merge
        mcg_module.minimal_coverability_tree = original_tree


def _interpret_soundness(outcome):
    """Ubah hasil pm4py.check_soundness menjadi (flag, teks_diagnostik)."""
    diagnostics = {}
    if isinstance(outcome, tuple):
        flag = outcome[0]
        if len(outcome) > 1 and isinstance(outcome[1], dict):
            diagnostics = outcome[1]
    else:
        flag = outcome
    if not isinstance(flag, bool) and type(flag).__name__ != "bool_":
        return None, f"Hasil soundness tidak dikenali: {flag!r}"
    return bool(flag), _summarize_diagnostics(diagnostics)


def _soundness_worker(conn, net, im, fm):
    """Dijalankan di proses terpisah agar bisa dihentikan bila terlalu lama."""
    try:
        import pm4py as _pm4py
        with _inplace_node_merging():
            outcome = _pm4py.check_soundness(net, im, fm)
        conn.send(("ok",) + _interpret_soundness(outcome))
    except Exception as exc:
        conn.send(("error", f"{type(exc).__name__}: {exc}"))
    finally:
        conn.close()


def _soundness_with_timeout(net, im, fm, timeout):
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    parent, child = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_soundness_worker, args=(child, net, im, fm), daemon=True)
    proc.start()
    child.close()
    try:
        if not parent.poll(timeout):
            return Soundness(
                "N/A",
                f"Pemeriksaan soundness (Woflan di PM4Py) melebihi batas {timeout:.0f} detik "
                "dan dihentikan; status tidak dapat ditentukan.")
        try:
            message = parent.recv()
        except EOFError:
            return Soundness("N/A", "Proses pemeriksaan soundness berhenti tanpa hasil.")
    finally:
        if proc.is_alive():
            proc.terminate()
        proc.join(2)
    if message[0] == "error":
        return Soundness("N/A", f"Pemeriksaan gagal: {message[1]}")
    _kind, flag, note = message
    if flag is None:
        return Soundness("N/A", note)
    if flag:
        return Soundness("Sound", note or "Workflow net sound menurut pemeriksaan PM4Py.")
    return Soundness("Not Sound", note or "PM4Py melaporkan model tidak sound.")


def check_soundness(net, im, fm, timeout=None):
    """Periksa soundness. Tuple (bool, diagnostik) di-unpack, bukan dibaca sebagai True.

    timeout (detik) None/0 = jalan langsung tanpa batas; selain itu dijalankan di
    proses terpisah dan dihentikan bila melewati batas (hasil N/A + alasan).
    """
    if timeout:
        return _soundness_with_timeout(net, im, fm, float(timeout))
    try:
        with _inplace_node_merging():
            outcome = pm4py.check_soundness(net, im, fm)
        flag, note = _interpret_soundness(outcome)
    except Exception as exc:
        return Soundness("N/A", f"Pemeriksaan gagal: {type(exc).__name__}: {exc}")
    if flag is None:
        return Soundness("N/A", note)
    if flag:
        return Soundness("Sound", note or "Workflow net sound menurut pemeriksaan PM4Py.")
    return Soundness("Not Sound", note or "PM4Py melaporkan model tidak sound.")


def evaluate_model(df, net, im, fm, progress=None, soundness_timeout=None):
    """Hitung soundness + 4 metrik, semuanya dengan parameter default PM4Py."""
    report = QualityReport()
    notify = progress or (lambda _text: None)

    def timed(name, label, func):
        notify(f"Menghitung {label}...")
        start = time.perf_counter()
        value = func()
        report.timings[name] = time.perf_counter() - start
        return value

    report.soundness = timed("soundness", "soundness", lambda: check_soundness(net, im, fm, soundness_timeout))
    report.fitness = timed("fitness", "fitness", lambda: _safe(
        lambda: pm4py.fitness_token_based_replay(df, net, im, fm)["log_fitness"]))
    report.precision = timed("precision", "precision", lambda: _safe(
        pm4py.precision_token_based_replay, df, net, im, fm))
    report.generalization = timed("generalization", "generalization", lambda: _safe(
        pm4py.generalization_tbr, df, net, im, fm))
    report.simplicity = timed("simplicity", "simplicity", lambda: _safe(
        pm4py.simplicity_petri_net, net, im, fm))
    return report
