# frankenstein-hvi-app

The v7 Colab notebook (`../gis-kirokween-linked-to-uav/frankenstein_hvi_integrated_drone_v7_karlsruhe.ipynb`) reorganised as a Python project.
- **What it covers:** Karlsruhe heat vulnerability on H3 hexagons, a city drone programme, and agent memory in Relate DB.
- **Web side:** a static 3D map plus a FastAPI JSON API, deployable to Vercel.

**Live deployment:** https://neo4j-relatedb-heatwave-horror2.vercel.app/

| Page | URL |
|---|---|
| 3D map | https://neo4j-relatedb-heatwave-horror2.vercel.app/ |
| API health | https://neo4j-relatedb-heatwave-horror2.vercel.app/api/health |
| Top hexagons (re-weighted HVI) | https://neo4j-relatedb-heatwave-horror2.vercel.app/api/score?exposure=0.8&sensitivity=0.1&adaptive=0.1&top=5 |
| Relate graph counts | https://neo4j-relatedb-heatwave-horror2.vercel.app/api/graph/counts |
| Check report | https://neo4j-relatedb-heatwave-horror2.vercel.app/report.json |
| Interactive API docs | https://neo4j-relatedb-heatwave-horror2.vercel.app/docs |

> **Status when this was added:** the map at `/` loads. `/api/health` and `/docs` returned **HTTP 404**, which means the Python function
> is not part of this deployment and only the static `public/` folder is being served. Likely fix: in the Vercel project, open
> Settings > Build and Deployment and set **Framework Preset** to **FastAPI**. Keep the Root Directory at the repository root, leave the
> build command and output directory empty, then redeploy. See [DEPLOY_VERCEL.md](DEPLOY_VERCEL.md), section 6.

Deployment steps are in **[DEPLOY_VERCEL.md](DEPLOY_VERCEL.md)**.

> **Status:** written but not run end to end. The shell on the machine where this was written failed during testing, and fastapi, pytest and relate-db were not installed there.
> The map template was extracted successfully from the v7 notebook. The code is a port of notebook cells that had been tested locally
> (data download, drone model, map JavaScript), but the project's own tests have **not** been run. Run section 3 first.

## Use case description

**Who:** a city heat-resilience team in Karlsruhe, made up of public health, fire and emergency services, and public works. Residents also need to know where help goes.

**Problem:** during a heatwave the city must decide which neighbourhoods to act on first and what to send there. Heat risk combines three things held in different datasets:
- how hot a place gets (exposure)
- who lives there (sensitivity)
- how little shade and how much sealed ground it has (adaptive deficit)

The city's picture of these is modelled and uncertain. Officials want to request drone surveys for the riskiest areas, then send healthcare drones (wellness checks, supplies) where they are needed most.

**What the application does:**
1. **Builds the map.** It scores 331 H3 hexagons (about 0.74 km2 each) around Karlsruhe from public data:
   - Landsat surface temperature
   - ESA WorldCover tree-cover and built-up shares
   - a Zensus 2022 census-grid stand-in for social vulnerability
   - Open-Meteo tropical nights

   The Heat Vulnerability Index (HVI) can be re-weighted in the map or through `/api/score`.
2. **Simulates surveys.** Officials request drone data for the top-ranked hexagons. The surveys are simulated, and measured exposure and morphology replace the modelled values.
3. **Simulates health drones.** They are deployed to surveyed hexagons in range of a drone base. The bases are OpenStreetMap fire stations and the clinics are hospitals. Social vulnerability and the readiness deficit fall under stated assumptions.
4. **Checks the drone data is better.** The checks measure error against a hidden simulated truth, data confidence, and how well the priority list matches that truth.
5. **Records the programme as agent memory** in Relate DB, alongside permissions and the facilities:
   - who may do what
   - what happened when
   - which facts rest on weak evidence
   - which hexagons to survey next

**What the user gets:**
- a ranked list of hexagons, each with its lead department, a budget estimate, a PDF action plan and a CSV export
- a record of drone requests and deployments, with before and after values
- a pass/fail report that separates measured results from assumptions

## How it uses Relate

> The requested template text for this section describes a different project. That text covers a `store/citeweave/` directory, a `paper_embed` vector index,
> `SEARCH ... IN (...)`, reciprocal rank fusion and spectral methods, and this application has none of those. The section below keeps the template's
> structure but describes what this code does. The last table checks each template item against the code.

**Mode: single file, plus in-memory.** The application uses two Relate stores and does not commit either one.

| Store | Where | Created by | Purpose |
|---|---|---|---|
| `data/frankenstein_programme.rl` | Single-file Relate store on the build machine | `python -m frankenstein_hvi check` | The full programme graph, used for the graph checks and as the handoff file a second agent opens. Listed in `.gitignore` and excluded from the Vercel bundle |
| `:memory:` | Inside each Vercel function instance | `app.py`, on the first graph request | The same graph rebuilt from `data/programme.json` and served by the `/api/graph/*` endpoints |
| `:memory:` sandboxes | Inside `graph.sandbox_social()` | `/api/what-if/social`, and the sandbox check | One throw-away graph per what-if, discarded after the answer |

**Why this mode:**
- **Small deployable source:** the committed source of truth is `data/programme.json`. It is small, readable and diffable, and it is all the Vercel function needs. The function's file system is read-only apart from temporary space, so rebuilding a graph of about 330 hexagons in memory on cold start is simpler than shipping and opening a store file.
- **One portable file:** the `.rl` file holds the hexagons, missions, facilities, org chart and agent memory together. `checks.handoff_check` opens it as a "second agent" and recovers the pending deployments from it alone.
- **Throw-away what-ifs:** `:memory:` is right for questions that should leave no trace. A check confirms the main graph is unchanged afterwards.
- **Trade-off:** the graph is not a permanent record. It is rebuilt from `programme.json` on each run or cold start.

**What the graph models** (`frankenstein_hvi/graph.py`):

| Node | Key | Properties |
|---|---|---|
| `Hexagon` | `id`, the H3 cell (unique constraint) | `city`, `exposure_model`, `sensitivity_model`, `adaptive_model`, `status` (none, surveyed, deployed), `lat`, `lng`, `location` (point). Set in Cypher: `exposure_meas`, `peak_temp`, `mean_rh`, `n_samples`, `surveyed` |
| `Mission` | `id` (unique constraint) | `kind` (survey or health), `requested_by` |
| `DroneSample` | `id` (unique constraint) | `temp`, `rh`, `dew` |
| `Facility` | `id` | `kind` (drone_base or clinic), `name`, `hex`, `location` (point) |
| `Role`, `Action`, `Agent` | `id` | none |
| `Tool` | `id` | `description` |
| `Episode` | `id` | `title`, `at`, `summary`, `mean_confidence` |
| `Fact` | `id` | `hex`, `kind`, `text`, `value`, `at` |
| `ModelCall` | `id` | `engine` (dataset, survey, outreach, or rule-based dispatcher), `at` |
| `Session` | `id` | `purpose`, `created_at`, `next_actions` (JSON to-do list) |
| `H` (sandbox only) | none | `sens` |

| Relationship | From -> to | Properties |
|---|---|---|
| `NEIGHBOR` | Hexagon -> Hexagon | none (H3 ring-1 adjacency) |
| `COVERS` | Mission -> Hexagon | none (survey requested) |
| `IN_HEX` | DroneSample -> Hexagon | none |
| `SERVES` | Mission -> Hexagon | `drones`, `coverage` (health drones deployed) |
| `MAY` | Role -> Action | none |
| `HAS_ROLE` | Agent -> Role | none |
| `REQUIRES` | Tool -> Action | none |
| `ABOUT` | Episode -> Hexagon, Fact -> Hexagon | none |
| `JUDGED` | ModelCall -> Fact | `confidence` |
| `MADE` | Agent -> ModelCall | none |
| `CHOSE` | ModelCall -> Hexagon | `rank` |
| `INCLUDES` | Session -> Episode | none |

**Relate is used for more than storage.** Every item below is checked against an independent Python computation in `checks.py`.
- **Aggregation in Cypher.** Measured exposure per hexagon is computed from the stored drone samples (`avg(s.temp)`). The health-drone effect is recomputed from `SERVES.coverage`.
- **Graph traversal.**
  - "Survey these next": unsurveyed neighbours of hot surveyed hexagons, via `/api/graph/next-to-survey`.
  - `shortestPath` routes over `NEIGHBOR`, via `/api/graph/route`.
  - A graph-walking cursor whose only move is `next_hop()`, so it cannot invent an edge, via `/api/graph/next-hop/{h3}` and `/api/graph/walk/{h3}`.
- **Spatial queries.** `point.distance` gives the nearest drone base per hexagon and the facilities within a radius (`/api/graph/facilities-near`). A `CREATE POINT INDEX` on `Facility.location` is attempted, and the result is reported in the build notes.
- **Permissions as queries.** "May this agent do X" and "which tools can it use" are Cypher over `Agent -> Role -> Action <- Tool` (`/api/graph/can`, `/api/graph/permissions`). The map's "Acting as" selector uses the same role matrix.
- **Agent memory and a judgment ledger.**
  - A temporal query finds what happened before a given episode (`/api/graph/memory/before`).
  - `max(JUDGED.confidence) < 0.6` finds facts resting only on low-confidence calls (`/api/graph/ledger/low-confidence`). The result is exactly the unsurveyed hexagons, so it doubles as the survey to-do list.
- **Ephemeral sandboxes.** `/api/what-if/social` answers each question in a fresh `:memory:` graph.

**Where the science is:** the application's contribution is the information-improvement test (`checks.information_checks`), not a ranking algorithm.
- **Error:** drone surveys must lower the error against the hidden truth.
- **Confidence:** confidence must rise only where drones flew.
- **Ranking:** the priority list must agree better with the truth, averaged over 30 simulated surveys.
- **Limit reported:** surveying only the modelled top regions cannot find true hotspots outside them. The graph's next-to-survey query exists to close that gap.

The truth is simulated, so these results show that the pipeline behaves correctly. They are not evidence about Karlsruhe.

**Template items checked against this code:**

| Template item | In this application? |
|---|---|
| Directory mode, `store/...` committed in the repository | No. A single-file `.rl` store on the build machine (not committed), plus `:memory:` in the API |
| Manifest, write-ahead log, Parquet snapshots | Relate's internal file format. Not configured or inspected here |
| Vector index on an embedding (384 dimensions, cosine) | No vector index or embeddings |
| Full-text index | No |
| `SEARCH ... IN (VECTOR INDEX ...)` / `(FULLTEXT INDEX ...)` | No |
| Reciprocal rank fusion | No |
| Citation neighbourhood, bridges, collaborators | No. The equivalents are hexagon neighbours, routes and role graphs |
| Spectral methods (heat-kernel diffusion, Fiedler communities, closeness centrality) | No. The graph methods used are breadth-first search, `shortestPath` and neighbour traversal |

Natural next steps are a vector index over hexagon feature vectors ("hexagons that behave like this one") and heat-kernel diffusion of HVI over the `NEIGHBOR` graph. Neither exists yet.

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
