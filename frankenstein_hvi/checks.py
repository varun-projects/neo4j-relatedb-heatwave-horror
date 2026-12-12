"""Pass/fail checks: did the drone data improve the information, did the scores improve after health drones,
and does the Relate graph agree with an independent Python computation?"""
import json
from collections import Counter, deque

import numpy as np

from . import config, drone_model as dm, graph, logistics
from .programme import vault_cells


class Results:
    def __init__(self, echo=True):
        self.items = []
        self.echo = echo

    def record(self, stage, name, ok, detail=""):
        self.items.append({"stage": stage, "name": name, "ok": bool(ok), "detail": str(detail)})
        if self.echo:
            print(("PASS " if ok else "FAIL ") + f"[{stage}] {name}" + (f"  -> {detail}" if detail else ""))

    def safe(self, stage, name, fn):
        """Run a check that may raise (for example a Relate statement). An exception becomes a FAIL, not a crash."""
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, f"{type(e).__name__}: {str(e)[:220]}"
        self.record(stage, name, ok, detail)

    def summary(self):
        by = {}
        for r in self.items:
            p, t = by.get(r["stage"], (0, 0))
            by[r["stage"]] = (p + r["ok"], t + 1)
        return {"passed": sum(r["ok"] for r in self.items), "total": len(self.items),
                "by_stage": {k: {"passed": p, "total": t} for k, (p, t) in by.items()},
                "data_improved": all(r["ok"] for r in self.items if r["stage"] == "data"),
                "scores_improved": all(r["ok"] for r in self.items if r["stage"] == "outcome"),
                "graph_agrees": all(r["ok"] for r in self.items if r["stage"] in ("relate", "physical", "agent", "memory", "cursor", "sandbox", "handoff"))}

    def to_json(self, extra=None):
        return json.dumps({**(extra or {}), "summary": self.summary(), "results": self.items}, indent=2)


def _ctx(programme):
    cells = vault_cells(programme)
    byid = {c["h3"]: c for c in cells}
    payload = {h["h3"]: h["programme"] for h in programme["hexagons"]}
    status = {h["h3"]: h["status"] for h in programme["hexagons"]}
    return cells, byid, payload, status, programme["requested"], programme["deployed"]


# ------------------------------------------------------------------------------ information (stage "data")
def information_checks(programme, res: Results, reps=30):
    cells, byid, payload, status, req, dep = _ctx(programme)
    w = tuple(programme["weights"])
    truth = {h: dm.hidden_truth(byid[h]) for h in byid}

    def err(pill, use_survey):
        return np.array([abs((payload[h]["survey"][pill] if use_survey else byid[h]["scores"][pill]) - truth[h][pill]) for h in req])

    e_b, e_a = err("exposure", False), err("exposure", True)
    res.record("data", "exposure error against truth falls after the survey", e_a.mean() < e_b.mean(), f"{e_b.mean():.4f} -> {e_a.mean():.4f}")
    res.record("data", "exposure improves for at least 90% of surveyed hexagons", (e_a < e_b).mean() >= 0.9, f"{(e_a < e_b).mean():.0%}")
    a_b, a_a = err("adaptive_deficit", False), err("adaptive_deficit", True)
    res.record("data", "morphology error against truth falls after the survey", a_a.mean() < a_b.mean(), f"{a_b.mean():.4f} -> {a_a.mean():.4f}")
    s_b, s_a = err("sensitivity", False), err("sensitivity", True)
    res.record("data", "a survey leaves the social layer unchanged (drones cannot measure it)", np.allclose(s_b, s_a))

    def conf(h):
        return dm.effective_scores(byid[h], payload[h], status[h])[1]
    res.record("data", "confidence rises for surveyed hexagons", all(conf(h) > payload[h]["base_confidence"] for h in req))
    res.record("data", "confidence is unchanged for hexagons nobody surveyed",
               all(abs(conf(h) - payload[h]["base_confidence"]) < 1e-12 for h in status if status[h] == "none"))
    before = float(np.mean([payload[h]["base_confidence"] for h in status]))
    after = float(np.mean([conf(h) for h in status]))
    res.record("data", "map-wide mean confidence increases", after > before, f"{before:.3f} -> {after:.3f}")

    def rank_quality(rep):
        prog = {c["h3"]: dm.programme_for_cell(c, programme["sigma_noise"], rep=rep) for c in cells}
        t_rank = dm.top_regions([{"h3": h, "scores": prog[h][1]} for h in prog], len(cells), w)
        b_rank = dm.top_regions(cells, len(cells), w)
        chosen = set(dm.top_regions(cells, programme["n_request"], w))
        after_cells = [{"h3": c["h3"], "scores": {k: prog[c["h3"]][0]["survey"][k] for k in dm.PILLARS}} if c["h3"] in chosen else c
                       for c in cells]
        a_rank = dm.top_regions(after_cells, len(cells), w)
        k = programme["n_request"]
        return dm.precision_at_k(b_rank, t_rank, k), dm.precision_at_k(a_rank, t_rank, k), len(set(t_rank[:k]) - chosen)

    q = [rank_quality(r) for r in range(reps)]
    pb, pa, blind = (float(np.mean([x[i] for x in q])) for i in range(3))
    res.record("data", f"priority list agrees better with the truth after surveying the top regions (mean of {reps} draws)",
               pa > pb, f"precision@{programme['n_request']} {pb:.3f} -> {pa:.3f}; true top hexagons never surveyed: {blind:.1f}")
    return {"precision_before": pb, "precision_after": pa, "blind_spots": blind}


# ------------------------------------------------------------------------------ outcomes (stage "outcome")
def outcome_checks(programme, res: Results):
    cells, byid, payload, status, req, dep = _ctx(programme)
    w = tuple(programme["weights"])
    rows = []
    for h in dep:
        m = byid[h]["scores"]
        now = dm.effective_scores(byid[h], payload[h], "deployed")[0]
        sv = payload[h]["survey"]
        rows.append({"h3": h, "svi_model": m["sensitivity"], "svi_now": now["sensitivity"],
                     "adap_survey": sv["adaptive_deficit"], "adap_now": now["adaptive_deficit"],
                     "hvi_model": dm.hvi_of(m, w), "hvi_survey": dm.hvi_of(sv, w), "hvi_now": dm.hvi_of(now, w)})
    up = float(np.mean([dm.hvi_of(payload[h]["survey"], w) > dm.hvi_of(byid[h]["scores"], w) for h in req]))
    res.record("outcome", "social vulnerability falls in every deployed hexagon", all(r["svi_now"] < r["svi_model"] for r in rows))
    res.record("outcome", "social score (100 = best) rises in every deployed hexagon", all(r["svi_now"] < r["svi_model"] for r in rows),
               f"mean {np.mean([100 * (1 - r['svi_model']) for r in rows]):.1f} -> {np.mean([100 * (1 - r['svi_now']) for r in rows]):.1f}")
    res.record("outcome", "readiness deficit falls in every deployed hexagon versus its surveyed value",
               all(r["adap_now"] < r["adap_survey"] for r in rows))
    res.record("outcome", "HVI falls in every deployed hexagon versus its surveyed value", all(r["hvi_now"] < r["hvi_survey"] for r in rows),
               f"mean {np.mean([r['hvi_survey'] for r in rows]):.3f} -> {np.mean([r['hvi_now'] for r in rows]):.3f}; "
               f"the survey itself raised HVI in {up:.0%} of surveyed hexagons")
    res.record("outcome", "exposure after deployment equals the measured exposure (drones do not cool streets)",
               all(abs(payload[h]["post"]["exposure"] - payload[h]["survey"]["exposure"]) < 1e-12 for h in dep))
    rel = max((r["svi_model"] - r["svi_now"]) / r["svi_model"] for r in rows)
    res.record("outcome", "largest relative cut in social vulnerability stays within the assumed maximum",
               rel <= dm.SOCIAL_EFFECT + 1e-9, f"{rel:.3f} <= {dm.SOCIAL_EFFECT}")
    res.record("outcome", "hexagons nobody surveyed keep their modelled scores exactly",
               all(dm.effective_scores(byid[h], payload[h], "none")[0] == {k: byid[h]["scores"][k] for k in dm.PILLARS}
                   for h in status if status[h] == "none"))
    sweep = [float(np.mean([100 * (1 - byid[h]["scores"]["sensitivity"] * (1 - dm.SOCIAL_EFFECT * dm.coverage_for(n))) for h in dep]))
             for n in range(6)]
    d1 = np.diff(sweep)
    res.record("outcome", "more drones give a higher social score with diminishing returns", bool((d1 > 0).all() and (np.diff(d1) < 0).all()),
               " -> ".join(f"{x:.1f}" for x in sweep))
    return sweep


# ------------------------------------------------------------------------------ graph (stages relate, physical, agent, memory, cursor, sandbox)
def _bfs(nbr, src, dst=None, depth=None):
    seen = {src: 0}
    dq = deque([src])
    while dq:
        u = dq.popleft()
        if depth is not None and seen[u] == depth:
            continue
        for v in nbr[u]:
            if v not in seen:
                seen[v] = seen[u] + 1
                if v == dst:
                    return seen[v]
                dq.append(v)
    return seen if dst is None else None


def graph_checks(db, programme, res: Results, sweep=None):
    cells, byid, payload, status, req, dep = _ctx(programme)
    hexes = {h["h3"]: h for h in programme["hexagons"]}
    nbr = {h: set(v["neighbours"]) for h, v in hexes.items()}
    pairs = {(a, b) for a in nbr for b in nbr[a] if a < b}

    res.safe("relate", "Hexagon count equals dataset size", lambda: (graph.counts(db)["Hexagon"] == len(cells), len(cells)))
    res.safe("relate", "NEIGHBOR edges equal H3 ring-1 pairs", lambda: (graph.counts(db)["NEIGHBOR"] == len(pairs), len(pairs)))
    res.safe("relate", "DroneSample count equals surveyed hexagons x readings",
             lambda: (graph.counts(db)["DroneSample"] == len(req) * dm.SAMPLES_PER_HEX, len(req) * dm.SAMPLES_PER_HEX))

    def meas():
        got = graph.measured_exposure(db)
        want = {h: (float(np.mean(hexes[h]["survey_samples"]["temps"])) - dm.TEMP_BASE_C) / dm.TEMP_RANGE_C for h in req}
        return set(got) == set(want) and all(abs(got[h] - want[h]) < 1e-9 for h in want), f"{len(got)} hexagons"
    res.safe("relate", "exposure computed in Cypher from stored drone samples equals the Python value", meas)
    res.safe("relate", "status counts in the graph equal the scenario",
             lambda: (graph.status_counts(db) == dict(Counter(status.values())), graph.status_counts(db)))

    def post():
        got = graph.post_social(db)
        return set(got) == set(dep) and all(abs(got[h] - payload[h]["post"]["sensitivity"]) < 2e-4 for h in dep), f"{len(got)} hexagons"
    res.safe("relate", "post-deployment social vulnerability recomputed in Cypher equals the Python model", post)

    def nxt():
        meas_ = {h: (float(np.mean(hexes[h]["survey_samples"]["temps"])) - dm.TEMP_BASE_C) / dm.TEMP_RANGE_C for h in req}
        thr = float(np.median([payload[h]["survey"]["exposure"] for h in req]))
        got = graph.next_to_survey(db, thr)
        hot = Counter()
        for b in byid:
            if status[b] == "none":
                hot[b] = sum(1 for a in nbr[b] if status[a] != "none" and meas_[a] >= thr)
        want = sorted([(-n, b) for b, n in hot.items() if n > 0])[:10]
        return [(r["id"], r["hot"]) for r in got] == [(b, -n) for n, b in want] and len(got) > 0, f"top: {got[:3]}"
    res.safe("relate", "next-to-survey recommendation equals an independent Python computation and is non-empty", nxt)

    # physical world
    ll = {h: (v["lat"], v["lng"]) for h, v in hexes.items()}
    lg = {h: payload[h]["logistics"] for h in byid}
    bases = [f for f in programme["facilities"] if f["kind"] == "drone_base"]

    def nearest():
        got = graph.nearest_base_distances(db)
        worst = max(abs(got[h] - lg[h]["dist_m"]) / max(lg[h]["dist_m"], 1.0) for h in got if lg[h]["dist_m"] > 200)
        return len(got) == len(byid) and worst < 0.01, f"largest relative difference to haversine {worst:.4%}"
    res.safe("physical", "nearest drone base from point.distance matches haversine (within 1%)", nearest)

    def radius():
        top = dm.top_regions(cells, 1, tuple(programme["weights"]))[0]
        lat, lng = ll[top]
        ds = sorted((float(logistics.haversine_m(lat, lng, f["lat"], f["lng"])), f["id"]) for f in programme["facilities"])
        g, i = max((ds[k + 1][0] - ds[k][0], k) for k in range(len(ds) - 1))    # radius in the widest gap, robust to small model differences
        r = (ds[i][0] + ds[i + 1][0]) / 2.0
        want = sorted(x[1] for x in ds if x[0] < r)
        got = sorted(x["id"] for x in graph.facilities_within(db, lat, lng, r))
        return got == want, f"{len(got)} facilities within {r:.0f} m of the top hexagon"
    res.safe("physical", "facilities within a radius equal the numpy answer", radius)

    def route():
        base_hex = {f["id"]: f["h3"] for f in bases}
        bad = []
        for t in dep[:5]:
            src = base_hex[lg[t]["base"]]
            if src == t:
                continue
            want = _bfs(nbr, src, t)
            got = graph.route_hops(db, src, t)
            if got != want:
                bad.append((t, got, want))
        return not bad, "checked base-to-target routes" + (f"; mismatches {bad}" if bad else "")
    res.safe("physical", "shortestPath hop counts over NEIGHBOR equal breadth-first search", route)
    n_in = sum(lg[h]["in_range"] for h in byid)
    res.record("physical", "at least one hexagon is within drone-base range", n_in > 0,
               f"{n_in} of {len(byid)} hexagons, {sum(lg[h]['in_range'] for h in dep)} of {len(dep)} deployed hexagons "
               f"within {config.DRONE_RANGE_M:.0f} m (the map skips out-of-range deployments)")

    # org chart and tools
    res.safe("agent", "permission matrix queried from the graph equals the role definitions",
             lambda: ({r: sorted(a for a, v in m.items() if v) for r, m in graph.permissions_matrix(db).items()}
                      == {r: sorted(a) for r, a in config.ROLES.items()}, ""))
    res.safe("agent", "the dispatcher bot may request surveys but may not deploy health drones",
             lambda: (graph.can_agent(db, "dispatcher-bot", "request_survey") and not graph.can_agent(db, "dispatcher-bot", "deploy_health"), ""))
    res.safe("agent", "a resident may only view scores",
             lambda: ([a for a in config.ACTIONS if graph.can_agent(db, "public-portal", a)] == ["view_scores"], ""))
    res.safe("agent", "tools per agent (roles -> actions <- tools) equal the expectation",
             lambda: (all(graph.tools_for(db, ag) == sorted(k for k, v in config.TOOL_DEFS.items() if v[1] in config.ROLES[role])
                          for ag, role in config.AGENTS.items()), ""))

    # memory and ledger
    res.safe("memory", "what happened before the deployment review (temporal query over shared topics)",
             lambda: ([r["title"] for r in graph.episodes_before(db)] == ["health drones deployed", "drone survey requested", "modelled baseline loaded"], ""))

    def ledger():
        got = [r["hex"] for r in graph.low_confidence_facts(db)]
        want = sorted(h for h in byid if dm.effective_scores(byid[h], payload[h], status[h])[1] < 0.6)
        return got == want, f"{len(got)} facts rest only on low-confidence calls"
    res.safe("memory", "facts resting only on low-confidence calls equal the un-surveyed hexagons", ledger)

    # cursor
    def cursor():
        starts = sorted((h for h in req if any(status[n] == "none" for n in nbr[h])), key=lambda h: -payload[h]["survey"]["exposure"])
        route_ = graph.walk_route(db, starts[0])
        legal = all(b in nbr[a] for a, b in zip(route_, route_[1:]))
        fresh = all(status[h] == "none" for h in route_[1:])
        far = next(h for h in byid if h != route_[0] and h not in nbr[route_[0]])
        rejected = far not in {x["id"] for x in graph.next_hop(db, route_[0])}
        return len(route_) >= 2 and legal and fresh and rejected, f"{len(route_)} hexagons; invented hop rejected: {rejected}"
    res.safe("cursor", "the route planner moves only along real NEIGHBOR edges to unsurveyed hexagons", cursor)

    # sandbox
    def sandbox():
        sens = [byid[h]["scores"]["sensitivity"] for h in dep]
        before = graph.counts(db)["Hexagon"]
        got = [graph.sandbox_social(sens, n)[0] for n in range(6)]
        want = sweep or [float(np.mean([100 * (1 - s * (1 - dm.SOCIAL_EFFECT * dm.coverage_for(n))) for s in sens])) for n in range(6)]
        return all(abs(a - b) < 1e-6 for a, b in zip(got, want)) and graph.counts(db)["Hexagon"] == before, \
            f"6 sandboxes; social {got[0]:.1f} -> {got[-1]:.1f}"
    res.safe("sandbox", "six :memory: sandboxes reproduce the sweep and leave the programme store untouched", sandbox)


def handoff_check(path, programme, res: Results):
    """A second agent opens only the store file and recovers the pending work."""
    pending = sorted(h["h3"] for h in programme["hexagons"] if h["status"] == "surveyed")

    def go():
        second = graph.connect(str(path))
        try:
            s = graph.session(second)
            got = sorted(r["id"] for r in graph.rows(second, "MATCH (h:Hexagon {status: 'surveyed'}) RETURN h.id AS id", cols=["id"]))
            low = len(graph.low_confidence_facts(second))
        finally:
            del second
        return s is not None and got == pending == s["next_actions"]["deploy_health_to"] and low == s["next_actions"]["low_confidence_facts"], \
            f"{len(pending)} pending deployments, {low} weak facts"
    res.safe("handoff", "a second agent opening only the store file recovers the pending work and the weak data", go)
