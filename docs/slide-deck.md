# Heat, Drones and Agent Memory in One Relate File

**Relate by Neo4j Hackathon 2026: "Context, connected"**

Slide deck as markdown. Slides are separated by `---`. Figures are Mermaid diagrams, which render on GitHub, in VS Code (Markdown Preview Mermaid Support) and in Kiro. To present, use any markdown slide tool that supports Mermaid, or scroll the file.

> **Which project this covers.** The deck describes the Karlsruhe notebook `frankenstein_hvi_integrated_drone_v7_karlsruhe.ipynb` (folder `gis-kirokween-linked-to-uav`), the most complete entry in the workspace. Every fact comes from `readme_v7.md`, `why-karlsruhe.md`, the repo `README.md` and `BRANCH_drone_urban_patrol.md`. I did not run the notebook, and the source docs say it has not been run in Colab either. Cypher snippets are **sketches** that match the documented graph model. They are not copied from the notebook.
>
> Also: the GitHub URL `github.com/tasktest06-star/neo4j_relate_hackathon` returned 404 when I fetched it without credentials, so it is private. I used the local clone and notes.

---

## Slide 1. The one-line pitch

**A city heat team decides where to act first. One Relate file holds the map, the drone programme and the agents' memory, so every decision can be traced.**

```mermaid
flowchart LR
    A[Satellite + census<br/>+ weather data] --> B[Heat Vulnerability<br/>Index per hexagon]
    B --> C[Request drone<br/>surveys]
    C --> D[Deploy health<br/>drones]
    D --> E[Did the data<br/>really improve?]
    B -.-> R[(One Relate file)]
    C -.-> R
    D -.-> R
    E -.-> R
```

Challenge fit: "show how connected data helps agents, apps, or people find and use the relationships that matter."

---

## Slide 2. The story

1. **A heatwave arrives.** Public health, fire and emergency services and public works must pick **which neighbourhoods to help first** and **what to send**.
2. **Risk has three parts, held in different datasets.**
   - Exposure: how hot the place gets.
   - Sensitivity: who lives there (older people, children, low income).
   - Adaptive deficit: how little shade, how much sealed ground.
3. **The city's picture is modelled and uncertain.** So officials want drones to measure the riskiest areas.
4. **Then send healthcare drones** (wellness checks, supplies) to the places that need them, within range of a base.
5. **And be able to say what changed and whether the data got better.** Not just show a map.

```mermaid
flowchart TB
    subgraph Problem
      P1[Heatwave]-->P2{Where to act first?}
    end
    subgraph Evidence
      E1[Exposure]-->HVI
      E2[Sensitivity]-->HVI
      E3[Adaptive deficit]-->HVI
      HVI[HVI 0 to 1]
    end
    subgraph Action
      A1[Survey drones<br/>replace modelled values]
      A2[Health drones<br/>lower social vulnerability]
    end
    P2 --> HVI --> A1 --> A2
    A2 --> V[Verify: error, confidence,<br/>priority-list agreement]
```

---

## Slide 3. Why Karlsruhe

The only place found with **a public UAV dataset** and **open data for all five signals**, plus a real summer heat problem.

| | Karlsruhe | Pallas (FI) | Paris | Baltimore / Richmond |
|---|---|---|---|---|
| Public UAV dataset | **TBBR (KIT)** | FMI backpack | none found | none |
| Dense urban | **Yes** | No | Yes | Yes |
| Summer 2022 peak air temp | **36.7 C** | 24.7 C | 39.1 C | 35.5 / 36.5 C |
| Days at 30 C or more | **31** | 0 | 18 | 37 / 65 |
| Tropical nights | **4** | 0 | 1 | 44 / 56 |
| In the EU | Yes | Yes | Yes | No |

Weather rows were measured from Open-Meteo reanalysis at each city centre (December 2026).

Honest limit: the TBBR drone survey was flown on 19 March 2019 at about 4 C, so it cannot validate summer heat. The notebook only marks the hexagons it overlaps.

---

## Slide 4. High-level architecture

```mermaid
flowchart TB
    subgraph Sources[Public data, downloaded at run time]
      L[Landsat 9 LST<br/>Planetary Computer]
      W[ESA WorldCover 2021]
      Z[Zensus 2022 1 km grid]
      O[Open-Meteo<br/>tropical nights]
      M[OpenStreetMap<br/>fire stations, hospitals]
      F[FMI drone flights<br/>Zenodo]
    end

    subgraph Build[Part A: build the map]
      H[331 H3 hexagons<br/>about 0.74 km2 each]
      I[HVI per hexagon<br/>user re-weightable]
    end

    subgraph Relate[Relate DB, in-process]
      S1[(uav_heat.rl)]
      S2[(frankenstein_programme.rl)]
      S3[(handoff .rl copy)]
      S4[(:memory: what-if sandboxes)]
    end

    subgraph Logic[Parts B to E]
      B[B: drone flights<br/>to 3D cells]
      C[C: city drone programme<br/>survey + health drones]
      E[E: agent infrastructure<br/>roles, memory, ledger, planner]
    end

    subgraph UI[C7: 3D map in the notebook]
      U[Map, role selector,<br/>drone buttons, inspector]
    end

    L --> H
    W --> H
    Z --> H
    O --> H
    H --> I
    I --> S2
    F --> B --> S1
    I --> C --> S2
    M --> E --> S2
    S2 --> S3
    E --> S4
    S2 --> U
    C --> V[Checks and report JSON]
    E --> V
```

Everything runs in the notebook process. **No server, no account, no network for the database.** The network is used only to download source data.

---

## Slide 5. Why Relate fits this problem

| Need | What Relate provides |
|---|---|
| One artifact for map + programme + memory | A single-file `.rl` store |
| No infrastructure in Colab | Embedded engine, `relate.connect(path)` |
| Cheap, throw-away what-if runs | `:memory:` graphs, dropped after each scenario |
| Hand the work to a second agent | Copy the file, open it, query it |
| Constraints and traversals | Unique constraints, variable-length paths, `shortestPath` |
| Spatial and vector queries | `point.distance`, `vector.similarity.cosine` |

The decision to use files, not a server, follows the Relate Ideas list: *Agent Handoff Object*, *Ephemeral Agent Sandboxes*, *Graph-Native Agent Memory*, *The Judgment Ledger*, *The Graph-Walking Agent Cursor*, *Crew Org Chart*.

```mermaid
flowchart LR
    subgraph Ideas[relate-ideas]
      I1[Agent Handoff Object]
      I2[Ephemeral Agent Sandboxes]
      I3[Graph-Native Agent Memory]
      I4[Judgment Ledger]
      I5[Graph-Walking Agent Cursor]
      I6[Crew Org Chart]
    end
    subgraph Notebook[Part E in this project]
      N1[E6 handoff file]
      N2[E5 :memory: scenarios]
      N3[Episode + Fact graph]
      N4[ModelCall -JUDGED-> Fact]
      N5[next_hop planner]
      N6[Role -MAY-> Action]
    end
    I1-->N1
    I2-->N2
    I3-->N3
    I4-->N4
    I5-->N5
    I6-->N6
```

---

## Slide 6. Data sources and how they become hexagon values

| Signal | Source | Resolution | Becomes |
|---|---|---|---|
| Surface temperature (exposure) | Landsat 9 Collection 2 L2, 9 Aug 2022 | 30 m | Mean of clear pixels; exposure = percentile rank scaled 0.05 to 0.95 |
| Tree cover, built-up | ESA WorldCover 2021 | 10 m | Class shares; deficit = 0.5 * min(built/0.70, 1) + 0.5 * (1 - min(tree/0.40, 1)) |
| Social vulnerability | Zensus 2022 (65+, under 18, rent per m2) | 1 km | Composite percentile of three fields, cells with at least 50 residents |
| Tropical nights | Open-Meteo archive, Jun to Aug 2022 | about 10 km | Days with minimum above 20 C (4 days); one value for every hexagon |
| Bases and clinics | OSM: fire stations, hospitals | points | Snapped to containing hexagon |
| Sensor noise | FMI drone backpack (Pallas) | tracks | Spread of residuals, feeds the survey simulation |

Every download has a labelled synthetic fallback. `provenance.layers` records which layers are real.

```mermaid
flowchart LR
    LST[Landsat LST] --> EXP[Exposure<br/>percentile rank]
    WC[WorldCover shares] --> ADA[Adaptive deficit]
    ZEN[Zensus fields] --> SEN[Sensitivity<br/>composite percentile]
    EXP --> HVI((HVI))
    SEN --> HVI
    ADA --> HVI
    TN[Tropical nights] -.context.-> HVI
```

---

## Slide 7. The graph model: map and programme

The programme store `frankenstein_programme.rl` holds everything the decision needs.

```mermaid
flowchart LR
    Hex1((Hexagon)) -- NEIGHBOR --> Hex2((Hexagon))
    Mission((Mission)) -- COVERS --> Hex1
    Mission -- "SERVES<br/>{drones, coverage}" --> Hex2
    DS((DroneSample)) -- IN_HEX --> Hex1
    Fac((Facility<br/>drone_base or clinic)) -. snapped to .-> Hex1
    Ep((Episode)) -- ABOUT --> Hex1
    Fact((Fact)) -- ABOUT --> Hex1
    MC((ModelCall)) -- "JUDGED<br/>{confidence}" --> Fact
    MC -- "CHOSE {rank}" --> Hex2
    Ag((Agent)) -- MADE --> MC
    Ag -- HAS_ROLE --> Role((Role))
    Role -- MAY --> Act((Action))
    Tool((Tool)) -- REQUIRES --> Act
    Sess((Session)) -- INCLUDES --> Ep
```

Node properties worth knowing:

| Node | Key properties |
|---|---|
| `Hexagon` | `id` (H3 cell, unique), `exposure_model`, `sensitivity_model`, `adaptive_model`, `status` (none, surveyed, deployed); after surveys: `exposure_meas`, `peak_temp`, `mean_rh`, `n_samples`, `location` (point) |
| `Mission` | `kind` (survey or health), `requested_by` |
| `Facility` | `kind`, `name`, `hex`, `location` (point) |
| `Fact` | `hex`, `kind`, `text`, `value`, `at` |
| `ModelCall` | `engine` (dataset, survey, outreach, rule-based dispatcher), `at` |
| `Session` | `purpose`, `created_at`, `next_actions` (JSON to-do list) |

Unique constraints exist on `Flight`, `Sample`, `Cell`, `Hexagon`, `Mission` and `DroneSample` ids.

---

## Slide 8. The graph model: drone flights in 3D cells

The UAV heat store `uav_heat.rl` turns a drone track into a graph you can walk in time and in space.

```mermaid
flowchart LR
    Flight((Flight)) -- HAS_SAMPLE --> S1((Sample))
    S1 -- "NEXT {dt_s}" --> S2((Sample))
    S2 -- "NEXT {dt_s}" --> S3((Sample))
    S1 -- IN_CELL --> C1((Cell<br/>55 m x 55 m x 10 m))
    S2 -- IN_CELL --> C1
    S3 -- IN_CELL --> C2((Cell))
    C1 -- ADJACENT_TO --> C2
```

- `Sample`: `ts`, `lat`, `lon`, `alt`, `temp`, `rh`, `dew`, `heat_index`, `stress`, `pm25`, `wind`.
- `Cell`: averages computed in Cypher (`avg_temp`, `avg_rh`, `avg_dew`, `max_heat_index`) and a 4-number `FLOAT32` feature vector.
- Data: real FMI flights from Pallas plus a synthetic heatwave transect. These calibrate sensor noise. They are not Karlsruhe data.

Sketch of the aggregation:

```cypher
// illustrative: compute cell averages inside the database
MATCH (s:Sample)-[:IN_CELL]->(c:Cell)
WITH c, avg(s.temp) AS t, avg(s.rh) AS rh, max(s.heat_index) AS hi
SET c.avg_temp = t, c.avg_rh = rh, c.max_heat_index = hi
```

---

## Slide 9. How the notebook flows, part by part

```mermaid
flowchart LR
    A[Part A<br/>Karlsruhe map<br/>331 hexagons, HVI] --> B[Part B<br/>FMI flights<br/>into Relate<br/>checked vs pandas]
    B --> C[Part C<br/>Drone programme<br/>request, survey,<br/>health drones]
    C --> D[Part D optional<br/>re-test the<br/>drone-patrol entry]
    C --> E[Part E<br/>Agent infrastructure]
    E --> F[C7 3D map<br/>role selector,<br/>drone buttons]
    E --> G[Final report<br/>PASS or FAIL per stage]
```

83 code cells in total. Each Relate step is checked against an independent Python result where one exists (pandas, breadth-first search, haversine, numpy).

---

## Slide 10. The city drone programme

```mermaid
sequenceDiagram
    actor Off as City official
    participant Map as 3D map
    participant G as Relate programme graph
    participant Sim as Drone model (simulated)

    Off->>Map: Request drone data for top N hexagons
    Map->>G: CREATE Mission(kind=survey) -[:COVERS]-> Hexagon
    G->>Sim: Which hexagons?
    Sim-->>G: DroneSample nodes (-[:IN_HEX]->)
    G->>G: Recompute measured exposure in Cypher
    Off->>Map: Deploy health drones
    Map->>G: Check role permission, base within 2,500 m
    G->>G: CREATE Mission(kind=health) -[:SERVES {drones, coverage}]-> Hexagon
    G-->>Map: Updated HVI, status rings, before/after table
```

What changes in the data:

| Action | Effect |
|---|---|
| Survey | Measured values replace modelled exposure and morphology. The social layer is untouched. |
| Health drones | Lower social vulnerability and raise readiness, using stated assumptions (`SOCIAL_EFFECT` 0.15, `READINESS_EFFECT` 0.10). |
| Range rule | Health drones are deployed only within `DRONE_RANGE_M` (2,500 m) of a base. |

Sketch of a survey request:

```cypher
// illustrative
MATCH (h:Hexagon) WHERE h.id IN $top_hexes
CREATE (m:Mission {id: $mid, kind: 'survey', requested_by: 'City Officials'})-[:COVERS]->(h)
SET h.status = 'requested'
```

---

## Slide 11. Where Relate does the work (not just storage)

| Capability | Example in the project |
|---|---|
| Aggregation | Cell averages, measured hexagon exposure from `DroneSample`, health effect from `SERVES.coverage` |
| Traversal | Cool-refuge cells within 3 steps (`ADJACENT_TO*1..3`), "survey next" = unsurveyed neighbours of hot surveyed hexagons |
| Shortest path | Base-to-hexagon route over `NEIGHBOR`, checked against BFS |
| Spatial | `point.distance` radius counts, nearest base per hexagon, facilities near the top hexagon |
| Vector | `vector.similarity.cosine` over 4-number cell features to find analogue cells |
| Permissions | "May this agent do X" as a query over `Agent -> Role -> Action <- Tool` |
| Memory | Temporal query over shared `ABOUT` topics |
| Ledger | Facts that rest only on low-confidence model calls |

```mermaid
mindmap
  root((Relate in the notebook))
    Store
      single-file .rl
      :memory: sandboxes
      handoff copy
    Query
      Cypher aggregation
      variable-length paths
      shortestPath
      point.distance
      vector.similarity.cosine
    Integrity
      unique constraints
      checks vs pandas / BFS / numpy
    Agents
      roles and permissions
      episode memory
      judgment ledger
      next_hop planner
```

---

## Slide 12. Agent infrastructure (Part E)

```mermaid
flowchart TB
    subgraph Governance
      R1[Role: City Official] -- MAY --> A1[request survey]
      R2[Role: Health Coordinator] -- MAY --> A2[deploy health drones]
      T1[Tool: request_survey] -- REQUIRES --> A1
      T2[Tool: deploy_health] -- REQUIRES --> A2
    end
    subgraph Memory
      EP[Episode] -- ABOUT --> HX[Hexagon]
      FA[Fact] -- ABOUT --> HX
      MC[ModelCall] -- JUDGED_conf --> FA
    end
    subgraph Planner
      NH[next_hop hexagon] --> NB[NEIGHBOR edges only]
    end
    Agent -- HAS_ROLE --> R1
    Agent -- MADE --> MC
    Session -- INCLUDES --> EP
```

Three queries (sketches that match the documented model):

```cypher
// 1. May this agent do X?
MATCH (a:Agent {id: $agent})-[:HAS_ROLE]->(:Role)-[:MAY]->(act:Action {id: $action})
RETURN count(act) > 0 AS allowed

// 2. Which facts rest only on low-confidence calls?  (becomes the survey to-do list)
MATCH (f:Fact)<-[j:JUDGED]-(:ModelCall)
WITH f, max(j.confidence) AS best
WHERE best < 0.6
RETURN f.hex AS hexagon, best ORDER BY best

// 3. Planner may only move along real edges
MATCH (:Hexagon {id: $here})-[:NEIGHBOR]->(next:Hexagon)
RETURN next.id AS option
```

An invented hop to a non-neighbour is rejected. The dispatcher is a **rule-based policy, not a language model**.

---

## Slide 13. Judgment ledger: from uncertainty to to-do list

```mermaid
flowchart LR
    DS[Dataset-based model call<br/>confidence low] -->|JUDGED| F1[Fact: exposure of hex A]
    SV[Survey model call<br/>confidence high] -->|JUDGED| F2[Fact: exposure of hex B]
    F1 --> Q{max confidence below 0.6?}
    F2 --> Q
    Q -- yes --> TODO[Survey this hexagon]
    Q -- no --> OK[Skip]
```

In the notebook this query returns **exactly the unsurveyed hexagons**, so the ledger doubles as the next-actions list. That is the value of storing *who judged what, with what confidence* as edges.

---

## Slide 14. Handoff and sandboxes

```mermaid
flowchart LR
    P[(frankenstein_programme.rl)] -->|copy| H[(drone_programme_handoff.rl)]
    H --> A2[Second agent opens it<br/>and answers: what is pending?<br/>where is data weak?]
    P --> S{What-if:<br/>drones per hexagon}
    S --> M1[(:memory: scenario 1)]
    S --> M2[(:memory: scenario 2)]
    S --> M3[(:memory: scenario 3)]
    M1 -.drop.-> X[ ]
    M2 -.drop.-> X
    M3 -.drop.-> X
    X --> V[Check: programme store unchanged]
```

- **Handoff.** The `Session` node stores `purpose`, `created_at` and a JSON `next_actions` list. One file carries the whole context.
- **Sandbox.** Each scenario is a `:memory:` graph (`H {id, sens}`), created and dropped. A check confirms the real store is untouched.
- Trade-off: stores are rebuilt every run and Colab deletes `/content` at session end. Copy files to Drive to keep them.

```python
# illustrative
import relate, shutil
shutil.copy("/content/frankenstein_programme.rl", "/content/drone_programme_handoff.rl")
second_agent_db = relate.connect("/content/drone_programme_handoff.rl")
pending = list(second_agent_db.execute("MATCH (s:Session) RETURN s.next_actions AS todo"))
```

---

## Slide 15. The 3D map (C7)

```mermaid
flowchart LR
    subgraph TopBar
      b1[Request Drone Data]
      b2[Health Drones]
      b3[Bases and Clinics]
    end
    subgraph Panel[Drone Programme panel]
      p1[Acting as: role selector]
      p2[Top N, request, deploy, reset, log]
      p3[KPIs: confidence, social score,<br/>low-confidence hexagons, in-range]
    end
    subgraph Inspector
      i1[Modelled vs now table]
      i2[Nearest base, distance, flight time]
      i3[Existing UAV overlap]
    end
    subgraph Map
      m1[3D extrusion + status rings<br/>amber requested, blue surveyed, green deployed]
      m2[Facility markers]
    end
    Panel --> Map
    TopBar --> Map
    Inspector --> Map
```

Kept from v4: weight sliders and presets, Delta Mode, Top 15%, hotspot list, playbooks and budget estimates, CSV and PDF export. The permission matrix behind "Acting as" comes from a Relate query.

Label fix: "Peak Temp" became "Surface Temp (LST)", because the value is Landsat surface temperature, not air temperature.

---

## Slide 16. Did the data really improve? (the science)

The notebook's own contribution is a test, not a ranking algorithm.

```mermaid
flowchart TB
    S[Simulated hidden truth] --> T1[Error before vs after survey]
    S --> T2[Confidence rises only where drones flew]
    S --> T3[Priority list agrees better with truth<br/>30 simulated surveys]
    T1 --> R[Verdict 1: data improved?]
    T2 --> R
    T3 --> R
    R --> V2[Verdict 2: scores improved after health drones?]
    V2 --> V3[Verdict 3: agent and physical-world checks passed?]
```

Rules checked:

- Exposure error must drop in at least 90% of surveyed hexagons.
- A survey must leave the social layer untouched.
- Confidence rises only where drones flew.

Reported honestly:

- Surveying only the modelled top regions cannot find true hotspots outside them. The graph-based "survey next" recommendation covers that gap.
- A survey raises HVI in roughly half of the surveyed hexagons, because drones can show a place is worse than modelled.
- The truth is simulated, so results show the pipeline works. They are **not evidence about Karlsruhe**.

---

## Slide 17. Verification and the final report

Every check records PASS or FAIL with detail. A failing Relate call does not stop the run.

```mermaid
flowchart LR
    st1[karlsruhe] --> st2[helpers] --> st3[data] --> st4[synthetic] --> st5[prepare] --> st6[graph]
    st6 --> st7[query] --> st8[traverse] --> st9[spatial] --> st10[vector] --> st11[persist]
    st11 --> st12[relate-cli] --> st13[drone] --> st14[outcome] --> st15[relate]
    st15 --> st16[physical] --> st17[uav] --> st18[agent] --> st19[memory]
    st19 --> st20[cursor] --> st21[sandbox] --> st22[handoff] --> REP[(report JSON)]
```

Examples of independent checks:

| Relate result | Compared with |
|---|---|
| Cell averages | pandas |
| Cool-refuge traversal, shortest routes | breadth-first search |
| Radius counts | haversine |
| Cosine similarity | numpy (accepts true cosine or `(1 + cos) / 2`, and reports which one it got) |

Output: `/content/frankenstein_integrated_v7_report.json`.

**What was checked locally:** the notebook builds, all 83 code cells parse, the map JavaScript passes `node --check`, and the data code ran against live services with square stand-in cells. All five layers returned real data and 30 OSM facilities were found.
**Not run:** the notebook in Colab, real H3 hexagons, every Relate statement, the official `relate` CLI, the map in a browser, Part D. A first run may show failed checks, each with its error.

---

## Slide 18. Lessons about Relate 1.1.0 found in the wider repo

The repo has more than 40 entries. These traps came up repeatedly and apply here.

| Trap | What to do |
|---|---|
| The cosine vector index and `vector.similarity.cosine` return `(1 + cos) / 2`. Orthogonal vectors score 0.5. | Recover cosine with `2 * score - 1`. Not changed in Relate 1.2.0. |
| `queryNodes(k)` spends one slot on the probe, so you get `k - 1` rows. | Ask for `k + 1`, and exclude the probe itself. |
| A filtered similarity query cannot use the ANN index. | Use both paths and test both. |
| Storage cost: about 56 bytes per vector dimension per node, about 73 bytes per relationship property (measured per store). | Budget the file in bytes before building. |
| Relate's on-disk layout is not byte-deterministic. Element ids are insertion-ordered. | Claim identity by business key, never by hash or `elementId()`. |
| No built-in graph algorithms in 1.1.0. | Run networkx or numpy and write results back with the algorithm, library and version. |
| Reduce embeddings with TruncatedSVD, not PCA, if you publish cosines. | PCA centring distorts values and ranking checks cannot see it. |

---

## Slide 19. Wider context: the repository

```mermaid
flowchart TB
    Repo[tasktest06-star/neo4j_relate_hackathon]
    Repo --> K[Knowledge graph entries<br/>11 renewable-energy projects]
    Repo --> TS[Graph data science on<br/>long time series, 5 entries]
    Repo --> CV[Computer vision entries]
    CV --> CV1[Images connected to knowledge<br/>7 + 3 in progress]
    CV --> CV2[Vision for sustainability<br/>5 entries]
    CV --> CV3[Classification is one hop<br/>graph is the rest, 5 entries]
    Repo --> VLM[VLM scene descriptions as<br/>time series, 5 entries]
    Repo --> CI[Continuous ingest and insights<br/>1 entry]
    VLM --> D[drone urban patrol<br/>patrolgraph]
    Repo --> KA[Karlsruhe HVI v7 notebook<br/>this deck]
    D -.Part D re-test.-> KA
```

The drone-patrol entry (`patrolgraph`) is a sibling: 42 UAVid flights, a Markov scene-state graph, a rule corpus and 44 named Cypher tools in one 15.3 MB store. The Karlsruhe notebook can optionally re-test it in Part D.

Common thread: **every entry reports a result that went against it.** That is part of the story.

---

## Slide 20. Honest limits

- Drone surveys, the hidden truth they are scored against, and timestamps are **simulated**.
- Health-drone effects, costs, range, speed and "fire stations as drone bases" are **assumptions**.
- Surface temperature is one Landsat morning snapshot, not the air temperature people feel.
- Tropical nights is one city-wide number (4 in 2022).
- The social layer is a census stand-in, not the CDC/ATSDR SVI.
- WorldCover gives class shares, not canopy density or sealing percentages.
- Outer forested hexagons often lack a census cell with at least 50 residents and get the median.
- The existing Karlsruhe UAV data (TBBR) is cold-season and covers a few blocks.
- The relevant Copernicus layers (HRL Tree Cover Density and Imperviousness) returned HTTP 503 during development and were not used.

---

## Slide 21. What a judge can do in five minutes

1. Open `frankenstein_hvi_integrated_drone_v7_karlsruhe.ipynb` in Colab, CPU runtime.
2. Optional: set `RUN_PATROL_E2E = False` to skip Part D (it needs a `GITHUB_TOKEN` Colab secret if the repo is private).
3. Runtime > Run all. Expect a few extra minutes on first run for downloads.
4. Read the final report: three verdicts and per-stage PASS or FAIL.
5. Open the 3D map. Pick a role in **Acting as**, request drone data, then deploy health drones.
6. Query the stores directly:

```bash
relate --database /content/frankenstein_programme.rl --read-only \
  "MATCH (h:Hexagon) RETURN h.status AS status, count(*) AS n ORDER BY n DESC"
```

Network access needed: `pypi.org`, `planetarycomputer.microsoft.com`, `archive-api.open-meteo.com`, `services2.arcgis.com`, `overpass-api.de`, `zenodo.org` (and `github.com` for Part D).

---

## Slide 22. Next steps

- Fly a **summer** thermal survey over Karlsruhe, which removes the biggest limitation.
- Swap in Copernicus HRL layers when the service is up.
- Add a vector index over hexagon feature vectors ("find hexagons that behave like this one").
- Diffuse HVI over the `NEIGHBOR` graph.
- Replace the rule-based dispatcher with a language-model agent that calls the same permissioned tools.
- Keep a persistent store outside `/content` so the programme history survives sessions.

---

## Slide 23. Takeaways

1. **Connected data answers "where first, and why."** Hexagons, drones, facilities, roles and judgments are one graph.
2. **One Relate file replaced a server.** It holds the map, the programme and the memory, and a copy of it is a handoff.
3. **Throw-away graphs make what-ifs safe.** `:memory:` scenarios leave no trace.
4. **Trust is stored as edges.** Confidence on `JUDGED` turns uncertainty into a to-do list.
5. **Honest checks matter.** Every Relate result is compared with an independent calculation, and the limits are stated.

---

## Appendix A. Files

| File | Role |
|---|---|
| `frankenstein_hvi_integrated_drone_v7_karlsruhe.ipynb` | The notebook (83 cells) |
| `make_integrated_notebook_v7.py` | Builds v7 from v6 |
| `karlsruhe_data_src.py` | Data download and hexagon scoring |
| `drone_model_src.py`, `logistics_src.py` | Drone model, facility logistics |
| `ui_patches.py`, `ui_patches_v6.py` | Map patches |
| `why-karlsruhe.md` | Why Karlsruhe |
| `readme_v7.md` | Full technical README |
| `setup-instructions.md`, `colab-setup.md` | Setup |

## Appendix B. Links

- Relate: https://github.com/relatedb/relate
- Relate Ideas: https://github.com/jexp/relate-ideas
- Docs: https://relatedb.ai
- Project repo: https://github.com/tasktest06-star/neo4j_relate_hackathon (private, 404 without credentials)
- Related guides in this folder: `relate-guide.md`, `relate-ideas-summary.md`, `db-setup.md`, `neo4j_to_relate.ipynb`
