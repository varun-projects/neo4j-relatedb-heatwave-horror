"""City drone programme model.

WHAT IS REAL AND WHAT IS ASSUMED
  * Hexagon scores come from the Karlsruhe dataset (public data, with labelled fallbacks).
  * A drone survey is SIMULATED. Each hexagon gets a hidden "true" value; the modelled score is that truth plus an
    error of size SIGMA_MODEL; a drone measurement is the truth plus a much smaller error. The checks then verify that
    the information really improves (smaller error, higher confidence, better ranking).
  * Health-drone EFFECTS (SOCIAL_EFFECT, READINESS_EFFECT, costs) are scenario ASSUMPTIONS, not measured results.
"""
import hashlib
import math

import numpy as np

SIGMA_MODEL = {"exposure": 0.08, "sensitivity": 0.06, "adaptive_deficit": 0.07}   # assumed error of modelled layers
SIGMA_REF = 0.10                 # sigma at which confidence reaches 0
SIGMA_NOISE_DEFAULT = 0.30       # drone thermometer noise, deg C (replaced by the FMI-calibrated value when available)
SAMPLES_PER_HEX = 8              # drone readings per hexagon per survey
TEMP_BASE_C, TEMP_RANGE_C = 28.0, 10.0   # simulated air temperature = 28 + 10 * exposure
ADAPT_OBS_SIGMA = 0.03           # error of the drone-derived morphology estimate
SENS_OUTREACH_SIGMA = 0.04       # uncertainty of the social layer once drone-assisted outreach data exists
N_DRONES_PER_HEX = 2
COVERAGE_RATE = 0.7              # coverage = 1 - exp(-rate * drones)
SOCIAL_EFFECT = 0.15             # ASSUMPTION: max fractional cut in social vulnerability at full coverage
READINESS_EFFECT = 0.10          # ASSUMPTION: max fractional cut in the morphology / readiness deficit at full coverage
COST_SURVEY_USD = 4000           # ASSUMPTION: per hexagon
COST_HEALTH_DRONE_USD = 18000    # ASSUMPTION: per drone, year 1
PILLARS = ("exposure", "sensitivity", "adaptive_deficit")


def _rng(h3, tag):
    seed = int.from_bytes(hashlib.sha256(f"{h3}|{tag}".encode()).digest()[:8], "big")
    return np.random.default_rng(seed)


def clip01(x):
    return float(min(0.99, max(0.01, x)))


def dew_point_c(t_c, rh):
    a, b = 17.62, 243.12
    rh = np.clip(np.asarray(rh, float), 1e-3, 100.0)
    t = np.asarray(t_c, float)
    g = np.log(rh / 100.0) + a * t / (b + t)
    return b * g / (a - g)


def hidden_truth(cell, rep=0):
    """Truth such that modelled = truth + N(0, SIGMA_MODEL). Never shipped to the map or the API."""
    z = _rng(cell["h3"], f"truth{rep}").normal(0, 1, 3)
    return {k: clip01(cell["scores"][k] - SIGMA_MODEL[k] * zi) for k, zi in zip(PILLARS, z)}


def coverage_for(n_drones):
    return 1.0 - math.exp(-COVERAGE_RATE * n_drones)


def confidence_from_sigma(sig):
    return float(min(1.0, max(0.0, 1.0 - (sum(sig.values()) / len(sig)) / SIGMA_REF)))


def svi_from_sensitivity(s):
    """Sensitivity scores are percentile ranks scaled to 0.05..0.95; convert back to a 0..100 percentile."""
    return round(min(100.0, max(0.0, (s - 0.05) / 0.9 * 100.0)), 1)


def simulate_survey(cell, truth, sigma_noise, rep=0):
    r = _rng(cell["h3"], f"survey{rep}")
    n = SAMPLES_PER_HEX
    temps = TEMP_BASE_C + TEMP_RANGE_C * truth["exposure"] + r.normal(0, sigma_noise, n)
    rh = np.clip(70 - 25 * truth["exposure"] + r.normal(0, 2.0, n), 10, 100)
    dew = dew_point_c(temps, rh)
    exp_raw = (float(temps.mean()) - TEMP_BASE_C) / TEMP_RANGE_C
    adap_meas = clip01(truth["adaptive_deficit"] + float(r.normal(0, ADAPT_OBS_SIGMA)))
    return {"temps": temps, "rh": rh, "dew": dew, "exposure_raw": exp_raw,
            "exposure": clip01(exp_raw), "adaptive_deficit": adap_meas}


def programme_for_cell(cell, sigma_noise=SIGMA_NOISE_DEFAULT, n_drones=N_DRONES_PER_HEX, rep=0):
    """Survey result and post-deployment result for one hexagon. Returns (programme, truth, raw survey)."""
    truth = hidden_truth(cell, rep)
    sv = simulate_survey(cell, truth, sigma_noise, rep)
    sc = cell["scores"]
    sig_survey = {"exposure": sigma_noise / math.sqrt(SAMPLES_PER_HEX) / TEMP_RANGE_C,
                  "sensitivity": SIGMA_MODEL["sensitivity"], "adaptive_deficit": ADAPT_OBS_SIGMA}
    survey = {
        "exposure": round(sv["exposure"], 4), "sensitivity": sc["sensitivity"], "adaptive_deficit": round(sv["adaptive_deficit"], 4),
        "sigma": {k: round(v, 4) for k, v in sig_survey.items()},
        "confidence": round(confidence_from_sigma(sig_survey), 3),
        # Surface temperature (summer_max_c) and the WorldCover shares are NOT overwritten: a drone reading is air temperature
        "metrics": {"drone_air_max_c": round(float(sv["temps"].max()), 1), "mean_rh": round(float(sv["rh"].mean()), 1),
                    "mean_dew_c": round(float(sv["dew"].mean()), 1), "n_samples": SAMPLES_PER_HEX},
    }
    cov = coverage_for(n_drones)
    sens_post = clip01(sc["sensitivity"] * (1.0 - SOCIAL_EFFECT * cov))
    adap_post = clip01(survey["adaptive_deficit"] * (1.0 - READINESS_EFFECT * cov))
    sig_post = dict(sig_survey, sensitivity=SENS_OUTREACH_SIGMA)
    post = {
        "exposure": survey["exposure"], "sensitivity": round(sens_post, 4), "adaptive_deficit": round(adap_post, 4),
        "sigma": {k: round(v, 4) for k, v in sig_post.items()},
        "confidence": round(confidence_from_sigma(sig_post), 3),
        "coverage": round(cov, 3), "drones": n_drones,
        "metrics": {"svi_percentile": svi_from_sensitivity(sens_post)},
    }
    prog = {"survey": survey, "post": post,
            "costs": {"survey_usd": COST_SURVEY_USD, "health_usd": COST_HEALTH_DRONE_USD * n_drones},
            "base_confidence": round(confidence_from_sigma(SIGMA_MODEL), 3), "base_sigma": dict(SIGMA_MODEL)}
    return prog, truth, sv


def hvi_of(vals, w=(0.34, 0.33, 0.33)):
    tw = sum(w)
    return sum(wi / tw * vals[k] for wi, k in zip(w, PILLARS))


def effective_scores(cell, prog, status):
    """Scores for a hexagon in a status: none | requested | surveyed | deployed. Returns (scores, confidence)."""
    if status == "deployed":
        src = prog["post"]
    elif status == "surveyed":
        src = prog["survey"]
    else:
        return {k: cell["scores"][k] for k in PILLARS}, prog["base_confidence"]
    return {k: src[k] for k in PILLARS}, src["confidence"]


def top_regions(cells, n, w=(0.34, 0.33, 0.33)):
    ranked = sorted(cells, key=lambda c: (-hvi_of(c["scores"], w), c["h3"]))
    return [c["h3"] for c in ranked[:n]]


def precision_at_k(ranked_ids, truth_ids, k):
    return len(set(ranked_ids[:k]) & set(truth_ids[:k])) / float(k)
