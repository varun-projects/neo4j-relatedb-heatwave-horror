"""The programme graph in Relate DB: build it from programme.json and query it.

Graph model (labels -> relationships):
  Hexagon -[:NEIGHBOR]- Hexagon            Mission -[:COVERS]-> Hexagon (survey)   Mission -[:SERVES {drones, coverage}]-> Hexagon (health)
  DroneSample -[:IN_HEX]-> Hexagon         Facility {location: point}
  Agent -[:HAS_ROLE]-> Role -[:MAY]-> Action <-[:REQUIRES]- Tool
  Episode -[:ABOUT]-> Hexagon              Fact -[:ABOUT]-> Hexagon
  ModelCall -[:JUDGED {confidence}]-> Fact Agent -[:MADE]-> ModelCall -[:CHOSE {rank}]-> Hexagon
  Session -[:INCLUDES]-> Episode

Relate connections are thread-affine: use one connection per thread (the API keeps it on the event-loop thread).
"""
import json

from . import config, drone_model as dm


# ------------------------------------------------------------------------------ small helpers
def connect(path=":memory:"):
    import relate
    return relate.connect(path)


def run(db, q, params=None):
    return list(db.execute(q, params or {}))


def rows(db, q, params=None, cols=()):
    return [{c: r[c] for c in cols} for r in run(db, q, params)]


def scalar(db, q, params=None, col="c"):
    return rows(db, q, params, [col])[0][col]


def chunks(lst, n=500):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


# ------------------------------------------------------------------------------ build
def _mean_conf(programme, state):
    vals = []
    for h in programme["hexagons"]:
        cell = {"h3": h["h3"], "scores": h["scores"]}
        vals.append(dm.effective_scores(cell, h["programme"], state[h["h3"]])[1])
    return sum(vals) / len(vals)


def build(db, programme):
    """Write the whole programme into an empty Relate database. Returns notes about optional steps."""
    notes = {}
    hexes = programme["hexagons"]
    status = {h["h3"]: h["status"] for h in hexes}
    for stmt in ["CREATE CONSTRAINT hex_id FOR (h:Hexagon) REQUIRE h.id IS UNIQUE",
                 "CREATE CONSTRAINT mission_id FOR (m:Mission) REQUIRE m.id IS UNIQUE",
                 "CREATE CONSTRAINT dsample_id FOR (s:DroneSample) REQUIRE s.id IS UNIQUE"]:
        try:
            run(db, stmt)
        except Exception as e:
            notes.setdefault("constraints_skipped", []).append(type(e).__name__)

    rows_ = [{"id": h["h3"], "city": programme["key"], "exp": float(h["scores"]["exposure"]),
              "sens": float(h["scores"]["sensitivity"]), "adap": float(h["scores"]["adaptive_deficit"]),
              "status": h["status"], "lat": float(h["lat"]), "lng": float(h["lng"])} for h in hexes]
    for part in chunks(rows_):
        run(db, """UNWIND $rows AS r CREATE (:Hexagon {id: r.id, city: r.city, exposure_model: r.exp, sensitivity_model: r.sens,
                   adaptive_model: r.adap, status: r.status, lat: r.lat, lng: r.lng,
                   location: point({latitude: r.lat, longitude: r.lng})})""", {"rows": part})
    pairs = sorted({(a, b) for h in hexes for a, b in [(h["h3"], n) for n in h["neighbours"]] if a < b})
    for part in chunks([{"a": a, "b": b} for a, b in pairs], 1000):
        run(db, "UNWIND $rows AS r MATCH (a:Hexagon {id: r.a}), (b:Hexagon {id: r.b}) CREATE (a)-[:NEIGHBOR]->(b)", {"rows": part})

    # missions, drone samples, measured exposure computed inside Relate
    run(db, "CREATE (:Mission {id: 'M-SURVEY-1', kind: 'survey', requested_by: 'City Officials'}), "
            "(:Mission {id: 'M-HEALTH-1', kind: 'health', requested_by: 'City Officials'})")
    run(db, "UNWIND $ids AS id MATCH (m:Mission {id: 'M-SURVEY-1'}), (h:Hexagon {id: id}) CREATE (m)-[:COVERS]->(h)",
        {"ids": programme["requested"]})
    samples = []
    for h in hexes:
        s = h.get("survey_samples")
        if s:
            for i, (t, r_, d) in enumerate(zip(s["temps"], s["rh"], s["dew"])):
                samples.append({"id": f"{h['h3']}:{i}", "hex": h["h3"], "temp": float(t), "rh": float(r_), "dew": float(d)})
    for part in chunks(samples):
        run(db, "UNWIND $rows AS r MATCH (h:Hexagon {id: r.hex}) "
                "CREATE (:DroneSample {id: r.id, temp: r.temp, rh: r.rh, dew: r.dew})-[:IN_HEX]->(h)", {"rows": part})
    run(db, f"""MATCH (h:Hexagon)<-[:IN_HEX]-(s:DroneSample)
               WITH h, avg(s.temp) AS t, max(s.temp) AS tmax, avg(s.rh) AS rh, count(s) AS n
               SET h.exposure_meas = (t - {dm.TEMP_BASE_C}) / {dm.TEMP_RANGE_C}, h.peak_temp = tmax, h.mean_rh = rh,
                   h.n_samples = n, h.surveyed = true""")
    run(db, "MATCH (h:Hexagon) WHERE h.surveyed IS NULL SET h.surveyed = false")
    cov = dm.coverage_for(dm.N_DRONES_PER_HEX)
    run(db, "UNWIND $ids AS id MATCH (m:Mission {id: 'M-HEALTH-1'}), (h:Hexagon {id: id}) "
            "CREATE (m)-[:SERVES {drones: $n, coverage: $cov}]->(h)",
        {"ids": programme["deployed"], "n": dm.N_DRONES_PER_HEX, "cov": cov})

    # facilities with point locations
    fac = [{"id": f["id"], "kind": f["kind"], "name": f["name"], "h3": f["h3"], "lat": float(f["lat"]), "lng": float(f["lng"])}
           for f in programme["facilities"]]
    run(db, "UNWIND $rows AS r CREATE (:Facility {id: r.id, kind: r.kind, name: r.name, hex: r.h3, "
            "location: point({latitude: r.lat, longitude: r.lng})})", {"rows": fac})
    try:
        run(db, "CREATE POINT INDEX facility_loc FOR (f:Facility) ON (f.location)")
        notes["point_index"] = "created"
    except Exception as e:
        notes["point_index"] = f"not created ({type(e).__name__}); queries still work without it"

    # crew org chart and tools as a graph
    run(db, "UNWIND $rows AS r CREATE (:Role {id: r})", {"rows": sorted(config.ROLES)})
    run(db, "UNWIND $rows AS r CREATE (:Action {id: r})", {"rows": config.ACTIONS})
    run(db, "UNWIND $rows AS r MATCH (ro:Role {id: r.role}), (ac:Action {id: r.action}) CREATE (ro)-[:MAY]->(ac)",
        {"rows": [{"role": r, "action": a} for r, acts in config.ROLES.items() for a in acts]})
    run(db, "UNWIND $rows AS r CREATE (:Agent {id: r})", {"rows": sorted(config.AGENTS)})
    run(db, "UNWIND $rows AS r MATCH (ag:Agent {id: r.agent}), (ro:Role {id: r.role}) CREATE (ag)-[:HAS_ROLE]->(ro)",
        {"rows": [{"agent": a, "role": r} for a, r in config.AGENTS.items()]})
    run(db, "UNWIND $rows AS r CREATE (:Tool {id: r.id, description: r.d})",
        {"rows": [{"id": k, "d": v[0]} for k, v in config.TOOL_DEFS.items()]})
    run(db, "UNWIND $rows AS r MATCH (t:Tool {id: r.id}), (a:Action {id: r.a}) CREATE (t)-[:REQUIRES]->(a)",
        {"rows": [{"id": k, "a": v[1]} for k, v in config.TOOL_DEFS.items()]})

    # agent memory: episodes, facts, model calls and the judgment ledger
    t0 = config.T0
    ids = sorted(status)
    surveyed_only = {h: ("surveyed" if s == "deployed" else s) for h, s in status.items()}
    episodes = [
        {"id": "E1", "title": "modelled baseline loaded", "at": t0, "hexes": ids, "conf": _mean_conf(programme, {h: "none" for h in ids}),
         "summary": "Hexagon scores loaded from the Karlsruhe dataset; no drone data yet."},
        {"id": "E2", "title": "drone survey requested", "at": t0 + 3600, "hexes": sorted(programme["requested"]),
         "conf": _mean_conf(programme, surveyed_only),
         "summary": f"City officials requested drone data for the top {len(programme['requested'])} regions."},
        {"id": "E3", "title": "health drones deployed", "at": t0 + 7200, "hexes": sorted(programme["deployed"]),
         "conf": _mean_conf(programme, status),
         "summary": f"Health drones deployed to {len(programme['deployed'])} surveyed hexagons."},
        {"id": "E4", "title": "deployment review", "at": t0 + 10800, "hexes": sorted(programme["deployed"]),
         "conf": _mean_conf(programme, status), "summary": "Review of the deployed hexagons and the data gaps left."},
    ]
    run(db, "UNWIND $rows AS r CREATE (:Episode {id: r.id, title: r.title, at: r.at, summary: r.summary, mean_confidence: r.conf})",
        {"rows": [{k: e[k] for k in ("id", "title", "at", "summary", "conf")} for e in episodes]})
    for e in episodes:
        for part in chunks(e["hexes"]):
            run(db, "UNWIND $ids AS id MATCH (e:Episode {id: $e}), (h:Hexagon {id: id}) CREATE (e)-[:ABOUT]->(h)",
                {"e": e["id"], "ids": part})
    facts = []
    for h in hexes:
        cell = {"h3": h["h3"], "scores": h["scores"]}
        eff, conf = dm.effective_scores(cell, h["programme"], h["status"])
        call = {"none": "M0", "surveyed": "M1", "deployed": "M2"}[h["status"]]
        facts.append({"id": f"F:{h['h3']}", "hex": h["h3"], "text": f"exposure of {h['h3']} is {eff['exposure']:.3f} ({h['status']})",
                      "value": eff["exposure"], "at": {"M0": t0, "M1": t0 + 3600, "M2": t0 + 7200}[call], "call": call,
                      "conf": conf, "base": h["programme"]["base_confidence"]})
    for part in chunks(facts):
        run(db, "UNWIND $rows AS r CREATE (:Fact {id: r.id, hex: r.hex, kind: 'exposure', text: r.text, value: r.value, at: r.at})",
            {"rows": part})
        run(db, "UNWIND $rows AS r MATCH (f:Fact {id: r.id}), (h:Hexagon {id: r.hex}) CREATE (f)-[:ABOUT]->(h)", {"rows": part})
    run(db, """CREATE (:ModelCall {id: 'M0', engine: 'dataset (modelled layers)', at: $t0}),
                      (:ModelCall {id: 'M1', engine: 'simulated drone survey', at: $t1}),
                      (:ModelCall {id: 'M2', engine: 'simulated health-drone outreach', at: $t2}),
                      (:ModelCall {id: 'M3', engine: 'rule-based dispatcher policy (not an LLM)', at: $t1})""",
        {"t0": t0, "t1": t0 + 3600, "t2": t0 + 7200})
    for part in chunks(facts):
        run(db, "UNWIND $rows AS r MATCH (m:ModelCall {id: r.call}), (f:Fact {id: r.id}) CREATE (m)-[:JUDGED {confidence: r.conf}]->(f)",
            {"rows": part})
        base = [f for f in part if f["call"] != "M0"]
        if base:
            run(db, "UNWIND $rows AS r MATCH (m:ModelCall {id: 'M0'}), (f:Fact {id: r.id}) CREATE (m)-[:JUDGED {confidence: r.base}]->(f)",
                {"rows": base})
    run(db, "MATCH (m:ModelCall {id: 'M3'}), (a:Agent {id: 'dispatcher-bot'}) CREATE (a)-[:MADE]->(m)")
    run(db, "UNWIND $rows AS r MATCH (m:ModelCall {id: 'M3'}), (h:Hexagon {id: r.id}) CREATE (m)-[:CHOSE {rank: r.rank}]->(h)",
        {"rows": [{"id": h, "rank": i + 1} for i, h in enumerate(programme["requested"])]})

    # session: the handoff object
    pending = sorted(h for h, s in status.items() if s == "surveyed")
    todo = {"deploy_health_to": pending, "low_confidence_facts": sum(1 for s in status.values() if s == "none")}
    run(db, "CREATE (:Session {id: 'S-KARLSRUHE-1', purpose: 'drone programme: survey the top regions, then deploy health drones', "
            "created_at: $t, next_actions: $na})", {"t": t0 + 10800, "na": json.dumps(todo)})
    run(db, "MATCH (s:Session {id: 'S-KARLSRUHE-1'}), (e:Episode) CREATE (s)-[:INCLUDES]->(e)")
    notes["episodes"] = len(episodes)
    notes["facts"] = len(facts)
    return notes


# ------------------------------------------------------------------------------ queries
def counts(db):
    out = {}
    for label in ("Hexagon", "Mission", "DroneSample", "Facility", "Role", "Action", "Agent", "Tool", "Episode", "Fact", "ModelCall", "Session"):
        out[label] = scalar(db, f"MATCH (n:{label}) RETURN count(n) AS c")
    out["NEIGHBOR"] = scalar(db, "MATCH ()-[r:NEIGHBOR]->() RETURN count(r) AS c")
    return out


def status_counts(db):
    return {r["s"]: r["n"] for r in rows(db, "MATCH (h:Hexagon) RETURN h.status AS s, count(h) AS n", cols=["s", "n"])}


def measured_exposure(db):
    return {r["id"]: r["m"] for r in rows(db, "MATCH (h:Hexagon) WHERE h.surveyed RETURN h.id AS id, h.exposure_meas AS m",
                                          cols=["id", "m"])}


def post_social(db, effect=dm.SOCIAL_EFFECT):
    return {r["id"]: r["s"] for r in rows(db, """MATCH (:Mission {kind: 'health'})-[r:SERVES]->(h:Hexagon)
                                              RETURN h.id AS id, h.sensitivity_model * (1 - $eff * r.coverage) AS s""",
                                          {"eff": effect}, ["id", "s"])}


def next_to_survey(db, threshold, limit=10):
    """Unsurveyed neighbours of hot surveyed hexagons, most hot neighbours first."""
    return rows(db, """MATCH (a:Hexagon)-[:NEIGHBOR]-(b:Hexagon)
                       WHERE a.surveyed AND a.exposure_meas >= $t AND NOT b.surveyed
                       RETURN b.id AS id, count(DISTINCT a) AS hot ORDER BY hot DESC, id LIMIT $k""",
                {"t": threshold, "k": limit}, ["id", "hot"])


def permissions_matrix(db):
    out = {}
    for r in rows(db, "MATCH (r:Role) OPTIONAL MATCH (r)-[:MAY]->(a:Action) RETURN r.id AS role, collect(a.id) AS actions",
                  cols=["role", "actions"]):
        acts = set(r["actions"] or [])
        out[r["role"]] = {a: (a in acts) for a in config.ACTIONS}
    return out


def can_agent(db, agent, action):
    return scalar(db, "MATCH (:Agent {id: $a})-[:HAS_ROLE]->(:Role)-[:MAY]->(x:Action {id: $x}) RETURN count(x) AS c",
                  {"a": agent, "x": action}) > 0


def tools_for(db, agent):
    return [r["t"] for r in rows(db, """MATCH (:Agent {id: $a})-[:HAS_ROLE]->(:Role)-[:MAY]->(:Action)<-[:REQUIRES]-(t:Tool)
                                       RETURN DISTINCT t.id AS t ORDER BY t""", {"a": agent}, ["t"])]


def episodes_before(db, title="deployment review"):
    return rows(db, """MATCH (m:Episode {title: $title})
                       MATCH (e:Episode)-[:ABOUT]->(topic)<-[:ABOUT]-(m)
                       WHERE e.at < m.at
                       RETURN DISTINCT e.title AS title, e.at AS at, e.summary AS summary ORDER BY at DESC""",
                {"title": title}, ["title", "at", "summary"])


def low_confidence_facts(db, threshold=0.6):
    return rows(db, """MATCH (f:Fact)<-[j:JUDGED]-(:ModelCall)
                       WITH f, max(j.confidence) AS best
                       WHERE best < $t
                       RETURN f.hex AS hex, best ORDER BY hex""", {"t": threshold}, ["hex", "best"])


def nearest_base_distances(db):
    return {r["id"]: r["d"] for r in rows(db, """MATCH (h:Hexagon), (b:Facility {kind: 'drone_base'})
                                              WITH h, min(point.distance(h.location, b.location)) AS d
                                              RETURN h.id AS id, d""", cols=["id", "d"])}


def facilities_within(db, lat, lng, radius_m):
    return rows(db, """MATCH (f:Facility) WHERE point.distance(f.location, point({latitude: $lat, longitude: $lng})) < $r
                       RETURN f.id AS id, f.kind AS kind, f.name AS name ORDER BY id""",
                {"lat": lat, "lng": lng, "r": radius_m}, ["id", "kind", "name"])


def route_hops(db, a, b):
    return scalar(db, "MATCH p = shortestPath((a:Hexagon {id: $a})-[:NEIGHBOR*]-(b:Hexagon {id: $b})) RETURN length(p) AS c",
                  {"a": a, "b": b})


def next_hop(db, hex_id):
    """The only movement primitive the route planner may call: real neighbours only."""
    return rows(db, """MATCH (a:Hexagon {id: $id})-[:NEIGHBOR]-(b:Hexagon)
                       RETURN b.id AS id, b.status AS status, b.exposure_model AS exp, b.sensitivity_model AS sens,
                              b.adaptive_model AS adap ORDER BY id""", {"id": hex_id}, ["id", "status", "exp", "sens", "adap"])


def walk_route(db, start, max_steps=8):
    """Extend coverage from `start`: repeatedly step to the unsurveyed neighbour with the highest modelled HVI."""
    route, seen = [start], {start}
    for _ in range(max_steps):
        cands = [n for n in next_hop(db, route[-1]) if n["id"] not in seen and n["status"] == "none"]
        if not cands:
            break
        nxt = max(cands, key=lambda n: (0.34 * n["exp"] + 0.33 * n["sens"] + 0.33 * n["adap"], n["id"]))
        route.append(nxt["id"])
        seen.add(nxt["id"])
    return route


def session(db):
    r = rows(db, "MATCH (s:Session) RETURN s.id AS id, s.purpose AS purpose, s.next_actions AS na", cols=["id", "purpose", "na"])
    if not r:
        return None
    return {"id": r[0]["id"], "purpose": r[0]["purpose"], "next_actions": json.loads(r[0]["na"])}


def sandbox_social(sensitivities, n_drones, effect=dm.SOCIAL_EFFECT):
    """Ephemeral what-if: one throw-away :memory: database per call."""
    sb = connect(":memory:")
    list(sb.execute("UNWIND $rows AS r CREATE (:H {sens: r})", {"rows": [float(s) for s in sensitivities]}))
    row = list(sb.execute("MATCH (h:H) RETURN avg(100 * (1 - h.sens * (1 - $eff * $cov))) AS social, count(h) AS n",
                          {"eff": effect, "cov": dm.coverage_for(n_drones)}))[0]
    out = (float(row["social"]), int(row["n"]))
    del sb
    return out
