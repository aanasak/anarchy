"""FastAPI server exposing the anarchy routing engine to the React frontend."""
from __future__ import annotations

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from engine import Engine

engine: Engine | None = None
_lock = threading.Lock()


def get_engine() -> Engine:
    global engine
    if engine is None:
        with _lock:
            if engine is None:
                engine = Engine()
    return engine


def _warm(eng: Engine):
    """Pre-solve the common knob positions for the default demand so the
    slider feels instant once the page loads."""
    for w in (0.0, 1.0, 2.0, 1.3):
        eng.assignment(30000, w)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the network and warm the default scenario in the background.
    eng = get_engine()
    threading.Thread(target=_warm, args=(eng,), daemon=True).start()
    yield


app = FastAPI(title="Anarchy Routing Engine", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/network")
def network():
    return get_engine().network_geojson()


class SimReq(BaseModel):
    n_trips: int = 30000
    w: float = 1.3


@app.post("/api/simulate")
def simulate(req: SimReq):
    w = max(0.0, min(2.0, req.w))
    return get_engine().simulate(req.n_trips, w)


class RouteReq(BaseModel):
    o_lon: float
    o_lat: float
    d_lon: float
    d_lat: float
    n_trips: int = 30000
    w: float = 1.3


@app.post("/api/route")
def route(req: RouteReq):
    w = max(0.0, min(2.0, req.w))
    return get_engine().plan(req.o_lon, req.o_lat, req.d_lon, req.d_lat,
                             req.n_trips, w)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8077)
