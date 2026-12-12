"""Settings and scenario assumptions. Everything a user might want to change lives here."""
from pathlib import Path
import os

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT = PACKAGE_DIR.parent
DATA_DIR = Path(os.environ.get("FHVI_DATA_DIR", ROOT / "data"))
PUBLIC_DIR = Path(os.environ.get("FHVI_PUBLIC_DIR", ROOT / "public"))
TEMPLATE_PATH = PACKAGE_DIR / "templates" / "map.html"

# ---------------------------------------------------------------- study area
CITY_SLUG, CITY_LABEL = "karlsruhe", "Karlsruhe, Germany"
CENTRE_LAT, CENTRE_LNG = 49.0069, 8.4037
HEX_RES, HEX_RINGS = 8, 10          # 331 hexagons of about 0.74 km2
DATASET_KEY = f"{CITY_SLUG}-{HEX_RES}"

# ---------------------------------------------------------------- data sources
LANDSAT_DATES = "2022-06-01/2022-08-31"
WEATHER_YEAR = 2022
WORLDCOVER_YEAR = "2021"
TREE_SAT, BUILT_SAT = 0.40, 0.70    # ASSUMPTION: shares at which the canopy / built-up terms saturate
HTTP_HEADERS = {"User-Agent": "frankenstein-hvi-karlsruhe/1.0 (research)"}
PC_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
PC_DATA = "https://planetarycomputer.microsoft.com/api/data/v1/item/bbox"
OPEN_METEO = "https://archive-api.open-meteo.com/v1/archive"
ZENSUS_URL = ("https://services2.arcgis.com/jUpNdisbWqRpMo35/arcgis/rest/services/"
              "Zensus2022_grid_final/FeatureServer/1/query")
OVERPASS_URLS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
ZENODO_RECORD = "14780929"          # FMI drone backpack, used only to calibrate drone thermometer noise
FMI_FILES = 6

# ---------------------------------------------------------------- programme scenario
WEIGHTS = (0.34, 0.33, 0.33)        # balanced HVI weights used to pick the top regions
N_REQUEST, N_DEPLOY = 15, 10        # hexagons surveyed, then given health drones
DRONE_RANGE_M = 2500.0              # ASSUMPTION: usable radius of a health-drone base
DRONE_SPEED_MS = 15.0               # ASSUMPTION: cruise speed, 54 km/h
N_SYNTHETIC_BASES, N_SYNTHETIC_CLINICS = 4, 6   # only used if OpenStreetMap is unreachable

# Existing UAV coverage: the TBBR thermal rooftop survey (KIT). Footprint is an APPROXIMATION.
TBBR_CENTRE, TBBR_RADIUS_M = (49.0094, 8.4090), 400.0
TBBR_INFO = {"dataset": "Thermal Bridges on Building Rooftops (TBBR), KIT", "flown": "19 March 2019, 07:00 to 08:00 local",
             "air_temp_c": "3.8 to 5.0", "note": "cold-season rooftop survey for heat loss; it cannot validate summer heat"}

# ---------------------------------------------------------------- crew org chart (permissions as data)
ROLES = {
    "programme_director": ["request_survey", "deploy_health", "view_scores", "export_data", "reset"],
    "city_official": ["request_survey", "view_scores", "export_data", "reset"],
    "health_operator": ["deploy_health", "view_scores"],
    "analyst": ["view_scores", "export_data"],
    "resident": ["view_scores"],
}
AGENTS = {"director-1": "programme_director", "dispatcher-bot": "city_official",
          "clinic-ops": "health_operator", "public-portal": "resident"}
TOOL_DEFS = {   # tool -> (description, required action)
    "request_survey": ("Ask drones to measure exposure and morphology in chosen hexagons", "request_survey"),
    "deploy_health": ("Send healthcare drones to surveyed hexagons", "deploy_health"),
    "next_hop": ("List the neighbours of one hexagon (the only way the route planner may move)", "view_scores"),
    "nearest_base": ("Distance and flight time from a hexagon to its nearest drone base", "view_scores"),
}
ACTIONS = sorted({a for acts in ROLES.values() for a in acts})
T0 = 1751360400     # 2025-07-01 09:00:00 UTC, simulated programme start
