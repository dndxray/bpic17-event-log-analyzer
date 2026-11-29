from dataclasses import dataclass
import time
from typing import Any

import pm4py

from columns import ACTIVITY, CASE, TIME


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
        rule=f"Inductive Miner (IMf) dengan noise_threshold={noise_threshold}; process tree dikonversi ke Petri net.",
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