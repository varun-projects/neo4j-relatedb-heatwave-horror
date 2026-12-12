"""Run the drone-programme scenario and assemble `programme.json`, the one file the API and the map read.

Pure numpy: geometry (centres, polygons, neighbours) is passed in, so this module does not need h3."""
import json
from pathlib import Path

from . import config, drone_model as dm, logistics


def simulate(cells, geometry, facilities, sigma_noise, noise_source, provenance, bbox,
             weights=config.WEIGHTS, n_request=config.N_REQUEST, n_deploy=config.N_DEPLOY):
    """cells: vault cells. geometry: (ll, polygons, neighbours) dicts keyed by h3."""
    ll, poly, nbr = geometry
    payload, surveys = {}, {}
    for c in cells:
        prog, _truth, sv = dm.programme_for_cell(c, sigma_noise)
        payload[c["h3"]] = prog
        surveys[c["h3"]] = sv
    for h, v in logistics.logistics_for(ll, facilities).items():
        payload[h]["logistics"] = v
    tbbr = [h for h, (la, lo) in ll.items()
            if float(logistics.haversine_m(la, lo, *config.TBBR_CENTRE)) <= config.TBBR_RADIUS_M]
    for h in tbbr:
        payload[h]["existing_uav"] = config.TBBR_INFO

    requested = dm.top_regions(cells, n_request, weights)
    deployed = requested[:n_deploy]
    status = {c["h3"]: "none" for c in cells}
    for h in requested:
        status[h] = "surveyed"
    for h in deployed:
        status[h] = "deployed"

    hexagons = []
    for c in cells:
        h = c["h3"]
        row = {"h3": h, "lat": round(ll[h][0], 6), "lng": round(ll[h][1], 6), "polygon": poly[h],
               "neighbours": nbr[h], "scores": c["scores"], "metrics": c.get("metrics", {}),
               "status": status[h], "programme": payload[h]}
        if h in requested:
            sv = surveys[h]
            row["survey_samples"] = {"temps": [round(float(x), 4) for x in sv["temps"]],
                                     "rh": [round(float(x), 4) for x in sv["rh"]],
                                     "dew": [round(float(x), 4) for x in sv["dew"]]}
        hexagons.append(row)
    return {
        "version": 1, "city": config.CITY_SLUG, "label": config.CITY_LABEL, "res": config.HEX_RES,
        "key": config.DATASET_KEY, "bbox": list(bbox), "weights": list(weights),
        "n_request": n_request, "n_deploy": n_deploy,
        "sigma_noise": sigma_noise, "noise_source": noise_source,
        "requested": requested, "deployed": deployed, "tbbr_hexagons": tbbr,
        "facilities": facilities, "provenance": provenance, "hexagons": hexagons,
    }


def write(programme, data_dir: Path):
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "programme.json"
    path.write_text(json.dumps(programme, separators=(",", ":")), encoding="utf-8")
    return path


def load(data_dir: Path):
    return json.loads((data_dir / "programme.json").read_text(encoding="utf-8"))


def vault_cells(programme):
    """Back to the plain cell format used by the drone model and scorer."""
    return [{"h3": h["h3"], "scores": h["scores"], "metrics": h["metrics"]} for h in programme["hexagons"]]
