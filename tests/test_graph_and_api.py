import pytest

from frankenstein_hvi import checks, config, render


def test_graph_checks_pass(programme, tmp_path):
    pytest.importorskip("relate")
    from frankenstein_hvi import graph
    store = tmp_path / "prog.rl"
    db = graph.connect(str(store))
    graph.build(db, programme)
    res = checks.Results(echo=False)
    checks.graph_checks(db, programme, res)
    del db
    import gc
    gc.collect()
    checks.handoff_check(store, programme, res)
    failed = [r for r in res.items if not r["ok"]]
    assert not failed, failed


def test_render_embeds_payload(programme):
    if not config.TEMPLATE_PATH.exists():
        pytest.skip("run scripts/extract_template.py first")
    html = render.render_html(programme)
    assert "__DATA_PAYLOAD__" not in html
    assert programme["key"] in html and "requestDroneDataTopRegions" in html


def test_api_endpoints(data_dir):
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    import app as app_module
    app_module.programme.cache_clear()
    app_module._graph.update({"db": None, "error": None, "notes": None})
    c = TestClient(app_module.app)
    assert c.get("/api/health").json()["hexagons"] == 121
    top = c.get("/api/score", params={"exposure": 1, "sensitivity": 0, "adaptive": 0, "top": 5}).json()
    assert len(top) == 5 and top[0]["rank"] == 1
    assert c.get("/api/score", params={"exposure": 0, "sensitivity": 0, "adaptive": 0}).status_code == 400
    h = top[0]["h3"]
    assert c.get(f"/api/hexagons/{h}").json()["h3"] == h
    assert c.get("/api/hexagons/nope").status_code == 404
    try:
        import relate  # noqa: F401
    except ImportError:
        assert c.get("/api/graph/counts").status_code == 503
        return
    counts = c.get("/api/graph/counts").json()
    assert counts["counts"]["Hexagon"] == 121
    assert c.get("/api/graph/can", params={"agent": "dispatcher-bot", "action": "deploy_health"}).json()["allowed"] is False
    assert c.get("/api/graph/memory/before").json()[0]["title"] == "health drones deployed"
    assert len(c.get("/api/graph/ledger/low-confidence").json()) == 121 - 15
    assert c.get("/api/what-if/social", params={"drones": 3}).json()["hexagons"] == 10
