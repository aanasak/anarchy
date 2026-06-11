"""Fetch a real road network from OpenStreetMap and reduce it to compact
numpy arrays the traffic-assignment solver can work with.

The heavy OSM download is cached to disk (GraphML) so we only hit the
Overpass API once per region.
"""
from __future__ import annotations

import re
import pickle
from dataclasses import dataclass

import numpy as np
import networkx as nx
import osmnx as ox

import config


@dataclass
class RoadNetwork:
    """Compact, solver-friendly view of a directed road graph.

    Edges are stored as parallel numpy arrays indexed 0..m-1.
    """
    n_nodes: int
    node_ids: np.ndarray          # OSM node id for each internal index
    node_xy: np.ndarray           # (n_nodes, 2) lon, lat
    edge_from: np.ndarray         # (m,) tail node index
    edge_to: np.ndarray           # (m,) head node index
    t0: np.ndarray                # (m,) free-flow travel time, seconds
    capacity: np.ndarray          # (m,) veh/hour
    length: np.ndarray            # (m,) metres
    geometry: list                # list of [[lon,lat],...] polylines per edge
    highway: list                 # road class per edge (for styling)
    edge_index: dict              # (u_idx, v_idx) -> edge id

    @property
    def n_edges(self) -> int:
        return len(self.edge_from)


def _first(value):
    """OSM tags are sometimes lists; take the first element."""
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _parse_speed_kph(maxspeed) -> float | None:
    raw = _first(maxspeed)
    if raw is None:
        return None
    m = re.search(r"\d+", str(raw))
    if not m:
        return None
    val = float(m.group())
    if "mph" in str(raw).lower():
        val *= 1.60934
    return val


def _parse_lanes(lanes) -> int | None:
    raw = _first(lanes)
    if raw is None:
        return None
    m = re.search(r"\d+", str(raw))
    return int(m.group()) if m else None


def _edge_attributes(data: dict) -> tuple[float, float, float, str]:
    """Return (t0_seconds, capacity_vph, length_m, highway) for one OSM edge."""
    hwy = _first(data.get("highway")) or "road"
    speed_def, lanes_def, cap_mult = config.ROAD_DEFAULTS.get(hwy, config.DEFAULT_ROAD)

    speed_kph = _parse_speed_kph(data.get("maxspeed")) or speed_def
    lanes = _parse_lanes(data.get("lanes")) or lanes_def
    length_m = float(data.get("length", 1.0))

    speed_mps = max(speed_kph, 5.0) / 3.6
    t0 = length_m / speed_mps
    capacity = max(lanes, 1) * config.PER_LANE_CAPACITY * cap_mult
    return t0, capacity, length_m, hwy


def _build_from_graph(G: nx.MultiDiGraph) -> RoadNetwork:
    # Collapse parallel edges, keeping the one with the smallest free-flow time.
    node_ids = list(G.nodes())
    node_idx = {nid: i for i, nid in enumerate(node_ids)}
    node_xy = np.array([[G.nodes[n]["x"], G.nodes[n]["y"]] for n in node_ids],
                       dtype=np.float64)

    best: dict[tuple[int, int], dict] = {}
    for u, v, data in G.edges(data=True):
        ui, vi = node_idx[u], node_idx[v]
        t0, cap, length_m, hwy = _edge_attributes(data)
        key = (ui, vi)
        if key in best and best[key]["t0"] <= t0:
            continue
        geom = data.get("geometry")
        if geom is not None:
            coords = [[float(x), float(y)] for x, y in geom.coords]
        else:
            coords = [list(node_xy[ui]), list(node_xy[vi])]
        best[key] = {"t0": t0, "capacity": cap, "length": length_m,
                     "highway": hwy, "geometry": coords}

    edge_from, edge_to, t0a, capa, lena, geoms, hwys = [], [], [], [], [], [], []
    edge_index: dict[tuple[int, int], int] = {}
    for (ui, vi), d in best.items():
        edge_index[(ui, vi)] = len(edge_from)
        edge_from.append(ui)
        edge_to.append(vi)
        t0a.append(d["t0"])
        capa.append(d["capacity"])
        lena.append(d["length"])
        geoms.append(d["geometry"])
        hwys.append(d["highway"])

    return RoadNetwork(
        n_nodes=len(node_ids),
        node_ids=np.array(node_ids),
        node_xy=node_xy,
        edge_from=np.array(edge_from, dtype=np.int32),
        edge_to=np.array(edge_to, dtype=np.int32),
        t0=np.array(t0a, dtype=np.float64),
        capacity=np.array(capa, dtype=np.float64),
        length=np.array(lena, dtype=np.float64),
        geometry=geoms,
        highway=hwys,
        edge_index=edge_index,
    )


def load_network(place: str | None = None, force: bool = False) -> RoadNetwork:
    place = place or config.PLACE
    safe = re.sub(r"[^a-z0-9]+", "_", place.lower())
    cache_file = config.CACHE_DIR / f"net_{safe}.pkl"

    if cache_file.exists() and not force:
        with open(cache_file, "rb") as f:
            return pickle.load(f)

    print(f"[network] downloading OSM drive network for: {place} ...")
    G = ox.graph_from_place(place, network_type=config.NETWORK_TYPE)
    # Keep the largest strongly-connected component so every node can reach
    # every other node (otherwise shortest paths can be infinite).
    G = ox.truncate.largest_component(G, strongly=True)
    net = _build_from_graph(G)
    with open(cache_file, "wb") as f:
        pickle.dump(net, f)
    print(f"[network] {net.n_nodes} nodes, {net.n_edges} edges cached.")
    return net


if __name__ == "__main__":
    net = load_network()
    print(f"nodes={net.n_nodes} edges={net.n_edges}")
    print("sample t0(s):", np.round(net.t0[:5], 1))
    print("sample cap:", np.round(net.capacity[:5]))
