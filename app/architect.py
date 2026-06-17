"""Formula architect — composes a NEW, logical formula from the raw-material library.

Constructive, rule-based engine (not a lookup, not generative AI). It knows the
canonical structure of common systems, the special requirements of certain product
types (sunscreen, antiperspirant, deodorant), and core formulation chemistry
(pH windows, electrolyte tolerance, UV-filter photostability and market rules),
then selects REAL raw materials from the database to fill each role and explains
every choice. It never invents ingredients or levels outside standard ranges.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from sqlmodel import Session, select

from app.models import RawMaterial, ActiveProfile
from app.recommend import _norm, _exclusion_key, _ingredient_hits_exclusion
from app.categories import get_category, category_intent
from app.chemistry import (
    compute_ph_window, incompatibility_warnings,
    is_electrolyte_source, is_electrolyte_sensitive_thickener,
    ACTIVE_PH_WINDOWS, synergy_notes,
)
from app.knowledge import (
    required_hlb_of, required_hlb_of_oil_phase, pick_emulsifier_system,
    pick_emollient_cascade, build_preservation, is_polar_emollient, classify_preservative,
)

# claim -> ingredient-selection hints (INCI/category/function keywords)
CLAIM_ACTIVE_HINTS = {
    "brightening": ["niacinamide", "vitamin c", "ascorb", "arbutin", "kojic", "tranexamic", "licorice", "glabridin"],
    "whitening": ["niacinamide", "arbutin", "kojic", "tranexamic", "glabridin", "ascorb"],
    "anti-aging": ["peptide", "retin", "bakuchiol", "coenzyme", "ubiquinone", "matrixyl", "argireline", "adenosine"],
    "anti-ageing": ["peptide", "retin", "bakuchiol", "coenzyme", "ubiquinone", "adenosine"],
    "hydrating": ["hyaluron", "glycerin", "panthenol", "betaine", "trehalose", "sodium pca", "urea"],
    "moisturizing": ["hyaluron", "glycerin", "panthenol", "squalane", "shea", "ceramide"],
    "soothing": ["panthenol", "allantoin", "bisabolol", "centella", "madecassoside", "oat", "avena"],
    "anti-inflammatory": ["bisabolol", "centella", "allantoin", "oat"],
    "barrier repair": ["ceramide", "cholesterol", "squalane", "shea", "fatty acid"],
    "exfoliating": ["glycolic", "lactic", "salicylic", "mandelic", "gluconolactone", "aha", "bha"],
    "antioxidant": ["tocopherol", "vitamin e", "ferulic", "resveratrol", "ascorb", "green tea"],
    "firming": ["peptide", "caffeine", "dmae", "centella"],
    "purifying": ["zinc", "salicylic", "niacinamide", "charcoal", "clay"],
    "mattifying": ["silica", "starch", "kaolin", "clay", "absorb"],
}

PRODUCT_INTENTS = [
    {"name": "sunscreen", "kind": "sunscreen",
     "detect": ["sunscreen", "sunblock", "spf", "sun protection", "uv protection", "sun cream", "sun milk"],
     "default_system": "OW"},
    {"name": "antiperspirant", "kind": "required_active",
     "detect": ["antiperspirant", "anti-perspirant", "antiperspirent", "sweat", "perspiration"],
     "active_keywords": ["chlorohydrate", "aluminum zirconium", "aluminium zirconium", "sesquichlorohydrate",
                          "potassium alum", "aluminum potassium sulfate", "aluminium potassium sulfate",
                          "octachlorohydrex", "tetrachlorohydrex", "aluminum chloride"],
     "exclude_keywords": ["alumina", "starch", "fragrance", "colorant"],
     "active_role": "Antiperspirant active (aluminium salt)", "pct": (15, 22), "count": (1, 1),
     "required": True, "default_system": "anhydrous", "electrolyte": True,
     "note": "aluminium salt provides the antiperspirant action; base kept electrolyte-tolerant"},
    {"name": "deodorant", "kind": "required_active",
     "detect": ["deodorant", "deodoriser", "deodorizer", "body odour", "body odor", "odour control", "odor control"],
     "active_keywords": ["zinc ricinoleate", "triethyl citrate", "farnesol", "caprylyl glycol",
                          "glyceryl caprylate", "zinc pca", "ethylhexylglycerin"],
     "active_role": "Deodorant active", "pct": (0.3, 3), "count": (1, 2),
     "required": False, "default_system": None, "note": "odour-control active"},
]

# UV-filter knowledge. eu_max/us_max = regulatory caps (% w/w); us_max None = not in US OTC monograph.
# spf_eff / uva_eff = indicative protection units contributed per 1% (industry rough guidance, ±30%).
FILTER_DB = [
    {"key": "ethylhexyl methoxycinnamate", "band": "UVB", "eu_max": 10.0, "us_max": 7.5,  "sol": "oil",     "spf_eff": 1.2, "uva_eff": 0.05},
    {"key": "butyl methoxydibenzoylmethane","band": "UVA", "eu_max": 5.0,  "us_max": 3.0,  "sol": "oil",     "spf_eff": 0.4, "uva_eff": 1.5},
    {"key": "octocrylene",                 "band": "UVB", "eu_max": 10.0, "us_max": 10.0, "sol": "oil",     "spf_eff": 0.8, "uva_eff": 0.25},
    {"key": "homosalate",                  "band": "UVB", "eu_max": 7.34, "us_max": 15.0, "sol": "oil",     "spf_eff": 0.45,"uva_eff": 0.0},
    {"key": "ethylhexyl salicylate",       "band": "UVB", "eu_max": 5.0,  "us_max": 5.0,  "sol": "oil",     "spf_eff": 0.5, "uva_eff": 0.0},
    {"key": "bis-ethylhexyloxyphenol methoxyphenyl triazine", "band": "broad", "eu_max": 10.0, "us_max": None, "sol": "oil", "spf_eff": 1.6, "uva_eff": 1.2},
    {"key": "benzotriazolyl tetramethylbutylphenol", "band": "broad", "eu_max": 10.0, "us_max": None, "sol": "oil", "spf_eff": 1.2, "uva_eff": 1.0},
    {"key": "diethylamino hydroxybenzoyl hexyl benzoate", "band": "UVA", "eu_max": 10.0, "us_max": None, "sol": "oil", "spf_eff": 0.4, "uva_eff": 1.2},
    {"key": "diethylhexyl butamido triazone", "band": "UVB", "eu_max": 10.0, "us_max": None, "sol": "oil", "spf_eff": 1.6, "uva_eff": 0.2},
    {"key": "ethylhexyl triazone",         "band": "UVB", "eu_max": 5.0,  "us_max": None, "sol": "oil",     "spf_eff": 2.0, "uva_eff": 0.1},
    {"key": "phenylbenzimidazole sulfonic acid", "band": "UVB", "eu_max": 8.0, "us_max": 4.0, "sol": "water", "spf_eff": 1.0, "uva_eff": 0.05},
    {"key": "terephthalylidene dicamphor sulfonic acid", "band": "UVA", "eu_max": 10.0, "us_max": None, "sol": "water", "spf_eff": 0.5, "uva_eff": 0.8},
    {"key": "disodium phenyl dibenzimidazole tetrasulfonate", "band": "UVA", "eu_max": 10.0, "us_max": None, "sol": "water", "spf_eff": 0.5, "uva_eff": 1.0},
    {"key": "drometrizole trisiloxane",    "band": "broad","eu_max": 15.0, "us_max": None, "sol": "oil",     "spf_eff": 1.0, "uva_eff": 0.8},
    {"key": "polysilicone-15",             "band": "UVB", "eu_max": 10.0, "us_max": None, "sol": "oil",     "spf_eff": 0.4, "uva_eff": 0.1},
    {"key": "tris-biphenyl triazine",      "band": "broad","eu_max": 10.0, "us_max": None, "sol": "oil",     "spf_eff": 1.5, "uva_eff": 0.8},
    {"key": "titanium dioxide",            "band": "broad","eu_max": 25.0, "us_max": 25.0, "sol": "mineral", "spf_eff": 1.0, "uva_eff": 0.3},
    {"key": "zinc oxide",                  "band": "broad","eu_max": 25.0, "us_max": 25.0, "sol": "mineral", "spf_eff": 0.6, "uva_eff": 0.5},
]
AVO = "butyl methoxydibenzoylmethane"
AVO_STABILIZERS = ["octocrylene", "bis-ethylhexyloxyphenol methoxyphenyl triazine", "benzotriazolyl tetramethylbutylphenol"]
PEARL_MARKERS = ["mica", "fluorphlogopite", "borosilicate", "bismuth", "tin oxide",
                 "iron oxide", "ci 77", "ci 42", "ci 75", "carmine", "calcium sodium"]


def _rm_view(rm: RawMaterial, active: Optional[ActiveProfile]) -> dict:
    return {"id": rm.id, "trade": rm.trade_name, "inci": rm.inci_name or "",
            "category": rm.ingredient_category or "", "functions": rm.functions or [],
            "use_min": rm.use_level_min, "use_max": rm.use_level_max,
            "nat": rm.natural_origin_index, "cost": rm.cost, "rating": rm.internal_rating,
            "complete": rm.completeness_score, "electrolyte_sensitive": bool(rm.electrolyte_sensitive),
            "active": active}


def _hay(v: dict) -> str:
    return _norm(v["inci"]) + " | " + _norm(v["category"]) + " | " + " ".join(_norm(f) for f in v["functions"])


def _matches(slot_match: dict, v: dict) -> bool:
    hay = _hay(v)
    return any(kw in hay for kw in slot_match.get("any", []))


def _kw_hit(v: dict, keywords) -> bool:
    hay = _hay(v)
    return any(kw in hay for kw in keywords)


def _excluded(v: dict, free_keys: List[str]) -> bool:
    return any(_ingredient_hits_exclusion(k, v["inci"], v["category"]) for k in free_keys)


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def _choose_pct(v: dict, lo: float, hi: float) -> float:
    mid = (lo + hi) / 2
    if v["use_min"] is not None and v["use_max"] is not None and v["use_max"] >= v["use_min"]:
        target = _clamp(mid, v["use_min"], v["use_max"])
    elif v["use_max"] is not None:
        target = min(mid, v["use_max"])
    elif v["use_min"] is not None:
        target = max(mid, v["use_min"])
    else:
        target = mid
    return round(target, 2)


def _score(v: dict, brief: dict, prefer: Optional[str] = None) -> float:
    s = 0.0
    if v["use_min"] is not None or v["use_max"] is not None:
        s += 1.0
    if v["inci"]:
        s += 0.3
    if (brief.get("naturalness_min") is not None or prefer == "natural") and v["nat"] is not None:
        s += 1.5 * v["nat"]
    if (brief.get("cost_max") is not None or prefer == "cheap") and v["cost"] is not None:
        s += 1.0 / (1 + v["cost"] / 10.0)
    if v["rating"]:
        s += 0.1 * v["rating"]
    if v["complete"]:
        s += 0.003 * v["complete"]
    return s


def _ph_note_for(inci: str) -> str:
    n = _norm(inci or "")
    for kw, lo, hi, _note in ACTIVE_PH_WINDOWS:
        if kw in n:
            return f"prefers pH {lo}–{hi}"
    return ""


def _why(role: str, v: dict, pct: float, n: int, brief: dict, extra: str = "") -> str:
    bits = [f"{role} at {pct}%"]
    if brief.get("naturalness_min") is not None and v["nat"] is not None:
        factor = f"chosen for natural origin {round(v['nat'] * 100)}%"
    elif brief.get("cost_max") is not None and v["cost"] is not None:
        factor = f"chosen as a lower-cost option (${v['cost']}/kg)"
    else:
        factor = "best-matching material in the library"
    if n and n > 1:
        factor += f" of {n} candidates"
    bits.append(factor)
    if v["use_min"] is not None or v["use_max"] is not None:
        lo = v["use_min"] if v["use_min"] is not None else 0
        hi = v["use_max"] if v["use_max"] is not None else "?"
        bits.append(f"within its {lo}–{hi}% use level")
    pn = _ph_note_for(v["inci"])
    if pn:
        bits.append(pn)
    if extra:
        bits.append(extra)
    return "; ".join(bits) + "."


def detect_intents(brief: dict) -> List[dict]:
    text = " ".join([_norm(brief.get("goal") or ""), _norm(brief.get("product_type") or ""),
                     " ".join(_norm(c) for c in brief.get("claims", []))])
    out = []
    for intent in PRODUCT_INTENTS:
        if any(d in text for d in intent["detect"]):
            out.append(intent)
    return out


def _claim_keywords(brief: dict) -> List[str]:
    kws = set()
    goal = _norm(brief.get("goal") or "")
    for c in list(brief.get("claims", [])):
        cn = _norm(c)
        kws.add(cn)
        for k, hints in CLAIM_ACTIVE_HINTS.items():
            if cn == k or cn in k or k in cn:
                kws.update(hints)
    for k, hints in CLAIM_ACTIVE_HINTS.items():
        if k in goal:
            kws.update(hints)
    return [k for k in kws if k]


# one ingredient per active *family* — three vitamin-C forms in one formula is
# redundancy, not potency. First substring hit wins.
ACTIVE_FAMILY_KEYS = ["ascorb", "retin", "tocopher", "niacinamide", "salicyl", "glycolic",
                      "lactic acid", "mandelic", "hyaluron", "bakuchiol", "azelaic",
                      "kojic", "arbutin", "tranexamic", "ceramide", "panthenol", "caffeine"]

def _active_family(inci: str):
    n = _norm(inci or "")
    return next((k for k in ACTIVE_FAMILY_KEYS if k in n), None)


# --------------------------------------------------------------------------- #
# UV filters
# --------------------------------------------------------------------------- #
def _classify_filter(v_or_inci):
    inci = _norm(v_or_inci["inci"] if isinstance(v_or_inci, dict) else (v_or_inci or ""))
    for f in FILTER_DB:
        if f["key"] in inci:
            return f
    return None


def _is_uv_filter(v: dict) -> bool:
    cat = _norm(v["category"]); inci = _norm(v["inci"]); funcs = " ".join(_norm(f) for f in v["functions"])
    if "colorant" in cat:
        return False
    if any(m in inci for m in PEARL_MARKERS):
        if inci.strip() not in ("titanium dioxide", "zinc oxide"):
            return False
    if _classify_filter(v):
        return True
    if ("sunscreen" in funcs or "uv filter" in funcs or funcs.strip() == "uv") and "booster" not in funcs:
        return True
    return False


def spf_estimate_for_pairs(pairs: List[tuple]) -> dict:
    """pairs = [(inci, pct)]. Indicative in-silico estimate, NOT a measurement."""
    spf, uva, matched = 0.0, 0.0, []
    for inci, pct in pairs:
        f = _classify_filter(inci)
        if not f or not pct:
            continue
        spf += pct * f["spf_eff"]
        uva += pct * f["uva_eff"]
        matched.append({"inci": inci, "pct": pct, "band": f["band"]})
    if not matched:
        return {"spf": None, "uva_pf": None, "broad_ok": None, "filters": []}
    spf = round(spf, 1)
    uva = round(uva, 1)
    broad = (uva >= spf / 3.0) and spf > 0
    return {"spf": spf, "uva_pf": uva, "broad_ok": broad, "filters": matched,
            "note": "In-silico indicative estimate (±30% or more). Use a spectral simulator (e.g. BASF) "
                    "for a better estimate; SPF/UVA claims require ISO 24444/24443 testing."}


def _market_cap(f: dict, market: str) -> Optional[float]:
    if market == "US":
        return f["us_max"]
    if market == "global":
        if f["us_max"] is None:
            return None
        return min(f["eu_max"], f["us_max"])
    return f["eu_max"]


def _pick_filters(pool: List[dict], brief: dict, used: set, anhydrous: bool = False) -> dict:
    market = (brief.get("market") or "EU")
    if market not in ("EU", "US", "global"):
        market = "EU"
    text = _norm(brief.get("goal") or "") + " " + " ".join(_norm(c) for c in brief.get("claims", []))
    mineral_only = bool(brief.get("mineral")) or any(t in text for t in ("mineral", "physical", "reef"))
    spf_target = brief.get("spf_target")

    cands = [v for v in pool if v["id"] not in used and _is_uv_filter(v)]
    enriched = []
    for v in cands:
        info = _classify_filter(v)
        if not info:
            info = {"key": None, "band": None, "eu_max": 10.0, "us_max": None, "sol": "oil", "spf_eff": 0.5, "uva_eff": 0.2}
        cap = _market_cap(info, market)
        if cap is None:
            continue                      # not permitted in this market
        if mineral_only and info["sol"] != "mineral":
            continue
        if anhydrous and info["sol"] == "water":
            continue
        if v["use_max"] is not None:
            cap = min(cap, v["use_max"])
        enriched.append((v, info, cap))

    band_rank = {"broad": 0, "UVA": 1, "UVB": 2, None: 3}
    enriched.sort(key=lambda t: (band_rank[t[1]["band"]], -t[1]["spf_eff"], -_score(t[0], brief)))

    chosen: List[dict] = []   # each: {v, info, cap, pct}
    warnings: List[str] = []
    seen_subs = set()
    bands = set()

    def est_now():
        return spf_estimate_for_pairs([(c["v"]["inci"], c["pct"]) for c in chosen])

    def has_key(key):
        return any(c["info"]["key"] == key for c in chosen)

    PRACTICAL_TOTAL = 32.0   # beyond ~32% total filters the product stops being makeable/wearable
    init_dose = {"broad": 5.0, "UVA": 3.0, "UVB": 4.0, None: 3.0}
    max_initial = 2 if mineral_only else 3
    for v, info, cap in enriched:
        if len(chosen) >= 6:
            break
        if info["key"] and info["key"] in seen_subs:
            continue
        # photostability: never combine avobenzone with octinoxate
        if info["key"] == "ethylhexyl methoxycinnamate" and has_key(AVO):
            warnings.append("Skipped octinoxate: it photo-destabilises the avobenzone already in the system.")
            continue
        if info["key"] == AVO and has_key("ethylhexyl methoxycinnamate"):
            continue
        pct = round(min(init_dose[info["band"]], cap), 2)
        if pct <= 0:
            continue
        total = sum(c["pct"] for c in chosen)
        if info["band"] == "UVB" and "UVB" in bands and total >= PRACTICAL_TOTAL * 0.6:
            continue  # one UVB seed is enough — the budget doser raises/adds later if the target needs it
        chosen.append({"v": v, "info": info, "cap": cap, "pct": pct})
        used.add(v["id"])
        if info["key"]:
            seen_subs.add(info["key"])
        if info["band"]:
            bands.add(info["band"])
        e = est_now()
        cov = ("UVB" in bands or "broad" in bands) and ("UVA" in bands or "broad" in bands)
        if cov and len(chosen) >= max_initial and (not spf_target or (e["spf"] or 0) >= spf_target):
            break

    # avobenzone needs a photostabiliser
    if has_key(AVO) and not any(has_key(k) for k in AVO_STABILIZERS):
        stab = next(((v, i, c) for v, i, c in enriched
                     if i["key"] in AVO_STABILIZERS and i["key"] not in seen_subs), None)
        if stab:
            v, i, c = stab
            chosen.append({"v": v, "info": i, "cap": c, "pct": round(min(7.0, c), 2)})
            used.add(v["id"]); seen_subs.add(i["key"]); bands.add(i["band"])
            warnings.append(f"Added {v['inci']} to photostabilise avobenzone.")
        else:
            warnings.append("Avobenzone selected without a photostabiliser (octocrylene / Tinosorb) in the library — expect photodegradation.")

    # SPF-target dosing under the practical budget: spend % on the most SPF-efficient
    # filters first, then rebalance toward UVA until UVA-PF ≥ SPF/3.
    def budget_left():
        return PRACTICAL_TOTAL - sum(c["pct"] for c in chosen)

    if spf_target and chosen:
        for _round in range(3):
            e = est_now()
            needed = spf_target - (e["spf"] or 0)
            if needed <= 0:
                break
            for c in sorted(chosen, key=lambda c: -c["info"]["spf_eff"]):
                if needed <= 0 or budget_left() <= 0.05:
                    break
                eff = c["info"]["spf_eff"] or 0.01
                bump = min(c["cap"] - c["pct"], budget_left(), needed / eff)
                if bump > 0.05:
                    c["pct"] = round(c["pct"] + bump, 2)
                    needed -= bump * eff
            if needed <= 0 or budget_left() <= 0.05:
                break
            nxt = next(((v, i, c) for v, i, c in enriched
                        if v["id"] not in used and (not i["key"] or i["key"] not in seen_subs)
                        and not (i["key"] == "ethylhexyl methoxycinnamate" and has_key(AVO))
                        and not (i["key"] == AVO and has_key("ethylhexyl methoxycinnamate"))), None)
            if not nxt:
                break
            v, i, c = nxt
            chosen.append({"v": v, "info": i, "cap": c, "pct": round(min(5.0, c, budget_left()), 2)})
            used.add(v["id"])
            if i["key"]:
                seen_subs.add(i["key"])
            bands.add(i["band"])

        # UVA rebalance: EU broad-spectrum needs UVA-PF ≥ SPF/3
        e = est_now()
        if (e["spf"] or 0) > 0 and (e["uva_pf"] or 0) < e["spf"] / 3.0:
            for c in sorted(chosen, key=lambda c: -c["info"]["uva_eff"]):
                e = est_now()
                deficit = e["spf"] / 3.0 - (e["uva_pf"] or 0)
                if deficit <= 0:
                    break
                ue = c["info"]["uva_eff"]
                if ue < 0.3:
                    continue
                bump = min(c["cap"] - c["pct"], budget_left(), deficit / ue)
                if bump > 0.05:
                    c["pct"] = round(c["pct"] + bump, 2)
            e = est_now()
            if (e["uva_pf"] or 0) < e["spf"] / 3.0 and budget_left() > 1:
                uva_next = next(((v, i, c) for v, i, c in sorted(enriched, key=lambda t: -t[1]["uva_eff"])
                                 if v["id"] not in used and i["uva_eff"] >= 0.5
                                 and (not i["key"] or i["key"] not in seen_subs)), None)
                if uva_next:
                    v, i, c = uva_next
                    chosen.append({"v": v, "info": i, "cap": c, "pct": round(min(5.0, c, budget_left()), 2)})
                    used.add(v["id"])
                    if i["key"]:
                        seen_subs.add(i["key"])
                    bands.add(i["band"])
                    warnings.append(f"Added {v['inci']} to bring UVA-PF up toward the ⅓-of-SPF rule.")

        e = est_now()
        if (e["spf"] or 0) < spf_target:
            warnings.append(f"Within the practical ~{PRACTICAL_TOTAL:.0f}% filter budget and {market} caps the estimated SPF is "
                            f"≈ {e['spf']} vs target {spf_target}. Reaching it needs more efficient filters in the library "
                            "(e.g. Ethylhexyl Triazone, Tinosorb S) — adding load beyond this is rarely viable.")

    # safety net: never exceed the practical load
    total_now = sum(c["pct"] for c in chosen)
    if total_now > PRACTICAL_TOTAL + 0.05:
        scale = PRACTICAL_TOTAL / total_now
        for c in chosen:
            c["pct"] = round(c["pct"] * scale, 2)
        warnings.append(f"Filter load trimmed to a practical {PRACTICAL_TOTAL}% total (was {round(total_now, 1)}%).")

    est = est_now()
    total = round(sum(c["pct"] for c in chosen), 2)
    items, us_blocked = [], []
    for c in chosen:
        v, info, pct = c["v"], c["info"], c["pct"]
        bandtxt = {"broad": "broad-spectrum (UVA+UVB)", "UVA": "UVA", "UVB": "UVB", None: "UV"}[info["band"]]
        capmkt = _market_cap(info, market)
        extra = f"{bandtxt} filter ({market} max {capmkt}%; ≈{info['spf_eff']} SPF unit/%)"
        if market == "EU" and info["us_max"] is None:
            extra += "; EU-approved, NOT US-approved"
            us_blocked.append(v["inci"])
        phase = ("A" if anhydrous else ("A" if info["sol"] == "water" else "B"))
        if info["key"] == "phenylbenzimidazole sulfonic acid":
            extra += "; pre-neutralise (TEA/NaOH) to dissolve"
        items.append({"raw_material_id": v["id"], "trade": v["trade"], "inci": v["inci"],
                      "function": "UV filter", "role": "UV filter", "is_active": True,
                      "percent": pct, "phase": phase,
                      "rationale": _why("UV filter", v, pct, len(enriched), brief, extra)})

    covers_uva = ("UVA" in bands) or ("broad" in bands)
    if not chosen:
        scope = {"US": "US-permitted ", "global": "globally-permitted ", "EU": ""}[market]
        warnings.append(f"No usable {scope}UV filters found in the library — cannot build a functional sunscreen for this market.")
    else:
        if "UVB" not in bands and "broad" not in bands:
            warnings.append("No clear UVB filter selected — UVB protection may be insufficient.")
        if not covers_uva:
            warnings.append("No UVA/broad-spectrum filter — result may not pass broad-spectrum; add a UVA filter.")
        if est["broad_ok"] is False:
            warnings.append("Estimated UVA-PF is below 1/3 of SPF (EU broad-spectrum rule) — raise UVA filters.")
        if total > 25:
            warnings.append(f"High filter load ({total}%) — expect heavy skin feel; add dry-touch esters and check solubility of organic filters.")
        if us_blocked:
            warnings.append("EU-only filters in use (" + ", ".join(dict.fromkeys(us_blocked)) + ") — reformulate for the US market (set Market = US).")
    return {"items": items, "total": total, "bands": sorted(b for b in bands if b),
            "broad_spectrum": bool(covers_uva and ("UVB" in bands or "broad" in bands)),
            "estimate": est, "market": market, "warnings": warnings}


# --------------------------------------------------------------------------- #
# System skeletons
# --------------------------------------------------------------------------- #
def _templates():
    EMOLLIENT = ["emollient", "ester", "triglyceride", "caprylic", "squalane", "oil", "jojoba", "isononanoate", "isopropyl"]
    WO_EMULS = ["polyglyceryl-3 polyricinoleate", "pgpr", "polyglyceryl-2 dipolyhydroxystearate",
                "peg-30 dipolyhydroxystearate", "sorbitan oleate", "sorbitan isostearate",
                "cetyl peg/ppg", "lanolin alcohol", "w/o emulsif"]
    return {
        "OW": {"balance": "qs_water", "kind": "leaveon", "slots": [
            {"role": "Water", "phase": "A", "match": {"any": ["aqua", "water"]}, "qs": True, "required": True},
            {"role": "Chelator", "phase": "A", "match": {"any": ["chelat", "edta", "phytate", "gluconate"]}, "pct": (0.1, 0.2), "count": (0, 1)},
            {"role": "Humectant", "phase": "A", "match": {"any": ["humectant", "glycerin", "glycol", "betaine", "panthenol"]}, "pct": (3, 5), "count": (1, 2)},
            {"role": "Gelling agent", "phase": "A", "match": {"any": ["rheolog", "thicken", "gum", "carbomer", "cellulose", "acrylate"]}, "pct": (0.2, 0.6), "count": (0, 1), "rheology": True},
            {"role": "Primary emulsifier", "phase": "B", "match": {"any": ["emulsif"]}, "pct": (3, 5), "count": (1, 1), "required": True},
            {"role": "Co-emulsifier / consistency", "phase": "B", "match": {"any": ["cetearyl alcohol", "cetyl alcohol", "stearyl alcohol", "co-emulsif", "fatty alcohol"]}, "pct": (1, 3), "count": (0, 1)},
            {"role": "Emollient", "phase": "B", "match": {"any": EMOLLIENT}, "pct": (3, 6), "count": (2, 3)},
            {"role": "Antioxidant", "phase": "B", "match": {"any": ["antioxidant", "tocopherol"]}, "pct": (0.1, 0.5), "count": (0, 1)},
            {"role": "Active", "phase": "C", "active": True, "count": (0, 3)},
            {"role": "Preservative", "phase": "C", "match": {"any": ["preservativ"]}, "pct": (0.8, 1.0), "count": (1, 1), "required": True},
            {"role": "pH adjuster", "phase": "C", "match": {"any": ["citric", "sodium hydroxide", "lactic acid", "triethanolamine", "ph adjust"]}, "pct": (0.1, 0.2), "count": (0, 1), "note": "adjust to target pH"},
        ]},
        "WO": {"balance": "qs_water", "kind": "leaveon", "slots": [
            {"role": "Water", "phase": "A", "match": {"any": ["aqua", "water"]}, "qs": True, "required": True},
            {"role": "Electrolyte stabiliser", "phase": "A", "match": {"any": ["magnesium sulfate", "sodium chloride"]}, "pct": (0.5, 1.0), "count": (0, 1), "note": "salts stabilise the internal water phase of W/O"},
            {"role": "Humectant", "phase": "A", "match": {"any": ["humectant", "glycerin", "glycol", "betaine"]}, "pct": (3, 5), "count": (1, 1)},
            {"role": "W/O emulsifier", "phase": "B", "match": {"any": WO_EMULS}, "pct": (3, 6), "count": (1, 1), "required": True},
            {"role": "Consistency wax", "phase": "B", "match": {"any": ["wax", "cera alba", "beeswax", "candelilla", "microcrystalline"]}, "pct": (1, 3), "count": (0, 1)},
            {"role": "Emollient", "phase": "B", "match": {"any": EMOLLIENT}, "pct": (6, 9), "count": (2, 3)},
            {"role": "Butter", "phase": "B", "match": {"any": ["butter", "occlusive"]}, "pct": (3, 6), "count": (0, 1)},
            {"role": "Antioxidant", "phase": "B", "match": {"any": ["antioxidant", "tocopherol"]}, "pct": (0.1, 0.5), "count": (0, 1)},
            {"role": "Active", "phase": "C", "active": True, "count": (0, 2)},
            {"role": "Preservative", "phase": "C", "match": {"any": ["preservativ"]}, "pct": (0.8, 1.0), "count": (1, 1), "required": True},
        ]},
        "gel_cream": {"balance": "qs_water", "kind": "leaveon", "slots": [
            {"role": "Water", "phase": "A", "match": {"any": ["aqua", "water"]}, "qs": True, "required": True},
            {"role": "Chelator", "phase": "A", "match": {"any": ["chelat", "edta", "phytate"]}, "pct": (0.1, 0.2), "count": (0, 1)},
            {"role": "Humectant", "phase": "A", "match": {"any": ["humectant", "glycerin", "glycol", "betaine"]}, "pct": (3, 5), "count": (1, 2)},
            {"role": "Gelling emulsifier", "phase": "A", "match": {"any": ["acrylate", "carbomer", "emulsif"]}, "pct": (1, 3), "count": (1, 1), "required": True, "rheology": True},
            {"role": "Emollient", "phase": "B", "match": {"any": EMOLLIENT}, "pct": (2, 4), "count": (1, 2)},
            {"role": "Active", "phase": "C", "active": True, "count": (0, 3)},
            {"role": "Preservative", "phase": "C", "match": {"any": ["preservativ"]}, "pct": (0.8, 1.0), "count": (1, 1), "required": True},
            {"role": "pH adjuster", "phase": "C", "match": {"any": ["citric", "sodium hydroxide", "ph adjust"]}, "pct": (0.1, 0.2), "count": (0, 1)},
        ]},
        "aqueous": {"balance": "qs_water", "kind": "leaveon", "slots": [
            {"role": "Water", "phase": "A", "match": {"any": ["aqua", "water"]}, "qs": True, "required": True},
            {"role": "Humectant", "phase": "A", "match": {"any": ["humectant", "glycerin", "glycol", "betaine"]}, "pct": (2, 4), "count": (1, 2)},
            {"role": "Gelling agent", "phase": "A", "match": {"any": ["rheolog", "thicken", "gum", "carbomer", "cellulose", "acrylate"]}, "pct": (0.3, 0.8), "count": (0, 1), "rheology": True},
            {"role": "Active", "phase": "B", "active": True, "count": (0, 3)},
            {"role": "Preservative", "phase": "B", "match": {"any": ["preservativ"]}, "pct": (0.8, 1.0), "count": (1, 1), "required": True},
            {"role": "pH adjuster", "phase": "B", "match": {"any": ["citric", "sodium hydroxide", "ph adjust"]}, "pct": (0.1, 0.2), "count": (0, 1)},
        ]},
        "surfactant": {"balance": "qs_water", "kind": "cleanser", "slots": [
            {"role": "Water", "phase": "A", "match": {"any": ["aqua", "water"]}, "qs": True, "required": True},
            {"role": "Primary surfactant", "phase": "A", "match": {"any": ["surfactant", "glucoside", "sulfosuccinate", "isethionate", "sarcosinate", "taurate", "sci", "sulfate"]}, "pct": (8, 14), "count": (1, 1), "required": True},
            {"role": "Secondary surfactant", "phase": "A", "match": {"any": ["betaine", "amphoacetate", "cocamidopropyl", "glucoside"]}, "pct": (3, 6), "count": (0, 1)},
            {"role": "Humectant", "phase": "A", "match": {"any": ["humectant", "glycerin", "betaine"]}, "pct": (2, 4), "count": (0, 1)},
            {"role": "Thickener", "phase": "A", "match": {"any": ["thicken", "peg-150", "sodium chloride", "gum", "cellulose"]}, "pct": (0.5, 1.5), "count": (0, 1), "rheology": True},
            {"role": "Active", "phase": "B", "active": True, "count": (0, 2)},
            {"role": "Preservative", "phase": "B", "match": {"any": ["preservativ"]}, "pct": (0.8, 1.0), "count": (1, 1), "required": True},
            {"role": "pH adjuster", "phase": "B", "match": {"any": ["citric", "lactic acid", "ph adjust"]}, "pct": (0.2, 0.4), "count": (0, 1)},
        ]},
        "anhydrous": {"balance": "qs_fill", "kind": "leaveon", "slots": [
            {"role": "Emollient oils", "phase": "A", "match": {"any": EMOLLIENT}, "pct": (10, 22), "count": (2, 3)},
            {"role": "Butter", "phase": "A", "match": {"any": ["butter", "occlusive"]}, "pct": (10, 20), "count": (1, 2)},
            {"role": "Wax", "phase": "A", "match": {"any": ["wax", "cera alba", "beeswax", "candelilla", "carnauba"]}, "pct": (6, 14), "count": (1, 1)},
            {"role": "Antioxidant", "phase": "B", "match": {"any": ["antioxidant", "tocopherol"]}, "pct": (0.2, 0.5), "count": (0, 1)},
            {"role": "Active", "phase": "B", "active": True, "count": (0, 2)},
        ]},
        "anhydrous_oil": {"balance": "qs_fill", "kind": "leaveon", "slots": [
            {"role": "Emollient oils", "phase": "A", "match": {"any": EMOLLIENT}, "pct": (12, 28), "count": (3, 4)},
            {"role": "Dry-touch ester", "phase": "A", "match": {"any": ["isononanoate", "isopropyl", "coco-caprylate", "ethylhexyl", "neopentanoate"]}, "pct": (8, 16), "count": (0, 1)},
            {"role": "Antioxidant", "phase": "B", "match": {"any": ["antioxidant", "tocopherol"]}, "pct": (0.2, 0.5), "count": (0, 1)},
            {"role": "Active", "phase": "B", "active": True, "count": (0, 2)},
        ]},
    }


_METHOD = {
    "OW": "Heat Phase A (water phase) and Phase B (oil phase) separately to 75–80 °C. Add B into A under homogenisation (2–3 min high shear), then switch to sweep mixing and cool. Below 40 °C add Phase C items one at a time, mixing until uniform.{ph} Compensate evaporated water to 100%.",
    "WO": "Heat Phase A (internal water) and Phase B (oil/emulsifier, continuous) separately to 75–80 °C. Add A slowly into B under continuous homogenisation, then cool with gentle anchor stirring (shear breaks W/O). Below 40 °C add Phase C.{ph}",
    "gel_cream": "Disperse the gelling emulsifier in Phase A; heat A and B to 70–75 °C if waxy esters are present, otherwise process warm/cold. Combine under homogenisation, cool, add Phase C below 40 °C.{ph}",
    "aqueous": "Cold process: disperse gums/gelling agents into the water with high shear until fully hydrated, add remaining Phase A, then Phase B items one at a time.{ph}",
    "surfactant": "Cold/warm process: dissolve surfactants gently in water (avoid aeration), add humectants and thickener, then Phase B.{ph} Adjust viscosity last (salt curve if applicable).",
    "anhydrous": "Melt waxes and butters at 70–75 °C (Phase A), add liquid oils, mix until clear/uniform. Cool with stirring; below 40–45 °C add Phase B (actives/antioxidant). Pour at the lowest workable temperature.",
    "anhydrous_oil": "Blend the oils (Phase A) at room temperature or with gentle warming (≤40 °C). Add Phase B with stirring until uniform.",
}
_PHASE_TEMPS = {
    "OW": {"A": 78, "B": 78, "C": 38}, "WO": {"A": 78, "B": 78, "C": 38},
    "gel_cream": {"A": 72, "B": 72, "C": 38}, "aqueous": {"A": 25, "B": 25},
    "surfactant": {"A": 30, "B": 25}, "anhydrous": {"A": 73, "B": 42}, "anhydrous_oil": {"A": 30, "B": 25},
}


# Library cache: loading ~2,600 ORM rows per ✨/⚖ call is the slow part on modest
# machines. Key on (row count, max id, max active id); any import changes it.
_LIB_CACHE: dict = {"sig": None, "rms": None, "actives": None}

def _cached_library(session: Session):
    from sqlalchemy import func
    n, mx = session.exec(select(func.count(RawMaterial.id), func.max(RawMaterial.id))).one()
    amx = session.exec(select(func.max(ActiveProfile.id))).one()
    sig = (n, mx, amx)
    if _LIB_CACHE["sig"] != sig:
        rms = session.exec(select(RawMaterial)).all()
        actives = {a.raw_material_id: a for a in session.exec(select(ActiveProfile)).all()}
        # detach so cached objects survive the request session
        for o in rms:
            session.expunge(o)
        for o in actives.values():
            session.expunge(o)
        _LIB_CACHE.update(sig=sig, rms=rms, actives=actives)
    return _LIB_CACHE["rms"], _LIB_CACHE["actives"]


def propose(session: Session, brief: dict) -> dict:
    intents = detect_intents(brief)
    intent_names = [i["name"] for i in intents]

    cat = get_category(brief.get("category"))
    cat_intent = category_intent(brief.get("category"))
    if cat_intent and cat_intent not in intent_names:
        for pi in PRODUCT_INTENTS:
            if pi["name"] == cat_intent:
                intents.append(pi); intent_names.append(cat_intent)

    system = brief.get("system_type")
    if cat:
        system = cat["system"]
    if not system:
        for i in intents:
            if i.get("default_system"):
                system = i["default_system"]; break
    system = system or "OW"
    templates = _templates()
    if system not in templates:
        system = "OW"
    tpl = templates[system]
    free_keys = [_exclusion_key(x) for x in brief.get("free_from", []) if x]

    rms, actives_by_rm = _cached_library(session)
    pool = [_rm_view(rm, actives_by_rm.get(rm.id)) for rm in rms]
    pool = [v for v in pool if not _excluded(v, free_keys)]

    used = set()
    phases: Dict[str, list] = {}
    warnings: List[str] = []
    oil_total = 0.0
    is_anhydrous = system in ("anhydrous", "anhydrous_oil")
    is_sun = any(i["kind"] == "sunscreen" for i in intents)
    high_electrolyte = any(i.get("electrolyte") for i in intents) or any(
        is_electrolyte_source(x) for x in brief.get("required_inci", []) if x)

    def add(item, phase):
        phases.setdefault(phase, []).append(item)

    # 1) must-include INCIs — exact INCI beats prefix beats substring, so
    #    "ascorbic acid" lands on L-AA, not Ethyl Ascorbic Acid
    used_families: set = set()
    for raw_req in [x for x in brief.get("required_inci", []) if x]:
        needle = _norm(raw_req)
        def _req_rank(v):
            ni, nt = _norm(v["inci"]), _norm(v["trade"])
            if ni == needle or nt == needle:
                return 0
            if ni.startswith(needle) or nt.startswith(needle):
                return 1
            if needle in ni or needle in nt:
                return 2
            return 9
        ranked = sorted((v for v in pool if v["id"] not in used and _req_rank(v) < 9),
                        key=lambda v: (_req_rank(v), len(_norm(v["inci"]))))
        m = ranked[0] if ranked else None
        if m is None:
            warnings.append(f"Required ingredient “{raw_req}” was not found in the library — it was NOT added. Import it if you need it.")
            continue
        substitute = _req_rank(m) > 0
        if substitute:
            warnings.append(f"No exact “{raw_req}” in the library — using the closest match, {m['inci']} ({m['trade']}). "
                            f"Add the exact material if the brief depends on it.")
        pct = _choose_pct(m, 1, 4); used.add(m["id"])
        fam = _active_family(m["inci"])
        if fam:
            used_families.add(fam)
        why = f"Included on request at {pct}%."
        if substitute:
            why = f"Closest library match to requested “{raw_req}” — included at {pct}%."
        add({"raw_material_id": m["id"], "trade": m["trade"], "inci": m["inci"],
             "function": (m["functions"][0] if m["functions"] else None), "role": "Requested ingredient",
             "percent": pct, "rationale": why}, "B" if is_anhydrous else "C")

    # 2) intent required-actives injected as slots
    extra_slots = []
    for intent in intents:
        if intent["kind"] != "required_active":
            continue
        extra_slots.append({
            "role": intent["active_role"], "phase": ("B" if is_anhydrous else "C"),
            "match": {"any": intent["active_keywords"]}, "exclude": intent.get("exclude_keywords", []),
            "pct": intent["pct"], "count": intent["count"], "required": intent["required"],
            "is_active": True, "note": intent.get("note"), "intent": intent["name"],
        })
    slots = extra_slots + list(tpl["slots"])
    # sunscreen water-resistance: film former
    if is_sun and not is_anhydrous:
        slots.append({"role": "Film former (water resistance)", "phase": "B",
                      "match": {"any": ["film former", "film-form", "acrylates copolymer", "vp/eicosene",
                                         "vp/hexadecene", "trimethylsiloxysilicate", "polyester-"]},
                      "pct": (1, 3), "count": (0, 1), "note": "improves water resistance and film uniformity (helps real-world SPF)"})

    # Roles handled by the dedicated formulation-intelligence builders below
    # (HLB-matched emulsifier system, emollient spreading cascade, broad-spectrum
    # preservation). Remove them from the generic keyword walk so we don't pick twice.
    smart_emulsion = system in ("OW", "WO", "gel_cream")
    do_cascade = smart_emulsion
    do_hlb = system in ("OW", "WO")
    do_preservation = tpl["balance"] == "qs_water"
    strip_roles = set()
    if do_cascade:
        strip_roles |= {"Emollient"}
    if do_hlb:
        strip_roles |= {"Primary emulsifier", "Co-emulsifier / consistency", "W/O emulsifier"}
    if do_preservation:
        strip_roles |= {"Preservative"}
    slots = [s for s in slots if s["role"] not in strip_roles]

    # 3) walk slots
    for slot in slots:
        if slot.get("qs"):
            continue
        cmin, cmax = slot.get("count", (1, 1))

        if slot.get("active"):
            keywords = _claim_keywords(brief)
            if not keywords:
                continue
            cands = [v for v in pool if v["id"] not in used and (_kw_hit(v, keywords) or
                     (v["active"] and any(_norm(c) in " ".join(_norm(x) for x in (v["active"].cosmetic_claims or []))
                                          for c in brief.get("claims", []))))]
            cands.sort(key=lambda v: (-(1 if v["active"] else 0), -_score(v, brief)))
            picked = 0
            for v in cands:
                if picked >= cmax:
                    break
                fam = _active_family(v["inci"])
                if fam and fam in used_families:
                    continue  # this active family is already in the formula
                ap = v["active"]
                if ap and ap.recommended_dose_min is not None:
                    lo, hi = ap.recommended_dose_min, (ap.recommended_dose_max or ap.recommended_dose_min + 2)
                else:
                    lo, hi = (1.0, 3.0)
                pct = _choose_pct(v, lo, hi); used.add(v["id"])
                if fam:
                    used_families.add(fam)
                picked += 1
                add({"raw_material_id": v["id"], "trade": v["trade"], "inci": v["inci"], "function": "active",
                     "role": "Active", "is_active": True, "percent": pct,
                     "rationale": _why("Active", v, pct, len(cands), brief,
                                       f"serves the brief ({', '.join(brief.get('claims', []) or [brief.get('goal','')])}); "
                                       "added in cool-down (<40 °C) to protect it")}, slot["phase"])
            continue

        cands = [v for v in pool if _matches(slot["match"], v) and v["id"] not in used]
        if slot.get("exclude"):
            cands = [v for v in cands if not any(x in _hay(v) for x in slot["exclude"])]
        if high_electrolyte and slot.get("rheology"):
            before = len(cands)
            cands = [v for v in cands if not is_electrolyte_sensitive_thickener(v["inci"], v["category"], v["electrolyte_sensitive"])]
            if before and not cands:
                warnings.append("All available thickeners are electrolyte-sensitive (carbomer-type) — they will crash with aluminium salts. Add an electrolyte-tolerant rheology modifier (e.g. HEC, sclerotium gum) to the library.")
        if slot["role"] == "Primary emulsifier":
            cands.sort(key=lambda v: (("co-emulsif" in _norm(v["category"]) or "alcohol" in _norm(v["inci"])), -_score(v, brief)))
        else:
            cands.sort(key=lambda v: -_score(v, brief))
        if not cands:
            if slot.get("required"):
                if slot.get("intent"):
                    warnings.append(f"You asked for a {slot['intent']} but no suitable active was found in the library "
                                    f"(need e.g. {', '.join(slot['match']['any'][:3])}). It was NOT added, so this will not function as a {slot['intent']}.")
                else:
                    warnings.append(f"No raw material found for required role “{slot['role']}”.")
            continue
        lo, hi = slot.get("pct", (1, 2))
        picked = 0
        for v in cands:
            if picked >= cmax:
                break
            pct = _choose_pct(v, lo, hi); used.add(v["id"]); picked += 1
            if slot["role"] in ("Emollient", "Emollient oils", "Butter", "Wax"):
                oil_total += pct
            extra = slot.get("note") or ""
            if high_electrolyte and slot.get("rheology"):
                extra = (extra + "; " if extra else "") + "electrolyte-tolerant choice (aluminium salts present)"
            add({"raw_material_id": v["id"], "trade": v["trade"], "inci": v["inci"],
                 "function": (v["functions"][0] if v["functions"] else None), "role": slot["role"],
                 "is_active": bool(slot.get("is_active")), "percent": pct,
                 "rationale": _why(slot["role"], v, pct, len(cands), brief, extra)}, slot["phase"])

    # 4) sunscreen — UV filter system
    sun_meta = None
    if is_sun:
        sun = _pick_filters(pool, brief, used, anhydrous=is_anhydrous)
        sun_meta = sun
        for it in sun["items"]:
            add(it, it["phase"])
        warnings.extend(sun["warnings"])
        warnings.append("SPF figures here are in-silico estimates only. Use the BASF Sunscreen Simulator for a spectral estimate; claims require ISO 24444 (in-vivo) / ISO 24443 (in-vitro) and market-specific approval checks.")

    # 4b) FORMULATION INTELLIGENCE — emollient cascade, HLB-matched emulsifier
    #     system, and broad-spectrum preservation, built with full knowledge of
    #     what is already in the formula.
    score_fn = lambda v: _score(v, brief)
    used_in_phase = lambda inci: any(_norm(i["inci"]) == _norm(inci) for items in phases.values() for i in items)

    # oil already placed (butters/waxes from the walk + oil-soluble UV filters)
    def _oil_pairs_now():
        pairs = []
        for items in phases.values():
            for i in items:
                if i.get("raw_material_id") and i["role"] in ("Butter", "Consistency wax", "Wax", "Emollient", "Emollient oils"):
                    pairs.append((i["inci"], i["percent"]))
        return pairs
    filter_oil = 0.0
    if sun_meta:
        for it in sun_meta["items"]:
            if it.get("phase") == "B":  # oil-soluble filters sit in the oil phase
                filter_oil += it.get("percent", 0) or 0
    oil_placed = sum(p for _, p in _oil_pairs_now()) + filter_oil

    need_solvent = bool(is_sun) or any(
        any(k in _norm(i["inci"]) for k in ("retin", "bakuchiol", "tocopher", "ubiquinone", "coq10"))
        for items in phases.values() for i in items if i.get("is_active"))

    if do_cascade:
        base = {"OW": 14, "WO": 22, "gel_cream": 6}.get(system, 12)
        texture = (str(brief.get("texture") or "") + " " + str(brief.get("goal") or "")).lower()
        if system == "OW":
            if any(w in texture for w in ("light", "gel", "fluid", "oil-free", "oil free", "weightless", "watery")):
                base = 9
            elif any(w in texture for w in ("rich", "nourish", "balm", "heavy", "comfort", "dry skin", "barrier")):
                base = 20
        target_oil = max(2.0, base - oil_placed)
        em_cands = [v for v in pool if v["id"] not in used
            and not classify_preservative(v["inci"]) and "preservativ" not in _hay(v)
            and "emulsif" not in _hay(v) and not v["active"]
            and ("emollient" in _hay(v) or "oil" in _norm(v["inci"]) or
                 any(k in _norm(v["inci"]) for k in ("triglyceride", "squalane", "carbonate", "alkyl benzoate",
                      "caprylate", "myristate", "palmitate", "isononanoate", "ethylhexanoate", "jojoba",
                      "dimethicone", "butter", "ester")))
            and not is_electrolyte_sensitive_thickener(v["inci"], v["category"], v["electrolyte_sensitive"])]
        em_picks, em_meta = pick_emollient_cascade(em_cands, target_oil, score_fn, need_solvent=need_solvent)
        for p in em_picks:
            v = p["v"]; used.add(v["id"]); oil_total += p["pct"]
            add({"raw_material_id": v["id"], "trade": v["trade"], "inci": v["inci"],
                 "function": (v["functions"][0] if v["functions"] else None), "role": "Emollient",
                 "percent": p["pct"], "rationale": p["rationale"]}, "B")
        warnings.extend(em_meta.get("warnings", []))

    if do_hlb:
        oil_pairs = _oil_pairs_now()
        oil_load = sum(p for _, p in oil_pairs) + filter_oil
        req_hlb = required_hlb_of_oil_phase(oil_pairs) if oil_pairs else None
        if system == "WO":
            req_hlb = 4.5  # W/O emulsification targets a low fixed HLB band
        if req_hlb is not None and oil_load > 0:
            wo_keys = ("pgpr", "polyricinoleate", "dipolyhydroxystearate", "sorbitan", "lecithin",
                       "cetyl peg/ppg", "dimethicone", "polyglyceryl-3 diisostearate", "polyglyceryl-4 isostearate")
            def _is_emuls(v):
                h = _hay(v)
                if "emulsif" in h:
                    return True
                n = _norm(v["inci"])
                if system == "WO":
                    return any(k in n for k in wo_keys)
                return any(k in n for k in ("glucoside", "polysorbate", "-eth-", "eth-2", "peg-", "phosphate",
                                            "glutamate", "stearate", "sucrose", "olivate", "polyglyceryl"))
            emuls_cands = [v for v in pool if v["id"] not in used and _is_emuls(v)]
            picks, hlb_meta = pick_emulsifier_system(emuls_cands, req_hlb, oil_load, score_fn,
                                                     prefer_pair=(system == "OW"))
            for p in picks:
                v = p["v"]; used.add(v["id"])
                add({"raw_material_id": v["id"], "trade": v["trade"], "inci": v["inci"],
                     "function": "emulsifier", "role": p["role"], "percent": p["pct"],
                     "rationale": p["rationale"]}, "B")
            warnings.extend(hlb_meta.get("warnings", []))
            warnings_note_hlb = hlb_meta.get("note")
            # OW gets a fatty-alcohol consistency factor to build the lamellar network
            if system == "OW":
                fa = next((v for v in pool if v["id"] not in used
                    and not any(q in _norm(v["inci"]) for q in ("monium", "quaternium", "behenamidopropyl"))
                    and any(k in _norm(v["inci"]) for k in ("cetearyl alcohol", "cetyl alcohol", "stearyl alcohol", "behenyl alcohol"))), None)
                if fa:
                    used.add(fa["id"])
                    fa_pct = round(max(1.5, min(3.0, 0.18 * oil_load)), 1)
                    add({"raw_material_id": fa["id"], "trade": fa["trade"], "inci": fa["inci"],
                         "function": "consistency", "role": "Co-emulsifier / consistency", "percent": fa_pct,
                         "rationale": "Fatty alcohol — thickens the oil phase and builds the lamellar gel "
                                      "network that gives the emulsion body and stability."}, "B")
                else:
                    warnings.append("No fatty alcohol (cetyl/cetearyl) available for the lamellar consistency "
                                    "network — the emulsion may feel thin. Add one to the library.")
        else:
            warnings.append("Could not compute the oil-phase required HLB (no oil placed) — emulsifier left to the bench.")
            warnings_note_hlb = None
    else:
        warnings_note_hlb = None

    if do_preservation:
        # provisional pH (from actives + product default) drives preservative choice
        prelim_inci = [i["inci"] for items in phases.values() for i in items if i.get("inci")]
        pv_kind = "sunscreen" if is_sun else tpl.get("kind", "leaveon")
        _plo, _phi, _, _ = compute_ph_window(prelim_inci, pv_kind)
        pres_cands = [v for v in pool if v["id"] not in used and (
            "preservativ" in _hay(v) or classify_preservative(v["inci"]))]
        prefer_nat = (brief.get("naturalness_min") or 0) >= 0.7 or any(
            "natural" in str(x).lower() or "cosmos" in str(x).lower() for x in (brief.get("claims") or []))
        pres_picks, pres_meta = build_preservation(pres_cands, _phi, score_fn, prefer_natural=prefer_nat)
        for p in pres_picks:
            v = p["v"]; used.add(v["id"])
            add({"raw_material_id": v["id"], "trade": v["trade"], "inci": v["inci"],
                 "function": "preservative", "role": p["role"], "percent": p["pct"],
                 "rationale": p["rationale"]}, "C")
        warnings.extend(pres_meta.get("warnings", []))
        preservation_note = pres_meta.get("note")
    else:
        preservation_note = None

    if oil_total > 4 and not any(i["role"] == "Antioxidant" for items in phases.values() for i in items):
        warnings.append("Oil phase present but no antioxidant available — consider adding one (e.g. Tocopherol).")

    # 5) balance to 100%
    flat = [i for items in phases.values() for i in items]
    placed = sum(i["percent"] for i in flat)
    if tpl["balance"] == "qs_water":
        water_v = next((v for v in pool if _norm(v["inci"]) in ("aqua", "water") or "water" in _norm(v["inci"])), None)
        if placed > 92:
            flex = [i for i in flat if i["role"] in ("Emollient", "Humectant", "Active")]
            over = placed - 90; fsum = sum(i["percent"] for i in flex) or 1
            for i in flex:
                i["percent"] = round(max(0.1, i["percent"] - over * (i["percent"] / fsum)), 2)
            placed = sum(i["percent"] for i in flat)
        water_pct = round(max(0.0, 100 - placed), 2)
        if water_v:
            first = {"raw_material_id": water_v["id"], "trade": water_v["trade"], "inci": water_v["inci"],
                     "function": "solvent", "role": "Water", "percent": water_pct,
                     "rationale": f"Continuous/internal water; q.s. to 100% ({water_pct}%)."}
            phases.setdefault("A", []); phases["A"].insert(0, first)
        else:
            warnings.append("No water/Aqua in the library; totals will not reach 100%.")
    elif tpl["balance"] == "qs_fill":
        fill = next((i for i in flat if i["role"] in ("Emollient oils", "Emollient")), None)
        others = sum(i["percent"] for i in flat if i is not fill)
        if fill is None:
            if placed > 0:
                fct = 100 / placed
                for i in flat:
                    i["percent"] = round(i["percent"] * fct, 2)
        else:
            if others > 99:
                flex = [i for i in flat if i is not fill and i["role"] in ("Emollient", "Active", "Butter")]
                over = others - 95; fsum = sum(i["percent"] for i in flex) or 1
                for i in flex:
                    i["percent"] = round(max(0.1, i["percent"] - over * (i["percent"] / fsum)), 2)
                others = sum(i["percent"] for i in flat if i is not fill)
            fill["percent"] = round(max(0.5, 100 - others), 2)
            fill["rationale"] = (fill.get("rationale", "") + f" Carrier oil; q.s. to 100% ({fill['percent']}%).").strip()

    flat = [i for items in phases.values() for i in items]
    rm_by_id = {rm.id: rm for rm in rms}
    total = round(sum(i["percent"] for i in flat), 2)
    nat_num = sum(i["percent"] * ((rm_by_id[i["raw_material_id"]].natural_origin_index or 0)
                  if i.get("raw_material_id") and rm_by_id.get(i["raw_material_id"]) else 0) for i in flat)
    natural_pct = round(nat_num / total * 100, 1) if total else None
    cost = sum(i["percent"] / 100 * ((rm_by_id[i["raw_material_id"]].cost or 0)
               if i.get("raw_material_id") and rm_by_id.get(i["raw_material_id"]) else 0) for i in flat)
    cost_pk = round(cost, 2) if cost else None

    # 6) chemistry checks — pH window + incompatibilities
    inci_list = [i["inci"] for i in flat if i.get("inci")]
    ph_lo = ph_hi = None
    if not is_anhydrous:
        kind = "sunscreen" if is_sun else tpl.get("kind", "leaveon")
        ph_lo, ph_hi, ph_notes, ph_conflicts = compute_ph_window(inci_list, kind)
        for cfl in ph_conflicts:
            warnings.append("pH window conflict: " + cfl + ". Resolve by swapping one of the materials or splitting into two products.")
        if ph_lo is not None and any("carbomer" in _norm(x) for x in inci_list):
            warnings.append("Carbomer present — neutralise (NaOH/TEA) to build viscosity, then trim to target pH.")
    warnings.extend(incompatibility_warnings(inci_list))

    PHASE_NAME = {"A": "Water phase", "B": "Oil phase", "C": "Cool-down", "D": "Adjust"}
    if is_anhydrous:
        PHASE_NAME = {"A": "Melt phase" if system == "anhydrous" else "Oil blend", "B": "Cool-down"}
    if system == "WO":
        PHASE_NAME = {"A": "Water phase (internal)", "B": "Oil phase (continuous)", "C": "Cool-down"}
    phase_out = [{"label": lab, "name": PHASE_NAME.get(lab, f"Phase {lab}"), "items": phases[lab]}
                 for lab in sorted(phases.keys())]

    ph_txt = f" Adjust to pH {ph_lo}–{ph_hi}." if ph_lo is not None else ""
    method = _METHOD.get(system, "").replace("{ph}", ph_txt)
    phase_meta = {lab: {"temp": _PHASE_TEMPS.get(system, {}).get(lab)} for lab in phases.keys()}

    roles = list(dict.fromkeys(i["role"] for i in flat))
    label = (", ".join(intent_names) + " ") if intent_names else ""
    explanation = (
        f"Architected a {label}{system} formula by filling each functional role from your library: "
        + ", ".join(roles) + ". Use levels were chosen inside standard ranges and clamped to each material's "
        "own limits, then the formula was balanced to 100%."
    )
    if ph_lo is not None:
        explanation += f" Computed compatible pH window: {ph_lo}–{ph_hi} (from the actives and preservative chosen)."
    if warnings_note_hlb:
        explanation += " " + warnings_note_hlb
    if preservation_note:
        explanation += " " + preservation_note
    _syn = synergy_notes(inci_list)
    if _syn:
        explanation += " Synergies worth noting: " + "; ".join(_syn) + "."
    if sun_meta:
        e = sun_meta["estimate"]
        explanation += (f" UV-filter system ({sun_meta['market']} rules): {sun_meta['total']}% total filters covering "
                        f"{', '.join(sun_meta['bands']) or 'unverified bands'}"
                        f"{' (broad-spectrum by estimate)' if sun_meta['broad_spectrum'] and e.get('broad_ok') else ''}.")
        if e.get("spf") is not None:
            explanation += f" Estimated SPF ≈ {e['spf']}, UVA-PF ≈ {e['uva_pf']} (in-silico, indicative)."
    if brief.get("naturalness_min") is not None:
        explanation += " Selection was biased toward higher natural origin."
    if brief.get("cost_max") is not None:
        explanation += " Selection favoured lower-cost materials."

    return {
        "system_type": system, "intents": intent_names, "brief": brief,
        "phases": phase_out, "ingredients": flat,
        "ph_window": {"min": ph_lo, "max": ph_hi},
        "manufacturing_method": method,
        "phase_meta": phase_meta,
        "summary": {"ingredient_count": len(flat), "total_percent": total,
                    "natural_origin_pct": natural_pct, "cost_per_kg": cost_pk,
                    "filter_total": sun_meta["total"] if sun_meta else None,
                    "broad_spectrum": sun_meta["broad_spectrum"] if sun_meta else None,
                    "estimated_spf": (sun_meta["estimate"]["spf"] if sun_meta else None),
                    "estimated_uva_pf": (sun_meta["estimate"]["uva_pf"] if sun_meta else None),
                    "market": sun_meta["market"] if sun_meta else None},
        "warnings": warnings,
        "explanation": explanation,
        "disclaimer": "Generated starting point composed from your raw-material library using formulation rules. "
                      "Estimates are indicative. Review every level and compatibility, then run stability and "
                      "regulatory checks and bench-test before relying on it.",
    }
