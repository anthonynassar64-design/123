"""FormulaBase recommendation engine.

Implements the blueprint's three-stage pipeline:
  1. Filter   - hard required filters + free-from exclusions build a candidate set
  2. Score    - weighted criteria with exact / partial / synonym matching + boosts
  3. Rank     - normalize to 0-100, sort, documented tie-breakers

Nothing is generated. The engine only orders and explains existing Formula rows.
Every returned item carries: match_score, matched criteria, missing criteria,
warnings, a plain-language rationale, suggested actives, and similar formulas.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from sqlmodel import Session, select

from app.models import (
    Formula, FormulaIngredient, RawMaterial, ActiveProfile,
    Claim, IngredientIncompatibility, RegulatoryRestriction,
)

# --------------------------------------------------------------------------- #
# Tunable configuration (an admin would edit these in a real deployment)
# --------------------------------------------------------------------------- #
WEIGHTS = {
    "product_type": 20,
    "system_type": 15,
    "claims": 20,
    "skin_type": 10,
    "texture": 10,
    "ph": 5,
    "cost": 5,
    "naturalness": 5,
}
BOOSTS = {            # added on top of fit; cannot rescue a poor fit
    "stability": 5,
    "challenge": 3,
    "documentation": 5,
    "approved": 4,
    "recent": 2,
}
BOOST_MAX = sum(BOOSTS.values())          # 19
COMPLETENESS_THRESHOLD = 80
RECENT_MONTHS = 18

# Synonym / equivalence map -> canonical claim tokens
CLAIM_SYNONYMS = {
    "moisturizing": "hydrating", "moisturising": "hydrating", "moisture": "hydrating",
    "hydration": "hydrating", "dewy": "hydrating",
    "anti-wrinkle": "anti-aging", "antiwrinkle": "anti-aging", "wrinkle": "anti-aging",
    "mature": "anti-aging", "firming": "anti-aging", "anti-age": "anti-aging",
    "whitening": "brightening", "radiance": "brightening", "glow": "brightening",
    "even tone": "brightening", "even skin tone": "brightening", "luminosity": "brightening",
    "calming": "soothing", "anti-redness": "soothing", "anti redness": "soothing",
    "anti-irritant": "soothing", "comfort": "soothing",
    "oil control": "sebum control", "oil-control": "sebum control", "mattifying": "sebum control",
    "matte": "sebum control", "anti-shine": "sebum control",
    "exfoliant": "exfoliating", "resurfacing": "exfoliating", "peeling": "exfoliating",
    "barrier support": "barrier repair", "barrier": "barrier repair",
}
# Synonym map -> canonical sensory/texture tokens
TEXTURE_SYNONYMS = {
    "light": "lightweight", "fast-absorbing": "lightweight", "fast absorbing": "lightweight",
    "non-greasy": "lightweight", "non greasy": "lightweight", "quick-absorbing": "lightweight",
    "fluid": "lightweight",
    "heavy": "rich", "occlusive": "rich", "nourishing": "rich", "cushiony": "rich",
    "buttery": "rich",
    "powdery": "velvety", "soft-finish": "velvety", "dry-finish": "velvety", "silky": "velvety",
    "jelly": "gel", "gel-like": "gel",
}

# Product-type relatedness (for partial credit)
PRODUCT_TYPE_GROUPS = [
    {"emulsion", "cream", "lotion", "milk", "fluid", "moisturizer"},
    {"serum", "essence", "ampoule", "concentrate"},
    {"gel"},
    {"cleanser", "wash", "foam", "shampoo", "body wash", "face wash"},
    {"balm", "butter", "ointment", "salve"},
    {"toner", "mist", "essence water"},
    {"oil", "facial oil", "body oil"},
    {"mask", "masque"},
    {"conditioner"},
]
# System/emulsion adjacency (for partial credit when NOT a hard requirement)
SYSTEM_ADJACENCY = {
    "OW": {"gel_cream"},
    "gel_cream": {"OW"},
}


def _norm(s: Optional[str]) -> str:
    return (s or "").strip().lower()


def _canon_claim(token: str) -> str:
    t = _norm(token)
    return CLAIM_SYNONYMS.get(t, t)


def _canon_texture(token: str) -> str:
    t = _norm(token)
    return TEXTURE_SYNONYMS.get(t, t)


def _group_of(product_type: str):
    p = _norm(product_type)
    for g in PRODUCT_TYPE_GROUPS:
        if p in g:
            return g
    return None


# --------------------------------------------------------------------------- #
# Exclusion (free-from) detection over a formula's resolved ingredient list
# --------------------------------------------------------------------------- #
def _exclusion_key(token: str) -> str:
    t = _norm(token).replace("-free", "").replace(" free", "").strip()
    return t


def _ingredient_hits_exclusion(key: str, inci: str, category: str) -> bool:
    inci = _norm(inci)
    category = _norm(category)
    if key in ("silicone", "silicones"):
        return ("silicone" in category or "silicone" in inci or "siloxane" in inci
                or "dimethicone" in inci or "dimethiconol" in inci)
    if key in ("fragrance", "parfum", "perfume"):
        return ("fragrance" in category or inci in ("parfum", "fragrance")
                or "fragrance" in inci or inci == "parfum (fragrance)")
    if key in ("sulfate", "sulfates", "sulphate"):
        return "sulfate" in inci or "sulphate" in inci
    if key == "paraben" or key == "parabens":
        return "paraben" in inci
    if key == "peg" or key == "pegs":
        return inci.startswith("peg-") or inci.startswith("peg ") or "peg/ppg" in inci
    if key in ("alcohol",):  # drying alcohol only, not fatty alcohols
        return inci in ("alcohol", "alcohol denat.", "alcohol denat", "ethanol") or "denat" in inci
    if key in ("essential oil", "essential oils"):
        return "essential oil" in category or "oil (essential)" in inci
    # generic fallback: treat the key as a category or inci substring
    return key in category or key in inci


# --------------------------------------------------------------------------- #
# Candidate assembly
# --------------------------------------------------------------------------- #
def _ingredient_views(session: Session) -> Dict[int, List[dict]]:
    """formula_id -> list of {inci, category, raw_material_id, is_active, percent}."""
    rms = {r.id: r for r in session.exec(select(RawMaterial)).all()}
    out: Dict[int, List[dict]] = {}
    for ing in session.exec(select(FormulaIngredient)).all():
        rm = rms.get(ing.raw_material_id) if ing.raw_material_id else None
        inci = ing.inci_name or (rm.inci_name if rm else ing.raw_material_text) or ""
        category = rm.ingredient_category if rm else ""
        out.setdefault(ing.formula_id, []).append({
            "inci": inci,
            "category": category or "",
            "raw_material_id": ing.raw_material_id,
            "is_active": ing.is_active,
            "percent": ing.percent_w_w,
        })
    return out


# --------------------------------------------------------------------------- #
# Scoring a single candidate
# --------------------------------------------------------------------------- #
def _score(formula: Formula, ings: List[dict], brief: dict,
           claims_index: Dict[str, Claim],
           incompat: List[IngredientIncompatibility],
           restrictions: List[RegulatoryRestriction]) -> dict:
    matched, missing, warnings = [], [], []
    fit_earned = 0.0
    fit_max = 0.0  # only criteria the user actually specified count toward the denominator

    # ---- product type ----
    if brief.get("product_type"):
        fit_max += WEIGHTS["product_type"]
        want = _norm(brief["product_type"])
        have_pt, have_fmt = _norm(formula.product_type), _norm(formula.format)
        if want in (have_pt, have_fmt):
            fit_earned += WEIGHTS["product_type"]
            matched.append({"criterion": "Product type", "points": WEIGHTS["product_type"],
                            "match": "exact", "detail": formula.product_type or formula.format})
        else:
            g = _group_of(want)
            if g and (have_pt in g or have_fmt in g):
                fit_earned += WEIGHTS["product_type"] / 2
                matched.append({"criterion": "Product type", "points": WEIGHTS["product_type"] / 2,
                                "match": "related", "detail": f"{formula.product_type} (related)"})
            else:
                missing.append({"criterion": "Product type",
                                "reason": f"is {formula.product_type or formula.format or 'n/a'}"})

    # ---- system / emulsion type ----
    if brief.get("system_type"):
        fit_max += WEIGHTS["system_type"]
        want = brief["system_type"]
        have = formula.system_type
        if have == want:
            fit_earned += WEIGHTS["system_type"]
            matched.append({"criterion": "Emulsion/system type", "points": WEIGHTS["system_type"],
                            "match": "exact", "detail": have})
        elif have in SYSTEM_ADJACENCY.get(want, set()):
            fit_earned += WEIGHTS["system_type"] / 2
            matched.append({"criterion": "Emulsion/system type", "points": WEIGHTS["system_type"] / 2,
                            "match": "adjacent", "detail": f"{have} (adjacent)"})
        else:
            missing.append({"criterion": "Emulsion/system type", "reason": f"is {have or 'n/a'}"})

    # ---- claims ----
    if brief.get("claims"):
        fit_max += WEIGHTS["claims"]
        want = [_canon_claim(c) for c in brief["claims"]]
        have = {_canon_claim(c) for c in formula.claims}
        hit = [c for c in want if c in have]
        if want:
            pts = WEIGHTS["claims"] * len(hit) / len(want)
            fit_earned += pts
            via_syn = any(_norm(o) != _canon_claim(o) and _canon_claim(o) in have for o in brief["claims"])
            if hit:
                matched.append({"criterion": "Claims",
                                "points": round(pts, 1),
                                "match": ("synonym" if via_syn and len(hit) == len(want) else
                                          ("exact" if len(hit) == len(want) else "partial")),
                                "detail": f"{len(hit)}/{len(want)} claims: {', '.join(hit)}"})
            unmet = [c for c in want if c not in have]
            if unmet:
                missing.append({"criterion": "Claims", "reason": f"missing: {', '.join(unmet)}"})

    # ---- skin / hair type ----
    if brief.get("skin_type") or brief.get("hair_type"):
        fit_max += WEIGHTS["skin_type"]
        want = _norm(brief.get("skin_type") or brief.get("hair_type"))
        pool = [_norm(x) for x in (formula.target_skin_type + formula.target_hair_type)]
        if want in pool:
            fit_earned += WEIGHTS["skin_type"]
            matched.append({"criterion": "Skin/hair type", "points": WEIGHTS["skin_type"],
                            "match": "exact", "detail": want})
        elif "all" in pool or any(want in p or p in want for p in pool if p):
            fit_earned += WEIGHTS["skin_type"] / 2
            matched.append({"criterion": "Skin/hair type", "points": WEIGHTS["skin_type"] / 2,
                            "match": "overlap", "detail": ", ".join(pool) or "all"})
        else:
            missing.append({"criterion": "Skin/hair type", "reason": f"targets {', '.join(pool) or 'n/a'}"})

    # ---- texture ----
    if brief.get("texture"):
        fit_max += WEIGHTS["texture"]
        want = _canon_texture(brief["texture"])
        have = {_canon_texture(s) for s in formula.sensorial_profile}
        if want in have:
            fit_earned += WEIGHTS["texture"]
            via_syn = _norm(brief["texture"]) != want
            matched.append({"criterion": "Texture", "points": WEIGHTS["texture"],
                            "match": ("synonym" if via_syn else "exact"), "detail": want})
        elif want and want in _norm(formula.texture_description):
            fit_earned += WEIGHTS["texture"] / 2
            matched.append({"criterion": "Texture", "points": WEIGHTS["texture"] / 2,
                            "match": "partial", "detail": formula.texture_description})
        else:
            missing.append({"criterion": "Texture",
                            "reason": f"is {', '.join(formula.sensorial_profile) or formula.texture_description or 'n/a'}"})

    # ---- pH ----
    if brief.get("ph_min") is not None and brief.get("ph_max") is not None:
        fit_max += WEIGHTS["ph"]
        bmin, bmax = brief["ph_min"], brief["ph_max"]
        fmin, fmax = formula.ph_target_min, formula.ph_target_max
        if fmin is None or fmax is None:
            missing.append({"criterion": "pH", "reason": "formula pH not recorded"})
        elif bmin >= fmin and bmax <= fmax:
            fit_earned += WEIGHTS["ph"]
            matched.append({"criterion": "pH", "points": WEIGHTS["ph"], "match": "exact",
                            "detail": f"target {fmin}-{fmax} covers {bmin}-{bmax}"})
        else:
            overlap = max(0.0, min(bmax, fmax) - max(bmin, fmin))
            span = (bmax - bmin) or 1.0
            pts = WEIGHTS["ph"] * overlap / span
            if pts > 0:
                fit_earned += pts
                matched.append({"criterion": "pH", "points": round(pts, 1), "match": "partial",
                                "detail": f"formula {fmin}-{fmax} partially overlaps {bmin}-{bmax}"})
            else:
                missing.append({"criterion": "pH", "reason": f"formula targets {fmin}-{fmax}"})
                warnings.append(f"pH mismatch: you asked {bmin}-{bmax}, this base targets {fmin}-{fmax}")

    # ---- cost ----
    if brief.get("cost_max") is not None:
        fit_max += WEIGHTS["cost"]
        cap, cost = brief["cost_max"], formula.cost_per_kg
        if cost is None:
            missing.append({"criterion": "Cost", "reason": "cost not recorded"})
        elif cost <= cap:
            fit_earned += WEIGHTS["cost"]
            matched.append({"criterion": "Cost", "points": WEIGHTS["cost"], "match": "exact",
                            "detail": f"{cost:.2f} <= target {cap:.2f}/kg"})
        elif cost <= cap * 1.2:
            pts = WEIGHTS["cost"] * (1 - (cost - cap) / (cap * 0.2))
            fit_earned += max(0.0, pts)
            matched.append({"criterion": "Cost", "points": round(max(0.0, pts), 1), "match": "partial",
                            "detail": f"{cost:.2f}/kg slightly over target {cap:.2f}"})
        else:
            missing.append({"criterion": "Cost", "reason": f"{cost:.2f}/kg exceeds target {cap:.2f}"})

    # ---- naturalness ----
    if brief.get("naturalness_min") is not None:
        fit_max += WEIGHTS["naturalness"]
        floor, pct = brief["naturalness_min"], formula.natural_origin_pct
        if pct is None:
            missing.append({"criterion": "Naturalness", "reason": "natural origin % not recorded"})
        elif pct >= floor:
            fit_earned += WEIGHTS["naturalness"]
            matched.append({"criterion": "Naturalness", "points": WEIGHTS["naturalness"], "match": "exact",
                            "detail": f"{pct:.0f}% >= target {floor:.0f}%"})
        else:
            pts = WEIGHTS["naturalness"] * max(0.0, pct / floor) if floor else 0.0
            fit_earned += min(WEIGHTS["naturalness"], pts)
            missing.append({"criterion": "Naturalness", "reason": f"{pct:.0f}% below target {floor:.0f}%"})

    # ------------------------------------------------------------------ #
    # Quality & confidence boosts
    # ------------------------------------------------------------------ #
    boost_earned = 0.0
    boost_detail = []
    if formula.stability_status == "passed":
        boost_earned += BOOSTS["stability"]; boost_detail.append("stability-tested")
    elif formula.stability_status in ("not_tested", "in_progress", "failed"):
        warnings.append(f"stability: {formula.stability_status.replace('_', ' ')}")
    if formula.challenge_status == "passed":
        boost_earned += BOOSTS["challenge"]; boost_detail.append("challenge-tested")
    elif formula.system_type in ("OW", "WO", "gel_cream", "surfactant") and formula.challenge_status != "passed":
        warnings.append(f"preservative challenge: {formula.challenge_status.replace('_', ' ')}")
    if (formula.completeness_score or 0) >= COMPLETENESS_THRESHOLD:
        boost_earned += BOOSTS["documentation"]; boost_detail.append("well-documented")
    if formula.status == "approved":
        boost_earned += BOOSTS["approved"]; boost_detail.append("approved")
    else:
        warnings.append(f"status: {formula.status.replace('_', ' ')} (not approved)")
    if formula.approved_at and formula.approved_at >= datetime.utcnow() - timedelta(days=RECENT_MONTHS * 30):
        boost_earned += BOOSTS["recent"]; boost_detail.append("recently approved")

    # ------------------------------------------------------------------ #
    # Compliance & substantiation warnings (rule-based aids, not approvals)
    # ------------------------------------------------------------------ #
    inci_set = {_norm(i["inci"]) for i in ings if i["inci"]}
    for claim in formula.claims:
        c = claims_index.get(_norm(claim))
        if c and c.requires_substantiation:
            warnings.append(f"claim '{claim}' may require substantiation")
    for pair in incompat:
        a, b = _norm(pair.inci_a), _norm(pair.inci_b)
        if any(a in s for s in inci_set) and any(b in s for s in inci_set):
            warnings.append(f"incompatibility ({pair.severity}): {pair.inci_a} + {pair.inci_b}")
    for r in restrictions:
        if r.restriction_type == "prohibited" and r.inci_name and any(_norm(r.inci_name) in s for s in inci_set):
            warnings.append(f"restricted ingredient ({r.region}): {r.inci_name}")

    # ------------------------------------------------------------------ #
    # Normalize
    # ------------------------------------------------------------------ #
    max_possible = fit_max + BOOST_MAX if fit_max > 0 else (BOOST_MAX or 1)
    raw = fit_earned + boost_earned
    score = round(100 * raw / max_possible)

    why_bits = []
    strong = [m["criterion"].lower() for m in matched if m["match"] in ("exact", "synonym")]
    if strong:
        why_bits.append("strong fit on " + ", ".join(strong[:4]))
    if boost_detail:
        why_bits.append("boosted: " + ", ".join(boost_detail))
    why = "; ".join(why_bits) or "limited fit to the brief"

    return {
        "score": score,
        "matched": matched,
        "missing": missing,
        "warnings": warnings,
        "why": why,
    }


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #
def recommend(session: Session, brief: dict, limit: int = 10) -> dict:
    ing_views = _ingredient_views(session)
    claims_index = {_norm(c.name): c for c in session.exec(select(Claim)).all()}
    incompat = session.exec(select(IngredientIncompatibility)).all()
    restrictions = session.exec(select(RegulatoryRestriction)).all()

    all_formulas = session.exec(select(Formula)).all()

    candidates = []
    filtered_out = {"archived": 0, "draft": 0, "system_type": 0, "exclusion": 0, "required_inci": 0}

    free_from_keys = [_exclusion_key(x) for x in brief.get("free_from", []) if x]
    required_inci = [_norm(x) for x in brief.get("required_inci", []) if x]
    sys_required = bool(brief.get("system_type")) and bool(brief.get("system_type_required"))

    for f in all_formulas:
        if f.status == "archived" and not brief.get("include_archived"):
            filtered_out["archived"] += 1
            continue
        if f.status == "draft" and not brief.get("include_drafts"):
            filtered_out["draft"] += 1
            continue
        if sys_required and f.system_type != brief["system_type"]:
            filtered_out["system_type"] += 1
            continue

        ings = ing_views.get(f.id, [])

        # free-from exclusions
        excluded = False
        for key in free_from_keys:
            if any(_ingredient_hits_exclusion(key, i["inci"], i["category"]) for i in ings):
                excluded = True
                break
        if excluded:
            filtered_out["exclusion"] += 1
            continue

        # required ingredients (must contain)
        if required_inci:
            inci_set = {_norm(i["inci"]) for i in ings if i["inci"]}
            if not all(any(req in s for s in inci_set) for req in required_inci):
                filtered_out["required_inci"] += 1
                continue

        candidates.append((f, ings))

    # Score
    scored = []
    for f, ings in candidates:
        r = _score(f, ings, brief, claims_index, incompat, restrictions)
        scored.append((f, ings, r))

    # Rank: score desc, then status, completeness, recency
    status_rank = {"approved": 3, "in_review": 2, "draft": 1, "archived": 0}
    scored.sort(key=lambda t: (
        t[2]["score"],
        status_rank.get(t[0].status, 0),
        t[0].completeness_score or 0,
        t[0].approved_at or t[0].created_at,
    ), reverse=True)

    top = scored[:limit]

    # Suggested actives for requested claims (from the database only)
    wanted_claims = {_canon_claim(c) for c in brief.get("claims", [])}
    suggested_actives = []
    if wanted_claims:
        rms = {r.id: r for r in session.exec(select(RawMaterial)).all()}
        for ap in session.exec(select(ActiveProfile)).all():
            ap_claims = {_canon_claim(c) for c in ap.cosmetic_claims} | {_canon_claim(ap.active_category or "")}
            if ap_claims & wanted_claims:
                rm = rms.get(ap.raw_material_id)
                if rm:
                    suggested_actives.append({
                        "raw_material_id": rm.id,
                        "trade_name": rm.trade_name,
                        "inci_name": rm.inci_name,
                        "active_category": ap.active_category,
                        "dose": f"{ap.recommended_dose_min or '?'}-{ap.recommended_dose_max or '?'}%",
                        "claims": ap.cosmetic_claims,
                    })
        suggested_actives = suggested_actives[:6]

    # Similar formulas to the top match (raw-material + claim/tag overlap)
    similar = []
    if top:
        top_f, top_ings, _ = top[0]
        top_rms = {i["raw_material_id"] for i in top_ings if i["raw_material_id"]}
        top_tags = {_canon_claim(c) for c in top_f.claims} | {_norm(t) for t in top_f.tags}
        seen = {tf.id for tf, _, _ in top}
        sims = []
        for f, ings in candidates:
            if f.id in seen:
                continue
            rms_ids = {i["raw_material_id"] for i in ings if i["raw_material_id"]}
            tags = {_canon_claim(c) for c in f.claims} | {_norm(t) for t in f.tags}
            rm_overlap = len(top_rms & rms_ids) / len(top_rms | rms_ids) if (top_rms | rms_ids) else 0
            tag_overlap = len(top_tags & tags) / len(top_tags | tags) if (top_tags | tags) else 0
            sim = round(100 * (0.6 * rm_overlap + 0.4 * tag_overlap))
            if sim > 0:
                sims.append((sim, f))
        sims.sort(key=lambda x: x[0], reverse=True)
        similar = [{"id": f.id, "code": f.code, "name": f.name, "similarity": s}
                   for s, f in sims[:4]]

    results = []
    for f, ings, r in top:
        results.append({
            "id": f.id, "code": f.code, "name": f.name,
            "product_type": f.product_type, "format": f.format, "system_type": f.system_type,
            "status": f.status, "version_label": f.version_label,
            "claims": f.claims,
            "natural_origin_pct": f.natural_origin_pct,
            "cost_per_kg": f.cost_per_kg, "cost_currency": f.cost_currency,
            "ph_target_min": f.ph_target_min, "ph_target_max": f.ph_target_max,
            "viscosity_value": f.viscosity_value, "viscosity_unit": f.viscosity_unit,
            "appearance": f.appearance,
            "emulsifier_system": f.emulsifier_system, "preservative_system": f.preservative_system,
            "stability_status": f.stability_status, "challenge_status": f.challenge_status,
            "completeness_score": f.completeness_score,
            "key_ingredients": [i["inci"] for i in sorted(ings, key=lambda x: x["percent"], reverse=True)[:6]],
            "active_ingredients": [i["inci"] for i in ings if i["is_active"]],
            "score": r["score"], "matched": r["matched"], "missing": r["missing"],
            "warnings": r["warnings"], "why": r["why"],
        })

    return {
        "brief": brief,
        "result_count": len(results),
        "candidate_count": len(candidates),
        "filtered_out": filtered_out,
        "results": results,
        "suggested_actives": suggested_actives,
        "similar": similar,
    }
