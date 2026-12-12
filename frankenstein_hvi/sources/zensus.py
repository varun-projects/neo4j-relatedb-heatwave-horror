"""Zensus 2022 1 km census grid (German federal statistics) as a social-vulnerability stand-in."""
import math

import numpy as np

from .. import config, httpclient


def etrs89_laea(lat, lng):
    """ETRS89 / LAEA Europe (EPSG:3035) easting and northing in metres (ellipsoidal Lambert azimuthal equal-area)."""
    a, f = 6378137.0, 1 / 298.257222101
    e2 = 2 * f - f * f
    e = math.sqrt(e2)
    phi0, lam0, fe, fn = math.radians(52.0), math.radians(10.0), 4321000.0, 3210000.0

    def q(phi):
        s = math.sin(phi)
        return (1 - e2) * (s / (1 - e2 * s * s) - (1 / (2 * e)) * math.log((1 - e * s) / (1 + e * s)))

    qp, q0 = q(math.pi / 2), q(phi0)
    beta0 = math.asin(q0 / qp)
    rq = a * math.sqrt(qp / 2)
    d = a * (math.cos(phi0) / math.sqrt(1 - e2 * math.sin(phi0) ** 2)) / (rq * math.cos(beta0))
    phi, lam = math.radians(lat), math.radians(lng)
    beta = math.asin(q(phi) / qp)
    b = rq * math.sqrt(2 / (1 + math.sin(beta0) * math.sin(beta) + math.cos(beta0) * math.cos(beta) * math.cos(lam - lam0)))
    x = b * d * math.cos(beta) * math.sin(lam - lam0)
    y = (b / d) * (math.cos(beta0) * math.sin(beta) - math.sin(beta0) * math.cos(beta) * math.cos(lam - lam0))
    return fe + x, fn + y


def zensus_cell_id(lat, lng):
    e_, n_ = etrs89_laea(lat, lng)
    return f"CRS3035RES1000mN{int(math.floor(n_ / 1000) * 1000)}E{int(math.floor(e_ / 1000) * 1000)}"


def fetch_zensus(bbox):
    import pandas as pd
    rows, off = [], 0
    while True:
        r = httpclient.get(config.ZENSUS_URL, params={
            "f": "json", "where": "1=1", "geometry": f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}",
            "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
            "returnGeometry": "false",
            "outFields": "GITTER_ID_1km,Einwohner,AnteilUeber65,AnteilUnter18,durchschnMieteQM,Durchschnittsalter",
            "resultOffset": off, "resultRecordCount": 2000}).json()
        if "error" in r:
            raise RuntimeError(str(r["error"])[:200])
        got = r.get("features", [])
        rows += [g["attributes"] for g in got]
        if len(got) < 2000 and not r.get("exceededTransferLimit"):
            break
        off += len(got)
    return pd.DataFrame(rows)


def zensus_vulnerability(cells, ll, bbox, min_residents=50):
    """Composite percentile (0 to 1) of share aged 65+, share under 18 and low average rent (an income proxy)."""
    import pandas as pd
    df = fetch_zensus(bbox)
    df = df[df["Einwohner"].fillna(0) >= min_residents].copy()
    if len(df) < 20:
        raise RuntimeError(f"only {len(df)} usable census grid cells")
    ranks = pd.DataFrame({"older": df["AnteilUeber65"].rank(pct=True),
                          "young": df["AnteilUnter18"].rank(pct=True),
                          "low_rent": 1.0 - df["durchschnMieteQM"].rank(pct=True)})
    df["composite"] = ranks.mean(axis=1, skipna=True)
    comp = df.set_index("GITTER_ID_1km")["composite"]
    vals = np.array([comp.get(zensus_cell_id(*ll[c]), np.nan) for c in cells], dtype=float)
    return vals, {"grid_cells_used": int(len(df)), "hexagons_without_census_cell": int(np.isnan(vals).sum())}
