"""FastAPI app: the Vercel entrypoint (Vercel looks for `app` in app.py at the project root).

Static files in public/ (the 3D map, report.json) are served by Vercel's CDN. This function serves the JSON API.
The programme graph is rebuilt in a Relate :memory: database on the first request of each function instance, from
data/programme.json. Graph endpoints are `async def` so they all run on the event-loop thread, because Relate
connections are thread-affine. If relate-db cannot be imported, the graph endpoints return 503 and the rest still works.
"""
import threading
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse

from frankenstein_hvi import __version__, config, drone_model as dm, programme as prog_mod, scoring

app = FastAPI(title="Frankenstein HVI, Karlsruhe", version=__version__,
              description="Heat vulnerability on H3 hexagons, a city drone programme and agent memory in Relate DB.")
_lock = threading.Lock()
_graph = {"db": None, "error": None, "notes": None}


@lru_cache(maxsize=1)
def programme():
    try:
        return prog_mod.load(config.DATA_DIR)
    except FileNotFoundError:
        raise HTTPException(503, "data/programme.json is missing: run `python -m frankenstein_hvi all` and commit data/")


def cells():
    return prog_mod.vault_cells(programme())


def hex_by_id(h3):
    for h in programme()["hexagons"]:
        if h["h3"] == h3:
            return h
    raise HTTPException(404, f"unknown hexagon {h3}")


def graph_db():
    from frankenstein_hvi import graph
    with _lock:
        if _graph["db"] is None and _graph["error"] is None:
            try:
                db = graph.connect(":memory:")
                _graph["notes"] = graph.build(db, programme())
                _graph["db"] = db
            except Exception as e:      # ImportError when relate-db is not installed, or a Relate statement failing
                _graph["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    if _graph["db"] is None:
        raise HTTPException(503, f"Relate graph unavailable: {_graph['error']}")
    return graph, _graph["db"]


# ------------------------------------------------------------------------------ basic
@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/index.html", status_code=307)   # normally the CDN answers / with public/index.html first


@app.get("/api/health")
def health():
    p = programme()
    return {"ok": True, "version": __version__, "city": p["label"], "hexagons": len(p["hexagons"]),
            "graph": "ready" if _graph["db"] is not None else (_graph["error"] or "not built yet"),
            "layers": p["provenance"].get("layers", {}), "noise_source": p["noise_source"]}


@app.get("/api/score")
def score(exposure: float = Query(0.34, ge=0), sensitivity: float = Query(0.33, ge=0),
          adaptive: float = Query(0.33, ge=0), top: int = Query(15, ge=1, le=1000)):
    """Re-weight the HVI and return the top hexagons."""
    try:
        return scoring.score_cells(cells(), exposure, sensitivity, adaptive)[:top]
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/hexagons/{h3}")
def hexagon(h3: str):
    h = hex_by_id(h3)
    cell = {"h3": h3, "scores": h["scores"]}
    eff, conf = dm.effective_scores(cell, h["programme"], h["status"])
    return {"h3": h3, "center": [h["lng"], h["lat"]], "status": h["status"], "scores_modelled": h["scores"],
            "scores_now": eff, "confidence": conf, "metrics": h["metrics"], "neighbours": h["neighbours"],
            "survey": h["programme"]["survey"], "post": h["programme"]["post"], "logistics": h["programme"].get("logistics"),
            "existing_uav": h["programme"].get("existing_uav")}


@app.get("/api/programme")
def programme_summary():
    p = programme()
    return {"requested": p["requested"], "deployed": p["deployed"], "weights": p["weights"],
            "facilities": p["facilities"], "tbbr_hexagons": p["tbbr_hexagons"],
            "assumptions": {"social_effect": dm.SOCIAL_EFFECT, "readiness_effect": dm.READINESS_EFFECT,
                            "drones_per_hex": dm.N_DRONES_PER_HEX, "drone_range_m": config.DRONE_RANGE_M,
                            "drone_speed_ms": config.DRONE_SPEED_MS, "survey_cost_usd": dm.COST_SURVEY_USD,
                            "health_drone_cost_usd": dm.COST_HEALTH_DRONE_USD}}


# ------------------------------------------------------------------------------ graph (Relate)
@app.get("/api/graph/counts")
async def graph_counts():
    g, db = graph_db()
    return {"counts": g.counts(db), "status": g.status_counts(db), "notes": _graph["notes"]}


@app.get("/api/graph/next-to-survey")
async def next_to_survey(threshold: float | None = Query(None, ge=0, le=1), limit: int = Query(10, ge=1, le=100)):
    g, db = graph_db()
    p = programme()
    if threshold is None:
        vals = sorted(h["programme"]["survey"]["exposure"] for h in p["hexagons"] if h["h3"] in set(p["requested"]))
        threshold = vals[len(vals) // 2] if vals else 0.5
    return {"threshold": threshold, "hexagons": g.next_to_survey(db, threshold, limit)}


@app.get("/api/graph/route")
async def route(src: str, dst: str):
    g, db = graph_db()
    hex_by_id(src), hex_by_id(dst)
    return {"from": src, "to": dst, "hops": g.route_hops(db, src, dst)}


@app.get("/api/graph/next-hop/{h3}")
async def next_hop(h3: str):
    g, db = graph_db()
    hex_by_id(h3)
    return g.next_hop(db, h3)


@app.get("/api/graph/walk/{h3}")
async def walk(h3: str, steps: int = Query(8, ge=1, le=50)):
    g, db = graph_db()
    hex_by_id(h3)
    return {"route": g.walk_route(db, h3, steps)}


@app.get("/api/graph/facilities-near")
async def facilities_near(lat: float, lng: float, radius_m: float = Query(2500, gt=0, le=50000)):
    g, db = graph_db()
    return g.facilities_within(db, lat, lng, radius_m)


@app.get("/api/graph/permissions")
async def permissions():
    g, db = graph_db()
    return g.permissions_matrix(db)


@app.get("/api/graph/can")
async def can(agent: str, action: str):
    g, db = graph_db()
    if agent not in config.AGENTS or action not in config.ACTIONS:
        raise HTTPException(404, "unknown agent or action")
    return {"agent": agent, "action": action, "allowed": g.can_agent(db, agent, action), "tools": g.tools_for(db, agent)}


@app.get("/api/graph/memory/before")
async def memory_before(episode: str = "deployment review"):
    g, db = graph_db()
    return g.episodes_before(db, episode)


@app.get("/api/graph/ledger/low-confidence")
async def ledger(threshold: float = Query(0.6, ge=0, le=1)):
    g, db = graph_db()
    return g.low_confidence_facts(db, threshold)


@app.get("/api/graph/session")
async def session():
    g, db = graph_db()
    return g.session(db)


@app.get("/api/what-if/social")
async def what_if(drones: int = Query(2, ge=0, le=10)):
    """Ephemeral sandbox: a fresh :memory: database answers the question and is discarded."""
    from frankenstein_hvi import graph
    p = programme()
    sens = [h["scores"]["sensitivity"] for h in p["hexagons"] if h["h3"] in set(p["deployed"])]
    try:
        social, n = graph.sandbox_social(sens, drones)
    except ImportError as e:
        raise HTTPException(503, f"relate-db not installed: {e}")
    return {"drones_per_hex": drones, "coverage": dm.coverage_for(drones), "mean_social_score": social, "hexagons": n,
            "note": "scenario assumption, not a measured result"}
