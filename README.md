# Anarchy — congestion-aware routing that beats selfish shortest paths

Google and Apple Maps route with Dijkstra / A* on (live) travel time. That is
**selfish**: every driver is handed the single fastest road, so everyone piles
onto the same corridor while a million parallel streets sit empty. The result
is congestion that is worse *for everyone* — the classic **Price of Anarchy**.

This project models a real road network (Manhattan, from OpenStreetMap) and
shows that **spreading traffic onto the parallel roads selfish routing ignores
cuts the average travel time of every driver** — without throwing away the
sensible bias toward fast roads, just softening it.

---

## The idea in one knob

Road cost grows with load via the **BPR function**
`t(x) = t0 · (1 + 0.15·(x/c)^4)` — free-flow time `t0`, capacity `c`, flow `x`.

A single coordination knob **`w ∈ [0, 2]`** controls how drivers route, and
sweeps the entire spectrum from today's maps to the coordinated ideal:

| `w` | routing cost | meaning |
|----|--------------|---------|
| **0** | `t0` (free-flow) | **Naive — today's maps.** Everyone going A→B gets the *same* fastest road. Minimising `Σ t0·x` is exactly all-or-nothing shortest path: the pile-up. |
| **1** | `t(x)` (actual time) | **User Equilibrium — selfish but congestion-aware.** Each driver dodges jams for *themselves*. Roughly what live-traffic routing (Waze) converges to. |
| **2** | `t(x) + x·t'(x)` (marginal) | **System Optimum — coordinated.** Each driver also pays the delay they inflict on everyone behind them. Total travel time is minimised; a few take slightly longer personal routes. |
| **0<w<2** | blended | **The point of the project.** Biases softened, not erased — a value just above 1 keeps routes close to what people expect while pushing the worst of the herd onto parallel roads. |

The blended cost is the gradient of a convex potential for every `w`, so the
**Frank-Wolfe** algorithm solves the traffic assignment exactly in all regimes
(see [`backend/assignment.py`](backend/assignment.py) for the full derivation).

## What you see

On Manhattan with ~30,000 veh/h of demand:

- **Naive (today's maps):** ~22.3 min average trip.
- **Ours (`w ≈ 1.3`):** ~20.5 min average — **~8% faster for everyone.**
- **Price of Anarchy (UE/SO):** ≈ 1.01 — confirming the well-known empirical
  result that on dense grids selfish *equilibrium* is already close to optimal;
  the big, recoverable loss is from **naive same-route-for-everyone** routing,
  which our method removes.

The map colours every road by volume / capacity, and a **route planner** lets
you click a start and end to compare the selfish route (what maps give you)
against ours, which side-steps congested corridors onto parallel streets.

---

## Architecture

```
backend/   FastAPI + NumPy/SciPy traffic-assignment engine
  network.py     fetch + cache the OSM drive network -> compact arrays
  assignment.py  Frank-Wolfe solver with the w coordination knob  <- the core
  demand.py      origin-destination demand (hotspot corridors + background)
  routing.py     single-trip planner on the congested cost field
  engine.py      caching glue: network + demand + assignment + routing
  main.py        HTTP API (/api/network, /api/simulate, /api/route)

frontend/  React + Vite + Tailwind + Leaflet
  MapView.jsx    Leaflet map: congestion heat-map + route overlays
  App.jsx        controls (demand, the anarchy knob), metrics, planner
  api.js         backend client + congestion colour scale
```

## Running it

**Prerequisites:** Python 3.12+, Node 20+.

**macOS / Linux:**

```bash
# 1. Backend (one-time setup)
cd backend
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt

# 2. Frontend (one-time setup)
cd ../frontend
npm install

# 3. Run both (from the repo root)
cd ..
./start.sh
```

**Windows (PowerShell):**

```powershell
# 1. Backend (one-time setup)
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt

# 2. Frontend (one-time setup)
cd ..\frontend
npm install

# 3. Run both (from the repo root)
cd ..
.\start.ps1
```

Then open **http://localhost:5173**. The first network download (Manhattan,
~4,500 nodes / ~9,800 edges) is cached to `backend/cache/`, so it only happens
once. The backend runs on **port 8077** (8000 is blocked on some Windows
machines); the Vite dev server proxies `/api` to it.

> The first simulation at a new demand level takes a few seconds (Frank-Wolfe);
> results are cached so the knob feels instant afterwards. The default scenario
> is pre-warmed on startup.

## Changing the region

Edit `PLACE` in [`backend/config.py`](backend/config.py) — e.g. to add Newark
or Long Island. Bigger networks make the solver slower, so start small and
check solve time. Delete `backend/cache/*.pkl` to force a re-download.

## Data

OpenStreetMap via [OSMnx](https://osmnx.readthedocs.io/) — free, open, no auth.
The capacity / free-flow-speed model (lanes × per-lane capacity by road class)
lives in `config.py` and is the obvious place to plug in richer data (e.g. a
Foundry / proprietary speeds-and-capacities dataset) later.
