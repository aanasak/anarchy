"""Stateful engine tying network + demand + assignment + routing together,
with caching so the API stays responsive.
"""
from __future__ import annotations

import numpy as np

import config
from network import load_network, RoadNetwork
from demand import generate_demand
from assignment import assign, AssignmentResult
import routing


class Engine:
    def __init__(self, place: str | None = None):
        self.net: RoadNetwork = load_network(place)
        self._demand_cache: dict = {}
        self._assign_cache: dict = {}
        self._hotspots: list[int] = []

    # -- demand --------------------------------------------------------------
    def _demand(self, n_trips: int):
        if n_trips not in self._demand_cache:
            od, hot = generate_demand(self.net, n_trips=n_trips)
            self._demand_cache[n_trips] = od
            self._hotspots = hot
        return self._demand_cache[n_trips]

    # -- assignment ----------------------------------------------------------
    def assignment(self, n_trips: int, w: float) -> AssignmentResult:
        key = (n_trips, round(w, 3))
        if key not in self._assign_cache:
            od = self._demand(n_trips)
            self._assign_cache[key] = assign(self.net, od, w=w)
        return self._assign_cache[key]

    # -- network geojson (static geometry, sent once) ------------------------
    def network_geojson(self) -> dict:
        net = self.net
        feats = []
        for e in range(net.n_edges):
            feats.append({
                "type": "Feature",
                "properties": {"id": e, "highway": net.highway[e]},
                "geometry": {"type": "LineString", "coordinates": net.geometry[e]},
            })
        xs = net.node_xy[:, 0]
        ys = net.node_xy[:, 1]
        return {
            "type": "FeatureCollection",
            "features": feats,
            "bbox": [float(xs.min()), float(ys.min()),
                     float(xs.max()), float(ys.max())],
            "place": config.PLACE,
            "n_nodes": net.n_nodes,
            "n_edges": net.n_edges,
        }

    # -- simulate: compare naive / selfish / ours / optimum ------------------
    def simulate(self, n_trips: int, w: float) -> dict:
        naive = self.assignment(n_trips, 0.0)   # w=0  today's maps (same route)
        ue = self.assignment(n_trips, 1.0)      # w=1  selfish but congestion-aware
        ours = self.assignment(n_trips, w)      # w    the chosen coordination level
        so = self.assignment(n_trips, 2.0)      # w=2  system optimum

        def improvement(a, b):
            return 100.0 * (a - b) / a if a > 0 else 0.0

        # Per-edge load for the chosen w, for the heat-map.
        loads = [
            {"id": e, "vc": round(float(ours.vc_ratio[e]), 3),
             "flow": round(float(ours.flow[e]), 1)}
            for e in range(self.net.n_edges)
            if ours.flow[e] > 1.0
        ]

        return {
            "n_trips": n_trips,
            "w": w,
            # Formal Price of Anarchy = selfish-equilibrium cost / optimum cost.
            "price_of_anarchy": round(ue.total_time / so.total_time, 4)
            if so.total_time > 0 else None,
            # How much worse naive "same route for everyone" is than the optimum.
            "naive_penalty": round(naive.total_time / so.total_time, 4)
            if so.total_time > 0 else None,
            "naive": self._summary(naive),
            "selfish": self._summary(ue),
            "ours": self._summary(ours),
            "system_optimum": self._summary(so),
            # Headline: ours vs the naive routing today's apps effectively do.
            "improvement": {
                "avg_time_pct": round(improvement(naive.avg_time, ours.avg_time), 2),
                "total_time_pct": round(improvement(naive.total_time, ours.total_time), 2),
                "max_vc_pct": round(improvement(float(naive.vc_ratio.max()),
                                                float(ours.vc_ratio.max())), 2),
            },
            "loads": loads,
        }

    @staticmethod
    def _summary(r: AssignmentResult) -> dict:
        congested = int((r.vc_ratio > 0.9).sum())
        return {
            "w": r.w,
            "avg_time_sec": round(r.avg_time, 1),
            "avg_time_min": round(r.avg_time / 60.0, 2),
            "total_time_hr": round(r.total_time, 1),
            "max_vc": round(float(r.vc_ratio.max()), 2),
            "congested_edges": congested,
            "iterations": r.iterations,
        }

    # -- interactive single route -------------------------------------------
    def plan(self, o_lon, o_lat, d_lon, d_lat, n_trips: int, w: float) -> dict:
        o = routing.nearest_node(self.net, o_lon, o_lat)
        d = routing.nearest_node(self.net, d_lon, d_lat)

        naive = self.assignment(n_trips, 0.0)
        ours = self.assignment(n_trips, w)

        r_selfish = routing.route(self.net, naive.flow, 0.0, o, d)
        r_ours = routing.route(self.net, ours.flow, w, o, d)

        return {
            "origin": [self.net.node_xy[o, 0], self.net.node_xy[o, 1]],
            "dest": [self.net.node_xy[d, 0], self.net.node_xy[d, 1]],
            "selfish": r_selfish,
            "ours": r_ours,
        }
