"""ORM models for FormulaBase (MVP core of the Section 4 schema).

Design notes:
- Structural relationships use real foreign keys.
- Multi-valued descriptive fields (claims, tags, skin/hair types, functions,
  sensorial profile) use JSON arrays. The recommendation engine treats these as
  sets, so the logic is identical to a normalized tag model; production would
  push these into the join tables described in the blueprint for indexed search.
- Formula here represents the current/active version and carries its spec
  columns directly. A full FormulaVersion history table is part of the schema
  but is not exercised by the MVP code (noted in the README).
"""
from __future__ import annotations

from datetime import datetime, date
from typing import List, Optional

from sqlalchemy import Column, JSON
from sqlmodel import SQLModel, Field


def _now() -> datetime:
    return datetime.utcnow()


# --------------------------------------------------------------------------- #
# Suppliers & raw materials
# --------------------------------------------------------------------------- #
class Supplier(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    aliases: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    website: Optional[str] = None
    country: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    rating: Optional[int] = None
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=_now)


class RawMaterial(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    trade_name: str = Field(index=True)
    inci_name: str = Field(index=True)
    inci_aliases: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    ingredient_category: Optional[str] = Field(default=None, index=True)
    supplier_id: Optional[int] = Field(default=None, foreign_key="supplier.id")
    functions: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    use_level_min: Optional[float] = None
    use_level_max: Optional[float] = None
    solubility: Optional[str] = None          # water/oil/both/dispersible/insoluble
    ph_compat_min: Optional[float] = None
    ph_compat_max: Optional[float] = None
    appearance: Optional[str] = None
    odor: Optional[str] = None
    active_content_pct: Optional[float] = None
    preservative_content_pct: Optional[float] = None
    natural_origin_index: Optional[float] = None   # ISO 16128, 0-1
    is_vegan: Optional[bool] = None
    cosmos_status: Optional[str] = None
    ecocert_status: Optional[str] = None
    region_restrictions: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    regulatory_limitations: Optional[str] = None
    allergen_info: Optional[str] = None
    suggested_applications: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    addition_phase: Optional[str] = None      # water/oil/cooldown/any
    heat_sensitive: Optional[bool] = None
    electrolyte_sensitive: Optional[bool] = None
    incompatibilities: Optional[str] = None
    internal_rating: Optional[int] = None
    cost: Optional[float] = None
    currency: Optional[str] = "USD"
    lead_time_days: Optional[int] = None
    moq: Optional[float] = None
    moq_unit: Optional[str] = None
    notes: Optional[str] = None
    tags: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    completeness_score: Optional[int] = None
    created_at: datetime = Field(default_factory=_now)


class ActiveProfile(SQLModel, table=True):
    """1:1 extension of a RawMaterial that adds performance/claims data."""
    id: Optional[int] = Field(default=None, primary_key=True)
    raw_material_id: int = Field(foreign_key="rawmaterial.id", unique=True)
    active_category: Optional[str] = Field(default=None, index=True)
    cosmetic_claims: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    recommended_dose_min: Optional[float] = None
    recommended_dose_max: Optional[float] = None
    best_product_types: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    suitable_skin_types: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    ph_compat_min: Optional[float] = None
    ph_compat_max: Optional[float] = None
    heat_sensitive: Optional[bool] = None
    usage_limitations: Optional[str] = None
    marketing_claim_examples: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    synergistic_inci: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    avoid_combining_inci: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    evaluation_notes: Optional[str] = None


# --------------------------------------------------------------------------- #
# Product taxonomy & formulas
# --------------------------------------------------------------------------- #
class ProductCategory(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    parent_id: Optional[int] = Field(default=None, foreign_key="productcategory.id")
    description: Optional[str] = None
    sort_order: int = 0


class Formula(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    name: str = Field(index=True)
    product_category_id: Optional[int] = Field(default=None, foreign_key="productcategory.id")
    product_type: Optional[str] = Field(default=None, index=True)   # emulsion/serum/cleanser...
    format: Optional[str] = Field(default=None, index=True)         # cream/lotion/gel...
    system_type: Optional[str] = Field(default=None, index=True)    # OW/WO/gel_cream/anhydrous/surfactant...
    status: str = Field(default="approved", index=True)             # draft/in_review/approved/archived
    version_label: Optional[str] = "v1"
    version_no: int = 1
    is_design: bool = False                                          # authored in the UI as a draft design
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    category: Optional[str] = None                                   # product category id (drives editor fields)
    spf_target: Optional[float] = None                               # target SPF (sunscreen categories)

    target_skin_type: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    target_hair_type: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    texture_description: Optional[str] = None
    sensorial_profile: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    claims: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    tags: List[str] = Field(default_factory=list, sa_column=Column(JSON))

    ph_target_min: Optional[float] = None
    ph_target_max: Optional[float] = None
    ph_measured: Optional[float] = None
    viscosity_value: Optional[float] = None
    viscosity_unit: Optional[str] = None
    viscosity_method: Optional[str] = None
    appearance: Optional[str] = None
    natural_origin_pct: Optional[float] = None
    cost_per_kg: Optional[float] = None
    cost_currency: Optional[str] = "USD"

    emulsifier_system: Optional[str] = None
    preservative_system: Optional[str] = None
    rheology_system: Optional[str] = None
    surfactant_system: Optional[str] = None

    manufacturing_method: Optional[str] = None
    processing_temp_notes: Optional[str] = None

    stability_status: str = "not_tested"      # not_tested/in_progress/passed/failed
    challenge_status: str = "not_tested"
    regulatory_status: str = "not_reviewed"   # not_reviewed/in_review/cleared/restricted

    completeness_score: Optional[int] = None
    internal_notes: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class FormulaPhase(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    formula_id: int = Field(foreign_key="formula.id", index=True)
    phase_label: str                         # 'A', 'B', 'C'
    phase_name: Optional[str] = None
    phase_type: Optional[str] = None         # water/oil/cooldown/other
    sort_order: int = 0
    heat_temp_c: Optional[float] = None
    mix_speed_rpm: Optional[int] = None
    mix_time_min: Optional[int] = None
    instructions: Optional[str] = None


class FormulaIngredient(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    formula_id: int = Field(foreign_key="formula.id", index=True)
    phase_id: Optional[int] = Field(default=None, foreign_key="formulaphase.id")
    raw_material_id: Optional[int] = Field(default=None, foreign_key="rawmaterial.id")
    raw_material_text: Optional[str] = None   # captured name if not yet linked
    inci_name: Optional[str] = None
    percent_w_w: float = 0.0
    function: Optional[str] = None
    addition_order: Optional[int] = None
    is_active: bool = False
    notes: Optional[str] = None


# --------------------------------------------------------------------------- #
# Vocabulary, compliance & tests
# --------------------------------------------------------------------------- #
class Claim(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    description: Optional[str] = None
    claim_type: Optional[str] = None          # performance/free_from/...
    requires_substantiation: bool = False


class Tag(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    category: Optional[str] = None            # claim/sensory/free_from/...


class RegulatoryRestriction(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    inci_name: Optional[str] = Field(default=None, index=True)
    ingredient_category: Optional[str] = None
    region: str = "EU"
    restriction_type: str = "max_use_level"   # prohibited/max_use_level/condition_of_use
    max_use_level_pct: Optional[float] = None
    applies_to: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    citation: Optional[str] = None
    notes: Optional[str] = None


class IngredientIncompatibility(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    inci_a: str = Field(index=True)
    inci_b: str = Field(index=True)
    severity: str = "warning"                 # info/warning/blocker
    reason: Optional[str] = None
    citation: Optional[str] = None


class StabilityTest(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    formula_id: int = Field(foreign_key="formula.id", index=True)
    protocol: Optional[str] = None
    conditions: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    result: Optional[str] = None              # pass/fail/inconclusive/ongoing
    observations: Optional[str] = None


# --------------------------------------------------------------------------- #
# Projects (the working layer: save shortlisted formulas, the brief, and notes)
# --------------------------------------------------------------------------- #
class Project(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    description: Optional[str] = None
    status: str = Field(default="active", index=True)   # active/on_hold/complete/archived
    target_product_type: Optional[str] = None
    target_system_type: Optional[str] = None
    brief: Optional[dict] = Field(default=None, sa_column=Column(JSON))  # saved finder brief
    notes: Optional[str] = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class ProjectItem(SQLModel, table=True):
    """A formula saved into a project, with its own working status and note."""
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    formula_id: int = Field(foreign_key="formula.id", index=True)
    status: str = Field(default="candidate")   # candidate/shortlisted/selected/rejected
    note: Optional[str] = None
    added_at: datetime = Field(default_factory=_now)
