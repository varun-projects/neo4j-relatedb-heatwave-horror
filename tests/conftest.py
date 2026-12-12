"""Offline fixtures: a fake 11 x 11 grid of 'hexagons' around Karlsruhe, so tests need neither h3 nor the network."""
import math

import pytest

from frankenstein_hvi import config, drone_model as dm, programme as prog_mod

N = 11
LAT_STEP, LNG_STEP = 0.0065, 0.0095


def _id(i, j):
    return f"r{i:02d}c{j:02d}"


def fake_cells():
    cells = []
    for i in range(N):
        for j in range(N):
            k = i * N + j
            lat = config.CENTRE_LAT + (i - N // 2) * LAT_STEP
            lng = config.CENTRE_LNG + (j - N // 2) * LNG_STEP
            dist = math.hypot(i - N // 2, j - N // 2) / N
            hval = abs(math.sin(k * 12.9898) * 43758.5453) % 1.0
            cells.append({"h3": _id(i, j), "lat": lat, "lng": lng,
                          "scores": {"exposure": round(min(0.95, max(0.05, 0.85 - dist + (hval - 0.5) * 0.2)), 4),
                                     "sensitivity": round(min(0.95, max(0.05, 0.3 + hval * 0.6)), 4),
                                     "adaptive_deficit": round(min(0.95, max(0.05, 0.8 - dist * 0.9)), 4)},
                          "metrics": {"summer_max_c": round(30 + 10 * (1 - dist), 1), "tropical_nights": 4,
                                      "svi_percentile": 50.0, "tree_canopy_pct": 20.0, "impervious_pct": 40.0}})
    return cells


def fake_geometry(cells):
    ll = {c["h3"]: (c["lat"], c["lng"]) for c in cells}
    poly = {c["h3"]: [[c["lng"] - 0.004, c["lat"] - 0.003], [c["lng"] + 0.004, c["lat"] - 0.003],
                      [c["lng"] + 0.004, c["lat"] + 0.003], [c["lng"] - 0.004, c["lat"] + 0.003]] for c in cells}
    nbr = {}
    for i in range(N):
        for j in range(N):
            nbr[_id(i, j)] = sorted(_id(i + a, j + b) for a in (-1, 0, 1) for b in (-1, 0, 1)
                                    if (a, b) != (0, 0) and 0 <= i + a < N and 0 <= j + b < N)
    return ll, poly, nbr


def fake_facilities(cells):
    pick = {"B00": _id(2, 2), "B01": _id(8, 8), "B02": _id(5, 5), "C03": _id(2, 8), "C04": _id(8, 2)}
    by = {c["h3"]: c for c in cells}
    return [{"id": k, "kind": "drone_base" if k.startswith("B") else "clinic", "name": f"test {k}", "h3": h,
             "lat": by[h]["lat"], "lng": by[h]["lng"]} for k, h in pick.items()]


@pytest.fixture(scope="session")
def programme():
    cells = fake_cells()
    vault = [{"h3": c["h3"], "scores": c["scores"], "metrics": c["metrics"]} for c in cells]
    return prog_mod.simulate(vault, fake_geometry(cells), fake_facilities(cells), dm.SIGMA_NOISE_DEFAULT, "default",
                             {"layers": {"lst": "test"}}, [8.33, 48.97, 8.47, 49.04])


@pytest.fixture()
def data_dir(tmp_path, programme, monkeypatch):
    prog_mod.write(programme, tmp_path)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    return tmp_path
