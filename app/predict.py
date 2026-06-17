"""Stability & property predictor.

Given a formula (typically a draft *design*), predict its pH, viscosity, and the
likely outcomes of three common tests — centrifuge (phase separation), heat shock
(freeze/thaw + thermal cycling), and accelerated stability (40 C) — by analogy to
similar formulas already in the database that have known results, combined with
deterministic formulation rules.

Philosophy: this is grounded prediction, not generation. Numeric predictions are
weighted from real neighbouring formulas and every verdict cites its reasons and
the evidence formulas it leaned on. Output is clearly a *prediction/decision aid*,
never a guarantee — real testing still governs.
"""
from __future__ import annotations

import math
from typing import Dict, List

from sqlmodel import Session, select

from app.models import Formula, FormulaIngredient, RawMaterial

EMULSION_SYSTEMS = {"OW", "WO", "gel_cream"}


# --------------------------------------------------------------------------- #
# Feature extraction
# --------------------------------------------------------------------------- #
def _features(session: Session, formula: Formula, rms: Dict[int, RawMaterial]) -> dict:
    ings = session.exec(select(FormulaIngredient).where(FormulaIngredient.formula_id == formula.id)).all()
    oil = emul = thick = occlusive = wax = humectant = 0.0
    has_es_thickener = has_antioxidant = has_chelator = has_electrolyte = False
    has_coemulsifier = False
    preservative_ph = []          # (min, max) ranges of preservative ingredients
    rm_ids = set()
    total = 0.0
    for i in ings:
        rm = rms.get(i.raw_material_id) if i.raw_material_id else None
        p = i.percent_w_w or 0.0
        total += p
        cat = (rm.ingredient_category if rm else "").lower()
        funcs = [f.lower() for f in (rm.functions if rm else [])]
        inci = (i.inci_name or (rm.inci_name if rm else "")).lower()
        if rm:
            rm_ids.add(rm.id)
        is_oil = ("emollient" in cat or "silicone" in cat or "occlusive" in cat
                  or any("emollient" in f or "occlusive" in f for f in funcs))
        if is_oil:
            oil += p
        if "occlusive" in cat or "occlusive" in funcs or "butter" in inci or "wax" in inci:
            occlusive += p
        if "emulsif" in cat or any("emulsif" in f for f in funcs):
            emul += p
            if "co-emulsif" in cat or any("co-emulsif" in f for f in funcs):
                has_coemulsifier = True
        if "rheolog" in cat or "thicken" in cat or any("thicken" in f for f in funcs):
            thick += p
            if rm and rm.electrolyte_sensitive:
                has_es_thickener = True
        if "antioxidant" in cat or "antioxidant" in funcs:
            has_antioxidant = True
        if "chelat" in cat or "chelator" in funcs:
            has_chelator = True
        if "humectant" in cat or "humectant" in funcs:
            humectant += p
        if "preservative" in cat or "preservative" in funcs:
            if rm and rm.ph_compat_min is not None and rm.ph_compat_max is not None:
                preservative_ph.append((rm.ph_compat_min, rm.ph_compat_max))
        # crude electrolyte detection (ionic salts that stress carbomer-type gels)
        if ("chloride" in inci or inci.endswith(" salt") or "sodium chloride" in inci
                or "magnesium" in inci):
            has_electrolyte = True
    return {
        "oil": oil, "emul": emul, "thick": thick, "occlusive": occlusive,
        "humectant": humectant, "rm_ids": rm_ids, "n_ing": len(ings), "total": total,
        "has_es_thickener": has_es_thickener, "has_antioxidant": has_antioxidant,
        "has_chelator": has_chelator, "has_electrolyte": has_electrolyte,
        "has_coemulsifier": has_coemulsifier, "preservative_ph": preservative_ph,
    }


def _ref_ph(f: Formula):
    if f.ph_measured is not None:
        return f.ph_measured
    if f.ph_target_min is not None and f.ph_target_max is not None:
        return (f.ph_target_min + f.ph_target_max) / 2
    return None


# --------------------------------------------------------------------------- #
# Similarity
# --------------------------------------------------------------------------- #
def _similarity(d: Formula, r: Formula, fd: dict, fr: dict) -> float:
    s = 0.0
    if d.system_type and d.system_type == r.system_type:
        s += 0.35
    if d.product_type and d.product_type == r.product_type:
        s += 0.10
    od, orr = fd["oil"], fr["oil"]
    s += 0.15 * (1 - abs(od - orr) / max(od, orr, 1))
    a, b = fd["rm_ids"], fr["rm_ids"]
    if a or b:
        s += 0.30 * len(a & b) / len(a | b)
    # rheology family proximity
    if abs(fd["thick"] - fr["thick"]) <= 0.5:
        s += 0.10
    return round(s, 4)


def _level_worse(a: str, b: str) -> str:
    order = {"pass": 0, "watch": 1, "risk": 2}
    return a if order[a] >= order[b] else b


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #
def predict(session: Session, formula: Formula) -> dict:
    rms = {r.id: r for r in session.exec(select(RawMaterial)).all()}
    fd = _features(session, formula, rms)

    others = [f for f in session.exec(select(Formula)).all() if f.id != formula.id]
    neighbours = []
    for r in others:
        fr = _features(session, r, rms)
        sim = _similarity(formula, r, fd, fr)
        if sim > 0.15:
            neighbours.append((sim, r, fr))
    neighbours.sort(key=lambda t: t[0], reverse=True)
    top = neighbours[:6]

    # ---------- pH prediction ----------
    ph_pts, wsum = [], 0.0
    for sim, r, _ in top:
        v = _ref_ph(r)
        if v is not None:
            ph_pts.append((sim, v)); wsum += sim
    if ph_pts:
        ph_point = sum(s * v for s, v in ph_pts) / wsum
        vals = [v for _, v in ph_pts]
        ph_pred = {"point": round(ph_point, 1),
                   "min": round(min(min(vals), ph_point - 0.3), 1),
                   "max": round(max(max(vals), ph_point + 0.3), 1),
                   "basis": f"weighted from {len(ph_pts)} similar formula(s)"}
    else:
        ph_pred = {"point": None, "min": None, "max": None, "basis": "no comparable formulas with pH data"}

    # ---------- viscosity prediction (log space) ----------
    vis_pts, vwsum = [], 0.0
    unit = "cP"
    for sim, r, _ in top:
        if r.viscosity_value and r.viscosity_value > 0:
            vis_pts.append((sim, r.viscosity_value)); vwsum += sim
            if r.viscosity_unit:
                unit = r.viscosity_unit
    if vis_pts:
        log_mean = sum(s * math.log10(v) for s, v in vis_pts) / vwsum
        point = 10 ** log_mean
        vals = [v for _, v in vis_pts]
        vis_pred = {"point": int(round(point, -2)) if point >= 100 else round(point, 1),
                    "min": int(min(vals)), "max": int(max(vals)), "unit": unit,
                    "basis": f"weighted geometric mean of {len(vis_pts)} similar formula(s)"}
    else:
        vis_pred = {"point": None, "min": None, "max": None, "unit": unit,
                    "basis": "no comparable formulas with viscosity data"}

    # ---------- neighbour-based stability prior ----------
    passed = sum(s for s, r, _ in top if r.stability_status == "passed")
    failed = sum(s for s, r, _ in top if r.stability_status == "failed")
    tested_w = passed + failed
    if tested_w > 0:
        pass_rate = passed / tested_w
        prior_level = "pass" if pass_rate >= 0.75 else ("watch" if pass_rate >= 0.4 else "risk")
    else:
        pass_rate = None
        prior_level = "watch"

    emul_sys = formula.system_type in EMULSION_SYSTEMS
    oil, emul = fd["oil"], fd["emul"]

    # ---------- rule-based per-test verdicts ----------
    def verdict(level, *reasons):
        return {"level": level, "reasons": [r for r in reasons if r]}

    # Centrifuge / phase separation
    if not emul_sys:
        centrifuge = verdict("pass", f"{formula.system_type or 'single-phase'} system has no emulsion to separate; expect no phase split")
    else:
        ratio = emul / max(oil, 1)
        if oil > 20 and emul < 4:
            centrifuge = verdict("risk", f"high oil load ({oil:.0f}%) with low emulsifier ({emul:.1f}%) — separation likely under centrifuge")
        elif ratio < 0.15:
            centrifuge = verdict("watch", f"emulsifier-to-oil ratio is lean ({emul:.1f}% emulsifier vs {oil:.0f}% oil) — verify with centrifuge")
        else:
            centrifuge = verdict("pass", f"emulsifier load ({emul:.1f}%) appears adequate for {oil:.0f}% oil")
        if not fd["has_coemulsifier"] and oil > 10:
            centrifuge["level"] = _level_worse(centrifuge["level"], "watch")
            centrifuge["reasons"].append("no co-emulsifier/consistency factor detected — emulsions hold up better with one")

    # Heat shock (freeze/thaw + thermal cycling)
    hs_reasons, hs_level = [], "pass"
    if emul_sys:
        if fd["occlusive"] > 10:
            hs_level = _level_worse(hs_level, "watch")
            hs_reasons.append(f"high butter/wax content ({fd['occlusive']:.0f}%) can recrystallise or grain on thermal cycling")
        if not fd["has_coemulsifier"]:
            hs_level = _level_worse(hs_level, "watch")
            hs_reasons.append("no co-emulsifier to stabilise the interface across temperature swings")
        if not hs_reasons:
            hs_reasons.append("balanced emulsifier system; emulsions of this type usually survive cycling")
    else:
        hs_reasons.append(f"{formula.system_type or 'single-phase'} system; low phase-separation risk on cycling")
    if fd["has_es_thickener"] and fd["has_electrolyte"]:
        hs_level = _level_worse(hs_level, "watch")
        hs_reasons.append("electrolyte-sensitive thickener with ionic salts present — watch for viscosity loss")
    heat_shock = verdict(hs_level, *hs_reasons)

    # Accelerated stability (40 C)
    acc_reasons, acc_level = [], "pass"
    if not fd["has_chelator"]:
        acc_level = _level_worse(acc_level, "watch")
        acc_reasons.append("no chelator (e.g. EDTA) — discolouration/odour risk over time, especially with natural oils")
    if oil > 5 and not fd["has_antioxidant"]:
        acc_level = _level_worse(acc_level, "watch")
        acc_reasons.append(f"oil phase ({oil:.0f}%) without an antioxidant — oxidation/rancidity risk at 40 C")
    # preservative efficacy vs predicted pH
    if ph_pred["point"] is not None and fd["preservative_ph"]:
        pmin = max(p[0] for p in fd["preservative_ph"])
        pmax = min(p[1] for p in fd["preservative_ph"])
        if ph_pred["point"] < pmin or ph_pred["point"] > pmax:
            acc_level = _level_worse(acc_level, "risk")
            acc_reasons.append(f"predicted pH {ph_pred['point']} is outside the preservative's effective window ({pmin}-{pmax}) — preservation may fail")
    elif not fd["preservative_ph"] and formula.system_type not in ("anhydrous",):
        acc_level = _level_worse(acc_level, "watch")
        acc_reasons.append("no preservative with a defined pH range detected in a water-containing system")
    if not acc_reasons:
        acc_reasons.append("buffered, chelated and protected; expect to hold at 40 C")
    accelerated = verdict(acc_level, *acc_reasons)

    # Blend neighbour prior into each emulsion-relevant verdict
    if emul_sys and pass_rate is not None:
        for t in (centrifuge, heat_shock, accelerated):
            t["level"] = _level_worse(t["level"], prior_level) if prior_level == "risk" else t["level"]

    # ---------- overall + confidence ----------
    worst = "pass"
    for t in (centrifuge, heat_shock, accelerated):
        worst = _level_worse(worst, t["level"])
    overall_label = {"pass": "Likely stable", "watch": "Stable with watch-outs", "risk": "Stability at risk"}[worst]

    sim_sum = sum(s for s, _, _ in top)
    conf_score = min(1.0, sim_sum / 2.0) * (1 if len(top) >= 3 else 0.6)
    conf_level = "high" if conf_score >= 0.6 else ("moderate" if conf_score >= 0.3 else "low")
    conf_basis = (f"{len(top)} similar formula(s); "
                  f"{int(tested_w > 0 and sum(1 for s,r,_ in top if r.stability_status in ('passed','failed')) or 0)} with known stability results")

    def verdict_out(name, v):
        return {"test": name, "level": v["level"],
                "label": {"pass": "Likely pass", "watch": "Watch", "risk": "At risk"}[v["level"]],
                "reasons": v["reasons"]}

    return {
        "formula": {"id": formula.id, "code": formula.code, "name": formula.name,
                    "system_type": formula.system_type, "total_percent": round(fd["total"], 2)},
        "predicted_ph": ph_pred,
        "predicted_viscosity": vis_pred,
        "tests": [verdict_out("Centrifuge", centrifuge),
                  verdict_out("Heat shock", heat_shock),
                  verdict_out("Accelerated 40C", accelerated)],
        "overall": {"level": worst, "label": overall_label},
        "neighbour_pass_rate": None if pass_rate is None else round(pass_rate, 2),
        "confidence": {"level": conf_level, "score": round(conf_score, 2), "basis": conf_basis},
        "neighbours": [
            {"id": r.id, "code": r.code, "name": r.name, "similarity": round(sim, 2),
             "system_type": r.system_type, "ph": _ref_ph(r),
             "viscosity": r.viscosity_value, "viscosity_unit": r.viscosity_unit,
             "stability_status": r.stability_status, "challenge_status": r.challenge_status}
            for sim, r, _ in top
        ],
        "disclaimer": "Prediction by analogy to existing formulas plus formulation rules. A decision aid only — confirm with real bench testing.",
    }
