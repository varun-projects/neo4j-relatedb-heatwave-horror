"""Optional: estimate drone thermometer noise from the real FMI drone-backpack flights (Zenodo 14780929, CC BY 4.0).
Needs `netCDF4` (in the [build] extra). These flights are from Pallas, Finland; they are used only for the noise level."""
import re
from pathlib import Path

import numpy as np

from .. import config, httpclient


def _pick(ds, must, prefer=None, n=None):
    cands = []
    for name, v in ds.variables.items():
        if v.ndim != 1 or (n is not None and v.shape[0] != n):
            continue
        text = (name + " " + getattr(v, "long_name", "")).lower()
        if all(w in text for w in must):
            cands.append((name, text))
    if not cands:
        return None
    if prefer:
        for name, text in cands:
            if prefer in text:
                return name
    return cands[0][0]


def _temperature_series(path):
    import netCDF4
    ds = netCDF4.Dataset(path)
    try:
        tname = "time" if "time" in ds.variables else _pick(ds, ["time"])
        n = ds.variables[tname].shape[0]
        name = _pick(ds, ["temperature"], "sht85", n=n)
        if name is None:
            return np.array([])
        a = np.ma.filled(ds.variables[name][:], np.nan).astype(float)
        a[a < -9000] = np.nan            # FMI fill value -9999.9
        return a[np.isfinite(a)]
    finally:
        ds.close()


def calibrate_noise(cache_dir: Path, n_files=config.FMI_FILES, default=0.30):
    """Robust spread (1.4826 * MAD) of temperature residuals about a 15-sample rolling median, clipped to 0.1 to 1.0 C."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    meta = httpclient.get(f"https://zenodo.org/api/records/{config.ZENODO_RECORD}", timeout=60).json()
    files = sorted([f for f in meta["files"] if f["key"].endswith(".nc")], key=lambda f: f["key"])[:n_files]
    resid = []
    for f in files:
        local = cache_dir / f["key"]
        if not local.exists():
            local.write_bytes(httpclient.get(f["links"]["self"], timeout=120).content)
        t = _temperature_series(local)
        if len(t) < 20:
            continue
        k = 15
        med = np.array([np.median(t[max(0, i - k // 2): i + k // 2 + 1]) for i in range(len(t))])
        resid.append(t - med)
    if not resid:
        return default, "default (no usable FMI temperature series)"
    r = np.concatenate(resid)
    mad = float(np.median(np.abs(r - np.median(r))))
    sigma = float(np.clip(1.4826 * mad, 0.1, 1.0))
    return sigma, f"estimated from {len(r)} real FMI samples in {len(resid)} flights"
