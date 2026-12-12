"""Build the Karlsruhe hexagon dataset from public data and read or write it in the v4 Dataset Vault format.

`build_karlsruhe()` needs the [build] extra and network access. `load_vault()` only needs the standard library."""
import gzip
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import config


def synthetic_layer(name, cells, ll):
    """Labelled stand-in used when a real layer cannot be downloaded."""
    out = np.zeros(len(cells))
    for i, c in enumerate(cells):
        lat, lng = ll[c]
        dist = math.hypot(lat - config.CENTRE_LAT, (lng - config.CENTRE_LNG) * 0.65) * 18.0
        r = int(hashlib.sha256(f"{c}|{name}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        out[i] = {"lst": 38.0 - 4.0 * dist + (r - 0.5) * 3.0, "tree": min(0.9, 0.08 + 0.12 * dist + (r - 0.5) * 0.1),
                  "built": max(0.02, 0.75 - 0.15 * dist + (r - 0.5) * 0.1), "sens": r}[name]
    return out


def pct_scale(x, lo=0.05, hi=0.95):
    """Percentile rank mapped to [lo, hi]; NaN becomes the median rank."""
    x = np.asarray(x, dtype=float)
    finite = np.isfinite(x)
    n = int(finite.sum())
    ranks = np.full(len(x), np.nan)
    if n:
        # average rank for ties, divided by n: the same as pandas Series.rank(pct=True)
        vals = x[finite]
        sorter = np.argsort(vals, kind="mergesort")
        sv = vals[sorter]
        r = np.empty(n)
        i = 0
        while i < n:
            j = i
            while j + 1 < n and sv[j + 1] == sv[i]:
                j += 1
            r[i:j + 1] = (i + j) / 2.0 + 1.0
            i = j + 1
        rr = np.empty(n)
        rr[sorter] = r
        ranks[finite] = rr / n
    ranks = np.where(np.isnan(ranks), np.nanmedian(ranks) if n else 0.5, ranks)
    return lo + (hi - lo) * ranks


def scores_from_layers(cells, lst, tree, built, sens, air):
    """Turn the raw layers into the v4 cell format: scores are 0..1, higher is worse."""
    lst_f = np.where(np.isfinite(lst), lst, np.nanmedian(lst))
    exposure = pct_scale(lst_f)
    sensitivity = pct_scale(np.where(np.isfinite(sens), sens, np.nanmedian(sens)))
    tree_f = np.where(np.isfinite(tree), tree, np.nanmedian(tree))
    built_f = np.where(np.isfinite(built), built, np.nanmedian(built))
    adaptive = np.clip(0.5 * np.minimum(built_f / config.BUILT_SAT, 1.0)
                       + 0.5 * (1.0 - np.minimum(tree_f / config.TREE_SAT, 1.0)), 0.05, 0.95)
    out = []
    for i, c in enumerate(cells):
        out.append({
            "h3": c,
            "scores": {"exposure": round(float(exposure[i]), 4), "sensitivity": round(float(sensitivity[i]), 4),
                       "adaptive_deficit": round(float(adaptive[i]), 4)},
            "metrics": {"summer_max_c": round(float(lst_f[i]), 1), "tropical_nights": int(air["tropical_nights"]),
                        "svi_percentile": round(float(sensitivity[i] - 0.05) / 0.9 * 100, 1),
                        "tree_canopy_pct": round(float(tree_f[i]) * 100, 1),
                        "impervious_pct": round(float(built_f[i]) * 100, 1)}})
    return out


DEFINITIONS = {
    "exposure": "percentile rank of the hexagon mean Landsat land surface temperature on one clear summer scene, scaled 0.05 to 0.95",
    "sensitivity": "composite percentile of Zensus 2022 1 km grid: share aged 65+, share under 18, low average rent (income proxy)",
    "adaptive_deficit": f"0.5 * min(built-up share / {config.BUILT_SAT}, 1) + 0.5 * (1 - min(tree-cover share / {config.TREE_SAT}, 1)), ESA WorldCover classes",
    "summer_max_c": "hexagon mean Landsat surface temperature in Celsius (a surface, not air, temperature)",
    "tropical_nights": "city-wide count of nights with minimum 2 m air temperature above 20 C in June to August (Open-Meteo reanalysis)",
    "tree_canopy_pct": "share of 10 m pixels classed tree cover (not a canopy density)",
    "impervious_pct": "share of 10 m pixels classed built-up (buildings and roads, not a sealing density)",
}


def build_karlsruhe(log=print):
    """Download every layer, fall back to a labelled synthetic stand-in for any layer that fails."""
    from . import hexgrid, rasters
    from .sources import landsat, weather, worldcover, zensus

    cells, ll, bbox = hexgrid.study_cells()
    n = len(cells)
    w, h = rasters.pixel_grid_size(bbox)
    t0 = time.time()
    hexidx = rasters.pixel_hex_index(cells, bbox, w, h)
    log(f"{n} hexagons, {w}x{h} pixel grid ({time.time() - t0:.1f}s)")
    status = {}

    def layer(name, real_fn, fallback_fn):
        try:
            val, info = real_fn()
            status[name] = f"real: {info}"
            return val
        except Exception as e:
            status[name] = f"SYNTHETIC FALLBACK: {type(e).__name__}: {str(e)[:160]}"
            log(f"  layer {name} failed, using a synthetic stand-in -> {status[name]}")
            return fallback_fn()

    lst = layer("lst", lambda: landsat.landsat_lst(cells, bbox, w, h, hexidx), lambda: synthetic_layer("lst", cells, ll))
    try:
        tree, built, wc_info = worldcover.worldcover_shares(cells, bbox, w, h, hexidx)
        status["tree"] = status["built"] = f"real: {wc_info}"
    except Exception as e:
        status["tree"] = status["built"] = f"SYNTHETIC FALLBACK: {type(e).__name__}: {str(e)[:160]}"
        log(f"  layers tree/built failed -> {status['tree']}")
        tree, built = synthetic_layer("tree", cells, ll), synthetic_layer("built", cells, ll)
    sens = layer("sensitivity", lambda: zensus.zensus_vulnerability(cells, ll, bbox), lambda: synthetic_layer("sens", cells, ll))
    try:
        air = weather.air_summary()
        status["air"] = f"real: Open-Meteo reanalysis grid {air['grid']}"
    except Exception as e:
        air = {"year": config.WEATHER_YEAR, "air_tmax_peak_c": None, "days_ge_30c": None, "tropical_nights": 0, "days": 0, "grid": None}
        status["air"] = f"SYNTHETIC FALLBACK (no air-temperature data): {type(e).__name__}"
    out = scores_from_layers(cells, lst, tree, built, sens, air)
    provenance = {"mode": "karlsruhe-public-data", "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "layers": status, "air": air, "definitions": DEFINITIONS}
    return out, provenance, bbox


def write_vault(cells, provenance, bbox, data_dir: Path):
    data_dir.mkdir(parents=True, exist_ok=True)
    bb = [round(x, 5) for x in bbox]
    payload = {"city": config.CITY_SLUG, "city_label": config.CITY_LABEL, "res": config.HEX_RES, "bbox": bb,
               "provenance": provenance, "cells": cells}
    path = data_dir / f"{config.CITY_SLUG}-r{config.HEX_RES}.json.gz"
    path.write_bytes(gzip.compress(json.dumps(payload).encode("utf-8")))
    now = provenance["generated_utc"]
    index = {"cities": {config.CITY_SLUG: {"slug": config.CITY_SLUG, "label": config.CITY_LABEL, "bbox": bb,
                                           "timezone": "Europe/Berlin", "resolutions": [config.HEX_RES],
                                           "cells": {str(config.HEX_RES): len(cells)}, "generated_utc": now}},
             "generated_utc": now}
    (data_dir / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    return path


def load_vault(data_dir: Path):
    path = data_dir / f"{config.CITY_SLUG}-r{config.HEX_RES}.json.gz"
    raw = json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
    return raw["cells"], raw.get("provenance", {}), raw["bbox"]
