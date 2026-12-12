"""Drone bases, clinics, range and flight time. Pure numpy."""
import numpy as np

from . import config


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371000.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1
    dl = np.radians(lon2) - np.radians(lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def pick_sites(points, k):
    """Deterministic farthest-point sampling over {id: (lat, lng)}, starting nearest the centroid."""
    ids = sorted(points)
    lat_c = float(np.mean([points[i][0] for i in ids]))
    lng_c = float(np.mean([points[i][1] for i in ids]))
    first = min(ids, key=lambda i: (float(haversine_m(points[i][0], points[i][1], lat_c, lng_c)), i))
    chosen = [first]
    while len(chosen) < min(k, len(ids)):
        def gap(i):
            return (min(float(haversine_m(points[i][0], points[i][1], points[c][0], points[c][1])) for c in chosen), i)
        chosen.append(max((i for i in ids if i not in chosen), key=gap))
    return chosen


def synthetic_facilities(ll):
    """Fallback when OpenStreetMap is unreachable: bases and clinics at well-spread hexagon centres."""
    sites = pick_sites(ll, config.N_SYNTHETIC_BASES + config.N_SYNTHETIC_CLINICS)
    out = []
    for n, h in enumerate(sites):
        base = n < config.N_SYNTHETIC_BASES
        out.append({"id": f"{'B' if base else 'C'}{n:02d}", "kind": "drone_base" if base else "clinic",
                    "name": f"{'Drone base' if base else 'Clinic'} {n:02d} (synthetic)", "h3": h,
                    "lat": float(ll[h][0]), "lng": float(ll[h][1])})
    return out


def logistics_for(ll, facilities, range_m=config.DRONE_RANGE_M, speed_ms=config.DRONE_SPEED_MS):
    bases = [f for f in facilities if f["kind"] == "drone_base"]
    clinics = [f for f in facilities if f["kind"] == "clinic"]
    if not bases:
        raise ValueError("no drone bases")
    out = {}
    for h, (lat, lng) in ll.items():
        d, bid = min((float(haversine_m(lat, lng, b["lat"], b["lng"])), b["id"]) for b in bases)
        dc = min(float(haversine_m(lat, lng, c["lat"], c["lng"])) for c in clinics) if clinics else None
        out[h] = {"base": bid, "dist_m": int(round(d)), "eta_min": round(d / speed_ms / 60.0, 1),
                  "in_range": bool(d <= range_m), "clinic_m": None if dc is None else int(round(dc))}
    return out
