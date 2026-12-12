"""Landsat 8/9 Collection 2 Level-2 surface temperature via Microsoft Planetary Computer."""
import numpy as np

from .. import config, httpclient
from ..rasters import hex_mean, pc_array

ST_SCALE, ST_OFFSET = 0.00341802, 149.0     # Collection 2 surface temperature: kelvin = DN * scale + offset
QA_CLOUD_BITS = 0b11110                     # dilated cloud, cirrus, cloud, cloud shadow


def landsat_lst(cells, bbox, w, h, hexidx, min_clear=0.85):
    """Hexagon mean surface temperature (Celsius) from the clearest summer scene that covers the whole area."""
    body = {"collections": ["landsat-c2-l2"], "bbox": list(bbox), "datetime": config.LANDSAT_DATES, "limit": 100,
            "query": {"eo:cloud_cover": {"lt": 30}, "platform": {"in": ["landsat-8", "landsat-9"]}}}
    feats = httpclient.post(config.PC_STAC, json_body=body).json()["features"]
    cover = [f for f in feats if f["bbox"][0] <= bbox[0] and f["bbox"][1] <= bbox[1]
             and f["bbox"][2] >= bbox[2] and f["bbox"][3] >= bbox[3]]
    cover.sort(key=lambda f: f["properties"].get("eo:cloud_cover", 100.0))
    for f in cover[:4]:
        lst = pc_array("landsat-c2-l2", f["id"], "lwir11", bbox, w, h)
        qa = pc_array("landsat-c2-l2", f["id"], "qa_pixel", bbox, w, h)
        dn = lst[0].astype(np.float64)
        clear = (qa[0].astype(np.int64) & QA_CLOUD_BITS) == 0
        valid = (dn > 0) & clear & (lst[1] > 0)
        if float(valid.mean()) < min_clear:
            continue
        celsius = np.where(valid, dn * ST_SCALE + ST_OFFSET - 273.15, np.nan)
        info = {"scene": f["id"], "datetime": f["properties"]["datetime"],
                "cloud_cover": f["properties"].get("eo:cloud_cover"), "valid_share": round(float(valid.mean()), 3)}
        return hex_mean(celsius, hexidx, len(cells)), info
    raise RuntimeError("no Landsat scene covers the area with enough clear pixels")
