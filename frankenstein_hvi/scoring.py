"""Heat Vulnerability Index scoring (the v4 direct-array scorer). Pure Python, used by the API."""


def score_cells(cells, exposure=0.34, sensitivity=0.33, adaptive=0.33):
    """Weighted HVI per hexagon with the share each pillar contributes. Weights are normalised; at least one must be > 0."""
    total_w = exposure + sensitivity + adaptive
    if total_w <= 0:
        raise ValueError("At least one weight must be > 0.")
    w_exp, w_sens, w_adap = exposure / total_w, sensitivity / total_w, adaptive / total_w
    scored = []
    for cell in cells:
        s = cell["scores"]
        m = cell.get("metrics", {})
        c_exp = w_exp * s["exposure"]
        c_sens = w_sens * s["sensitivity"]
        c_adap = w_adap * s["adaptive_deficit"]
        hvi = c_exp + c_sens + c_adap
        denom = hvi if hvi > 1e-9 else 1.0
        share = {"exposure": c_exp / denom, "sensitivity": c_sens / denom, "adaptive": c_adap / denom}
        lead = max(share, key=share.get)
        scored.append({
            "h3": cell["h3"],
            "hvi": round(hvi, 4),
            "exposure_pct": round(share["exposure"] * 100, 1),
            "sensitivity_pct": round(share["sensitivity"] * 100, 1),
            "adaptive_pct": round(share["adaptive"] * 100, 1),
            "lead_department": {"exposure": "Fire & Emergency Mgmt", "sensitivity": "Health & Social Services",
                                "adaptive": "Public Works & Forestry"}[lead],
            "surface_temp_c": m.get("summer_max_c"),
            "svi_percentile": m.get("svi_percentile"),
            "tree_canopy_pct": m.get("tree_canopy_pct"),
            "impervious_pct": m.get("impervious_pct"),
        })
    scored.sort(key=lambda x: (-x["hvi"], x["h3"]))
    for idx, row in enumerate(scored, start=1):
        row["rank"] = idx
    return scored
