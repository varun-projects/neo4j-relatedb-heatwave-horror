# frankenstein-hvi-app

The v7 Colab notebook (`../gis-kirokween-linked-to-uav/frankenstein_hvi_integrated_drone_v7_karlsruhe.ipynb`) reorganised as a Python project.
- **What it covers:** Karlsruhe heat vulnerability on H3 hexagons, a city drone programme, and agent memory in Relate DB.
- **Web side:** a static 3D map plus a FastAPI JSON API, deployable to Vercel.

Deployment steps are in **[DEPLOY_VERCEL.md](DEPLOY_VERCEL.md)**.

> **Status:** written but not run end to end. The shell on the machine where this was written failed during testing, and fastapi, pytest and relate-db were not installed there.
> The map template was extracted successfully from the v7 notebook. The code is a port of notebook cells that had been tested locally
> (data download, drone model, map JavaScript), but the project's own tests have **not** been run. Run section 3 first.

## 1. Layout

```
frankenstein-hvi-app/
  app.py                      Vercel entrypoint: FastAPI `app` (JSON API)
  frankenstein_hvi/
    config.py                 study area, data URLs, scenario assumptions, roles
    hexgrid.py                H3 helpers (build time)
    httpclient.py             requests with retries (build time)
    rasters.py                pixel grids, per-hexagon means, Planetary Computer reads (build time)
    sources/                  landsat.py, worldcover.py, zensus.py, weather.py, osm.py, fmi.py (build time, network)
    dataset.py                build the Karlsruhe hexagon dataset; read/write the v4 Dataset Vault format
    drone_model.py            simulated drone surveys and health-drone effects (assumptions at the top)
    logistics.py              drone bases, clinics, range, flight time
    programme.py              run the scenario, write data/programme.json (the file the map and API read)
    checks.py                 information, outcome and graph checks (PASS/FAIL report)
    graph.py                  Relate DB graph: build it, query it
    render.py                 render public/index.html from templates/map.html
    templates/map.html        the v7 notebook's map, unchanged (deck.gl + MapLibre + jsPDF)
    cli.py, __main__.py       `python -m frankenstein_hvi ...`
  scripts/extract_template.py refresh templates/map.html from the notebook
  tests/                      offline tests on a fake 11 x 11 grid (no network, no h3)
  data/                       generated: karlsruhe-r8.json.gz, index.json, facilities.json, programme.json, report.json
  public/                     generated: index.html (the map), report.json. Served by Vercel's CDN
  pyproject.toml, requirements.txt (runtime), requirements-build.txt (build + tests)
  vercel.json, .vercelignore, .python-version, .github/workflows/build-and-deploy.yml
```

Notebook to module mapping:

| Notebook part | Module |
|---|---|
| Part A: Karlsruhe dataset, scoring | `dataset.py`, `sources/*`, `rasters.py`, `scoring.py` |
| Part B: FMI flights | `sources/fmi.py` (noise calibration only, `simulate --fmi`) |
| Part C1 to C5: drone programme, information and outcome checks | `drone_model.py`, `programme.py`, `checks.py` |
| Part C6 and E1 to E6: Relate graph, facilities, org chart, memory, ledger, cursor, sandboxes, handoff | `graph.py`, `logistics.py`, `checks.py` |
| C7: 3D map | `templates/map.html`, `render.py` |
| Final report | `checks.Results`, `data/report.json` |

**Not ported:**
- **Part B's own graph and checks:** the 3D heat graph of FMI samples, with pandas cross-checks.
- **Part B's synthetic heatwave transect.**
- **Part D:** the patrol-entry regression.

These stay in the notebook.

**Changes from the notebook:**
- **Surface temperature no longer overwritten:** a drone survey no longer replaces `tree_canopy_pct`, `impervious_pct` or `summer_max_c`. Those are real WorldCover and Landsat values. The drone reading is stored as `drone_air_max_c`.
- **Correct percentile after deployment:** the post-deployment `svi_percentile` now uses the same 0 to 100 scale as the dataset. The notebook multiplied the 0.05 to 0.95 score by 100.

## 2. How it works

```
build-data  ->  data/karlsruhe-r8.json.gz, data/facilities.json      (network: Planetary Computer, Zensus, Open-Meteo, Overpass)
simulate    ->  data/programme.json                                  (h3 for geometry; drone model)
check       ->  data/report.json, data/frankenstein_programme.rl     (numpy checks + Relate graph checks)
render      ->  public/index.html, public/report.json                (map with the data embedded)
```

`data/programme.json` is the single source for both the map and the API. It holds per hexagon:
- centre, polygon and neighbours
- modelled scores and metrics
- status (none, surveyed or deployed)
- the drone payload (survey, post-deployment, costs, logistics, existing UAV)
- the 8 simulated drone readings, for surveyed hexagons

It also holds the facilities. The hidden truth used to score the simulation is **not** stored. The checks recompute it.

## 3. Run locally

```powershell
cd C:\Users\varun\Downloads\neo4j_relate_hackathon\frankenstein-hvi-app
python -m venv .venv
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\pip install -r requirements-build.txt
.\.venv\Scripts\python -m pytest -q                  # offline tests
.\.venv\Scripts\python -m frankenstein_hvi all       # download data, simulate, check, render (a few minutes)
.\.venv\Scripts\python -m frankenstein_hvi serve     # API on http://127.0.0.1:8000
```

To view the map locally, serve `public/` with `python -m http.server -d public 8080`. Then open http://127.0.0.1:8080. The page needs internet access for the map libraries and tiles.

Other commands:
- `build-data --rebuild` downloads the data again.
- `simulate --fmi` calibrates drone noise from the real FMI flights. It needs `pip install netCDF4`.
- `check` exits with code 1 if any check fails. The report is written either way.

## 4. API

| Endpoint | What it returns |
|---|---|
| `GET /api/health` | City, hexagon count, data-layer status, graph status |
| `GET /api/score?exposure=&sensitivity=&adaptive=&top=` | Re-weighted HVI ranking (pure Python) |
| `GET /api/hexagons/{h3}` | Modelled and current scores, confidence, survey and post values, logistics, existing UAV data |
| `GET /api/programme` | Requested and deployed hexagons, facilities, assumptions |
| `GET /api/graph/counts` | Node counts and status counts from Relate |
| `GET /api/graph/next-to-survey?threshold=&limit=` | Unsurveyed neighbours of hot surveyed hexagons (Cypher) |
| `GET /api/graph/route?src=&dst=` | `shortestPath` hop count over `NEIGHBOR` |
| `GET /api/graph/next-hop/{h3}`, `GET /api/graph/walk/{h3}` | Graph-walking cursor: real neighbours only, and a coverage route |
| `GET /api/graph/facilities-near?lat=&lng=&radius_m=` | `point.distance` radius query |
| `GET /api/graph/permissions`, `GET /api/graph/can?agent=&action=` | Org chart as queries, and tools per agent |
| `GET /api/graph/memory/before?episode=` | Episodes before a given episode (agent memory) |
| `GET /api/graph/ledger/low-confidence?threshold=` | Facts resting only on low-confidence calls |
| `GET /api/graph/session` | The handoff session's open to-do list |
| `GET /api/what-if/social?drones=` | Ephemeral `:memory:` sandbox: social score for N drones per hexagon |
| `GET /docs` | Interactive OpenAPI docs |

**How the graph runs:**
- **Rebuilt per instance:** each function instance builds the programme graph once, in a Relate `:memory:` database, from `data/programme.json`. That is about 330 hexagons, so it should be quick, but this is untested.
- **Single thread:** graph endpoints are `async` so they run on one thread, because Relate connections are thread-affine.
- **Fallback:** if `relate-db` does not install on the host, graph endpoints return 503. The scoring and hexagon endpoints still work.

## 5. Caveats
These carry over from the notebook, see `../gis-kirokween-linked-to-uav/readme_v7.md`:
- **Simulated:** drone surveys, the hidden truth and timestamps.
- **Assumed:** health-drone effects, costs, range and speed, and fire stations as drone bases.
- **Stand-ins:** the social layer is a census stand-in, and land cover is WorldCover class shares.
- **Snapshots:** `summer_max_c` is one Landsat morning of surface temperature, and tropical nights is one city-wide number.
- **Existing UAV data:** the TBBR survey is cold-season, and its footprint here is approximate.

The API has no authentication and no state. "Request" and "deploy" in the map happen in the browser only.
