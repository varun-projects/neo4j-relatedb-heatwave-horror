"""Render the self-contained 3D map (deck.gl + MapLibre) from programme.json into public/index.html.

The HTML/CSS/JS template is the v7 notebook's map, extracted unchanged into templates/map.html
(scripts/extract_template.py). All scoring and drone actions run in the browser on the embedded arrays."""
import json
from pathlib import Path

from . import config


def map_payload(programme, permissions=None):
    cells = []
    for h in programme["hexagons"]:
        cells.append({"h3": h["h3"], "polygon": h["polygon"], "center": [h["lng"], h["lat"]],
                      "exposure": float(h["scores"]["exposure"]), "sensitivity": float(h["scores"]["sensitivity"]),
                      "adaptive_deficit": float(h["scores"]["adaptive_deficit"]),
                      "metrics": h["metrics"], "drone": h["programme"]})
    perms = permissions or {r: {a: (a in acts) for a in config.ACTIONS} for r, acts in config.ROLES.items()}
    return {programme["key"]: {"city": programme["city"], "label": f"{programme['label']} (Res {programme['res']})",
                               "res": programme["res"], "bbox": programme["bbox"], "cells": cells,
                               "facilities": programme["facilities"], "permissions": perms}}


def render_html(programme, permissions=None, template_path: Path = config.TEMPLATE_PATH):
    template = template_path.read_text(encoding="utf-8")
    if template.count("__DATA_PAYLOAD__") != 1:
        raise ValueError("map template must contain __DATA_PAYLOAD__ exactly once")
    # json.dumps output is safe inside a <script> block only if "</" is escaped
    payload = json.dumps(map_payload(programme, permissions)).replace("</", "<\\/")
    return template.replace("__DATA_PAYLOAD__", payload)


def write(programme, public_dir: Path = config.PUBLIC_DIR, permissions=None):
    public_dir.mkdir(parents=True, exist_ok=True)
    path = public_dir / "index.html"
    path.write_text(render_html(programme, permissions), encoding="utf-8")
    return path
