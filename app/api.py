"""JSON API for FormulaBase.

All read endpoints return database rows only; the recommend endpoint orders and
explains existing formulas via the recommendation engine. Nothing is generated.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlmodel import Session, select, func

from app.database import get_session
from app.models import (
    Supplier, RawMaterial, ActiveProfile, ProductCategory, Formula,
    FormulaPhase, FormulaIngredient, Claim, Tag, StabilityTest,
    Project, ProjectItem,
)
from app.recommend import recommend as run_recommend
from app.predict import predict as run_predict
from app.regulatory import evaluate as run_regulatory
from app.architect import propose as run_architect, spf_estimate_for_pairs, detect_intents as architect_detect_intents
from app.categories import CATEGORIES, get_category, category_system
from app.importer import import_csv_text, recompute_completeness, IMPORT_ORDER

router = APIRouter(prefix="/api")


# --------------------------------------------------------------------------- #
# Dashboard stats
# --------------------------------------------------------------------------- #
@router.get("/stats")
def stats(session: Session = Depends(get_session)):
    def count(model):
        return session.exec(select(func.count()).select_from(model)).one()

    formulas = session.exec(select(Formula)).all()
    by_status = {}
    for f in formulas:
        by_status[f.status] = by_status.get(f.status, 0) + 1
    avg_complete = round(sum((f.completeness_score or 0) for f in formulas) / len(formulas)) if formulas else 0
    recent = sorted(formulas, key=lambda f: (f.updated_at or f.created_at), reverse=True)[:6]

    by_system = {}
    for f in formulas:
        if f.system_type:
            by_system[f.system_type] = by_system.get(f.system_type, 0) + 1

    projects = session.exec(select(Project)).all()
    item_counts = {}
    for it in session.exec(select(ProjectItem)).all():
        item_counts[it.project_id] = item_counts.get(it.project_id, 0) + 1
    recent_projects = sorted(projects, key=lambda p: (p.updated_at or p.created_at), reverse=True)[:5]

    return {
        "formulas": len(formulas),
        "raw_materials": count(RawMaterial),
        "actives": count(ActiveProfile),
        "suppliers": count(Supplier),
        "projects": len(projects),
        "by_status": by_status,
        "by_system": by_system,
        "avg_completeness": avg_complete,
        "recent": [
            {"id": f.id, "code": f.code, "name": f.name, "product_type": f.product_type,
             "system_type": f.system_type, "status": f.status, "version_label": f.version_label,
             "completeness_score": f.completeness_score}
            for f in recent
        ],
        "recent_projects": [
            {"id": p.id, "name": p.name, "status": p.status, "item_count": item_counts.get(p.id, 0),
             "description": p.description}
            for p in recent_projects
        ],
    }


# --------------------------------------------------------------------------- #
# Meta (controlled vocabularies for the finder)
# --------------------------------------------------------------------------- #
@router.get("/categories")
def list_categories():
    return {"categories": CATEGORIES}


@router.get("/meta")
def meta(session: Session = Depends(get_session)):
    formulas = session.exec(select(Formula)).all()
    product_types = sorted({f.product_type for f in formulas if f.product_type})
    system_types = sorted({f.system_type for f in formulas if f.system_type})
    skin_types, hair_types, textures = set(), set(), set()
    for f in formulas:
        skin_types.update(f.target_skin_type)
        hair_types.update(f.target_hair_type)
        textures.update(f.sensorial_profile)
    claims = [c.name for c in session.exec(select(Claim).order_by(Claim.name)).all()]
    free_from = [t.name for t in session.exec(select(Tag).where(Tag.category == "free_from")).all()]
    perf_claims = [c.name for c in session.exec(
        select(Claim).where(Claim.claim_type == "performance").order_by(Claim.name)).all()]
    return {
        "product_types": product_types,
        "system_types": system_types,
        "skin_types": sorted(s for s in skin_types if s),
        "hair_types": sorted(h for h in hair_types if h),
        "textures": sorted(t for t in textures if t),
        "claims": claims,
        "performance_claims": perf_claims or claims,
        "free_from": free_from or ["silicone-free", "fragrance-free", "sulfate-free",
                                   "alcohol-free", "paraben-free", "peg-free"],
    }


# --------------------------------------------------------------------------- #
# Formula directory + detail
# --------------------------------------------------------------------------- #
def _supplier_names(session) -> dict:
    return {s.id: s.name for s in session.exec(select(Supplier)).all()}


@router.get("/formulas")
def list_formulas(
    q: Optional[str] = None,
    product_type: Optional[str] = None,
    system_type: Optional[str] = None,
    status: Optional[str] = None,
    claim: Optional[str] = None,
    tag: Optional[str] = None,
    sort: str = "name",
    session: Session = Depends(get_session),
):
    formulas = session.exec(select(Formula)).all()

    def keep(f: Formula) -> bool:
        if q:
            hay = f"{f.code} {f.name} {f.product_type} {f.system_type}".lower()
            if q.lower() not in hay:
                return False
        if product_type and f.product_type != product_type:
            return False
        if system_type and f.system_type != system_type:
            return False
        if status and f.status != status:
            return False
        if claim and claim.lower() not in [c.lower() for c in f.claims]:
            return False
        if tag and tag.lower() not in [t.lower() for t in f.tags]:
            return False
        return True

    rows = [f for f in formulas if keep(f)]
    if sort == "completeness":
        rows.sort(key=lambda f: f.completeness_score or 0, reverse=True)
    elif sort == "cost":
        rows.sort(key=lambda f: f.cost_per_kg if f.cost_per_kg is not None else 1e9)
    elif sort == "naturalness":
        rows.sort(key=lambda f: f.natural_origin_pct or 0, reverse=True)
    else:
        rows.sort(key=lambda f: f.name.lower())

    return {
        "count": len(rows),
        "results": [
            {"id": f.id, "code": f.code, "name": f.name, "product_type": f.product_type,
             "format": f.format, "system_type": f.system_type, "status": f.status,
             "version_label": f.version_label, "claims": f.claims, "tags": f.tags,
             "target_skin_type": f.target_skin_type, "target_hair_type": f.target_hair_type,
             "ph_target_min": f.ph_target_min, "ph_target_max": f.ph_target_max,
             "natural_origin_pct": f.natural_origin_pct, "cost_per_kg": f.cost_per_kg,
             "cost_currency": f.cost_currency, "stability_status": f.stability_status,
             "challenge_status": f.challenge_status, "completeness_score": f.completeness_score}
            for f in rows
        ],
    }


@router.get("/formulas/{formula_id}")
def get_formula(formula_id: int, session: Session = Depends(get_session)):
    f = session.get(Formula, formula_id)
    if not f:
        raise HTTPException(404, "formula not found")
    category = session.get(ProductCategory, f.product_category_id) if f.product_category_id else None
    phases = session.exec(select(FormulaPhase).where(FormulaPhase.formula_id == f.id)
                          .order_by(FormulaPhase.sort_order)).all()
    ings = session.exec(select(FormulaIngredient).where(FormulaIngredient.formula_id == f.id)
                        .order_by(FormulaIngredient.addition_order)).all()
    rms = {r.id: r for r in session.exec(select(RawMaterial)).all()}
    sup_names = _supplier_names(session)

    def ing_dict(i: FormulaIngredient):
        rm = rms.get(i.raw_material_id) if i.raw_material_id else None
        return {"id": i.id, "trade_name": i.raw_material_text or (rm.trade_name if rm else None),
                "inci_name": i.inci_name or (rm.inci_name if rm else None),
                "percent_w_w": i.percent_w_w, "function": i.function,
                "is_active": i.is_active, "raw_material_id": i.raw_material_id,
                "phase_id": i.phase_id, "notes": i.notes}

    phase_list = []
    for p in phases:
        p_ings = [ing_dict(i) for i in ings if i.phase_id == p.id]
        phase_list.append({
            "id": p.id, "phase_label": p.phase_label, "phase_name": p.phase_name,
            "phase_type": p.phase_type, "heat_temp_c": p.heat_temp_c,
            "mix_speed_rpm": p.mix_speed_rpm, "mix_time_min": p.mix_time_min,
            "instructions": p.instructions,
            "ingredients": p_ings,
            "subtotal": round(sum(i["percent_w_w"] for i in p_ings), 3),
        })
    unphased = [ing_dict(i) for i in ings if not i.phase_id]

    # distinct linked raw materials
    linked_ids = {i.raw_material_id for i in ings if i.raw_material_id}
    linked = []
    for rid in linked_ids:
        rm = rms.get(rid)
        if rm:
            linked.append({"id": rm.id, "trade_name": rm.trade_name, "inci_name": rm.inci_name,
                           "ingredient_category": rm.ingredient_category,
                           "supplier": sup_names.get(rm.supplier_id), "cost": rm.cost})
    linked.sort(key=lambda r: (r["ingredient_category"] or "", r["trade_name"]))

    tests = session.exec(select(StabilityTest).where(StabilityTest.formula_id == f.id)).all()

    data = f.model_dump()
    data["product_category_name"] = category.name if category else None
    _cc = get_category(f.category)
    data["category_label"] = _cc["label"] if _cc else (f.category or None)
    data["phases"] = phase_list
    data["unphased_ingredients"] = unphased
    data["raw_materials"] = linked
    data["total_percent"] = round(sum(i.percent_w_w for i in ings), 3)
    data["stability_tests"] = [t.model_dump() for t in tests]
    return data


# --------------------------------------------------------------------------- #
# Raw materials + detail
# --------------------------------------------------------------------------- #
def _usage_counts(session) -> dict:
    counts = {}
    for i in session.exec(select(FormulaIngredient)).all():
        if i.raw_material_id:
            counts.setdefault(i.raw_material_id, set()).add(i.formula_id)
    return {k: len(v) for k, v in counts.items()}


@router.get("/raw-materials")
def list_raw_materials(
    q: Optional[str] = None,
    category: Optional[str] = None,
    function: Optional[str] = None,
    actives_only: bool = False,
    limit: int = 100,
    offset: int = 0,
    session: Session = Depends(get_session),
):
    from app.architect import _cached_library
    materials, actives_map = _cached_library(session)
    sup_names = _supplier_names(session)
    usage = _usage_counts(session)
    active_ids = set(actives_map.keys())

    def keep(r: RawMaterial) -> bool:
        if actives_only and r.id not in active_ids:
            return False
        if q:
            hay = f"{r.trade_name} {r.inci_name} {r.ingredient_category}".lower()
            if q.lower() not in hay:
                return False
        if category and (r.ingredient_category or "").lower() != category.lower():
            return False
        if function and function.lower() not in [fn.lower() for fn in r.functions]:
            return False
        return True

    rows = [r for r in materials if keep(r)]
    rows.sort(key=lambda r: (r.ingredient_category or "", r.trade_name.lower()))
    total = len(rows)
    limit = max(1, min(int(limit or 100), 500))
    offset = max(0, int(offset or 0))
    page = rows[offset:offset + limit]
    return {
        "count": total,
        "offset": offset,
        "returned": len(page),
        "categories": sorted({r.ingredient_category for r in materials if r.ingredient_category}),
        "results": [
            {"id": r.id, "trade_name": r.trade_name, "inci_name": r.inci_name,
             "ingredient_category": r.ingredient_category, "functions": r.functions,
             "supplier": sup_names.get(r.supplier_id), "solubility": r.solubility,
             "use_level_min": r.use_level_min, "use_level_max": r.use_level_max,
             "natural_origin_index": r.natural_origin_index, "cost": r.cost, "currency": r.currency,
             "is_active": r.id in active_ids,
             "used_in": usage.get(r.id, 0), "completeness_score": r.completeness_score}
            for r in page
        ],
    }


def session_has_active(session, rm_id) -> bool:
    return session.exec(select(ActiveProfile).where(ActiveProfile.raw_material_id == rm_id)).first() is not None


@router.get("/raw-materials/{rm_id}")
def get_raw_material(rm_id: int, session: Session = Depends(get_session)):
    rm = session.get(RawMaterial, rm_id)
    if not rm:
        raise HTTPException(404, "raw material not found")
    sup = session.get(Supplier, rm.supplier_id) if rm.supplier_id else None
    active = session.exec(select(ActiveProfile).where(ActiveProfile.raw_material_id == rm.id)).first()
    usage = _usage_counts(session).get(rm.id, 0)
    used_in = []
    seen = set()
    for i in session.exec(select(FormulaIngredient).where(FormulaIngredient.raw_material_id == rm.id)).all():
        if i.formula_id in seen:
            continue
        seen.add(i.formula_id)
        f = session.get(Formula, i.formula_id)
        if f:
            used_in.append({"id": f.id, "code": f.code, "name": f.name, "percent": i.percent_w_w})
    data = rm.model_dump()
    data["supplier"] = sup.model_dump() if sup else None
    data["active_profile"] = active.model_dump() if active else None
    data["used_in_count"] = usage
    data["used_in"] = used_in
    return data


@router.get("/actives")
def list_actives(session: Session = Depends(get_session)):
    rms = {r.id: r for r in session.exec(select(RawMaterial)).all()}
    out = []
    for ap in session.exec(select(ActiveProfile)).all():
        rm = rms.get(ap.raw_material_id)
        if not rm:
            continue
        d = ap.model_dump()
        d["trade_name"] = rm.trade_name
        d["inci_name"] = rm.inci_name
        d["cost"] = rm.cost
        out.append(d)
    out.sort(key=lambda d: (d.get("active_category") or "", d["trade_name"]))
    return {"count": len(out), "results": out}


# --------------------------------------------------------------------------- #
# Recommendation
# --------------------------------------------------------------------------- #
class Brief(BaseModel):
    product_type: Optional[str] = None
    system_type: Optional[str] = None
    system_type_required: bool = False
    claims: List[str] = []
    skin_type: Optional[str] = None
    hair_type: Optional[str] = None
    texture: Optional[str] = None
    ph_min: Optional[float] = None
    ph_max: Optional[float] = None
    cost_max: Optional[float] = None
    naturalness_min: Optional[float] = None
    free_from: List[str] = []
    required_inci: List[str] = []
    include_drafts: bool = False
    include_archived: bool = False
    limit: int = 10


@router.post("/recommend")
def recommend_endpoint(brief: Brief, session: Session = Depends(get_session)):
    return run_recommend(session, brief.model_dump(), limit=brief.limit)


# --------------------------------------------------------------------------- #
# Import (load your data later)
# --------------------------------------------------------------------------- #
@router.get("/import/entities")
def import_entities():
    return {"entities": IMPORT_ORDER}


@router.post("/import/{entity}")
async def import_entity(entity: str, file: UploadFile = File(...),
                        session: Session = Depends(get_session)):
    if entity not in IMPORT_ORDER:
        raise HTTPException(400, f"unknown entity '{entity}'. valid: {', '.join(IMPORT_ORDER)}")
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    try:
        result = import_csv_text(session, entity, text)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"import failed: {e}")
    if entity in ("formulas", "formula_phases", "formula_ingredients", "stability_tests"):
        recompute_completeness(session)
    return result


# --------------------------------------------------------------------------- #
# Projects (save progress: shortlisted formulas + brief + notes)
# --------------------------------------------------------------------------- #
class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None
    status: Optional[str] = "active"
    target_product_type: Optional[str] = None
    target_system_type: Optional[str] = None
    brief: Optional[dict] = None
    notes: Optional[str] = None


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    target_product_type: Optional[str] = None
    target_system_type: Optional[str] = None
    brief: Optional[dict] = None
    notes: Optional[str] = None


class ItemCreate(BaseModel):
    formula_id: int
    status: Optional[str] = "candidate"
    note: Optional[str] = None


class ItemUpdate(BaseModel):
    status: Optional[str] = None
    note: Optional[str] = None


def _formula_summary(f: Formula) -> dict:
    return {
        "id": f.id, "code": f.code, "name": f.name, "product_type": f.product_type,
        "format": f.format, "system_type": f.system_type, "status": f.status,
        "version_label": f.version_label, "claims": f.claims,
        "natural_origin_pct": f.natural_origin_pct, "cost_per_kg": f.cost_per_kg,
        "cost_currency": f.cost_currency, "stability_status": f.stability_status,
        "challenge_status": f.challenge_status, "completeness_score": f.completeness_score,
    }


@router.get("/projects")
def list_projects(session: Session = Depends(get_session)):
    projects = session.exec(select(Project)).all()
    counts = {}
    for it in session.exec(select(ProjectItem)).all():
        counts[it.project_id] = counts.get(it.project_id, 0) + 1
    projects.sort(key=lambda p: (p.updated_at or p.created_at), reverse=True)
    return {
        "count": len(projects),
        "results": [
            {"id": p.id, "name": p.name, "description": p.description, "status": p.status,
             "target_product_type": p.target_product_type, "target_system_type": p.target_system_type,
             "item_count": counts.get(p.id, 0), "has_brief": bool(p.brief),
             "updated_at": (p.updated_at or p.created_at).isoformat()}
            for p in projects
        ],
    }


@router.post("/projects")
def create_project(body: ProjectCreate, session: Session = Depends(get_session)):
    if not body.name or not body.name.strip():
        raise HTTPException(400, "project name is required")
    p = Project(**body.model_dump())
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


@router.get("/projects/{pid}")
def get_project(pid: int, session: Session = Depends(get_session)):
    p = session.get(Project, pid)
    if not p:
        raise HTTPException(404, "project not found")
    items = session.exec(select(ProjectItem).where(ProjectItem.project_id == pid)
                         .order_by(ProjectItem.added_at)).all()
    formulas = {f.id: f for f in session.exec(select(Formula)).all()}
    item_list = []
    for it in items:
        f = formulas.get(it.formula_id)
        if not f:
            continue
        item_list.append({
            "item_id": it.id, "status": it.status, "note": it.note,
            "added_at": it.added_at.isoformat(), "formula": _formula_summary(f),
        })
    data = p.model_dump()
    data["items"] = item_list
    data["item_count"] = len(item_list)
    designs = session.exec(select(Formula).where(Formula.project_id == pid, Formula.is_design == True)  # noqa: E712
                           .order_by(Formula.created_at)).all()
    data["designs"] = [{
        "id": f.id, "code": f.code, "name": f.name, "system_type": f.system_type,
        "product_type": f.product_type, "status": f.status,
        "completeness_score": f.completeness_score} for f in designs]
    return data


@router.patch("/projects/{pid}")
def update_project(pid: int, body: ProjectUpdate, session: Session = Depends(get_session)):
    p = session.get(Project, pid)
    if not p:
        raise HTTPException(404, "project not found")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(p, k, v)
    p.updated_at = datetime.utcnow()
    session.add(p)
    session.commit()
    session.refresh(p)
    return p


@router.delete("/projects/{pid}")
def delete_project(pid: int, session: Session = Depends(get_session)):
    p = session.get(Project, pid)
    if not p:
        raise HTTPException(404, "project not found")
    for it in session.exec(select(ProjectItem).where(ProjectItem.project_id == pid)).all():
        session.delete(it)
    session.delete(p)
    session.commit()
    return {"deleted": pid}


@router.post("/projects/{pid}/items")
def add_project_item(pid: int, body: ItemCreate, session: Session = Depends(get_session)):
    p = session.get(Project, pid)
    if not p:
        raise HTTPException(404, "project not found")
    if not session.get(Formula, body.formula_id):
        raise HTTPException(404, "formula not found")
    existing = session.exec(select(ProjectItem).where(
        ProjectItem.project_id == pid, ProjectItem.formula_id == body.formula_id)).first()
    if existing:
        if body.note is not None:
            existing.note = body.note
        if body.status:
            existing.status = body.status
        created = False
        item = existing
    else:
        item = ProjectItem(project_id=pid, formula_id=body.formula_id,
                           status=body.status or "candidate", note=body.note)
        session.add(item)
        created = True
    p.updated_at = datetime.utcnow()
    session.add(p)
    session.commit()
    session.refresh(item)
    return {"created": created, "item_id": item.id, "formula_id": item.formula_id, "status": item.status}


@router.patch("/projects/{pid}/items/{iid}")
def update_project_item(pid: int, iid: int, body: ItemUpdate, session: Session = Depends(get_session)):
    item = session.get(ProjectItem, iid)
    if not item or item.project_id != pid:
        raise HTTPException(404, "item not found")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(item, k, v)
    session.add(item)
    session.commit()
    return {"item_id": iid, "status": item.status, "note": item.note}


@router.delete("/projects/{pid}/items/{iid}")
def delete_project_item(pid: int, iid: int, session: Session = Depends(get_session)):
    item = session.get(ProjectItem, iid)
    if not item or item.project_id != pid:
        raise HTTPException(404, "item not found")
    session.delete(item)
    session.commit()
    return {"deleted": iid}


# --------------------------------------------------------------------------- #
# Formula design (create/edit a draft formula, manage its ingredients)
# --------------------------------------------------------------------------- #
class DesignCreate(BaseModel):
    name: str
    project_id: Optional[int] = None
    code: Optional[str] = None
    product_type: Optional[str] = None
    system_type: Optional[str] = None
    category: Optional[str] = None


class DesignUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    product_type: Optional[str] = None
    format: Optional[str] = None
    system_type: Optional[str] = None
    status: Optional[str] = None
    target_skin_type: Optional[List[str]] = None
    target_hair_type: Optional[List[str]] = None
    sensorial_profile: Optional[List[str]] = None
    texture_description: Optional[str] = None
    claims: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    ph_target_min: Optional[float] = None
    ph_target_max: Optional[float] = None
    ph_measured: Optional[float] = None
    viscosity_value: Optional[float] = None
    viscosity_unit: Optional[str] = None
    natural_origin_pct: Optional[float] = None
    cost_per_kg: Optional[float] = None
    emulsifier_system: Optional[str] = None
    preservative_system: Optional[str] = None
    rheology_system: Optional[str] = None
    surfactant_system: Optional[str] = None
    manufacturing_method: Optional[str] = None
    internal_notes: Optional[str] = None
    category: Optional[str] = None
    spf_target: Optional[float] = None


class IngredientIn(BaseModel):
    raw_material_id: Optional[int] = None
    trade_name: Optional[str] = None
    inci_name: Optional[str] = None
    phase_label: Optional[str] = "A"
    percent_w_w: float = 0.0
    function: Optional[str] = None
    is_active: bool = False


class IngredientPatch(BaseModel):
    phase_label: Optional[str] = None
    percent_w_w: Optional[float] = None
    function: Optional[str] = None
    is_active: Optional[bool] = None


_PHASE_TYPE = {"a": "water", "b": "oil", "c": "cooldown", "d": "other"}


def _design_code(session: Session) -> str:
    n = len(session.exec(select(Formula).where(Formula.is_design == True)).all())  # noqa: E712
    code = f"DSN-{n + 1:03d}"
    while session.exec(select(Formula).where(Formula.code == code)).first():
        n += 1
        code = f"DSN-{n + 1:03d}"
    return code


def _recompute_design_derived(session: Session, f: Formula) -> None:
    """Roll up natural-origin % and cost/kg for a design from its ingredients."""
    rms = {r.id: r for r in session.exec(select(RawMaterial)).all()}
    ings = session.exec(select(FormulaIngredient).where(FormulaIngredient.formula_id == f.id)).all()
    total = sum(i.percent_w_w or 0 for i in ings)
    if total > 0:
        nat = sum((i.percent_w_w or 0) * ((rms.get(i.raw_material_id).natural_origin_index
                  if i.raw_material_id and rms.get(i.raw_material_id) and rms[i.raw_material_id].natural_origin_index is not None else 0))
                  for i in ings)
        f.natural_origin_pct = round(100 * nat / total, 1)
        cost = sum((i.percent_w_w or 0) / 100 * (rms.get(i.raw_material_id).cost
                   if i.raw_material_id and rms.get(i.raw_material_id) and rms[i.raw_material_id].cost is not None else 0)
                   for i in ings)
        f.cost_per_kg = round(cost, 2) if cost else None
    session.add(f)


@router.post("/designs")
def create_design(body: DesignCreate, session: Session = Depends(get_session)):
    if not body.name or not body.name.strip():
        raise HTTPException(400, "design name is required")
    if body.project_id and not session.get(Project, body.project_id):
        raise HTTPException(404, "project not found")
    code = (body.code or "").strip() or _design_code(session)
    if session.exec(select(Formula).where(Formula.code == code)).first():
        raise HTTPException(400, f"formula code '{code}' already exists")
    system = category_system(body.category) or body.system_type
    f = Formula(code=code, name=body.name.strip(), product_type=body.product_type,
                system_type=system, status="draft", is_design=True,
                project_id=body.project_id, version_label="draft", category=body.category)
    session.add(f)
    session.commit()
    session.refresh(f)
    return f


@router.patch("/formulas/{fid}")
def update_formula(fid: int, body: DesignUpdate, session: Session = Depends(get_session)):
    f = session.get(Formula, fid)
    if not f:
        raise HTTPException(404, "formula not found")
    data = body.model_dump(exclude_unset=True)
    if "code" in data and data["code"]:
        clash = session.exec(select(Formula).where(Formula.code == data["code"])).first()
        if clash and clash.id != fid:
            raise HTTPException(400, f"formula code '{data['code']}' already in use")
    for k, v in data.items():
        setattr(f, k, v)
    f.updated_at = datetime.utcnow()
    session.add(f)
    session.commit()
    session.refresh(f)
    return f


@router.delete("/formulas/{fid}")
def delete_formula(fid: int, session: Session = Depends(get_session)):
    f = session.get(Formula, fid)
    if not f:
        raise HTTPException(404, "formula not found")
    for i in session.exec(select(FormulaIngredient).where(FormulaIngredient.formula_id == fid)).all():
        session.delete(i)
    for p in session.exec(select(FormulaPhase).where(FormulaPhase.formula_id == fid)).all():
        session.delete(p)
    for it in session.exec(select(ProjectItem).where(ProjectItem.formula_id == fid)).all():
        session.delete(it)
    session.delete(f)
    session.commit()
    return {"deleted": fid}


def _get_or_make_phase(session: Session, fid: int, label: str) -> FormulaPhase:
    label = (label or "A").strip() or "A"
    phase = session.exec(select(FormulaPhase).where(
        FormulaPhase.formula_id == fid, FormulaPhase.phase_label == label)).first()
    if not phase:
        phase = FormulaPhase(formula_id=fid, phase_label=label, phase_name=f"Phase {label}",
                             phase_type=_PHASE_TYPE.get(label.lower(), "other"),
                             sort_order=ord(label.lower()[0]) - 96 if label[:1].isalpha() else 9)
        session.add(phase)
        session.commit()
        session.refresh(phase)
    return phase


@router.post("/formulas/{fid}/ingredients")
def add_ingredient(fid: int, body: IngredientIn, session: Session = Depends(get_session)):
    f = session.get(Formula, fid)
    if not f:
        raise HTTPException(404, "formula not found")
    rm = session.get(RawMaterial, body.raw_material_id) if body.raw_material_id else None
    inci = body.inci_name or (rm.inci_name if rm else None)
    trade = body.trade_name or (rm.trade_name if rm else None)
    if not inci:
        raise HTTPException(400, "ingredient requires a raw_material_id or an inci_name")
    phase = _get_or_make_phase(session, fid, body.phase_label or "A")
    ing = FormulaIngredient(formula_id=fid, phase_id=phase.id,
                            raw_material_id=rm.id if rm else None, raw_material_text=trade,
                            inci_name=inci, percent_w_w=body.percent_w_w or 0.0,
                            function=body.function or (rm.functions[0] if rm and rm.functions else None),
                            is_active=body.is_active, addition_order=None)
    session.add(ing)
    session.commit()
    if f.is_design:
        _recompute_design_derived(session, f)
        session.commit()
    recompute_completeness(session)
    session.refresh(ing)
    return {"id": ing.id, "inci_name": ing.inci_name, "phase_id": ing.phase_id}


@router.patch("/formulas/{fid}/ingredients/{iid}")
def patch_ingredient(fid: int, iid: int, body: IngredientPatch, session: Session = Depends(get_session)):
    ing = session.get(FormulaIngredient, iid)
    if not ing or ing.formula_id != fid:
        raise HTTPException(404, "ingredient not found")
    data = body.model_dump(exclude_unset=True)
    if "phase_label" in data and data["phase_label"]:
        ing.phase_id = _get_or_make_phase(session, fid, data.pop("phase_label")).id
    for k, v in data.items():
        setattr(ing, k, v)
    session.add(ing)
    session.commit()
    f = session.get(Formula, fid)
    if f and f.is_design:
        _recompute_design_derived(session, f)
        session.commit()
    recompute_completeness(session)
    return {"id": ing.id, "percent_w_w": ing.percent_w_w, "phase_id": ing.phase_id, "is_active": ing.is_active}


@router.delete("/formulas/{fid}/ingredients/{iid}")
def delete_ingredient(fid: int, iid: int, session: Session = Depends(get_session)):
    ing = session.get(FormulaIngredient, iid)
    if not ing or ing.formula_id != fid:
        raise HTTPException(404, "ingredient not found")
    session.delete(ing)
    session.commit()
    f = session.get(Formula, fid)
    if f and f.is_design:
        _recompute_design_derived(session, f)
        session.commit()
    recompute_completeness(session)
    return {"deleted": iid}


# --------------------------------------------------------------------------- #
# Analyses: stability prediction & regulatory evaluation
# --------------------------------------------------------------------------- #
class FormulaRef(BaseModel):
    formula_id: int


@router.post("/predict/stability")
def predict_stability(body: FormulaRef, session: Session = Depends(get_session)):
    f = session.get(Formula, body.formula_id)
    if not f:
        raise HTTPException(404, "formula not found")
    return run_predict(session, f)


@router.post("/regulatory/evaluate")
def regulatory_evaluate(body: FormulaRef, session: Session = Depends(get_session)):
    f = session.get(Formula, body.formula_id)
    if not f:
        raise HTTPException(404, "formula not found")
    return run_regulatory(session, f)


class CloneBody(BaseModel):
    project_id: Optional[int] = None
    name: Optional[str] = None


# Header fields worth carrying into a starting design. Measured results
# (pH/viscosity/stability/challenge), cost and naturalness are intentionally NOT
# copied — a new design hasn't been made or tested yet; those are recomputed/predicted.
_CLONE_HEADER = [
    "product_type", "format", "system_type", "target_skin_type", "target_hair_type",
    "texture_description", "sensorial_profile", "claims", "tags", "ph_target_min",
    "ph_target_max", "appearance", "emulsifier_system", "preservative_system",
    "rheology_system", "surfactant_system", "manufacturing_method", "processing_temp_notes",
]


@router.post("/formulas/{fid}/clone")
def clone_formula(fid: int, body: CloneBody, session: Session = Depends(get_session)):
    """Copy a formula (header + phases + ingredients) into a new draft design,
    optionally attached to a project. Returns the new formula."""
    src = session.get(Formula, fid)
    if not src:
        raise HTTPException(404, "formula not found")
    if body.project_id and not session.get(Project, body.project_id):
        raise HTTPException(404, "project not found")

    code = _design_code(session)
    new = Formula(code=code, name=(body.name or f"{src.name} (design)").strip(),
                  status="draft", is_design=True, project_id=body.project_id, version_label="draft")
    for f in _CLONE_HEADER:
        setattr(new, f, getattr(src, f))
    session.add(new)
    session.commit()
    session.refresh(new)

    phase_map = {}
    src_phases = session.exec(select(FormulaPhase).where(FormulaPhase.formula_id == fid)
                              .order_by(FormulaPhase.sort_order)).all()
    for ph in src_phases:
        npz = FormulaPhase(formula_id=new.id, phase_label=ph.phase_label, phase_name=ph.phase_name,
                           phase_type=ph.phase_type, sort_order=ph.sort_order, heat_temp_c=ph.heat_temp_c,
                           mix_speed_rpm=ph.mix_speed_rpm, mix_time_min=ph.mix_time_min, instructions=ph.instructions)
        session.add(npz)
        session.commit()
        session.refresh(npz)
        phase_map[ph.id] = npz.id

    for ing in session.exec(select(FormulaIngredient).where(FormulaIngredient.formula_id == fid)).all():
        session.add(FormulaIngredient(
            formula_id=new.id, phase_id=phase_map.get(ing.phase_id),
            raw_material_id=ing.raw_material_id, raw_material_text=ing.raw_material_text,
            inci_name=ing.inci_name, percent_w_w=ing.percent_w_w, function=ing.function,
            addition_order=ing.addition_order, is_active=ing.is_active, notes=ing.notes))
    session.commit()

    _recompute_design_derived(session, new)
    session.commit()
    recompute_completeness(session)
    session.refresh(new)
    return new


# --------------------------------------------------------------------------- #
# Formula architect — compose a NEW logical formula from the library
# --------------------------------------------------------------------------- #
class ArchitectBrief(BaseModel):
    goal: Optional[str] = None
    category: Optional[str] = None
    system_type: Optional[str] = None
    product_type: Optional[str] = None
    claims: Optional[List[str]] = []
    skin_type: Optional[str] = None
    texture: Optional[str] = None
    naturalness_min: Optional[float] = None
    cost_max: Optional[float] = None
    free_from: Optional[List[str]] = []
    required_inci: Optional[List[str]] = []
    spf_target: Optional[float] = None
    market: Optional[str] = None     # EU | US | global (sunscreen filter palette)
    mineral: Optional[bool] = None   # mineral-only sunscreen filters


class ArchitectBuild(ArchitectBrief):
    project_id: Optional[int] = None
    name: Optional[str] = None


@router.post("/architect/preview")
def architect_preview(body: ArchitectBrief, session: Session = Depends(get_session)):
    return run_architect(session, body.model_dump())


@router.post("/architect/variants")
def architect_variants(body: ArchitectBrief, session: Session = Depends(get_session)):
    """Build 2–3 alternative briefs and preview them side by side."""
    base = body.model_dump()
    is_sun = any(i["kind"] == "sunscreen" for i in architect_detect_intents(base)) or \
        (get_category(base.get("category")) or {}).get("intent") == "sunscreen"
    if is_sun:
        plans = [("EU filter system", {"market": "EU", "mineral": False}),
                 ("US-compliant", {"market": "US", "mineral": False}),
                 ("Mineral / reef-conscious", {"mineral": True})]
    else:
        plans = [("Balanced", {}),
                 ("Max natural", {"naturalness_min": max(base.get("naturalness_min") or 0, 0.85)}),
                 ("Lean cost", {"cost_max": base.get("cost_max") or 6.0})]
    out = []
    for label, patch in plans:
        brief = {**base, **patch}
        p = run_architect(session, brief)
        out.append({"label": label, "patch": patch,
                    "summary": p["summary"], "system_type": p["system_type"],
                    "ph_window": p.get("ph_window"),
                    "warnings": p["warnings"][:3], "warning_count": len(p["warnings"])})
    return {"variants": out}


@router.get("/formulas/{fid}/spf_estimate")
def formula_spf_estimate(fid: int, session: Session = Depends(get_session)):
    f = session.get(Formula, fid)
    if not f:
        raise HTTPException(404, "formula not found")
    ings = session.exec(select(FormulaIngredient).where(FormulaIngredient.formula_id == fid)).all()
    pairs = [(i.inci_name or "", i.percent_w_w or 0.0) for i in ings]
    return spf_estimate_for_pairs(pairs)


@router.post("/architect/build")
def architect_build(body: ArchitectBuild, session: Session = Depends(get_session)):
    if body.project_id and not session.get(Project, body.project_id):
        raise HTTPException(404, "project not found")
    brief = ArchitectBrief(**{k: getattr(body, k) for k in ArchitectBrief.model_fields}).model_dump()
    proposal = run_architect(session, brief)

    code = _design_code(session)
    notes = proposal["explanation"]
    if proposal["warnings"]:
        notes += "\n\nWatch-outs:\n- " + "\n- ".join(proposal["warnings"])
    name = (body.name or f"Generated {proposal['system_type']} formula").strip()
    if body.goal and not body.name:
        name = f"Generated {body.goal.strip()}"
    new = Formula(code=code, name=name, status="draft", is_design=True, project_id=body.project_id,
                  version_label="draft", system_type=proposal["system_type"], product_type=body.product_type,
                  claims=body.claims or [], internal_notes=notes,
                  category=brief.get("category"), spf_target=brief.get("spf_target"),
                  ph_target_min=proposal.get("ph_window", {}).get("min"),
                  ph_target_max=proposal.get("ph_window", {}).get("max"),
                  manufacturing_method=proposal.get("manufacturing_method") or None)
    session.add(new)
    session.commit()
    session.refresh(new)

    phase_meta = proposal.get("phase_meta") or {}
    order = 0
    for ph in proposal["phases"]:
        label = ph["label"]
        meta = phase_meta.get(label) or {}
        phase = FormulaPhase(formula_id=new.id, phase_label=label, phase_name=ph["name"],
                             phase_type=_PHASE_TYPE.get(label.lower(), "other"),
                             heat_temp_c=meta.get("temp"),
                             sort_order=ord(label.lower()[0]) - 96 if label[:1].isalpha() else 9)
        session.add(phase)
        session.commit()
        session.refresh(phase)
        for it in ph["items"]:
            order += 1
            session.add(FormulaIngredient(
                formula_id=new.id, phase_id=phase.id, raw_material_id=it.get("raw_material_id"),
                raw_material_text=it.get("trade"), inci_name=it.get("inci"),
                percent_w_w=it.get("percent") or 0.0,
                function=it.get("role") or it.get("function"), addition_order=order,
                is_active=bool(it.get("is_active") or it.get("role") == "Active"), notes=it.get("rationale")))
    session.commit()

    _recompute_design_derived(session, new)
    session.commit()
    recompute_completeness(session)
    session.refresh(new)
    return {"formula_id": new.id, "code": new.code, "name": new.name,
            "summary": proposal["summary"], "warnings": proposal["warnings"],
            "explanation": proposal["explanation"]}
