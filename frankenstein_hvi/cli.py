"""Command line: build the data, run the scenario, check it, render the map.

    python -m frankenstein_hvi build-data      # download public data -> data/karlsruhe-r8.json.gz, data/facilities.json
    python -m frankenstein_hvi simulate        # drone programme -> data/programme.json
    python -m frankenstein_hvi check           # checks + Relate store -> data/report.json, data/frankenstein_programme.rl
    python -m frankenstein_hvi render          # 3D map -> public/index.html (and public/report.json)
    python -m frankenstein_hvi all             # all four in order
    python -m frankenstein_hvi serve           # local API on http://127.0.0.1:8000
"""
import argparse
import gc
import json
import shutil
import sys
from pathlib import Path

from . import config


def cmd_build_data(args):
    from . import dataset, hexgrid
    from .sources import osm
    path = config.DATA_DIR / f"{config.CITY_SLUG}-r{config.HEX_RES}.json.gz"
    if path.exists() and not args.rebuild:
        print(f"{path.name} exists (use --rebuild to download again)")
    else:
        cells, prov, bbox = dataset.build_karlsruhe()
        dataset.write_vault(cells, prov, bbox, config.DATA_DIR)
        print(f"wrote {path} with {len(cells)} hexagons")
        for k, v in prov["layers"].items():
            print(f"  {k:<12} {str(v)[:140]}")
    cells, prov, bbox = dataset.load_vault(config.DATA_DIR)
    fac_path = config.DATA_DIR / "facilities.json"
    if fac_path.exists() and not args.rebuild:
        print(f"{fac_path.name} exists")
        return 0
    try:
        fac = osm.fetch_osm_facilities(bbox, {c["h3"] for c in cells})
        src = "openstreetmap"
    except Exception as e:
        print("OpenStreetMap unavailable, using synthetic facility sites:", type(e).__name__, str(e)[:120])
        from .logistics import synthetic_facilities
        fac = synthetic_facilities({c["h3"]: hexgrid.cell_to_latlng(c["h3"]) for c in cells})
        src = "synthetic"
    fac_path.write_text(json.dumps({"source": src, "facilities": fac}, indent=1), encoding="utf-8")
    print(f"wrote {fac_path.name}: {len(fac)} facilities ({src})")
    return 0


def cmd_simulate(args):
    from . import dataset, drone_model, hexgrid, programme
    cells, prov, bbox = dataset.load_vault(config.DATA_DIR)
    fac = json.loads((config.DATA_DIR / "facilities.json").read_text(encoding="utf-8"))
    sigma, src = drone_model.SIGMA_NOISE_DEFAULT, "default"
    if args.fmi:
        try:
            from .sources import fmi
            sigma, src = fmi.calibrate_noise(config.DATA_DIR / "fmi_cache")
        except Exception as e:
            src = f"default (FMI calibration failed: {type(e).__name__})"
    print(f"drone thermometer noise {sigma:.3f} C [{src}]")
    geom = hexgrid.geometry([c["h3"] for c in cells])
    prog = programme.simulate(cells, geom, fac["facilities"], sigma, src, {**prov, "facilities_source": fac["source"]}, bbox)
    path = programme.write(prog, config.DATA_DIR)
    print(f"wrote {path}: {len(prog['hexagons'])} hexagons, surveyed {len(prog['requested'])}, health drones {len(prog['deployed'])}")
    return 0


def cmd_check(args):
    from . import checks, graph, programme
    prog = programme.load(config.DATA_DIR)
    res = checks.Results()
    checks.information_checks(prog, res)
    sweep = checks.outcome_checks(prog, res)
    store = config.DATA_DIR / "frankenstein_programme.rl"
    try:
        if store.is_dir():
            shutil.rmtree(store)
        elif store.exists():
            store.unlink()
        db = graph.connect(str(store))
        notes = graph.build(db, prog)
        print("graph built:", notes)
        checks.graph_checks(db, prog, res, sweep)
        del db
        gc.collect()
        checks.handoff_check(store, prog, res)
    except ImportError as e:
        res.record("relate", "relate-db is installed", False, str(e))
    except Exception as e:
        res.record("relate", "programme graph built", False, f"{type(e).__name__}: {str(e)[:200]}")
    report = res.to_json({"city": prog["label"], "noise_source": prog["noise_source"], "provenance": prog["provenance"]})
    (config.DATA_DIR / "report.json").write_text(report, encoding="utf-8")
    s = res.summary()
    print(f"\n{s['passed']}/{s['total']} checks passed; data improved: {s['data_improved']}; "
          f"scores improved: {s['scores_improved']}; graph agrees: {s['graph_agrees']}")
    return 0 if s["passed"] == s["total"] else 1


def cmd_render(args):
    from . import programme, render
    prog = programme.load(config.DATA_DIR)
    path = render.write(prog)
    rep = config.DATA_DIR / "report.json"
    if rep.exists():
        shutil.copy2(rep, config.PUBLIC_DIR / "report.json")
    print(f"wrote {path} ({path.stat().st_size // 1024} kB)")
    return 0


def cmd_all(args):
    rc = 0
    for fn in (cmd_build_data, cmd_simulate, cmd_check, cmd_render):
        r = fn(args)
        rc = rc or (r if fn is cmd_check else 0)
        if r and fn is not cmd_check:
            return r
    return rc


def cmd_serve(args):
    import uvicorn
    uvicorn.run("app:app", host=args.host, port=args.port, reload=False)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="frankenstein_hvi", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("build-data", cmd_build_data), ("simulate", cmd_simulate), ("check", cmd_check),
                     ("render", cmd_render), ("all", cmd_all), ("serve", cmd_serve)):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        if name in ("build-data", "all"):
            s.add_argument("--rebuild", action="store_true", help="download the data again")
        if name in ("simulate", "all"):
            s.add_argument("--fmi", action="store_true", help="calibrate drone noise from the real FMI flights (needs netCDF4)")
        if name == "serve":
            s.add_argument("--host", default="127.0.0.1")
            s.add_argument("--port", type=int, default=8000)
    args = p.parse_args(argv)
    if args.cmd == "all":
        args.rebuild = getattr(args, "rebuild", False)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
