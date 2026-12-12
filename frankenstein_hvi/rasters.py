"""Pixel grids over the study area and per-hexagon aggregation (build time only)."""
import io
import math

import numpy as np

from . import config, hexgrid, httpclient


def pixel_grid_size(bbox, metres=30.0):
    lat_mid = (bbox[1] + bbox[3]) / 2.0
    w = int(round((bbox[2] - bbox[0]) * 111320.0 * math.cos(math.radians(lat_mid)) / metres))
    h = int(round((bbox[3] - bbox[1]) * 110540.0 / metres))
    return w, h


def pixel_hex_index(cells, bbox, w, h):
    """For each pixel centre of a w x h grid over bbox, the index of the hexagon it falls in (-1 if none)."""
    idx = {c: i for i, c in enumerate(cells)}
    lngs = bbox[0] + (np.arange(w) + 0.5) * (bbox[2] - bbox[0]) / w
    lats = bbox[3] - (np.arange(h) + 0.5) * (bbox[3] - bbox[1]) / h
    out = np.full((h, w), -1, dtype=np.int32)
    for j in range(h):
        lat = float(lats[j])
        for i in range(w):
            out[j, i] = idx.get(hexgrid.latlng_to_cell(lat, float(lngs[i]), config.HEX_RES), -1)
    return out


def hex_mean(values, hexidx, n, min_share=0.25):
    """Mean of finite values per hexagon; NaN where fewer than min_share of the hexagon's pixels are usable."""
    inside = hexidx >= 0
    ok = inside & np.isfinite(values)
    s = np.bincount(hexidx[ok], weights=values[ok], minlength=n)
    c = np.bincount(hexidx[ok], minlength=n)
    tot = np.bincount(hexidx[inside], minlength=n)
    good = (c > 0) & (c >= min_share * np.maximum(tot, 1))
    return np.where(good, s / np.maximum(c, 1), np.nan)


def pc_array(collection, item, asset, bbox, w, h):
    """A cropped, resampled raster from Microsoft Planetary Computer as (bands, h, w); the last band is a validity mask."""
    url = f"{config.PC_DATA}/{bbox[0]:.6f},{bbox[1]:.6f},{bbox[2]:.6f},{bbox[3]:.6f}/{w}x{h}.npy"
    r = httpclient.get(url, params={"collection": collection, "item": item, "assets": asset,
                                    "asset_bidx": f"{asset}|1", "resampling": "nearest"}, timeout=300)
    return np.load(io.BytesIO(r.content))
