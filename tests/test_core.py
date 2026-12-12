import math

import numpy as np
import pytest

from frankenstein_hvi import checks, dataset, drone_model as dm, logistics, scoring
from frankenstein_hvi.sources.zensus import zensus_cell_id


def test_scoring_ranks_and_normalises(programme):
    cells = [{"h3": h["h3"], "scores": h["scores"], "metrics": h["metrics"]} for h in programme["hexagons"]]
    a = scoring.score_cells(cells, 1, 1, 1)
    b = scoring.score_cells(cells, 34, 33, 33)
    assert [r["rank"] for r in a] == list(range(1, len(cells) + 1))
    assert a[0]["hvi"] >= a[-1]["hvi"]
    assert abs(sum([a[0]["exposure_pct"], a[0]["sensitivity_pct"], a[0]["adaptive_pct"]]) - 100) < 0.2
    assert [r["h3"] for r in b] == [r["h3"] for r in scoring.score_cells(cells, 0.34, 0.33, 0.33)]
    with pytest.raises(ValueError):
        scoring.score_cells(cells, 0, 0, 0)


def test_drone_model_is_deterministic_and_bounded():
    cell = {"h3": "x1", "scores": {"exposure": 0.7, "sensitivity": 0.6, "adaptive_deficit": 0.5}}
    p1, t1, _ = dm.programme_for_cell(cell)
    p2, t2, _ = dm.programme_for_cell(cell)
    assert p1 == p2 and t1 == t2
    assert dm.programme_for_cell(cell, rep=1)[1] != t1
    assert p1["post"]["exposure"] == p1["survey"]["exposure"]
    assert p1["post"]["sensitivity"] < cell["scores"]["sensitivity"]
    assert p1["survey"]["confidence"] > p1["base_confidence"]
    assert "summer_max_c" not in p1["survey"]["metrics"]          # drone air temperature never overwrites surface temperature
    assert abs(float(dm.dew_point_c(20, 50)) - 9.3) < 0.2
    assert 0 <= dm.svi_from_sensitivity(0.05) <= dm.svi_from_sensitivity(0.95) <= 100


def test_logistics_haversine_and_range():
    assert abs(float(logistics.haversine_m(49.0, 8.4, 49.0, 8.4)) - 0.0) < 1e-9
    d = float(logistics.haversine_m(49.0, 8.4, 49.009, 8.4))           # 0.009 deg latitude is about 1 km
    assert 990 < d < 1010
    fac = [{"id": "B0", "kind": "drone_base", "lat": 49.0, "lng": 8.4}, {"id": "C0", "kind": "clinic", "lat": 49.01, "lng": 8.4}]
    lg = logistics.logistics_for({"a": (49.0, 8.4), "b": (49.1, 8.4)}, fac, range_m=2500)
    assert lg["a"]["in_range"] and not lg["b"]["in_range"] and lg["a"]["base"] == "B0"


def test_zensus_grid_ids_match_the_service():
    # centroids and ids as returned by the Zensus 2022 1 km service (checked live during development)
    known = [(48.945594856366853, 8.4235700475553266, "CRS3035RES1000mN2871000E4205000"),
             (48.946351428540773, 8.47815085155962, "CRS3035RES1000mN2871000E4209000"),
             (48.952578804152864, 8.2868137688305286, "CRS3035RES1000mN2872000E4195000"),
             (48.953803864299282, 8.3686944806233239, "CRS3035RES1000mN2872000E4201000")]
    for lat, lng, cid in known:
        assert zensus_cell_id(lat, lng) == cid


def test_pct_scale_matches_ranking():
    x = np.array([3.0, 1.0, np.nan, 2.0, 2.0])
    s = dataset.pct_scale(x)
    assert s[1] < s[3] == s[4] < s[0]
    assert 0.05 <= s.min() and s.max() <= 0.95


def test_information_and_outcome_checks_pass(programme):
    res = checks.Results(echo=False)
    checks.information_checks(programme, res)
    checks.outcome_checks(programme, res)
    failed = [r for r in res.items if not r["ok"]]
    assert not failed, failed


def test_programme_json_has_no_hidden_truth(programme):
    import json
    text = json.dumps(programme)
    assert "truth" not in text
    assert len(programme["requested"]) == 15 and programme["deployed"] == programme["requested"][:10]
