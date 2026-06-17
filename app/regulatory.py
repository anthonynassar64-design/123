"""Regulatory & claims evaluator.

For a formula, aggregates its ingredients' attributes (vegan, COSMOS, ECOCERT,
region restrictions) plus the regulatory_restrictions table to report:
  - which marketing/standard claims it qualifies for (Vegan, COSMOS, ECOCERT, Natural)
  - per-market compliance (which countries it is clear in)
  - raw materials flagged for specific markets, with the reason

Everything is derived from the data you load; absence of a rule is reported as
"no flags on file", not as a guarantee of compliance.
"""
from __future__ import annotations

from typing import Dict, List

from sqlmodel import Session, select

from app.models import (
    Formula, FormulaIngredient, RawMaterial, RegulatoryRestriction,
)

# Markets we surface. EU typically carries the most rules in the dataset; others
# show "no flags on file" unless your data says otherwise.
MARKETS = ["EU", "UK", "USA", "Canada", "Japan", "China", "South Korea", "ASEAN"]


def _ok(status: str) -> bool:
    s = (status or "").lower()
    return any(k in s for k in ("approved", "compliant", "certified", "yes", "listed"))


def evaluate(session: Session, formula: Formula) -> dict:
    rms = {r.id: r for r in session.exec(select(RawMaterial)).all()}
    ings = session.exec(select(FormulaIngredient).where(FormulaIngredient.formula_id == formula.id)).all()
    restrictions = session.exec(select(RegulatoryRestriction)).all()

    # resolve each ingredient to (inci, percent, raw material)
    rows = []
    for i in ings:
        rm = rms.get(i.raw_material_id) if i.raw_material_id else None
        rows.append({"inci": (i.inci_name or (rm.inci_name if rm else i.raw_material_text) or ""),
                     "trade": (rm.trade_name if rm else i.raw_material_text),
                     "percent": i.percent_w_w or 0.0, "rm": rm})

    # ---------------- claims ----------------
    def claim_eval(label, predicate, missing_msg):
        offending, unverified = [], []
        for r in rows:
            rm = r["rm"]
            if rm is None:
                unverified.append(r["inci"]); continue
            state = predicate(rm)
            if state is True:
                continue
            elif state is False:
                offending.append(r["trade"] or r["inci"])
            else:  # None = unknown
                unverified.append(r["trade"] or r["inci"])
        if offending:
            status = "not_eligible"
        elif unverified:
            status = "unverified"
        else:
            status = "eligible"
        return {"claim": label, "status": status, "offending": offending,
                "unverified": unverified, "note": missing_msg if (offending or unverified) else ""}

    def vegan_pred(rm: RawMaterial):
        return rm.is_vegan if rm.is_vegan is not None else None

    def cosmos_pred(rm: RawMaterial):
        if rm.cosmos_status:
            return _ok(rm.cosmos_status)
        return None

    def ecocert_pred(rm: RawMaterial):
        if rm.ecocert_status:
            return _ok(rm.ecocert_status)
        return None

    claims = [
        claim_eval("Vegan", vegan_pred, "ingredients of unknown/animal origin must be substituted or verified"),
        claim_eval("COSMOS", cosmos_pred, "non-COSMOS-approved ingredients block this standard"),
        claim_eval("ECOCERT", ecocert_pred, "non-ECOCERT ingredients block this standard"),
    ]
    # Natural claim from natural origin %
    nat = formula.natural_origin_pct
    if nat is None:
        natural = {"claim": "Natural origin", "status": "unverified", "offending": [], "unverified": [],
                   "note": "natural origin % not recorded"}
    else:
        if nat >= 95:
            tier = f"Natural ({nat:.0f}% — meets common ≥95% thresholds)"
            st = "eligible"
        elif nat >= 50:
            tier = f"Naturally-derived ({nat:.0f}%)"
            st = "eligible"
        else:
            tier = f"Below natural thresholds ({nat:.0f}%)"
            st = "not_eligible"
        natural = {"claim": tier, "status": st, "offending": [], "unverified": [], "note": ""}
    claims.append(natural)

    # ---------------- per-market compliance ----------------
    markets_out = []
    for market in MARKETS:
        flags = []
        for r in rows:
            rm = r["rm"]
            inci = r["inci"].lower()
            # 1) raw material flagged as restricted in this market
            if rm and rm.region_restrictions and market in rm.region_restrictions:
                flags.append({"ingredient": r["trade"] or r["inci"], "severity": "restricted",
                              "reason": f"raw material marked restricted in {market}"})
            # 2) regulatory restriction rows that match this ingredient + market
            for res in restrictions:
                if res.region != market:
                    continue
                if not res.inci_name:
                    continue
                if res.inci_name.lower() in inci:
                    if res.restriction_type == "prohibited":
                        flags.append({"ingredient": r["trade"] or r["inci"], "severity": "prohibited",
                                      "reason": f"{res.inci_name} prohibited in {market}" + (f" ({res.citation})" if res.citation else "")})
                    elif res.restriction_type == "max_use_level" and res.max_use_level_pct is not None:
                        if r["percent"] > res.max_use_level_pct:
                            flags.append({"ingredient": r["trade"] or r["inci"], "severity": "over_limit",
                                          "reason": f"{res.inci_name} at {r['percent']:.2f}% exceeds {market} max {res.max_use_level_pct:.2f}%"})
                        else:
                            flags.append({"ingredient": r["trade"] or r["inci"], "severity": "condition",
                                          "reason": f"{res.inci_name} subject to {market} max {res.max_use_level_pct:.2f}% (currently {r['percent']:.2f}% — within limit)"})
                    else:
                        flags.append({"ingredient": r["trade"] or r["inci"], "severity": "condition",
                                      "reason": f"{res.inci_name}: conditions of use apply in {market}" + (f" ({res.citation})" if res.citation else "")})
        blocking = [f for f in flags if f["severity"] in ("prohibited", "over_limit", "restricted")]
        if blocking:
            status = "not_compliant"
        elif flags:
            status = "review"
        else:
            status = "clear"
        markets_out.append({"market": market, "status": status, "flags": flags})

    # raw materials flagged anywhere (rolled up)
    flagged_rm = {}
    for m in markets_out:
        for f in m["flags"]:
            entry = flagged_rm.setdefault(f["ingredient"], {"ingredient": f["ingredient"], "markets": []})
            entry["markets"].append({"market": m["market"], "severity": f["severity"], "reason": f["reason"]})
    flagged_list = sorted(flagged_rm.values(), key=lambda x: x["ingredient"])

    clear_markets = [m["market"] for m in markets_out if m["status"] == "clear"]
    eligible_claims = [c["claim"] for c in claims if c["status"] == "eligible"]

    return {
        "formula": {"id": formula.id, "code": formula.code, "name": formula.name},
        "claims": claims,
        "eligible_claims": eligible_claims,
        "markets": markets_out,
        "clear_markets": clear_markets,
        "flagged_raw_materials": flagged_list,
        "disclaimer": "Derived from your ingredient and restriction data. Markets with no rules on file show as no flags — that is not a positive compliance determination. Confirm with a regulatory specialist before making claims or selling.",
    }
