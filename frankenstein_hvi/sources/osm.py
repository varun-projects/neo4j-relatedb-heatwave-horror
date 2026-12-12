"""Fire stations (assumed drone bases) and hospitals (clinics) from OpenStreetMap through the Overpass API."""
import requests

from .. import config, hexgrid, httpclient


def fetch_osm_facilities(bbox, cell_set):
    s, w_, n_, e_ = bbox[1], bbox[0], bbox[3], bbox[2]
    box = f"({s},{w_},{n_},{e_})"
    q = ("[out:json][timeout:90];("
         + "".join(f'{t}["amenity"="{a}"]{box};' for a in ("hospital", "fire_station") for t in ("node", "way", "relation"))
         + ");out center tags;")
    els, last = None, None
    for url in config.OVERPASS_URLS:           # public servers are sometimes busy; try each in turn
        def go(url=url):
            r = requests.post(url, data={"data": q}, headers=config.HTTP_HEADERS, timeout=240)
            r.raise_for_status()
            return r.json()["elements"]
        try:
            els = httpclient.retry(go, tries=3, wait=8)
            break
        except Exception as e:
            last, els = e, None
    if els is None:
        raise RuntimeError(f"Overpass unavailable: {last}")
    rows = []
    for el in els:
        tags = el.get("tags", {})
        amen = tags.get("amenity")
        name = tags.get("name") or f"{amen} {el['type']}/{el['id']}"
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lng = el.get("lon", (el.get("center") or {}).get("lon"))
        if lat is None or lng is None:
            continue
        if amen == "fire_station" and ("Werk" in name or "ABC-Zug" in name):    # skip company brigades
            continue
        hid = hexgrid.latlng_to_cell(lat, lng, config.HEX_RES)
        if hid not in cell_set:
            continue
        rows.append({"kind": "drone_base" if amen == "fire_station" else "clinic", "name": name, "h3": hid,
                     "lat": float(lat), "lng": float(lng), "osm": f"{el['type']}/{el['id']}"})
    rows.sort(key=lambda r: (r["kind"] != "drone_base", r["name"]))
    for n, r in enumerate(rows):
        r["id"] = f"{'B' if r['kind'] == 'drone_base' else 'C'}{n:02d}"
    return rows
