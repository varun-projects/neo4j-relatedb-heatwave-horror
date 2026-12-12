"""H3 helpers (build time only). Works with h3 v3 and v4."""
from . import config


def _h3():
    import h3
    return h3


def latlng_to_cell(lat, lng, res=config.HEX_RES):
    h3 = _h3()
    return h3.latlng_to_cell(lat, lng, res) if hasattr(h3, "latlng_to_cell") else h3.geo_to_h3(lat, lng, res)


def grid_disk(cell, k):
    h3 = _h3()
    return list(h3.grid_disk(cell, k) if hasattr(h3, "grid_disk") else h3.k_ring(cell, k))


def cell_to_latlng(cell):
    h3 = _h3()
    lat, lng = h3.cell_to_latlng(cell) if hasattr(h3, "cell_to_latlng") else h3.h3_to_geo(cell)
    return float(lat), float(lng)


def cell_to_polygon(cell):
    """Boundary as [[lng, lat], ...] rounded to 6 decimals (the format the map expects)."""
    h3 = _h3()
    if hasattr(h3, "cell_to_boundary"):
        return [[round(lng, 6), round(lat, 6)] for lat, lng in h3.cell_to_boundary(cell)]
    return [[round(lng, 6), round(lat, 6)] for lng, lat in h3.h3_to_geo_boundary(cell, geo_json=True)]


def study_cells():
    """The study area: a k-ring disk of hexagons around the city centre, plus a bounding box with about one hexagon of margin."""
    centre = latlng_to_cell(config.CENTRE_LAT, config.CENTRE_LNG, config.HEX_RES)
    cells = sorted(grid_disk(centre, config.HEX_RINGS))
    ll = {c: cell_to_latlng(c) for c in cells}
    lats = [v[0] for v in ll.values()]
    lngs = [v[1] for v in ll.values()]
    bbox = (min(lngs) - 0.018, min(lats) - 0.012, max(lngs) + 0.018, max(lats) + 0.012)
    return cells, ll, bbox


def geometry(cell_ids):
    """Centres, polygons and in-set ring-1 neighbours for a list of hexagons."""
    s = set(cell_ids)
    ll = {c: cell_to_latlng(c) for c in cell_ids}
    poly = {c: cell_to_polygon(c) for c in cell_ids}
    nbr = {c: sorted(n for n in grid_disk(c, 1) if n != c and n in s) for c in cell_ids}
    return ll, poly, nbr
