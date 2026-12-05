from dataclasses import dataclass
import time
from typing import Any

import pm4py

from columns import ACTIVITY, CASE, TIME
from quality import QualityReport, evaluate_model


@dataclass
class DiscoveryResult:
    algorithm: str
    rule: str
    elapsed_seconds: float
    n_cases: int
    n_events: int
    n_places: int
    n_transitions: int
    image_path: str
    net: Any = None
    im: Any = None
    fm: Any = None
    pm4py_version: str = ""
    process_tree: str | None = None
    quality: QualityReport | None = None
    parameters: dict | None = None


def prepare_log(df):
    return df.sort_values([CASE, TIME], kind="mergesort").reset_index(drop=True)


def export_svg(result, path):
    from pm4py.visualization.petri_net import visualizer as pn_visualizer
    gviz = pn_visualizer.apply(
        result.net, result.im, result.fm,
        parameters={"format": "svg", "bgcolor": "white", "rankdir": "LR"})
    pn_visualizer.save(gviz, str(path))


def discover_and_evaluate(algo, df, out_png, params=None, progress=None):
    params = params or {}
    notify = progress or (lambda _text: None)
    notify("Menyiapkan log dan menjalankan discovery...")
    df = prepare_log(df)
    if algo == "alpha":
        result = discover_alpha(df, out_png)
        result.parameters = {}
    elif algo == "heuristics":
        result = discover_heuristics(
            df, out_png, params.get("dependency", 0.5),
            params.get("and_threshold", 0.65), params.get("loop_two", 0.5))
        result.parameters = {"dependency_threshold": params.get("dependency", 0.5),
                             "and_threshold": params.get("and_threshold", 0.65),
                             "loop_two_threshold": params.get("loop_two", 0.5)}
    elif algo == "inductive":
        noise = params.get("noise", 0.0)
        result = discover_inductive(df, out_png, noise)
        result.parameters = {"noise_threshold": noise}
    else:
        raise ValueError(f"Algoritma tidak dikenal: {algo}")
    result.quality = evaluate_model(df, result.net, result.im, result.fm, progress=notify,
                                    soundness_timeout=params.get("soundness_timeout"))
    return result


def marking_text(marking):
    if not marking:
        return "(kosong)"
    return ", ".join(f"{getattr(p, 'name', p)}:{n}" for p, n in marking.items())


def _count_elements(net):
    return len(net.places), len(net.transitions)


def discover_alpha(df, out_png):
    start = time.perf_counter()
    net, im, fm = pm4py.discover_petri_net_alpha(
        df,
        activity_key=ACTIVITY,
        timestamp_key=TIME,
        case_id_key=CASE,
    )
    elapsed = time.perf_counter() - start
    places, transitions = _count_elements(net)

    pm4py.save_vis_petri_net(
        net, im, fm, str(out_png),
        bgcolor="white", rankdir="LR"
    )

    return DiscoveryResult(
        algorithm="alpha",
        rule="Alpha Miner klasik; tanpa parameter tambahan.",
        elapsed_seconds=elapsed,
        n_cases=df[CASE].nunique(),
        n_events=len(df),
        n_places=places,
        n_transitions=transitions,
        image_path=str(out_png),
        net=net,
        im=im,
        fm=fm,
        pm4py_version=getattr(pm4py, "__version__", "unknown"),
    )


def discover_heuristics(df, out_png, dependency=0.5, and_threshold=0.65, loop_two=0.5):
    start = time.perf_counter()
    net, im, fm = pm4py.discover_petri_net_heuristics(
        df,
        dependency_threshold=dependency,
        and_threshold=and_threshold,
        loop_two_threshold=loop_two,
        activity_key=ACTIVITY,
        timestamp_key=TIME,
        case_id_key=CASE,
    )
    elapsed = time.perf_counter() - start
    places, transitions = _count_elements(net)

    pm4py.save_vis_petri_net(
        net, im, fm, str(out_png),
        bgcolor="white", rankdir="LR"
    )

    return DiscoveryResult(
        algorithm="heuristics",
        rule=(f"Heuristics Miner; dependency_threshold={dependency}, "
              f"and_threshold={and_threshold}, loop_two_threshold={loop_two}"),
        elapsed_seconds=elapsed,
        n_cases=df[CASE].nunique(),
        n_events=len(df),
        n_places=places,
        n_transitions=transitions,
        image_path=str(out_png),
        net=net,
        im=im,
        fm=fm,
        pm4py_version=getattr(pm4py, "__version__", "unknown"),
    )


def discover_inductive(df, out_png, noise_threshold=0.0):
    start = time.perf_counter()
    tree = pm4py.discover_process_tree_inductive(
        df,
        noise_threshold=noise_threshold,
        activity_key=ACTIVITY,
        timestamp_key=TIME,
        case_id_key=CASE,
    )
    net, im, fm = pm4py.convert_to_petri_net(tree)
    elapsed = time.perf_counter() - start
    places, transitions = _count_elements(net)

    pm4py.save_vis_petri_net(
        net, im, fm, str(out_png),
        bgcolor="white", rankdir="LR"
    )

    return DiscoveryResult(
        algorithm="inductive",
        rule=(f"Inductive Miner ({'IMf' if noise_threshold > 0 else 'IM'}), "
              f"noise_threshold={noise_threshold}; process tree dikonversi ke Petri net "
              "(waktu discovery sudah termasuk konversi)."),
        elapsed_seconds=elapsed,
        n_cases=df[CASE].nunique(),
        n_events=len(df),
        n_places=places,
        n_transitions=transitions,
        image_path=str(out_png),
        net=net,
        im=im,
        fm=fm,
        pm4py_version=getattr(pm4py, "__version__", "unknown"),
        process_tree=str(tree),
    )