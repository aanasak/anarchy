"""Traffic assignment via Frank-Wolfe.

This is the core of the project. Given an origin-destination demand matrix we
solve for the edge flows that result when drivers route themselves on a
generalised cost controlled by a single "coordination" knob w in [0, 2]:

    w in [0, 1]:   g_e(x) = (1 - w) * t0_e  +  w * t_e(x)
    w in [1, 2]:   g_e(x) = t_e(x)  +  (w - 1) * x_e * t_e'(x)

where t_e(x) is the BPR congestion cost. The single knob w sweeps the whole
spectrum from the routing the user is complaining about to the coordinated
ideal:

    w = 0  ->  NAIVE / "today's maps".
               Drivers route on free-flow time t0 and ignore congestion
               entirely. Minimising sum_e t0_e * x_e is exactly all-or-nothing
               shortest path -- everyone going A->B is handed the SAME fastest
               road. This is the pile-up the project is fighting: a million
               parallel streets sit empty while one corridor jams.

    w = 1  ->  USER EQUILIBRIUM (UE) / "selfish but congestion-aware".
               Each driver minimises their OWN actual time t_e(x). Roughly what
               live-traffic routing (Waze) converges to: traffic spreads, but
               only because each driver dodges jams for themselves.

    w = 2  ->  SYSTEM OPTIMUM (SO) / "coordinated".
               Each driver also pays the MARGINAL cost x_e * t_e'(x) -- the
               delay they inflict on everyone behind them. Total travel time is
               minimised; a few drivers take slightly longer personal routes.

    0 < w < 2  ->  the point of the whole thing. Biases are softened, not
                   erased. A value a little above 1 keeps routes close to what
                   people expect while pushing the worst of the herd onto the
                   parallel roads selfish routing leaves empty.

Frank-Wolfe is exact for every w because g is the gradient of a convex
potential, so the same all-or-nothing + line-search machinery minimises it:

    w<=1:  Phi(x) = sum_e [ (1-w) t0_e x_e + w INT_0^{x_e} t_e(s) ds ]
    w>=1:  Phi(x) = sum_e [ INT_0^{x_e} t_e(s) ds + (w-1) x_e t_e(x_e) ]
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

import config
from network import RoadNetwork


# --- BPR cost and its derivative --------------------------------------------
def bpr_time(t0, cap, x):
    """Actual travel time experienced on each edge at flow x (seconds)."""
    return t0 * (1.0 + config.BPR_ALPHA * (x / cap) ** config.BPR_BETA)


def bpr_deriv(t0, cap, x):
    """d t / d x."""
    return t0 * config.BPR_ALPHA * config.BPR_BETA * (x ** (config.BPR_BETA - 1)) / (cap ** config.BPR_BETA)


def routing_cost(t0, cap, x, w):
    """Generalised routing cost g_e as a function of the coordination knob w.

    w in [0,1]: blends free-flow time -> actual time (naive -> selfish-aware).
    w in [1,2]: blends actual time -> marginal cost (selfish-aware -> optimum).
    Both pieces are the gradient of a convex potential, so Frank-Wolfe is exact.
    """
    t = bpr_time(t0, cap, x)
    if w <= 1.0:
        return (1.0 - w) * t0 + w * t
    return t + (w - 1.0) * x * bpr_deriv(t0, cap, x)


# Backwards-compatible alias (older call sites used `generalised_cost`).
def generalised_cost(t0, cap, x, w):
    return routing_cost(t0, cap, x, w)


@dataclass
class AssignmentResult:
    flow: np.ndarray          # (m,) veh/hour on each edge
    travel_time: np.ndarray   # (m,) experienced seconds on each edge at `flow`
    vc_ratio: np.ndarray      # (m,) flow / capacity
    total_time: float         # vehicle-hours: sum_e flow_e * t_e(flow_e) / 3600
    avg_time: float           # average seconds per traveller
    iterations: int
    rel_gap: float
    w: float                  # coordination knob this result was solved at


def _all_or_nothing(net: RoadNetwork, cost: np.ndarray,
                    origins: np.ndarray, od_by_origin: dict) -> np.ndarray:
    """Load every OD pair entirely onto the shortest path under `cost`.

    Returns the auxiliary edge-flow vector y.
    """
    graph = csr_matrix((cost, (net.edge_from, net.edge_to)),
                       shape=(net.n_nodes, net.n_nodes))
    dist, preds = dijkstra(graph, directed=True, indices=origins,
                           return_predecessors=True)

    y = np.zeros(net.n_edges, dtype=np.float64)
    edge_index = net.edge_index
    for row, o in enumerate(origins):
        pred_row = preds[row]
        for d, demand in od_by_origin[o]:
            v = d
            # Walk predecessor chain from destination back to origin.
            while v != o and v >= 0:
                u = pred_row[v]
                if u < 0:
                    break  # unreachable; skip
                y[edge_index[(u, v)]] += demand
                v = u
    return y


def _line_search(net, x, y, w, iters=24):
    """Find step alpha in [0,1] minimising Phi(x + alpha (y-x)).

    Phi is convex so its directional derivative is monotone increasing in
    alpha; bisect for the root.
    """
    d = y - x
    t0, cap = net.t0, net.capacity

    def deriv(a):
        xa = x + a * d
        g = routing_cost(t0, cap, xa, w)
        return float(np.dot(d, g))

    lo, hi = 0.0, 1.0
    if deriv(1.0) <= 0:
        return 1.0
    if deriv(0.0) >= 0:
        return 0.0
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if deriv(mid) > 0:
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def assign(net: RoadNetwork, od_by_origin: dict, w: float = 1.0,
           max_iter: int = 35, tol: float = 5e-4) -> AssignmentResult:
    """Solve traffic assignment for a given coordination knob `w` in [0, 2].

    od_by_origin: {origin_idx: [(dest_idx, demand_vph), ...]}
    """
    origins = np.array(sorted(od_by_origin.keys()), dtype=np.int64)
    total_demand = sum(dem for trips in od_by_origin.values() for _, dem in trips)

    t0, cap = net.t0, net.capacity
    x = np.zeros(net.n_edges, dtype=np.float64)

    # Initialise with a free-flow all-or-nothing load.
    x = _all_or_nothing(net, routing_cost(t0, cap, x, w), origins, od_by_origin)

    rel_gap = 1.0
    it = 0
    for it in range(1, max_iter + 1):
        cost = routing_cost(t0, cap, x, w)
        y = _all_or_nothing(net, cost, origins, od_by_origin)

        # Relative gap: how much cheaper the all-or-nothing target is than the
        # current flow under current costs. -> 0 at equilibrium.
        cur = float(np.dot(x, cost))
        aon = float(np.dot(y, cost))
        rel_gap = abs(cur - aon) / max(cur, 1e-9)
        if rel_gap < tol:
            break

        alpha = _line_search(net, x, y, w)
        x = x + alpha * (y - x)

    tt = bpr_time(t0, cap, x)
    total_time = float(np.dot(x, tt)) / 3600.0  # vehicle-hours
    avg_time = float(np.dot(x, tt) / max(total_demand, 1e-9))  # seconds/traveller

    return AssignmentResult(
        flow=x,
        travel_time=tt,
        vc_ratio=x / cap,
        total_time=total_time,
        avg_time=avg_time,
        iterations=it,
        rel_gap=rel_gap,
        w=w,
    )
