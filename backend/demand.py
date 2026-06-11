"""Generate origin-destination (OD) travel demand over the network.

Real demand is bursty and corridor-shaped: lots of people travelling between
a handful of hotspots (business districts, bridges, tunnels). That concentration
is exactly what creates congestion corridors -- and what gives a smarter
assignment room to spread traffic onto parallel streets. We therefore mix
hotspot-to-hotspot demand with a diffuse random background.
"""
from __future__ import annotations

import numpy as np

from network import RoadNetwork


def _nearest_node(net: RoadNetwork, lon: float, lat: float) -> int:
    d2 = (net.node_xy[:, 0] - lon) ** 2 + (net.node_xy[:, 1] - lat) ** 2
    return int(np.argmin(d2))


def _auto_hotspots(net: RoadNetwork, k: int, rng: np.random.Generator) -> list[int]:
    """Pick k well-spread hotspot nodes via farthest-point sampling."""
    n = net.n_nodes
    first = int(rng.integers(n))
    chosen = [first]
    xy = net.node_xy
    d2 = (xy[:, 0] - xy[first, 0]) ** 2 + (xy[:, 1] - xy[first, 1]) ** 2
    for _ in range(k - 1):
        nxt = int(np.argmax(d2))
        chosen.append(nxt)
        nd2 = (xy[:, 0] - xy[nxt, 0]) ** 2 + (xy[:, 1] - xy[nxt, 1]) ** 2
        d2 = np.minimum(d2, nd2)
    return chosen


def generate_demand(net: RoadNetwork, n_trips: int = 6000, seed: int = 7,
                    hotspot_share: float = 0.7, n_hotspots: int = 6) -> dict:
    """Return od_by_origin: {origin_idx: [(dest_idx, demand_vph), ...]}.

    `n_trips` is the total vehicles/hour injected across the region.
    """
    rng = np.random.default_rng(seed)
    hotspots = _auto_hotspots(net, n_hotspots, rng)

    n_hot = int(n_trips * hotspot_share)
    n_rand = n_trips - n_hot

    # Accumulate into an OD dict keyed by (origin, dest).
    od: dict[tuple[int, int], float] = {}

    def add(o, d, w):
        if o == d:
            return
        od[(o, d)] = od.get((o, d), 0.0) + w

    # Hotspot-to-hotspot flows: a few dominant corridors.
    pairs = [(a, b) for a in hotspots for b in hotspots if a != b]
    weights = rng.random(len(pairs)) ** 2  # skew toward a few heavy corridors
    weights /= weights.sum()
    for (a, b), w in zip(pairs, weights):
        add(a, b, w * n_hot)

    # Diffuse background demand between random nodes.
    per = max(n_rand // 400, 1)
    for _ in range(400):
        o = int(rng.integers(net.n_nodes))
        d = int(rng.integers(net.n_nodes))
        add(o, d, per)

    # Reshape into od_by_origin.
    od_by_origin: dict[int, list] = {}
    for (o, d), w in od.items():
        od_by_origin.setdefault(o, []).append((d, w))

    return od_by_origin, hotspots
