"""Versi cepat minimal_coverability_tree (Woflan, PM4Py) dengan logika identik.

Hanya pencarian marking yang diganti: kesamaan marking lewat hash, perbandingan
<= / >= lewat satu operasi vektor numpy. Alur keputusan, urutan iterasi, dan
hasil graf sama dengan versi PM4Py.
"""
import numpy as np
from copy import copy
from pm4py.util import nx_utils
from pm4py.algo.analysis.woflan.graphs import utility as helper


class _Index:
    """Indeks marking dari node yang sudah diproses.

    Marking 0/1 diindeks dengan bitmap per place (query superset/subset jadi
    operasi bilangan bulat). Marking lain (token >1 atau omega) memakai matriks.
    """

    def __init__(self, width):
        self.width = width
        self.mat = np.zeros((1024, width), dtype=np.float64)
        self.n = 0
        self.row = {}
        self.node_of = {}
        self.simple = {}             # row -> True bila marking 0/1
        self.alive_bits = 0          # semua row hidup bertipe simple
        self.has = [0] * width       # has[p]: bit row simple hidup yang punya token di p
        self.complex_rows = set()    # row hidup yang tidak 0/1
        self.keys = {}
        self.key_of = {}

    def add(self, node, marking):
        if node in self.row:
            self.discard(node)
        if self.n == len(self.mat):
            self.mat = np.vstack([self.mat, np.zeros_like(self.mat)])
        r = self.n
        self.n += 1
        self.mat[r] = marking
        self.row[node] = r
        self.node_of[r] = node
        support = np.nonzero(marking)[0]
        is_simple = bool(np.all((marking == 0) | (marking == 1)))
        self.simple[r] = is_simple
        if is_simple:
            bit = 1 << r
            self.alive_bits |= bit
            for p in support:
                self.has[p] |= bit
        else:
            self.complex_rows.add(r)
        key = helper.marking_to_key(marking)
        self.key_of[node] = (key, support)
        self.keys[key] = self.keys.get(key, 0) + 1

    def discard(self, node):
        r = self.row.pop(node, None)
        if r is None:
            return
        del self.node_of[r]
        key, support = self.key_of.pop(node)
        if self.simple.pop(r):
            bit = 1 << r
            self.alive_bits &= ~bit
            for p in support:
                self.has[p] &= ~bit
        else:
            self.complex_rows.discard(r)
        c = self.keys[key] - 1
        if c:
            self.keys[key] = c
        else:
            del self.keys[key]

    def has_equal(self, marking):
        return helper.marking_to_key(marking) in self.keys

    @staticmethod
    def _is01(m):
        return bool(np.all((m == 0) | (m == 1)))

    def _complex_hits(self, m, geq):
        if not self.complex_rows:
            return []
        rows = np.fromiter(self.complex_rows, dtype=np.int64)
        sub = self.mat[rows]
        ok = np.all(sub >= m, axis=1) if geq else np.all(sub <= m, axis=1)
        return rows[ok].tolist()

    def _full_scan(self, m, geq):
        if not self.row:
            return []
        rows = np.fromiter(self.row.values(), dtype=np.int64)
        sub = self.mat[rows]
        ok = np.all(sub >= m, axis=1) if geq else np.all(sub <= m, axis=1)
        return rows[ok].tolist()

    def _hits(self, m, geq):
        """Row (hidup) dengan marking >= m (geq) atau <= m (bukan geq)."""
        if not self._is01(m):
            return self._full_scan(m, geq)
        support = np.nonzero(m)[0]
        if geq:
            bits = self.alive_bits
            for p in support:
                bits &= self.has[p]
                if not bits:
                    break
        else:
            outside = 0
            sup = set(support.tolist())
            for p in range(self.width):
                if p not in sup:
                    outside |= self.has[p]
            bits = self.alive_bits & ~outside
        rows = []
        while bits:
            low = bits & -bits
            rows.append(low.bit_length() - 1)
            bits ^= low
        return rows + self._complex_hits(m, geq)

    def any_geq(self, m):  # ada node diproses dengan marking >= m
        return bool(self._hits(m, True))

    def any_leq(self, m):  # ada node diproses dengan marking <= m
        return bool(self._hits(m, False))

    def nodes_leq(self, m):
        return {self.node_of[r] for r in self._hits(m, False)}


def minimal_coverability_tree(net, initial_marking, original_net=None):
    def get_first_smaller_marking_on_path(n, m2):
        path = nx_utils.shortest_path(G, source=0, target=n)
        for node in path:
            if all(np.less_equal(G.nodes[node]["marking"], m2)):
                return node
        return None

    def remove_subtree(tree, n):
        bfs_tree = nx_utils.bfs_tree(tree, n)
        for edge in bfs_tree.edges:
            tree.remove_edge(edge[0], edge[1])
        for node in bfs_tree.nodes:
            if node != n:
                tree.remove_node(node)
        return tree

    G = nx_utils.MultiDiGraph()
    _, req_sparse, deltas, _, _ = helper.compute_firing_requirement(net)
    initial_mark = helper.convert_marking(net, initial_marking, original_net)
    j = 0
    unprocessed_nodes = list()
    G.add_node(j, marking=initial_mark)
    unprocessed_nodes.append(j)
    j += 1

    processed_nodes = set()
    index = _Index(len(initial_mark))

    def p_add(node):
        processed_nodes.add(node)
        index.add(node, G.nodes[node]["marking"])

    def p_remove(node):
        processed_nodes.remove(node)
        index.discard(node)

    while len(unprocessed_nodes) > 0:
        n = unprocessed_nodes.pop()
        mark_n = G.nodes[n]["marking"]
        if index.has_equal(mark_n):
            p_add(n)
        elif index.any_geq(mark_n):
            predecessors = sorted(list(G.predecessors(n)))
            G.remove_edge(predecessors[0], n)
            G.remove_node(n)
        elif index.any_leq(mark_n):
            m2 = G.nodes[n]["marking"].copy()
            ancestor_bool = False
            ancestors = sorted(list(nx_utils.ancestors(G, n)))
            for ancestor in ancestors:
                if all(np.greater_equal(G.nodes[n]["marking"], G.nodes[ancestor]["marking"])):
                    i = 0
                    while i < len(G.nodes[n]["marking"]):
                        if G.nodes[ancestor]["marking"][i] < G.nodes[n]["marking"][i]:
                            m2[i] = np.inf
                        i += 1
            n1 = None
            for ancestor in ancestors:
                if all(np.less_equal(G.nodes[ancestor]["marking"], m2)):
                    n1 = get_first_smaller_marking_on_path(n, m2)
                    break
            if n1 is not None:
                ancestor_bool = True
                G.nodes[n1]["marking"] = m2.copy()
                subtree = sorted(list(nx_utils.bfs_tree(G, n1)))
                for node in subtree:
                    if node in processed_nodes:
                        p_remove(node)
                    if node in unprocessed_nodes:
                        del unprocessed_nodes[unprocessed_nodes.index(node)]
                G = remove_subtree(G, n1)
                if n1 not in unprocessed_nodes:
                    unprocessed_nodes.append(n1)
            candidates = index.nodes_leq(m2)
            if candidates:
                for node in [x for x in copy(processed_nodes) if x in candidates]:
                    if node in G.nodes:
                        subtree = nx_utils.bfs_tree(G, node)
                        for node in subtree:  # sengaja menimpa `node`, sama seperti PM4Py
                            if node in processed_nodes:
                                p_remove(node)
                            if node in unprocessed_nodes:
                                del unprocessed_nodes[unprocessed_nodes.index(node)]
                        remove_subtree(G, node)
                        G.remove_node(node)
            if not ancestor_bool:
                if n not in unprocessed_nodes:
                    unprocessed_nodes.append(n)
        else:
            enabled_markings = helper.enabled_markings(req_sparse, deltas, G.nodes[n]["marking"])
            for el in enabled_markings:
                G.add_node(j, marking=el[0])
                G.add_edge(n, j, transition=el[1])
                if j not in unprocessed_nodes:
                    unprocessed_nodes.append(j)
                j += 1
            p_add(n)
    return (G, req_sparse, deltas)
