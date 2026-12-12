"""Copy the 3D-map HTML template out of the v7 notebook into frankenstein_hvi/templates/map.html.

    python scripts/extract_template.py [path/to/frankenstein_hvi_integrated_drone_v7_karlsruhe.ipynb]

The template is taken unchanged: the text between `html_template = r\"\"\"` and the closing `\"\"\"` in the map cell."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_NB = ROOT.parent / "gis-kirokween-linked-to-uav" / "frankenstein_hvi_integrated_drone_v7_karlsruhe.ipynb"
OUT = ROOT / "frankenstein_hvi" / "templates" / "map.html"


def main():
    nb_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_NB
    cells = json.loads(nb_path.read_text(encoding="utf-8"))["cells"]
    src = [("".join(c["source"])) for c in cells if c["cell_type"] == "code" and "html_template = r\"\"\"" in "".join(c["source"])]
    if len(src) != 1:
        raise SystemExit(f"expected one map cell, found {len(src)}")
    body = src[0].split('html_template = r"""', 1)[1].split('"""', 1)[0]
    if body.count("__DATA_PAYLOAD__") != 1:
        raise SystemExit("template must contain __DATA_PAYLOAD__ exactly once")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(body, encoding="utf-8")
    print(f"wrote {OUT} ({len(body.splitlines())} lines)")


if __name__ == "__main__":
    main()
