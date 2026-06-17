"""CSV import pipeline.

Parses CSVs that match the blueprint's Section 11 templates, validates required
fields, normalizes simple values, resolves relationships (supplier by name,
formula by code, phase by label, raw material by trade+INCI), and upserts.

This is the path you use to load your own data later: drop CSVs in data/<dir>
or POST them to /api/import/{entity}. The demo dataset is loaded through this
same code, so the importer is always exercised.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from sqlmodel import Session, select

from app.models import (
    Supplier, RawMaterial, ActiveProfile, ProductCategory, Formula,
    FormulaPhase, FormulaIngredient, Claim, Tag,
    RegulatoryRestriction, IngredientIncompatibility, StabilityTest,
)

LIST_SEP = ";"


# --------------------------------------------------------------------------- #
# Value parsing helpers
# --------------------------------------------------------------------------- #
def _s(v) -> Optional[str]:
    if v is None:
        return None
    v = str(v).strip()
    return v or None


def _list(v) -> List[str]:
    if not v:
        return []
    return [x.strip() for x in str(v).split(LIST_SEP) if x.strip()]


def _f(v) -> Optional[float]:
    v = _s(v)
    if v is None:
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _i(v) -> Optional[int]:
    f = _f(v)
    return int(f) if f is not None else None


def _b(v) -> Optional[bool]:
    v = _s(v)
    if v is None:
        return None
    return v.lower() in ("true", "yes", "y", "1", "t")


# --------------------------------------------------------------------------- #
# Lookups
# --------------------------------------------------------------------------- #
def _supplier_by_name(session: Session) -> Dict[str, Supplier]:
    return {s.name.strip().lower(): s for s in session.exec(select(Supplier)).all()}


def _category_by_name(session: Session) -> Dict[str, ProductCategory]:
    return {c.name.strip().lower(): c for c in session.exec(select(ProductCategory)).all()}


def _rm_by_key(session: Session) -> Dict[Tuple[str, str], RawMaterial]:
    out = {}
    for r in session.exec(select(RawMaterial)).all():
        out[(r.trade_name.strip().lower(), r.inci_name.strip().lower())] = r
        out[(r.trade_name.strip().lower(), "")] = r  # also resolve by trade name alone
    return out


def _formula_by_code(session: Session) -> Dict[str, Formula]:
    return {f.code.strip().lower(): f for f in session.exec(select(Formula)).all()}


# --------------------------------------------------------------------------- #
# Per-entity importers
# --------------------------------------------------------------------------- #
def _imp_suppliers(session, rows, res):
    existing = _supplier_by_name(session)
    for n, row in enumerate(rows, start=2):
        name = _s(row.get("name"))
        if not name:
            res["errors"].append(f"row {n}: supplier missing required 'name'"); continue
        obj = existing.get(name.lower())
        data = dict(
            name=name, aliases=_list(row.get("aliases")), website=_s(row.get("website")),
            country=_s(row.get("country")), contact_name=_s(row.get("contact_name")),
            contact_email=_s(row.get("contact_email")), contact_phone=_s(row.get("contact_phone")),
            rating=_i(row.get("rating")), notes=_s(row.get("notes")),
        )
        if obj:
            for k, v in data.items():
                setattr(obj, k, v)
            res["updated"] += 1
        else:
            obj = Supplier(**data); session.add(obj); existing[name.lower()] = obj
            res["created"] += 1
    session.commit()


def _imp_claims(session, rows, res):
    existing = {c.name.strip().lower(): c for c in session.exec(select(Claim)).all()}
    for n, row in enumerate(rows, start=2):
        name = _s(row.get("name"))
        if not name:
            res["errors"].append(f"row {n}: claim missing required 'name'"); continue
        data = dict(name=name, description=_s(row.get("description")),
                    claim_type=_s(row.get("claim_type")),
                    requires_substantiation=bool(_b(row.get("requires_substantiation"))))
        obj = existing.get(name.lower())
        if obj:
            for k, v in data.items():
                setattr(obj, k, v)
            res["updated"] += 1
        else:
            obj = Claim(**data); session.add(obj); existing[name.lower()] = obj; res["created"] += 1
    session.commit()


def _imp_tags(session, rows, res):
    existing = {t.name.strip().lower(): t for t in session.exec(select(Tag)).all()}
    for n, row in enumerate(rows, start=2):
        name = _s(row.get("name"))
        if not name:
            res["errors"].append(f"row {n}: tag missing required 'name'"); continue
        obj = existing.get(name.lower())
        if obj:
            obj.category = _s(row.get("category")); res["updated"] += 1
        else:
            obj = Tag(name=name, category=_s(row.get("category")))
            session.add(obj); existing[name.lower()] = obj; res["created"] += 1
    session.commit()


def _completeness_rm(rm: RawMaterial) -> int:
    fields = [rm.inci_name, rm.ingredient_category, rm.functions, rm.use_level_max,
              rm.solubility, rm.cost, rm.supplier_id]
    present = sum(1 for x in fields if x not in (None, "", [], 0))
    return round(100 * present / len(fields))


def _imp_raw_materials(session, rows, res):
    suppliers = _supplier_by_name(session)
    existing = _rm_by_key(session)
    for n, row in enumerate(rows, start=2):
        trade = _s(row.get("trade_name")); inci = _s(row.get("inci_name"))
        if not trade or not inci:
            res["errors"].append(f"row {n}: raw material requires 'trade_name' and 'inci_name'"); continue
        sup = suppliers.get(_s(row.get("supplier_name") or "").lower() if row.get("supplier_name") else "")
        if row.get("supplier_name") and not sup:
            # auto-create a stub supplier so the link is not lost
            sup = Supplier(name=_s(row.get("supplier_name")))
            session.add(sup); session.commit(); session.refresh(sup)
            suppliers[sup.name.lower()] = sup
        data = dict(
            trade_name=trade, inci_name=inci,
            inci_aliases=_list(row.get("inci_aliases")),
            ingredient_category=_s(row.get("ingredient_category")),
            supplier_id=sup.id if sup else None,
            functions=_list(row.get("functions")),
            use_level_min=_f(row.get("use_level_min")), use_level_max=_f(row.get("use_level_max")),
            solubility=_s(row.get("solubility")),
            ph_compat_min=_f(row.get("ph_compat_min")), ph_compat_max=_f(row.get("ph_compat_max")),
            appearance=_s(row.get("appearance")), odor=_s(row.get("odor")),
            active_content_pct=_f(row.get("active_content_pct")),
            preservative_content_pct=_f(row.get("preservative_content_pct")),
            natural_origin_index=_f(row.get("natural_origin_index")),
            is_vegan=_b(row.get("is_vegan")), cosmos_status=_s(row.get("cosmos_status")),
            ecocert_status=_s(row.get("ecocert_status")),
            region_restrictions=_list(row.get("region_restrictions")),
            regulatory_limitations=_s(row.get("regulatory_limitations")),
            allergen_info=_s(row.get("allergen_info")),
            suggested_applications=_list(row.get("suggested_applications")),
            addition_phase=_s(row.get("addition_phase")),
            heat_sensitive=_b(row.get("heat_sensitive")),
            electrolyte_sensitive=_b(row.get("electrolyte_sensitive")),
            incompatibilities=_s(row.get("incompatibilities")),
            internal_rating=_i(row.get("internal_rating")),
            cost=_f(row.get("cost")), currency=_s(row.get("currency")) or "USD",
            lead_time_days=_i(row.get("lead_time_days")),
            moq=_f(row.get("moq")), moq_unit=_s(row.get("moq_unit")),
            notes=_s(row.get("notes")), tags=_list(row.get("tags")),
        )
        obj = existing.get((trade.lower(), inci.lower()))
        if obj:
            for k, v in data.items():
                setattr(obj, k, v)
            obj.completeness_score = _completeness_rm(obj); res["updated"] += 1
        else:
            obj = RawMaterial(**data); obj.completeness_score = _completeness_rm(obj)
            session.add(obj); existing[(trade.lower(), inci.lower())] = obj; res["created"] += 1
    session.commit()


def _imp_active_profiles(session, rows, res):
    rmk = _rm_by_key(session)
    existing = {ap.raw_material_id: ap for ap in session.exec(select(ActiveProfile)).all()}
    for n, row in enumerate(rows, start=2):
        trade = _s(row.get("trade_name")); inci = _s(row.get("inci_name"))
        if not trade or not inci or not _s(row.get("active_category")):
            res["errors"].append(f"row {n}: active profile requires trade_name, inci_name, active_category"); continue
        rm = rmk.get((trade.lower(), inci.lower())) or rmk.get((trade.lower(), ""))
        if not rm:
            res["errors"].append(f"row {n}: active '{trade}' has no matching raw material (import raw materials first)")
            continue
        data = dict(
            raw_material_id=rm.id, active_category=_s(row.get("active_category")),
            cosmetic_claims=_list(row.get("cosmetic_claims")),
            recommended_dose_min=_f(row.get("recommended_dose_min")),
            recommended_dose_max=_f(row.get("recommended_dose_max")),
            best_product_types=_list(row.get("best_product_types")),
            suitable_skin_types=_list(row.get("suitable_skin_types")),
            ph_compat_min=_f(row.get("ph_compat_min")), ph_compat_max=_f(row.get("ph_compat_max")),
            heat_sensitive=_b(row.get("heat_sensitive")),
            usage_limitations=_s(row.get("usage_limitations")),
            marketing_claim_examples=_list(row.get("marketing_claim_examples")),
            synergistic_inci=_list(row.get("synergistic_inci")),
            avoid_combining_inci=_list(row.get("avoid_combining_inci")),
            evaluation_notes=_s(row.get("evaluation_notes")),
        )
        obj = existing.get(rm.id)
        if obj:
            for k, v in data.items():
                setattr(obj, k, v)
            res["updated"] += 1
        else:
            obj = ActiveProfile(**data); session.add(obj); existing[rm.id] = obj; res["created"] += 1
    session.commit()


def _imp_formulas(session, rows, res):
    cats = _category_by_name(session)
    existing = _formula_by_code(session)
    for n, row in enumerate(rows, start=2):
        code = _s(row.get("code")); name = _s(row.get("name"))
        if not code or not name or not _s(row.get("system_type")):
            res["errors"].append(f"row {n}: formula requires code, name, system_type"); continue
        cat = None
        cat_name = _s(row.get("product_category"))
        if cat_name:
            cat = cats.get(cat_name.lower())
            if not cat:
                cat = ProductCategory(name=cat_name); session.add(cat); session.commit()
                session.refresh(cat); cats[cat_name.lower()] = cat
        status = _s(row.get("status")) or "approved"
        data = dict(
            code=code, name=name,
            product_category_id=cat.id if cat else None,
            product_type=_s(row.get("product_type")), format=_s(row.get("format")),
            system_type=_s(row.get("system_type")), status=status,
            version_label=_s(row.get("version_label")) or "v1",
            target_skin_type=_list(row.get("target_skin_type")),
            target_hair_type=_list(row.get("target_hair_type")),
            texture_description=_s(row.get("texture_description")),
            sensorial_profile=_list(row.get("sensorial_profile")),
            claims=_list(row.get("claims")), tags=_list(row.get("tags")),
            ph_target_min=_f(row.get("ph_target_min")), ph_target_max=_f(row.get("ph_target_max")),
            ph_measured=_f(row.get("ph_measured")),
            viscosity_value=_f(row.get("viscosity_value")),
            viscosity_unit=_s(row.get("viscosity_unit")),
            viscosity_method=_s(row.get("viscosity_method")),
            appearance=_s(row.get("appearance")),
            natural_origin_pct=_f(row.get("natural_origin_pct")),
            cost_per_kg=_f(row.get("cost_per_kg")), cost_currency=_s(row.get("cost_currency")) or "USD",
            emulsifier_system=_s(row.get("emulsifier_system")),
            preservative_system=_s(row.get("preservative_system")),
            rheology_system=_s(row.get("rheology_system")),
            surfactant_system=_s(row.get("surfactant_system")),
            manufacturing_method=_s(row.get("manufacturing_method")),
            processing_temp_notes=_s(row.get("processing_temp_notes")),
            stability_status=_s(row.get("stability_status")) or "not_tested",
            challenge_status=_s(row.get("challenge_status")) or "not_tested",
            regulatory_status=_s(row.get("regulatory_status")) or "not_reviewed",
            internal_notes=_s(row.get("internal_notes")),
            approved_at=datetime.utcnow() if status == "approved" else None,
        )
        obj = existing.get(code.lower())
        if obj:
            for k, v in data.items():
                setattr(obj, k, v)
            obj.updated_at = datetime.utcnow(); res["updated"] += 1
        else:
            obj = Formula(**data); session.add(obj); existing[code.lower()] = obj; res["created"] += 1
    session.commit()


def _imp_phases(session, rows, res):
    fmap = _formula_by_code(session)
    for n, row in enumerate(rows, start=2):
        fcode = _s(row.get("formula_code")); label = _s(row.get("phase_label"))
        if not fcode or not label:
            res["errors"].append(f"row {n}: phase requires formula_code and phase_label"); continue
        f = fmap.get(fcode.lower())
        if not f:
            res["errors"].append(f"row {n}: phase references unknown formula '{fcode}'"); continue
        existing = session.exec(select(FormulaPhase).where(
            FormulaPhase.formula_id == f.id, FormulaPhase.phase_label == label)).first()
        data = dict(
            formula_id=f.id, phase_label=label, phase_name=_s(row.get("phase_name")),
            phase_type=_s(row.get("phase_type")), sort_order=_i(row.get("sort_order")) or 0,
            heat_temp_c=_f(row.get("heat_temp_c")), mix_speed_rpm=_i(row.get("mix_speed_rpm")),
            mix_time_min=_i(row.get("mix_time_min")), instructions=_s(row.get("instructions")),
        )
        if existing:
            for k, v in data.items():
                setattr(existing, k, v)
            res["updated"] += 1
        else:
            session.add(FormulaPhase(**data)); res["created"] += 1
    session.commit()


def _imp_ingredients(session, rows, res):
    fmap = _formula_by_code(session)
    rmk = _rm_by_key(session)
    # phase lookup per formula
    phases = {}
    for p in session.exec(select(FormulaPhase)).all():
        phases[(p.formula_id, p.phase_label.lower())] = p
    for n, row in enumerate(rows, start=2):
        fcode = _s(row.get("formula_code")); inci = _s(row.get("inci_name"))
        if not fcode or not inci or _f(row.get("percent_w_w")) is None:
            res["errors"].append(f"row {n}: ingredient requires formula_code, inci_name, percent_w_w"); continue
        f = fmap.get(fcode.lower())
        if not f:
            res["errors"].append(f"row {n}: ingredient references unknown formula '{fcode}'"); continue
        trade = _s(row.get("trade_name"))
        rm = None
        if trade:
            rm = rmk.get((trade.lower(), inci.lower())) or rmk.get((trade.lower(), ""))
        plabel = _s(row.get("phase_label"))
        phase = phases.get((f.id, plabel.lower())) if plabel else None
        if plabel and not phase:
            # auto-create phase so ingredient is not orphaned
            ptype = {"a": "water", "b": "oil", "c": "cooldown"}.get(plabel.lower(), "other")
            phase = FormulaPhase(formula_id=f.id, phase_label=plabel,
                                 phase_name=f"Phase {plabel}", phase_type=ptype,
                                 sort_order=ord(plabel.lower()[0]) - 96)
            session.add(phase); session.commit(); session.refresh(phase)
            phases[(f.id, plabel.lower())] = phase
        existing = session.exec(select(FormulaIngredient).where(
            FormulaIngredient.formula_id == f.id,
            FormulaIngredient.inci_name == inci,
            FormulaIngredient.phase_id == (phase.id if phase else None))).first()
        data = dict(
            formula_id=f.id, phase_id=phase.id if phase else None,
            raw_material_id=rm.id if rm else None,
            raw_material_text=trade, inci_name=inci,
            percent_w_w=_f(row.get("percent_w_w")) or 0.0,
            function=_s(row.get("function")), addition_order=_i(row.get("addition_order")),
            is_active=bool(_b(row.get("is_active"))), notes=_s(row.get("notes")),
        )
        if not rm and trade:
            res["warnings"].append(f"row {n}: ingredient '{trade}' not linked to a raw material card")
        if existing:
            for k, v in data.items():
                setattr(existing, k, v)
            res["updated"] += 1
        else:
            session.add(FormulaIngredient(**data)); res["created"] += 1
    session.commit()


def _imp_restrictions(session, rows, res):
    for n, row in enumerate(rows, start=2):
        if not _s(row.get("region")) or not _s(row.get("restriction_type")):
            res["errors"].append(f"row {n}: restriction requires region and restriction_type"); continue
        session.add(RegulatoryRestriction(
            inci_name=_s(row.get("inci_name")), ingredient_category=_s(row.get("ingredient_category")),
            region=_s(row.get("region")), restriction_type=_s(row.get("restriction_type")),
            max_use_level_pct=_f(row.get("max_use_level_pct")),
            applies_to=_list(row.get("applies_to")), citation=_s(row.get("citation")),
            notes=_s(row.get("notes")),
        )); res["created"] += 1
    session.commit()


def _imp_incompat(session, rows, res):
    for n, row in enumerate(rows, start=2):
        a, b = _s(row.get("inci_a")), _s(row.get("inci_b"))
        if not a or not b:
            res["errors"].append(f"row {n}: incompatibility requires inci_a and inci_b"); continue
        session.add(IngredientIncompatibility(
            inci_a=a, inci_b=b, severity=_s(row.get("severity")) or "warning",
            reason=_s(row.get("reason")), citation=_s(row.get("citation")),
        )); res["created"] += 1
    session.commit()


def _imp_stability(session, rows, res):
    fmap = _formula_by_code(session)
    for n, row in enumerate(rows, start=2):
        fcode = _s(row.get("formula_code"))
        f = fmap.get(fcode.lower()) if fcode else None
        if not f:
            res["errors"].append(f"row {n}: stability test references unknown formula '{fcode}'"); continue
        result = _s(row.get("result"))
        session.add(StabilityTest(
            formula_id=f.id, protocol=_s(row.get("protocol")), conditions=_s(row.get("conditions")),
            result=result, observations=_s(row.get("observations")),
        ))
        if result == "pass":
            f.stability_status = "passed"
        res["created"] += 1
    session.commit()


_DISPATCH = {
    "suppliers": _imp_suppliers,
    "claims": _imp_claims,
    "tags": _imp_tags,
    "raw_materials": _imp_raw_materials,
    "active_profiles": _imp_active_profiles,
    "formulas": _imp_formulas,
    "formula_phases": _imp_phases,
    "formula_ingredients": _imp_ingredients,
    "regulatory_restrictions": _imp_restrictions,
    "ingredient_incompatibilities": _imp_incompat,
    "stability_tests": _imp_stability,
}

# Order that respects relationships for a full dataset load
IMPORT_ORDER = [
    "suppliers", "claims", "tags", "raw_materials", "active_profiles",
    "formulas", "formula_phases", "formula_ingredients",
    "regulatory_restrictions", "ingredient_incompatibilities", "stability_tests",
]


def import_rows(session: Session, entity: str, rows: List[dict]) -> dict:
    if entity not in _DISPATCH:
        raise ValueError(f"unknown entity '{entity}'. valid: {', '.join(_DISPATCH)}")
    res = {"entity": entity, "created": 0, "updated": 0, "errors": [], "warnings": []}
    _DISPATCH[entity](session, rows, res)
    return res


def import_csv_text(session: Session, entity: str, text: str) -> dict:
    rows = list(csv.DictReader(io.StringIO(text)))
    return import_rows(session, entity, rows)


def recompute_completeness(session: Session) -> None:
    """Formula completeness: presence of phases, INCI on every line, totals ~100,
    process method, pH targets, and test status."""
    from app.models import FormulaPhase, FormulaIngredient
    for f in session.exec(select(Formula)).all():
        ings = session.exec(select(FormulaIngredient).where(FormulaIngredient.formula_id == f.id)).all()
        phs = session.exec(select(FormulaPhase).where(FormulaPhase.formula_id == f.id)).all()
        total = sum(i.percent_w_w for i in ings)
        checks = [
            len(phs) > 0,
            len(ings) > 0,
            all(i.inci_name for i in ings) if ings else False,
            99.0 <= total <= 101.0 if ings else False,
            bool(f.manufacturing_method),
            f.ph_target_min is not None and f.ph_target_max is not None,
            f.viscosity_value is not None or f.system_type == "anhydrous",
            f.stability_status != "not_tested",
        ]
        f.completeness_score = round(100 * sum(1 for c in checks if c) / len(checks))
    session.commit()


def import_all_from_dir(session: Session, directory) -> List[dict]:
    """Load every recognized CSV from a directory in dependency order."""
    from pathlib import Path
    directory = Path(directory)
    results = []
    for entity in IMPORT_ORDER:
        path = directory / f"{entity}.csv"
        if path.exists():
            results.append(import_csv_text(session, entity, path.read_text(encoding="utf-8")))
    recompute_completeness(session)
    return results
