"""Versi cepat minimal coverability tree harus identik dengan PM4Py."""
import random

import numpy as np
import pm4py.algo.analysis.woflan.graphs.minimal_coverability_graph.minimal_coverability_graph as mcg
from pm4py.objects.petri_net.obj import Marking, PetriNet
from pm4py.objects.petri_net.utils import petri_utils as pu

from src import fast_mct

ORIGINAL = mcg.minimal_coverability_tree


def _random_net(rng):
    n = PetriNet("r")
    places = [PetriNet.Place(f"p{i}") for i in range(rng.randint(3, 7))]
    for p in places:
        n.places.add(p)
    for j in range(rng.randint(3, 8)):
        t = PetriNet.Transition(f"t{j}", f"t{j}")
        n.transitions.add(t)
        for p in rng.sample(places, rng.randint(1, 2)):
            pu.add_arc_from_to(p, t, n, weight=rng.choice([1, 1, 1, 2]))
        for p in rng.sample(places, rng.randint(1, 3)):
            pu.add_arc_from_to(t, p, n, weight=rng.choice([1, 1, 1, 2]))
    return n, Marking({places[0]: rng.choice([1, 1, 2])})


def test_tree_identik_pada_net_acak():
    rng = random.Random(7)
    for _ in range(80):
        net, im = _random_net(rng)
        a, b = ORIGINAL(net, im)[0], fast_mct.minimal_coverability_tree(net, im)[0]
        assert set(a.nodes) == set(b.nodes)
        for n in a.nodes:
            assert np.array_equal(a.nodes[n]["marking"], b.nodes[n]["marking"])
        edges = lambda g: sorted((u, v, str(d)) for u, v, d in g.edges(data="transition"))
        assert edges(a) == edges(b)
