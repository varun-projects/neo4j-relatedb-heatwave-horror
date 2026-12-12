"""ESA WorldCover 10 m tree-cover and built-up shares via Microsoft Planetary Computer."""
import numpy as np

from .. import config, httpclient
from ..rasters import pc_array

TREE_CLASS, BUILT_CLASS = 10, 50


def worldcover_shares(cells, bbox, w, h, hexidx):
    body = {"collections": ["esa-worldcover"], "bbox": list(bbox),
            "datetime": f"{config.WORLDCOVER_YEAR}-01-01/{config.WORLDCOVER_YEAR}-12-31", "limit": 10}
    items = httpclient.post(config.PC_STAC, json_body=body).json()["features"]
    if len(items) != 1:
        raise RuntimeError(f"expected one WorldCover tile for the area, found {len(items)}")
    cls = pc_array("esa-worldcover", items[0]["id"], "map", bbox, 3 * w, 3 * h)[0]     # 10 m = 3x the 30 m grid
    big = np.kron(hexidx, np.ones((3, 3), dtype=np.int32))
    inside = (big >= 0) & (cls > 0)
    n = len(cells)
    tot = np.bincount(big[inside], minlength=n).astype(float)
    tree = np.bincount(big[inside & (cls == TREE_CLASS)], minlength=n) / np.maximum(tot, 1)
    built = np.bincount(big[inside & (cls == BUILT_CLASS)], minlength=n) / np.maximum(tot, 1)
    tree[tot == 0] = np.nan
    built[tot == 0] = np.nan
    return tree, built, {"item": items[0]["id"], "classes": {"tree cover": TREE_CLASS, "built-up": BUILT_CLASS}}
