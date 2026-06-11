"""Single origin->destination planner used by the interactive demo.

Given the congestion field produced by a traffic assignment, route one
traveller on the generalised cost for a chosen anarchy level. Comparing the
lam=0 route (what Dijkstra/A* give you today) against a lam>0 route is the
visual proof that we use the parallel roads selfish routing ignores.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from network import RoadNetwork
from assignment import routing_cost, bpr_time


def nearest_node(net: RoadNetwork, lon: float, lat: float) -> int:
    d2 = (net.node_xy[:, 0] - lon) ** 2 + (net.node_xy[:, 1] - lat) ** 2
    return int(np.argmin(d2))


def shortest_path_edges(net: RoadNetwork, cost: np.ndarray,
                        origin: int, dest: int) -> list[int]:
    graph = csr_matrix((cost, (net.edge_from, net.edge_to)),
                       shape=(net.n_nodes, net.n_nodes))
    _, preds = dijkstra(graph, directed=True, indices=origin,
                        return_predecessors=True)
    edges = []
    v = dest
    while v != origin and v >= 0:
        u = preds[v]
        if u < 0:
            return []  # unreachable
        edges.append(net.edge_index[(u, v)])
        v = u
    edges.reverse()
    return edges


def route(net: RoadNetwork, flow: np.ndarray, w: float,
          origin: int, dest: int) -> dict:
    """Plan a route on the congested generalised cost; report experienced time."""
    cost = routing_cost(net.t0, net.capacity, flow, w)
    edges = shortest_path_edges(net, cost, origin, dest)
    if not edges:
        return {"found": False}

    experienced = bpr_time(net.t0, net.capacity, flow)
    coords: list[list[float]] = []
    for e in edges:
        seg = net.geometry[e]
        if coords and coords[-1] == seg[0]:
            coords.extend(seg[1:])
        else:
            coords.extend(seg)

    return {
        "found": True,
        "edges": edges,
        "coords": coords,                                   # [[lon,lat],...]
        "time_sec": float(experienced[edges].sum()),
        "distance_m": float(net.length[edges].sum()),
        "w": w,
    }
