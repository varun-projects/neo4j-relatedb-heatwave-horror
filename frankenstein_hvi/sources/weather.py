"""Summer air temperature and tropical nights from the Open-Meteo historical reanalysis archive."""
import numpy as np

from .. import config, httpclient


def air_summary(year=config.WEATHER_YEAR, lat=config.CENTRE_LAT, lng=config.CENTRE_LNG):
    d = httpclient.get(config.OPEN_METEO, params={
        "latitude": lat, "longitude": lng, "start_date": f"{year}-06-01", "end_date": f"{year}-08-31",
        "daily": "temperature_2m_max,temperature_2m_min", "timezone": "Europe/Berlin"}).json()
    tmax = np.array([np.nan if v is None else v for v in d["daily"]["temperature_2m_max"]], dtype=float)
    tmin = np.array([np.nan if v is None else v for v in d["daily"]["temperature_2m_min"]], dtype=float)
    return {"year": year, "air_tmax_peak_c": float(np.nanmax(tmax)), "days_ge_30c": int(np.nansum(tmax >= 30.0)),
            "tropical_nights": int(np.nansum(tmin > 20.0)), "days": int(len(tmax)),
            "grid": [d.get("latitude"), d.get("longitude")]}
