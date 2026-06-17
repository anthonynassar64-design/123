# FormulaBase — Product Specification & Development Blueprint

**A structured formulation knowledge base and recommendation engine for cosmetic and personal care R&D**

*Version 1.0 — Product & Engineering Specification*

---

## How to read this document

This is a database-first specification. The platform is a **structured formulation library with a rule-based, explainable recommendation engine** — not a generative system. Every formula, ingredient, active, and substitution the software ever surfaces comes from data that a formulator or admin has preloaded. The system retrieves, filters, ranks, and explains; it never invents.

Throughout, the term **base formula** means a reusable starting formulation (e.g., "Hydrating O/W cream base") that a formulator adapts into a finished product. The system's job is to put the right base formula and its supporting raw materials in front of the user as fast as possible, with the reasoning shown.

---

## Table of contents

1. Product Vision
2. Core User Types
3. Main Software Modules (A–K)
4. Database Schema
5. Recommendation Logic
6. User Interface
7. MVP Scope
8. Technical Architecture
9. Example User Flow
10. Example Recommendation Output
11. Data Import Templates
12. Development Plan
13. Risks and Challenges
14. Final Deliverable

---

## 1. Product Vision

FormulaBase is a structured formulation knowledge base for cosmetic and personal care formulators. It turns the scattered, tribal knowledge of a lab — formulas in spreadsheets, raw material data in PDFs, actives knowledge in people's heads — into a single searchable, filterable, comparable database, and it adds a recommendation layer that maps a new product brief onto the formulas that already exist.

The product is built around a simple operating belief: most "new" formulation work is adaptation of prior work, not invention from zero. A lab that has made two hundred emulsions already has, somewhere, a strong starting point for the two hundred and first. FormulaBase exists to find that starting point in seconds instead of days, and to make sure good prior work is reused rather than silently re-created.

Concretely, the platform helps formulators **store and organize formulas** in a consistent structure; **search formulas quickly** by name, code, ingredient, or free text; **filter formulas** by both technical criteria (emulsion type, pH, viscosity, emulsifier system) and marketing criteria (claims, skin type, naturalness); **find suitable base formulas for a new brief** through guided search and ranked recommendations; **view complete raw material and active ingredient details** on linked cards; **compare formulas side by side**; **reuse existing work** through duplicate-and-edit and versioning; **reduce duplicated R&D effort** by making prior formulas discoverable; and **standardize formulation knowledge** across a lab or company so that institutional knowledge survives staff turnover.

The recommendation engine is deliberately **explainable and bounded**. When it recommends a formula it shows the match score, the criteria that matched, the criteria that did not, and any warnings. It never returns a formula that does not exist in the database, and it never fabricates a percentage, an INCI name, or a supplier. This is a non-negotiable design constraint, both for trust and for regulatory defensibility.

The platform is intended as an **internal formulation aid**. It does not replace a qualified formulator, regulatory review, a cosmetic product safety report, stability testing, or preservative challenge testing. Its compliance and safety checks are rule-based aids that flag issues for a human to assess — they are not certifications.

The system is designed for **all personal care categories** — skincare, hair care, body care, sun care, toiletries, color cosmetics, and more — and to scale comfortably to thousands of formulas and tens of thousands of raw materials. The first version is intentionally practical and buildable; the schema and architecture are designed so that later capabilities (deeper analytics, predictive properties, supplier integrations) can be added without re-platforming.

---

## 2. Core User Types

The platform is multi-tenant and role-based. A single organization (a lab, a contract manufacturer, a brand's R&D team) contains multiple users, each with one or more roles that govern what they can see and do.

**Cosmetic formulator.** The primary user. Searches for base formulas, runs the guided finder, compares candidates, opens formula detail pages, duplicates a base into a new working formula, edits phases and percentages, and links ingredients to raw material cards. Needs speed, completeness, and confidence that recommendations are grounded in real, tested formulas.

**R&D manager.** Oversees a portfolio of projects and formulators. Wants visibility into what exists, what has been approved, where work is duplicated, and where data is incomplete. Uses comparison tools, completeness dashboards, and approval workflows. Often the person who decides which formulas become "approved" reference bases.

**Lab technician.** Executes bench work. Uses batch calculation and scaling, manufacturing instructions, processing parameters, and logs stability and challenge test observations against a formula version. Reads more than writes, but is a key source of test result data.

**Raw material data manager.** Owns the raw material library. Imports supplier data, normalizes INCI and trade names, maintains use levels, solubility, compatibility, sensitivities, documents (TDS/SDS/COA), and substitution groups. The quality of recommendations depends heavily on this person's work.

**Ingredient sourcing manager.** Focused on suppliers, cost, MOQ, lead time, and availability by region. Uses the raw material library and supplier records to evaluate sourcing options and flag supply risk. Cares about cost-per-kg fields feeding into formula cost.

**Regulatory reviewer.** Reviews formulas and ingredients against restrictions, maximum use levels, allergen labeling, regional rules, and claim substantiation requirements. Uses the rule-based compliance checks as a triage tool, then applies professional judgment. Can flag and comment but is the authority on regulatory status.

**Admin user.** Configures the organization: manages users and permissions, approves and locks formulas, archives outdated records, merges duplicate raw materials, manages controlled vocabularies (tags, claims, categories), validates imports, and reviews the audit log. Responsible for data governance.

A given person may wear several hats (in a small lab, one person may be formulator, sourcing, and admin). Roles are therefore additive and assigned per user per organization.

---

## 3. Main Software Modules

The platform is composed of eleven modules. Modules A–D are the data foundation, E–G are the discovery and recommendation layer, H–I are creation and ingestion, and J–K are governance and safety.

### A. Formula Directory

The Formula Directory is the browsable, searchable, filterable index of every stored formula. It is the default landing place for finding existing work.

Users can full-text search across formula name, code, claims, and key ingredients; filter on any indexed attribute; sort by relevance, recency, cost, naturalness, or approval status; and switch between a dense table view and a card view. Results respect the user's organization and permissions.

Each formula record in the directory carries the following attributes (the full set; the detail page in Module B expands several of these):

| Group | Fields |
|---|---|
| Identity | Formula name, formula code/ID, version label, status (draft / in review / approved / archived) |
| Classification | Product category, product type, format (cream, lotion, serum, gel, cleanser, balm, shampoo, conditioner, oil, butter, mask, toner, etc.), emulsion/system type (O/W, W/O, gel-cream, anhydrous, surfactant/cleansing system, biphase, suspension) |
| Targeting | Target skin type, target hair type, claims, region(s) of intended use |
| Sensory | Texture description, sensorial profile (e.g., light/fast-absorbing, rich/occlusive, powdery finish, cushiony) |
| Composition summary | Key ingredients, active ingredients, functional ingredients, preservative system, emulsifier system, thickener/rheology system, surfactant system (if applicable) |
| Technical | pH (target and measured), viscosity (value + method/spindle), appearance, natural origin % (ISO 16128 if available), cost per kg (if available) |
| Process | Manufacturing process/method, processing temperature, equipment notes |
| Quality & compliance | Stability test status, challenge (PET) test status, regulatory status |
| Meta | Internal notes, attachments, tags, created/updated by and dates |

The directory is the entry point for the actions that matter: open detail, add to comparison, duplicate, save to a project, or export.

### B. Formula Detail Page

The Formula Detail Page is the complete record of a single formula version. It is organized so a formulator can understand and reproduce the formula without leaving the page.

It presents, in order:

- **Formula summary** — name, code, version, status, category/type/format, headline claims, target skin/hair type, and a one-paragraph description.
- **Formula table by phase** — the heart of the page. Ingredients grouped into phases (e.g., Phase A water, Phase B oil, Phase C cool-down), each line showing: trade name, INCI name, supplier, % w/w, function, and a link to the raw material card. The table totals each phase and the whole formula, with a visible flag if the total is not 100% (± tolerance).
- **Batch calculation** — enter a target batch size (e.g., 2,000 g or 50 kg) and every percentage is converted to a weight, with rounding rules and a printable batch sheet.
- **Manufacturing method** — step-by-step instructions, including heating, order of addition, homogenization, neutralization, and cool-down.
- **Processing parameters** — heating temperature(s) per phase, combine temperature, mixing/homogenization speeds and times, cool-down temperature for the cool-down phase, pH adjustment step.
- **pH and viscosity targets** — target ranges and the method used to measure.
- **Stability notes** — observed behavior, conditions tested, current stability status and challenge test status with links to the underlying test records.
- **Packaging recommendations** — compatible/recommended packaging (e.g., airless for oxidation-sensitive actives, opaque for light-sensitive, no metal contact for low-pH).
- **Claims and tags** — marketing claims and the controlled tags that drive recommendations.
- **Related raw material cards** — every ingredient resolves to its raw material card; actives are highlighted.
- **Version history** — a list of versions with what changed, who changed it, when, and the ability to view or restore a prior version.
- **Actions** — duplicate, edit, "save as new formula", add to comparison, export (PDF / Excel), and (for authorized users) submit for approval, approve, lock, or archive.

### C. Raw Material Library

The Raw Material Library is the database of every ingredient the lab can use, independent of any one formula. Formulas reference these records, so editing a raw material once updates it everywhere it is linked.

Each raw material card includes:

| Group | Fields |
|---|---|
| Identity | Trade name, INCI name(s), supplier/manufacturer, ingredient category, alternate/legacy names |
| Function & use | Function(s), recommended use level (min–max %), suggested applications, addition phase, processing temperature |
| Physical/chemical | Solubility (water / oil / dispersible), compatible pH range, appearance, odor, active content (%), preservative content (%) |
| Sustainability | Natural origin index / ISO 16128 value, vegan status, COSMOS/ECOCERT status, RSPO/palm status if relevant |
| Regulatory | Region restrictions, regulatory limitations (e.g., max use level by region), allergen information |
| Compatibility | Heat sensitivity, electrolyte sensitivity, incompatibilities, alternatives/substitutes (substitution group) |
| Commercial | Cost, lead time, MOQ, supplier contact (linked supplier record) |
| Documents | TDS, SDS, COA, brochure, certificates |
| Meta | Internal rating, notes, tags, completeness score, created/updated by and dates |

The library supports the same search/filter/sort experience as the formula directory, plus a "used in N formulas" reverse lookup so a sourcing or regulatory change can be traced to every affected formula.

### D. Active Ingredient Cards

Actives are modeled as a **specialized profile linked one-to-one to a raw material record**, not a separate parallel library. This avoids duplication: an active like a niacinamide grade is still a raw material with a supplier, cost, and TDS — the active profile adds the claims-and-performance layer on top.

An active profile adds:

| Group | Fields |
|---|---|
| Classification | Active category (brightening, soothing, anti-aging, hydrating, barrier repair, exfoliating, sebum control, antioxidant, firming, etc.) |
| Performance | Cosmetic claims, recommended dosage range, best product types, suitable skin types, pH compatibility, solubility, heat sensitivity |
| Constraints | Usage limitations (regulatory and practical), ingredients to avoid combining |
| Synergy | Synergistic ingredients, recommended pairings |
| Marketing | Marketing claim examples (with note on substantiation needs) |
| Evidence & use | Example formulas using this active (linked), supporting documents (studies, efficacy data), internal evaluation notes |

Because the active profile links back to its raw material card, the recommendation engine can both (a) recommend formulas that contain a desired active and (b) suggest actives from the database that support a requested claim, while still surfacing real cost, supplier, and use-level data.

### E. Formula Recommendation System

This is the core of the product. Given a structured product brief, the engine retrieves matching base formulas from the database and ranks them by an explainable score. It never generates a formula — it only orders and explains what already exists.

**How a brief becomes a query.** The user expresses intent through filters or the guided finder (Module F). Free-text entry is supported but is immediately parsed into structured criteria using a controlled vocabulary and a synonym map (e.g., "moisturizing" → `hydrating`; "anti-wrinkle" → `anti-aging`; "for mature skin" → skin type `mature`). The user always sees and can correct the parsed criteria before results are shown — the system does not silently guess intent.

**Three classes of criteria.** Each criterion in a brief is one of:

- **Must-have (hard filter).** A formula that fails is excluded entirely. Example: "must be silicone-free" or "must be O/W". Used for non-negotiable requirements and exclusions.
- **Nice-to-have (weighted).** Contributes points if matched but does not exclude. Most criteria are weighted by default.
- **Exclusion (free-from).** "Free-from fragrance", "no silicones", "no PEGs" — implemented as hard filters against ingredient tags/categories on the formula's ingredient list.

**The matching pipeline.**

1. **Apply hard filters.** Start from all formulas in the user's organization; remove any failing a must-have or matching an exclusion. This produces the candidate set. Archived formulas are excluded by default (toggleable).
2. **Score each candidate** against the weighted criteria (full model in Section 5). Exact attribute matches score full points; near matches (via synonym map or numeric-range proximity) score partial points; misses score zero.
3. **Apply quality and confidence boosts.** Stability-tested formulas, challenge-tested formulas, formulas with complete documentation, approved (vs draft) formulas, and recently approved versions receive additional points. Optionally, internally popular/often-reused formulas are boosted.
4. **Normalize** the raw score to a 0–100 match score and sort descending. Ties break on (a) approval status, (b) documentation completeness, (c) recency.
5. **Generate the explanation** for each result: which criteria matched, which did not, partial-match reasons, and any warnings (e.g., "pH target 3.0 but this base is formulated at 5.5", "contains an allergen you asked to avoid is not present, but contains fragrance flagged for substantiation").

**What the engine returns** for each recommended formula: the formula name and code; the match score; product/emulsion type; claims; a plain-language "why it matched" reason; the list of matching criteria and the list of missing criteria; warnings or limitations; related raw materials; suggested actives from the database that support the requested claim(s); similar formulas (by raw material overlap and tag similarity); and possible substitutions from the database for any flagged or unavailable ingredients.

**Hard guarantee.** Every entity in the output — formulas, ingredients, actives, substitutions — is a real database record with a stable ID. There is no path by which the engine emits a formula, percentage, INCI, or supplier that does not exist in the data.

### F. Guided Formula Finder

The Guided Formula Finder is a step-by-step questionnaire that produces the same structured brief the recommendation engine consumes, designed for users who would rather be asked than build filters by hand. Each step offers controlled options (so the brief stays clean) plus a "no preference" choice.

The questionnaire collects, across a short sequence of steps: product category → product format → target skin or hair type → main claims (multi-select) → texture and sensory profile → technical constraints (pH range, viscosity range, emulsion/system type) → regional constraints → cost target → naturalness target → ingredient exclusions (free-from) → required ingredients (must contain) → packaging type. Steps adapt to earlier answers — choosing "hair care → shampoo" surfaces a surfactant-system step and hides emulsion-type questions.

At the end, the finder shows the assembled brief for confirmation, then displays matching formulas ranked by relevance using Module E, with each criterion labeled as must-have, nice-to-have, or exclusion so the user understands how the ranking was produced. The brief can be saved as a reusable saved search.

### G. Formula Comparison Tool

The Comparison Tool puts two to four formulas side by side so a formulator can choose between candidates or audit differences between versions. Formulas are added from the directory, search results, or recommendation output.

The comparison is presented as an aligned matrix with one column per formula and one row per dimension: full ingredient list (with shared ingredients highlighted), formula cost per kg, pH, viscosity, active system, preservative system, emulsifier system, thickener/rheology system, surfactant system, manufacturing complexity (a derived indicator from phase count, homogenization, and neutralization steps), stability status, challenge test status, sensory profile, and claims. A dedicated **raw material overlap** view shows which ingredients are common to all, common to some, or unique — useful for consolidating a shortlist onto a shared raw material set. Differences are visually emphasized so they are scannable, and the comparison can be exported.

### H. Formula Builder / Editor

The Builder is where formulas are created and maintained. It is structured around phases and ingredient lines, with live calculation and validation.

Users can: create a formula manually from scratch; import a formula from Excel or CSV (Module I); edit an existing formula; duplicate a formula or "save as new" to branch a base into a variant; and save versions with a change note (every save that alters composition creates a new version, preserving history).

Within a formula, users add **phases** (water, oil, cool-down, and custom phases) and within each phase add **ingredient lines** by searching the raw material library — each line links to a real raw material card and captures % w/w, function, and addition order. The builder **calculates the running total** per phase and overall and warns when it deviates from 100% beyond a configurable tolerance; **scales batch sizes** from percentages to weights for any target batch; **generates the INCI list** in descending-concentration order (with the standard "1% line" handling for ingredients at or below 1%, grouped and ordered per labeling convention); lets users **add processing instructions** and parameters per phase; **flags missing raw material data** (e.g., an ingredient with no INCI or no use level) so incomplete records are visible; and lets users **attach lab notes and test results** to the version. A live completeness score reflects how much required data is present.

### I. Dataset Upload and Data Management

This module ingests data at scale and keeps it clean. It accepts raw material lists, formula sheets, supplier documents, active ingredient profiles, regulatory notes, and stability test results.

**Input methods:** CSV upload, Excel upload (with the templates in Section 11), manual entry, PDF/document attachment storage, and bulk upload of multiple files. Each import runs through a staging step: the file is parsed, mapped to fields, validated, previewed, and only committed on user confirmation.

**Data validation** runs on every import and on manual saves:

- **Required-field checks** — rows missing mandatory fields are flagged and not committed until resolved.
- **Duplicate detection** — incoming raw materials are matched against existing records by normalized INCI + supplier + trade name; likely duplicates are surfaced for merge-or-create decisions. Formulas are matched by code.
- **INCI normalization** — INCI strings are normalized (casing, spacing, known synonyms, common misspellings) against a reference list so the same ingredient is not stored five different ways.
- **Supplier name normalization** — supplier strings are matched to existing supplier records to prevent "BASF", "Basf SE", and "B.A.S.F." becoming three suppliers.
- **Percentage total checks** — formula imports verify each phase and the overall total sum to ~100% within tolerance.
- **Missing-field warnings** — non-blocking warnings for recommended-but-not-required fields, lowering the record's completeness score.
- **Range validation** — pH outside 0–14, use levels outside a plausible 0–100%, dosages outside an ingredient's recommended range, or negative costs are flagged.
- **Formula completeness score** — a 0–100 score per formula based on presence of phases, INCI on every line, totals reconciling, process method, pH/viscosity targets, and test status. Surfaced in the directory and admin dashboard.

### J. Admin and Data Quality Tools

Admins govern the data and the workflow. The admin surface lets authorized users: **approve formulas** (moving draft → approved, optionally requiring a regulatory sign-off step); **archive outdated formulas** (hidden from default search, retained for history); **merge duplicate raw materials** (consolidating two records into one and repointing every formula line, with an audit trail); **validate imported data** from the staging queue; **manage tags, product categories, and claims** as controlled vocabularies (add, rename, deprecate, merge); **manage user permissions** (assign roles, deactivate users); **track formula changes** through version history and the audit log; **lock approved formulas** so they cannot be edited without an explicit unlock (forcing a new version instead); **add internal comments** on records; and **see incomplete records** ranked by completeness score so data-quality work can be prioritized.

A **data quality dashboard** aggregates: formulas below a completeness threshold, raw materials missing INCI or documents, suspected duplicate ingredients, orphaned ingredients (in no formula), formulas whose totals do not reconcile, and ingredients flagged by compliance rules.

### K. Safety and Compliance Checks

The platform runs **rule-based checks** against formulas and ingredients and surfaces flags for human review. These are encoded as data-driven rules (see the `regulatory_restrictions` and `ingredient_incompatibilities` tables), so they can be updated without code changes.

Checks include: **restricted ingredients** (presence of an ingredient on a restricted/prohibited list for a target region); **maximum use levels** (an ingredient exceeding its regulated or recommended max % in this formula); **pH incompatibilities** (an ingredient or active formulated outside its compatible pH range — e.g., a low-pH active in a base at pH 6); **heat-sensitive ingredients** (a heat-sensitive ingredient placed in a phase heated above its tolerance rather than the cool-down phase); **preservative system flags** (no preservative present in a water-containing formula, or a preservative used outside its effective pH range); **allergen labeling** (declarable allergens present above labeling thresholds); **regional restrictions** (ingredients restricted in a selected market); **claims requiring substantiation** (claims tagged as needing test data that is not attached); **stability test status** and **challenge test status** (flagging formulas presented as finished without completed testing); and **ingredient incompatibility warnings** (known incompatible pairs present together).

Each flag states the rule, the offending ingredient or condition, the severity (info / warning / blocker), and a short explanation. **These checks are decision aids only.** The specification states prominently, and the product UI repeats, that FormulaBase does not replace a qualified formulator, a regulatory review, a cosmetic product safety assessment (e.g., a CPSR), stability testing, or preservative efficacy (challenge) testing. A passing check is not an approval; a flag is a prompt to investigate.

---

## 4. Database Schema

A relational schema (PostgreSQL assumed). Types are generic (`uuid`, `text`, `numeric`, `int`, `bool`, `timestamptz`, `jsonb`, `enum`). Every table carries `created_at`, `updated_at`, and (where edits are tracked) `created_by` / `updated_by` referencing `users.id`; these are omitted below for brevity. Primary keys are `id uuid`. `FK→` denotes a foreign key.

### Identity & access

```
organizations
  id, name, slug, settings jsonb, plan_tier text, is_active bool

users
  id, email (unique), full_name, hashed_password (nullable if SSO),
  auth_provider, last_login_at, is_active bool

roles
  id, key text (e.g. 'formulator','rnd_manager','lab_tech','rawmat_manager',
       'sourcing','regulatory','admin'), name, description
  -- system-seeded; org-scoped custom roles optional

permissions
  id, key text (e.g. 'formula.read','formula.edit','formula.approve',
       'formula.lock','rawmat.edit','rawmat.merge','import.commit',
       'admin.users','vocab.manage'), description

role_permissions
  role_id FK→roles, permission_id FK→permissions   (composite unique)

memberships                         -- user ↔ org with roles
  id, user_id FK→users, organization_id FK→organizations,
  is_default bool                   (unique: user_id+organization_id)

membership_roles
  membership_id FK→memberships, role_id FK→roles   (composite unique)
```

Relationships: an organization has many memberships; a user can belong to many organizations; each membership has many roles; each role grants many permissions. All domain tables below are scoped by `organization_id` and access is filtered by the requesting membership's permissions.

### Product taxonomy & formula core

```
product_categories                  -- self-referencing tree
  id, organization_id FK, parent_id FK→product_categories (nullable),
  name, slug, description, sort_order int

formulas                            -- the formula "container" (identity)
  id, organization_id FK, code text (unique per org), name,
  product_category_id FK→product_categories,
  product_type text, format text,                 -- cream/serum/shampoo...
  system_type enum('OW','WO','gel_cream','anhydrous','surfactant',
                   'biphase','suspension','other'),
  current_version_id FK→formula_versions (nullable),
  status enum('draft','in_review','approved','archived'),
  is_locked bool, owner_user_id FK→users

formula_versions                    -- an immutable snapshot of composition + specs
  id, formula_id FK→formulas, version_no int, label text,
  status enum('draft','in_review','approved','archived'),
  change_note text, approved_by FK→users (nullable), approved_at,
  -- technical specs:
  target_skin_type text[], target_hair_type text[],
  texture_description text, sensorial_profile text[],
  ph_target_min numeric, ph_target_max numeric, ph_measured numeric,
  viscosity_value numeric, viscosity_unit text, viscosity_method text,
  appearance text, natural_origin_pct numeric,    -- ISO 16128 if available
  cost_per_kg numeric, cost_currency text,
  emulsifier_system text, preservative_system text,
  rheology_system text, surfactant_system text,
  manufacturing_method text, processing_temp_notes text,
  stability_status enum('not_tested','in_progress','passed','failed'),
  challenge_status  enum('not_tested','in_progress','passed','failed'),
  regulatory_status enum('not_reviewed','in_review','cleared','restricted'),
  completeness_score int,           -- 0–100, computed
  internal_notes text
  (unique: formula_id + version_no)

formula_phases
  id, formula_version_id FK→formula_versions, phase_label text,   -- 'A','B','C'
  phase_name text, phase_type enum('water','oil','cooldown','other'),
  sort_order int, instructions text,
  heat_temp_c numeric, mix_speed_rpm int, mix_time_min int

formula_ingredients                 -- one line item of a formula
  id, formula_version_id FK→formula_versions,
  formula_phase_id FK→formula_phases,
  raw_material_id FK→raw_materials (nullable if unresolved),
  raw_material_text text,           -- captured name if not yet linked
  percent_w_w numeric, function text, addition_order int,
  is_active bool, notes text

formula_properties                  -- extensible key/value for custom specs
  id, formula_version_id FK→formula_versions,
  property_key text, property_value text, unit text
```

Relationships: a `formula` has many `formula_versions`; `current_version_id` points to the active one. A version has many `formula_phases`, each with many `formula_ingredients`; each ingredient links to a `raw_materials` record. Core specs live as columns on the version for fast filtering; `formula_properties` holds anything custom without schema changes.

### Raw materials, actives & suppliers

```
suppliers
  id, organization_id FK, name (normalized), aliases text[],
  website, country, notes, rating int

supplier_contacts
  id, supplier_id FK→suppliers, name, email, phone, role

raw_materials
  id, organization_id FK, trade_name, inci_name text,      -- normalized
  inci_aliases text[], ingredient_category text,
  supplier_id FK→suppliers (primary supplier, nullable),
  functions text[], use_level_min numeric, use_level_max numeric,
  solubility enum('water','oil','both','dispersible','insoluble'),
  ph_compat_min numeric, ph_compat_max numeric,
  appearance text, odor text,
  active_content_pct numeric, preservative_content_pct numeric,
  natural_origin_index numeric,                            -- ISO 16128 0–1
  is_vegan bool, cosmos_status text, ecocert_status text,
  region_restrictions text[], regulatory_limitations text,
  allergen_info text, suggested_applications text[],
  addition_phase enum('water','oil','cooldown','any'),
  heat_sensitive bool, electrolyte_sensitive bool,
  internal_rating int, completeness_score int, notes text

raw_material_suppliers              -- multi-source a material (cost varies by supplier)
  id, raw_material_id FK→raw_materials, supplier_id FK→suppliers,
  cost numeric, currency text, lead_time_days int, moq numeric,
  moq_unit text, is_preferred bool

active_profiles                     -- 1:1 extension of a raw material
  id, raw_material_id FK→raw_materials (unique),
  active_category text,                                    -- brightening, soothing...
  cosmetic_claims text[], recommended_dose_min numeric,
  recommended_dose_max numeric, best_product_types text[],
  suitable_skin_types text[], ph_compat_min numeric, ph_compat_max numeric,
  heat_sensitive bool, usage_limitations text,
  marketing_claim_examples text[], evaluation_notes text

active_synergies                    -- directional pairing relationships
  id, active_profile_id FK→active_profiles,
  related_raw_material_id FK→raw_materials,
  relation enum('synergistic','avoid_combining'), note text
```

Relationships: a `raw_material` belongs to a primary `supplier` and may have many `raw_material_suppliers` (alternate sources with their own cost/MOQ/lead time). An `active_profile` extends exactly one `raw_material`. `active_synergies` express "works well with" / "avoid combining" links between an active and other materials, feeding compliance checks and active suggestions.

### Knowledge, vocabulary & documents

```
tags
  id, organization_id FK, name, category text,   -- 'claim','sensory','free_from'...
  is_deprecated bool

taggables                           -- polymorphic tag links
  id, tag_id FK→tags, taggable_type enum('formula_version','raw_material',
       'active_profile'), taggable_id uuid     (unique triple)

claims
  id, organization_id FK, name, description,
  requires_substantiation bool, claim_type text

formula_claims
  formula_version_id FK→formula_versions, claim_id FK→claims,
  substantiation_doc_id FK→documents (nullable)   (composite unique)

documents                           -- polymorphic attachments
  id, organization_id FK, owner_type enum('formula_version','raw_material',
       'supplier','active_profile','stability_test','challenge_test'),
  owner_id uuid, doc_type enum('TDS','SDS','COA','brochure','certificate',
       'study','batch_sheet','other'),
  file_name, storage_key text, mime_type, file_size_bytes int, version text

substitution_groups                 -- "these are interchangeable"
  id, organization_id FK, name, basis text       -- 'functional equivalent'...

substitution_group_members
  id, substitution_group_id FK→substitution_groups,
  raw_material_id FK→raw_materials, rank int, note text   (unique pair)

packaging_recommendations
  id, formula_version_id FK→formula_versions, package_type text,
  material text, reason text,                     -- 'airless: oxidation-sensitive'
  is_recommended bool
```

Relationships: `tags` and `documents` are polymorphic, attaching to formulas, raw materials, actives, suppliers, and tests. `substitution_groups` cluster interchangeable raw materials and power the "possible substitutions" output. `claims` carry a `requires_substantiation` flag that the compliance module reads.

### Compliance, testing & restrictions

```
regulatory_restrictions             -- data-driven rule set
  id, organization_id FK (nullable for global rules),
  inci_name text, ingredient_category text,
  region text,                                    -- 'EU','US','CN','ASEAN'...
  restriction_type enum('prohibited','max_use_level','condition_of_use'),
  max_use_level_pct numeric, applies_to text[],   -- product types
  citation text, notes text

ingredient_incompatibilities
  id, organization_id FK (nullable for global),
  inci_a text, inci_b text, severity enum('info','warning','blocker'),
  reason text, citation text                      (logical pair, order-agnostic)

stability_tests
  id, formula_version_id FK→formula_versions, protocol text,
  conditions text,                                -- '40C/75%RH, 4C, cycling'
  start_date date, end_date date,
  result enum('pass','fail','inconclusive','ongoing'),
  observations text, performed_by FK→users

challenge_tests                     -- preservative efficacy (PET)
  id, formula_version_id FK→formula_versions, method text,  -- 'ISO 11930'
  organisms text[], start_date date, end_date date,
  result enum('A','B','fail','ongoing'),          -- e.g. ISO 11930 criteria
  observations text, performed_by FK→users
```

Relationships: `regulatory_restrictions` and `ingredient_incompatibilities` are evaluated by the compliance engine against a formula's resolved INCI list; org-scoped rows override or extend global rows. `stability_tests` and `challenge_tests` attach to a formula version and drive the `stability_status` / `challenge_status` fields and the recommendation quality boosts.

### Search, saved briefs & recommendation logging

```
saved_searches                      -- a stored brief / filter set
  id, organization_id FK, user_id FK→users, name,
  criteria jsonb,                                 -- the structured brief
  is_shared bool

recommendation_logs                 -- audit + analytics + tuning
  id, organization_id FK, user_id FK→users,
  brief jsonb, parsed_criteria jsonb,
  results jsonb,                                  -- [{formula_version_id, score, matched, missing}]
  result_count int, top_score int,
  selected_formula_version_id FK→formula_versions (nullable), created_at
```

Relationships: `saved_searches` persist reusable briefs (shared at org level or private). `recommendation_logs` record every query, its parsed criteria, the ranked results, and what the user ultimately opened — feeding analytics, weight tuning, and "popular formula" boosts, and providing an audit trail of what the system recommended and why.

**Indexing notes.** Add GIN indexes on array and `jsonb` columns used in filtering (`target_skin_type`, `functions`, `criteria`), a trigram index on `inci_name` and `trade_name` for fuzzy match and normalization, and a full-text index over formula name/code/claims/key-ingredients for the directory search. The recommendation engine reads from a denormalized read model (see Section 8) refreshed on formula version commit.

---

## 5. Recommendation Logic

The engine runs in three stages — **filter**, **score**, **rank** — and produces an explanation alongside every result. Nothing is generated; the output is an ordered, annotated subset of existing formula versions.

### Stage 1 — Filters (gatekeeping)

**Required filters (must-have).** Any criterion the user marks as required becomes a hard `WHERE` condition. A candidate that fails is removed before scoring. Typical required filters: product type, system/emulsion type, a mandatory claim, or a region of use.

**Exclusion filters (free-from).** Implemented as "the formula's resolved ingredient list must contain no ingredient whose category or tag is X." Examples: silicone-free (no ingredient in category `silicone`), fragrance-free (no `fragrance`/`parfum`), PEG-free, sulfate-free, alcohol-free. A match against an exclusion removes the candidate.

**Default exclusions.** Archived formulas and (optionally) draft formulas are excluded unless the user opts in.

The output of Stage 1 is the **candidate set**. If it is empty, the UI reports which filters were most restrictive and offers to relax them (e.g., "0 results with naturalness ≥ 90% AND O/W AND silicone-free; 6 results if naturalness is treated as nice-to-have").

### Stage 2 — Weighted scoring

Each candidate accrues points across the weighted criteria. Default weights (tunable per organization):

| Criterion | Max points | Exact | Partial / near match |
|---|---:|---|---|
| Product type match | 20 | 20 | 10 if related type (e.g. lotion↔cream) |
| Emulsion / system type match | 15 | 15 | 7 if adjacent (e.g. gel-cream↔O/W) |
| Claim match | 20 | 20 (all requested claims present) | proportional: 20 × (matched claims ÷ requested claims), synonym matches count |
| Skin / hair type match | 10 | 10 | 5 if overlapping (e.g. "dry" vs "dry/sensitive") |
| Texture match | 10 | 10 | 5 via sensory synonym map |
| pH range match | 5 | 5 if target range ⊆ formula range | scaled by overlap of ranges |
| Cost target match | 5 | 5 if ≤ target | scaled down as it exceeds target, 0 above +20% |
| Naturalness target match | 5 | 5 if ≥ target | scaled by closeness below target |
| **Subtotal (fit)** | **90** | | |

**Quality & confidence boosts** (added to the fit subtotal):

| Boost | Points |
|---|---:|
| Stability-tested (passed) | +5 |
| Challenge-tested (passed) | +3 |
| Complete documentation (completeness ≥ threshold) | +5 |
| Approved version (vs draft/in-review) | +4 |
| Recently approved (within N months) | +2 |
| Internally popular / frequently reused (optional) | +1 |

Raw score = fit subtotal + boosts. Boosts deliberately cannot overturn a poor fit — a perfectly documented formula that matches nothing still scores near zero on fit.

### Synonym & equivalence mapping

A controlled synonym map normalizes user language to canonical tags before matching, so "moisturizing", "hydration", and "moisture boost" all resolve to `hydrating`; "anti-wrinkle"/"firming"/"mature skin care" map toward `anti-aging`; "oil-control"/"mattifying" → `sebum_control`; "calming"/"anti-redness" → `soothing`; "light"/"fast-absorbing"/"non-greasy" → sensory `lightweight`. The map is editable by admins so each lab can encode its own vocabulary. Synonym matches score as exact for claims and as partial for texture/sensory unless the lab marks them equivalent.

### Similarity matching (near matches)

Beyond per-criterion partial credit, the engine computes a **similarity score** between the brief and each candidate using (a) Jaccard overlap of tag sets (claims, sensory, free-from) and (b) numeric proximity for pH/cost/naturalness. This is what powers the "similar formulas" panel and lets the engine recover graceful near-misses when exact matches are scarce. Similarity is also used to relate two formulas to each other (raw material overlap + tag overlap) in the comparison and "similar formulas" features.

### Stage 3 — Ranking & normalization

Normalize the raw score to a 0–100 **match score**:

```
match_score = round( 100 × raw_score ÷ max_possible_score )
```

where `max_possible_score` is the sum of the max points of the criteria the user actually specified plus available boosts (so a brief with fewer criteria still spans 0–100). Sort descending. Break ties by: (1) approved before draft, (2) higher completeness score, (3) more recently approved.

### Explanation (always shown)

For every returned formula the engine emits a structured rationale that the UI renders in plain language:

- **Matching criteria** — each satisfied criterion, its points, and whether the match was exact or via synonym/near match.
- **Missing criteria** — each requested criterion not satisfied, with the formula's actual value ("you asked pH 5.0–6.0; this base targets 6.2–6.8").
- **Warnings/limitations** — compliance flags, untested status, incomplete documentation, or excluded-but-borderline notes.
- **Why it ranked here** — a one-line summary combining fit and boosts ("Strong fit on type, emulsion, and hydrating claim; ranked first because it is stability-tested and fully documented").

### Worked mini-example

Brief: O/W (required) · product type *emulsion* · claim *hydrating* · skin type *dry* · texture *lightweight* · pH 5.0–6.0 · naturalness ≥ 90% (nice-to-have) · silicone-free (exclusion).

A candidate "Lightweight Hydrating O/W Lotion for Dry Skin" that is silicone-free, O/W, hydrating + barrier-repair claims, dry-skin, lightweight, pH 5.2–5.6, 92% natural, stability-passed, fully documented, approved:

```
Fit:   product type 20 + emulsion 15 + claim 20 (hydrating present)
     + skin 10 + texture 10 + pH 5 (5.2–5.6 ⊆ 5.0–6.0) + naturalness 5 (92% ≥ 90%) = 85 / 90
Boost: stability +5, challenge +3, docs +5, approved +4, recent +2          = 19
Raw = 104 ;  max_possible (specified criteria 85 + boosts 19) = 104
match_score = round(100 × 104 / 104) = 100
```

A second candidate at pH 6.2–6.8 and 80% natural, otherwise similar but draft and untested, would lose the pH points, lose naturalness, and gain no boosts — scoring meaningfully lower and ranking below, with "pH target not met" and "not stability-tested" listed under missing/warnings.

---

## 6. User Interface

A persistent left navigation (Dashboard, Formulas, Finder, Raw Materials, Actives, Compare, Imports, Admin) with a global search box in the header and an organization/role switcher. Screens are described below as purpose, layout, filters, actions, data shown, and workflow.

**Dashboard.** *Purpose:* orient the user and surface what needs attention. *Layout:* a top row of metric cards over recent-activity and shortcut panels. *Filters:* time range, project. *Actions:* jump into the finder, resume a saved search, open a flagged record. *Data:* counts of formulas / raw materials / actives, recently viewed and recently approved formulas, saved searches, data-quality alerts (incomplete records, unresolved imports), and for managers a completeness summary. *Workflow:* land → see status → click through to the relevant module.

**Formula Directory.** *Purpose:* find existing formulas by browsing or searching. *Layout:* left filter rail, main results area toggling table/card view, sort control. *Filters:* category, product type, format, system type, claims, skin/hair type, pH range, viscosity range, naturalness, cost, emulsifier/preservative/surfactant system, status, has-stability, has-challenge, completeness. *Actions:* open, add to compare, duplicate, save to project, export, multi-select for bulk export. *Data:* the directory attribute set from Module A. *Workflow:* search/filter → scan ranked list → open or shortlist.

**Guided Formula Finder.** *Purpose:* build a brief by answering questions. *Layout:* single-question-per-step wizard with a progress indicator and a running summary of choices. *Filters:* the questionnaire *is* the filter builder. *Actions:* select options, mark a criterion must-have vs nice-to-have, skip, back, "show results", save brief. *Data:* controlled option sets per step, adapting to prior answers. *Workflow:* answer steps → confirm assembled brief → see ranked recommendations (next screen).

**Search Results / Recommendations.** *Purpose:* present ranked matches with reasons. *Layout:* result cards, each with match score, formula name/code, type, claims, "why it matched", matched vs missing criteria, and warnings; right rail with suggested actives, similar formulas, and "relax a filter" suggestions when results are thin. *Filters:* inline refinement of the brief without restarting. *Actions:* open formula, compare, duplicate, save to project, export; from the rail, open a suggested active or similar formula. *Data:* recommendation output from Section 5. *Workflow:* review top matches → refine or open → act.

**Formula Detail Page.** *Purpose:* fully understand and reproduce one formula. *Layout:* summary header; tabbed or sectioned body (Composition by phase, Process, Specs & stability, Packaging, Claims & tags, Raw materials, Version history). *Filters:* version selector. *Actions:* duplicate, save-as-new, edit, batch-calculate, export PDF/Excel, submit/approve/lock/archive, add comment. *Data:* everything in Module B. *Workflow:* read → calculate a batch or duplicate to start a variant.

**Formula Comparison.** *Purpose:* decide between or audit 2–4 formulas. *Layout:* aligned matrix, formulas as columns, dimensions as rows, differences highlighted; a raw-material-overlap view. *Filters:* choose which dimensions to show. *Actions:* add/remove formula, open any, export comparison. *Data:* the comparison dimensions from Module G. *Workflow:* shortlist → compare → pick a base.

**Raw Material Library.** *Purpose:* find and manage ingredients. *Layout:* filter rail + table/card results. *Filters:* category, function, supplier, solubility, pH range, naturalness, vegan, COSMOS/ECOCERT, region restriction, heat/electrolyte sensitivity, has-documents, completeness. *Actions:* open card, edit, add new, import, merge duplicates (admin), export. *Data:* raw material card fields (Module C). *Workflow:* search → open card or maintain data.

**Raw Material Card.** *Purpose:* the full ingredient record. *Layout:* identity header; sections for use & function, physical/chemical, sustainability, regulatory, compatibility, commercial (with alternate suppliers), documents, "used in N formulas". *Actions:* edit, attach document, set substitutes, view linked formulas, (admin) merge. *Data:* Module C fields plus reverse formula links. *Workflow:* open from a formula or the library → read or edit → trace usage.

**Active Ingredient Card.** *Purpose:* the performance/claims profile of an active. *Layout:* the raw material card plus an Actives panel (category, claims, dosage, best product types, suitable skin types, pH, synergies, avoid-combining, example formulas, supporting studies). *Actions:* edit profile, open example formulas, open synergistic materials. *Data:* Module D fields. *Workflow:* arrive from a recommendation or formula → evaluate the active → jump to formulas using it.

**Formula Builder / Editor.** *Purpose:* create and edit formulas. *Layout:* a phase-grouped editable table with a live totals/INCI/completeness sidebar. *Filters:* ingredient search to add lines. *Actions:* add phase/line, set %, function, order; reorder; batch-scale; generate INCI; add process steps/params; flag/resolve missing data; attach notes/tests; save version. *Data:* the working formula plus validation results. *Workflow:* create or duplicate → build phases and lines → validate → save/submit.

**Dataset Upload.** *Purpose:* bring data in at scale. *Layout:* file dropzone, template downloads, then a column-mapping step, then a validation preview. *Filters:* entity type (raw materials / formulas / etc.). *Actions:* upload, map columns, review errors/warnings, resolve duplicates, commit or cancel. *Data:* parsed rows with per-row status. *Workflow:* download template → upload → map → fix → commit.

**Data Validation Dashboard.** *Purpose:* monitor and fix data quality. *Layout:* alert tiles over drill-down lists. *Filters:* issue type, entity, severity. *Actions:* open and fix a record, merge duplicates, dismiss/acknowledge, re-run validation. *Data:* incomplete records, missing INCI/docs, suspected duplicates, orphaned ingredients, non-reconciling totals, compliance flags. *Workflow:* triage by severity → fix → watch metrics improve.

**Admin Settings.** *Purpose:* govern the organization. *Layout:* sectioned settings (Vocabularies, Workflow, Compliance rules, Organization). *Actions:* manage tags/claims/categories; configure approval steps and locking; edit regulatory restrictions and incompatibilities; tune recommendation weights and synonym map; manage org profile. *Data:* controlled vocabularies, rule sets, settings. *Workflow:* configure once, maintain over time.

**User Management.** *Purpose:* manage people and access. *Layout:* user table with role chips. *Actions:* invite, assign/revoke roles, deactivate, view last login. *Data:* users, roles, status, activity. *Workflow:* invite → assign roles → maintain.

---

## 7. MVP Scope

The first release proves the core loop — *load real data, find the right base formula with an explained recommendation, open and reuse it* — and nothing beyond what is needed to make that trustworthy.

**In scope for MVP:** formula directory with search and basic filters; raw material library; formula detail pages; manual formula entry (builder with phases, percentages, totals, INCI generation, batch scaling); CSV/Excel import with validation and duplicate detection; guided formula finder; rule-based, explainable formula recommendation (Section 5 scoring with default weights); active ingredient cards; admin data validation and approval/lock; user login with organizations and role-based access.

**Explicitly excluded from MVP:** advanced/generative AI of any kind; monetization, billing, or plans; external supplier portals or supplier self-service; complex regulatory automation (MVP ships a simple data-driven flag set, not jurisdiction-by-jurisdiction automation); public marketplace or cross-organization sharing; predictive property modeling; mobile-native apps.

The exclusions are deferrals, not dead ends — the schema and architecture below leave room for each.

---

## 8. Technical Architecture

A conventional, scalable web stack chosen for fast delivery, strong relational integrity, and good search — comfortably handling thousands of formulas and tens of thousands of raw materials, with headroom to grow.

**Frontend.** React + TypeScript (Next.js) with a component library (e.g., shadcn/ui or MUI) and TanStack Query for server state. Heavy tables virtualized; the builder and comparison views are the most interaction-dense screens and get dedicated attention.

**Backend.** A typed API service — either Node.js (NestJS) or Python (FastAPI) — exposing REST (or GraphQL) endpoints. Python is attractive if later analytics/property work is anticipated; Node keeps one language end-to-end. Business logic for the recommendation engine lives in a dedicated, well-tested module so its scoring is deterministic and auditable.

**Relational database.** PostgreSQL as the system of record, implementing the Section 4 schema with foreign keys, constraints, and the noted GIN/trigram/full-text indexes. The recommendation engine reads from a **denormalized read model** (a materialized projection of each approved formula version with its tags, resolved INCI list, and specs) refreshed on version commit, keeping queries fast and scoring simple.

**Search indexing.** Start with PostgreSQL full-text + `pg_trgm` (sufficient for MVP scale and keeps the stack small). Provide an abstraction so the directory/finder search can move to **OpenSearch/Elasticsearch or Meilisearch** if query volume or fuzziness needs grow, without changing callers.

**File storage.** S3-compatible object storage for TDS/SDS/COA/brochures/attachments, with the `documents` table holding metadata and `storage_key`. Signed, time-limited URLs for download; access checked against permissions.

**Authentication.** OAuth2/OIDC, supporting SSO (Google/Microsoft/SAML) plus email-password for smaller labs. Sessions via short-lived access tokens + refresh tokens.

**Role-based access control.** Enforced server-side from the `roles`/`permissions`/`membership_roles` tables on every request; the frontend hides controls a user lacks, but authorization is always re-checked at the API. All queries are organization-scoped (multi-tenant isolation).

**Import pipeline.** Uploads land in object storage; a background worker (BullMQ for Node, Celery/RQ for Python) parses, normalizes (INCI + supplier), validates, and stages rows for preview. Commit is transactional. Long imports report progress; failures are per-row, not all-or-nothing.

**Admin dashboard.** Part of the same app, gated by admin permissions, surfacing vocabularies, rules, validation queues, and the audit log.

**Hosting.** Containerized services on a managed platform — a managed Postgres (e.g., RDS/Cloud SQL/Neon), object storage, and the app/worker on a PaaS (Render/Fly/Railway) for MVP or Kubernetes later. Infrastructure as code from the start.

**Security.** TLS everywhere; secrets in a managed secret store; encryption at rest for DB and object storage; input validation and parameterized queries; rate limiting; least-privilege service credentials. Formula data is sensitive IP — tenant isolation and access logging are treated as first-class.

**Backups.** Automated daily Postgres backups with point-in-time recovery and periodic restore drills; object storage versioning/replication; documented RPO/RTO.

**Audit logs.** An append-only audit trail of security- and data-significant events (logins, permission changes, formula approve/lock/edit, raw material merges, import commits, recommendation queries via `recommendation_logs`), retained for traceability and to support the "formula IP protection" and regulatory-defensibility goals.

---

## 9. Example User Flow

A formulator needs a starting point and types into the global search or finder: **"I want a hydrating oil-in-water emulsion for dry skin."**

1. **Parse to structured criteria.** The system parses the free text against the controlled vocabulary and synonym map and shows the result for confirmation: product type = `emulsion`; system type = `O/W` (required, from "oil-in-water"); claim = `hydrating` (from "hydrating"); target skin type = `dry`. No texture, pH, cost, naturalness, or exclusions were stated, so those are left open. The user can adjust — say, mark "lightweight" texture and "silicone-free" — before continuing.
2. **Filter.** Stage 1 keeps only O/W emulsions (required), drops archived formulas, and applies any exclusion the user added. This yields the candidate set.
3. **Prioritize hydrating claims.** Candidates whose claims include `hydrating` (or a synonym) earn the full claim points; those with related claims (e.g., `barrier_repair` only) earn partial.
4. **Prioritize dry-skin formulas.** Candidates targeting `dry` (or overlapping like `dry/sensitive`) earn skin-type points.
5. **Rank tested formulas higher.** Stability-passed and challenge-passed candidates, fully documented and approved versions, receive the quality boosts and rise to the top.
6. **Show top matches.** The results screen lists the highest match scores with a "why it matched" line on each.
7. **Explain each match.** Every card shows matched criteria (type, emulsion, hydrating, dry-skin) and any missing ones (e.g., "no naturalness target specified" or "pH not constrained"), plus warnings (e.g., a candidate flagged because a contained active needs claim substantiation).
8. **Surface hydration actives.** The right rail suggests actives from the database tagged for hydration (e.g., a hyaluronic acid grade, a glycerin-based humectant blend, a panthenol grade), each linking to its active card with dosage and use level.
9. **Surface raw material cards.** The related raw materials for the top formula are listed, each resolving to a full card with supplier, cost, use level, and documents.
10. **Show weak/missing matches.** Near-misses appear under "similar formulas" with what they lack, and if the set is thin the system suggests relaxing the most restrictive filter.
11. **Act.** The user opens the top formula, reviews the phase table and process, runs a batch calculation, then **duplicates it into a new working formula saved to a project** — or adds two candidates to the comparison view first. The query, results, and the formula they opened are written to `recommendation_logs`.

---

## 10. Example Recommendation Output

*Placeholder data, illustrating the rendered result for the brief above (O/W · emulsion · hydrating · dry skin · "lightweight" texture · silicone-free added by the user).*

> ### 1. Lightweight Hydrating O/W Lotion — Dry Skin  ·  Match 96 / 100
> **Code:** EMU-OW-014 · v3 (Approved) · **Type:** O/W emulsion (lotion) · **Naturalness:** 91% · **Cost:** ~$4.10/kg
>
> **Claims:** Hydrating · 24h moisture · Barrier support · Suitable for dry & sensitive skin
>
> **Why it matched:** Exact match on product type, O/W emulsion, hydrating claim, and dry-skin target; texture tagged *lightweight*; silicone-free confirmed. Ranked first because the version is **stability-passed**, **challenge-passed (ISO 11930)**, fully documented, and recently approved.
>
> **Matching criteria:** product type ✓ · emulsion type ✓ · hydrating ✓ · dry skin ✓ · lightweight ✓ · silicone-free ✓
> **Missing / not specified:** pH and cost were not constrained in the brief (formula targets pH 5.2–5.6).
>
> **Formula summary:** A light, fast-absorbing O/W lotion built on a glucoside emulsifier system with a humectant-rich water phase and a lamellar-style emollient blend for barrier feel; cold-add rheology for a non-tacky finish.
>
> **Key ingredients:** Cetearyl Glucoside (& Cetearyl Alcohol) emulsifier · Glycerin · Caprylic/Capric Triglyceride · Squalane (plant-derived) · Xanthan/Sclerotium gum blend
> **Active ingredients:** Sodium Hyaluronate (0.10%) · Panthenol (1.0%) · Niacinamide (3.0%)
> **Technical:** pH 5.2–5.6 · Viscosity ~18,000 cP (Brookfield RV, sp.6) · Opaque white lotion · Preservative: Gluconolactone & Sodium Benzoate
>
> **Warnings:** None blocking. Niacinamide at 3% — confirm finished-product claim substantiation if "barrier" claims are used on pack.
>
> **Actions:** ⟶ View formula · Compare · Duplicate to project · Export (PDF/Excel)

> ### 2. Hydrating O/W Cream Base (Rich)  ·  Match 88 / 100
> **Code:** EMU-OW-007 · v5 (Approved) · **Type:** O/W emulsion (cream) · **Naturalness:** 78% · **Cost:** ~$3.60/kg
>
> **Why it matched:** Exact on type, emulsion, hydrating, dry skin; silicone-free. **Partial on texture** — tagged *rich/cushiony*, not *lightweight* (−5). Stability-passed and documented (boosts applied).
>
> **Matching:** type ✓ · emulsion ✓ · hydrating ✓ · dry skin ✓ · silicone-free ✓ **Missing:** texture (rich, not lightweight) · naturalness lower than typical targets.
> **Key ingredients:** Glyceryl Stearate (& PEG-100 Stearate) · Shea Butter · Glycerin · Dimethicone-free emollient blend · Carbomer (neutralized).
> **Active ingredients:** Glycerin (humectant) · Allantoin (0.5%).
> **Warnings:** Contains PEG-100 Stearate — flag if a "PEG-free" claim is intended (not requested here).
> **Actions:** View · Compare · Duplicate · Export

> ### 3. Lamellar Emulsion Base with Humectants  ·  Match 84 / 100
> **Code:** EMU-OW-021 · v2 (In review) · **Type:** O/W (lamellar) · **Naturalness:** 95% · **Cost:** ~$5.20/kg
>
> **Why it matched:** Strong fit on emulsion, hydrating, dry/sensitive skin, and high naturalness; **lower rank** because the version is **in review (not approved)** and **stability testing is in progress** (boosts withheld).
> **Missing / warnings:** Not yet approved · stability in progress · cost above the cheaper bases.
> **Actions:** View · Compare · Duplicate · Export

> **Suggested actives for "hydrating" (from your database):** Sodium Hyaluronate (HA-LMW grade) · Panthenol · Glycerin · Betaine · Saccharide Isomerate — each links to its active card with dosage, use level, and synergies.
>
> **Similar formulas you may have overlooked:** "Silicone-free Moisturizer Base" (EMU-OW-031, 81) · "Daily Fluid for Combination/Dry" (EMU-OW-009, 77).
>
> **Tip:** Add a pH target or cost ceiling to sharpen ranking. Removing "silicone-free" would surface 3 additional bases.

---

## 11. Data Import Templates

CSV/Excel column structures for each import type. Headers are stable; the import mapper tolerates reordering and extra columns. `*` marks required fields; list fields use `;`-separated values. One example row is shown per template.

**Raw materials** (`raw_materials.csv`)
```
trade_name*,inci_name*,ingredient_category*,supplier_name,functions,use_level_min,use_level_max,solubility,ph_compat_min,ph_compat_max,appearance,odor,active_content_pct,preservative_content_pct,natural_origin_index,is_vegan,cosmos_status,ecocert_status,region_restrictions,allergen_info,addition_phase,heat_sensitive,electrolyte_sensitive,cost,currency,lead_time_days,moq,moq_unit,internal_rating,notes
Montanov 68,Cetearyl Glucoside (and) Cetearyl Alcohol,Emulsifier,Seppic,emulsifier;co-emulsifier,3,6,oil,3,8,White flakes,Faint,100,0,0.95,true,COSMOS approved,Compliant,,,oil,false,false,12.50,USD,21,25,kg,5,O/W workhorse emulsifier
```

**Formulas** (`formulas.csv`) — the formula header/version record
```
code*,name*,product_category,product_type,format,system_type*,status,version_label,target_skin_type,target_hair_type,texture_description,sensorial_profile,claims,ph_target_min,ph_target_max,viscosity_value,viscosity_unit,viscosity_method,appearance,natural_origin_pct,cost_per_kg,cost_currency,emulsifier_system,preservative_system,rheology_system,surfactant_system,manufacturing_method,stability_status,challenge_status,regulatory_status,internal_notes
EMU-OW-014,Lightweight Hydrating O/W Lotion - Dry Skin,Facial Moisturizer,Lotion,lotion,OW,approved,v3,dry;sensitive,,Light fast-absorbing,lightweight;non-tacky,hydrating;barrier support,5.2,5.6,18000,cP,Brookfield RV sp.6,Opaque white lotion,91,4.10,USD,Cetearyl Glucoside system,Gluconolactone & Sodium Benzoate,Xanthan/Sclerotium blend,,Heat A&B to 75C; homogenize; cool; add C below 40C,passed,passed,cleared,Hero base for dry-skin line
```

**Formula ingredients** (`formula_ingredients.csv`) — links to a formula by code
```
formula_code*,version_label,phase_label*,trade_name,inci_name*,supplier_name,percent_w_w*,function,addition_order,is_active,notes
EMU-OW-014,v3,A,Glycerin 99.7%,Glycerin,Cargill,4.00,Humectant,2,false,
EMU-OW-014,v3,C,Hyacare 50,Sodium Hyaluronate,Evonik,0.10,Active humectant,1,true,Pre-hydrate
```

**Formula phases** (`formula_phases.csv`)
```
formula_code*,version_label,phase_label*,phase_name,phase_type,sort_order,heat_temp_c,mix_speed_rpm,mix_time_min,instructions
EMU-OW-014,v3,A,Water phase,water,1,75,300,10,Disperse gums then add humectants
EMU-OW-014,v3,C,Cool-down,cooldown,3,38,150,5,Add actives & preservative below 40C
```

**Active ingredient profiles** (`active_profiles.csv`) — extends a raw material by INCI/trade name
```
trade_name*,inci_name*,active_category*,cosmetic_claims,recommended_dose_min,recommended_dose_max,best_product_types,suitable_skin_types,ph_compat_min,ph_compat_max,heat_sensitive,usage_limitations,marketing_claim_examples,synergistic_inci,avoid_combining_inci,evaluation_notes
Hyacare 50,Sodium Hyaluronate,Hydrating,hydration;plumping,0.05,0.2,serum;emulsion;essence,all;dry,3,8,false,Hydrate before adding,Boosts skin hydration,Glycerin;Panthenol,,Reliable LMW grade
```

**Suppliers** (`suppliers.csv`)
```
name*,aliases,website,country,contact_name,contact_email,contact_phone,rating,notes
Seppic,Seppic SA,https://www.seppic.com,France,Jane Doe,jane@example.com,+33...,5,Emulsifier specialist
```

**Claims** (`claims.csv`)
```
name*,description,claim_type,requires_substantiation
hydrating,Increases/maintains skin hydration,performance,true
silicone-free,Contains no silicones,free_from,false
```

**Tags** (`tags.csv`)
```
name*,category
lightweight,sensory
silicone-free,free_from
barrier support,claim
```

**Regulatory restrictions** (`regulatory_restrictions.csv`)
```
inci_name,ingredient_category,region*,restriction_type*,max_use_level_pct,applies_to,citation,notes
Phenoxyethanol,Preservative,EU,max_use_level,1.0,leave-on;rinse-off,EU 1223/2009 Annex V,Max 1.0%
Salicylic Acid,Active,EU,condition_of_use,2.0,rinse-off,EU 1223/2009,Restrictions & warnings apply
```

**Ingredient incompatibilities** (`ingredient_incompatibilities.csv`)
```
inci_a*,inci_b*,severity*,reason,citation
Ascorbic Acid,Niacinamide,warning,Potential interaction at certain pH/temp; assess stability,
Carbomer,Electrolytes (NaCl),warning,Salt collapses carbomer viscosity,
```

**Stability tests** (`stability_tests.csv`)
```
formula_code*,version_label,protocol,conditions,start_date,end_date,result,observations,performed_by_email
EMU-OW-014,v3,Standard 3-month,40C/75RH;4C;cycling,2025-09-01,2025-12-01,pass,No separation/color shift,lab@example.com
```

---

## 12. Development Plan

Phased so a usable internal tool exists early and quality compounds. Phases overlap where sensible; each ends with a working, demoable increment.

1. **Discovery & workflow mapping.** Shadow real formulators; capture how briefs, formulas, and raw material data actually flow today; collect sample spreadsheets and PDFs; lock the controlled vocabularies (categories, claims, tags, units) and the default recommendation weights with the R&D lead.
2. **Data model design.** Finalize the Section 4 schema, enums, and the synonym map; define the formula completeness scoring rules; agree import templates (Section 11) against real files.
3. **UI/UX prototype.** Click-through prototypes of directory, finder, results, detail, builder, and comparison; validate with users before heavy build; settle the interaction model for the phase-table builder and the comparison matrix (the two hardest screens).
4. **Database & platform build.** Stand up Postgres, migrations, auth, RBAC, multi-tenancy, object storage, CI/CD, environments, and the audit-log substrate.
5. **Formula directory.** Read model + search/filter + table/card views + formula detail page (read-only first).
6. **Raw material library.** Cards, search/filter, supplier records, documents, "used in N formulas", and active profiles.
7. **Import system.** Upload → map → normalize (INCI/supplier) → validate → preview → commit, with duplicate detection and per-row errors. This is the data on-ramp that makes everything else real, so it lands early.
8. **Recommendation engine.** Filters, weighted scoring, synonym/similarity matching, ranking, explanations, and `recommendation_logs`; tune weights against real briefs.
9. **Formula builder.** Phase/line editing, live totals, INCI generation, batch scaling, versioning, missing-data flags, notes/test attachments.
10. **Admin & data-quality tools.** Approvals, locking, archiving, raw material merge, vocabulary management, validation dashboard, permissions.
11. **Compliance checks.** Wire the rule tables to formula evaluation; render flags with severity and explanation.
12. **Testing & validation.** Unit tests on scoring (deterministic), import edge cases, RBAC/tenant-isolation tests; UAT with formulators on real data; load-test directory/search and the recommendation read model at target scale.
13. **Internal launch.** Migrate a real dataset, train users, launch to one lab/team, gather feedback, and iterate before wider rollout.

---

## 13. Risks and Challenges

The hardest problems are about data, not code; recommendation quality is downstream of data quality.

- **Poor data quality.** Garbage in, garbage out — weak or incomplete records produce weak recommendations. *Mitigation:* completeness scoring, validation on import and save, and the data-quality dashboard that makes gaps visible and prioritized.
- **Inconsistent formula formats.** Every lab (and every formulator) records formulas differently. *Mitigation:* a canonical phase/line model, flexible import mapping, and a staging/preview step before commit.
- **Duplicate ingredients.** The same raw material entered many ways fragments the library and breaks "used in N formulas." *Mitigation:* INCI + supplier + trade-name duplicate detection on import and an admin merge tool with repointing and audit trail.
- **Missing INCI names.** Recommendations, INCI generation, and compliance all depend on INCI. *Mitigation:* INCI normalization against a reference list, required-field enforcement, and visible flags on incomplete lines.
- **Unverified raw material information.** Supplier data can be stale or wrong. *Mitigation:* document attachment (TDS/SDS/COA) with versions, internal rating, and clear "source/verified" provenance; never present unverified data as authoritative.
- **Incorrect tags weakening recommendations.** Mis-tagging silently degrades ranking. *Mitigation:* controlled vocabularies (not free text) for the fields that drive scoring, admin vocabulary management, and `recommendation_logs` analytics to spot systematically poor matches.
- **Regulatory liability.** Users may over-trust the compliance checks. *Mitigation:* prominent, repeated framing that checks are aids, not approvals, and that a qualified formulator, regulatory review, safety assessment, and testing remain required; flags cite their rule and severity rather than asserting compliance.
- **Formula IP protection.** Formulas are valuable, confidential IP. *Mitigation:* strict multi-tenant isolation, server-enforced RBAC, encryption at rest/in transit, signed document URLs, and a full audit log of access and changes.
- **User permission control.** Over-broad access risks leaks; over-narrow blocks work. *Mitigation:* role/permission model with least privilege, per-organization scoping, and admin-managed assignments.
- **Data migration complexity.** Onboarding a lab's history is the riskiest single task. *Mitigation:* templates validated against real files, a dry-run import per dataset, reconciliation reports (totals, counts, duplicates) before commit, and treating migration as its own project phase.

---

## 14. Final Deliverable

**Concise product summary.** FormulaBase is a database-first, multi-tenant formulation knowledge base for cosmetic and personal care R&D. Formulators and admins preload formulas, raw materials, and actives in a consistent structure; users then search, filter, and compare them, and receive **explainable, rule-based recommendations** of existing base formulas for a new brief. The system retrieves and ranks — it never invents — and serves skincare, hair care, body care, sun care, toiletries, and color cosmetics. It is an internal aid that does not replace a qualified formulator, regulatory review, safety assessment, or testing.

**MVP feature list.** Formula directory (search + basic filters) · raw material library · formula detail pages · manual formula builder (phases, %, totals, INCI, batch scaling) · CSV/Excel import with validation + duplicate detection · guided formula finder · explainable rule-based recommendation engine · active ingredient cards · admin data validation + approval/lock · login with organizations and role-based access.

**Full feature roadmap.** *Phase 2:* comparison tool at full depth, substitution-group suggestions, packaging recommendations, richer compliance rule packs by region, saved-search sharing, exports/printing. *Phase 3:* analytics on recommendation logs and weight auto-tuning, completeness/coverage dashboards, deeper version diffing, bulk operations. *Later (deferred):* predictive property estimation, supplier portals/integrations, cross-org or marketplace sharing, mobile apps — none requiring a re-platform given the schema and read-model design.

**Database schema.** Six domains, ~30 tables: identity & access (organizations, users, roles, permissions, memberships); formula core (product_categories, formulas, formula_versions, formula_phases, formula_ingredients, formula_properties); raw materials & suppliers (suppliers, supplier_contacts, raw_materials, raw_material_suppliers, active_profiles, active_synergies); knowledge & vocabulary (tags, taggables, claims, formula_claims, documents, substitution_groups + members, packaging_recommendations); compliance & testing (regulatory_restrictions, ingredient_incompatibilities, stability_tests, challenge_tests); search & recommendation (saved_searches, recommendation_logs). Full DDL and relationships in Section 4.

**Recommendation scoring model.** Filter → score → rank. Hard filters (required + free-from exclusions) form the candidate set; weighted criteria score fit out of 90 (product type 20, emulsion 15, claim 20, skin/hair 10, texture 10, pH 5, cost 5, naturalness 5) with exact/partial credit and synonym mapping; quality boosts (stability +5, challenge +3, docs +5, approved +4, recent +2, popularity +1) reward tested, complete, approved work without overturning a poor fit; normalized to 0–100 with documented tie-breakers; every result carries matched criteria, missing criteria, warnings, and a plain-language rationale. Full model and worked example in Section 5.

**Example user flow.** "Hydrating O/W emulsion for dry skin" → parse to structured criteria (confirmed by user) → filter to O/W → score hydrating + dry-skin matches → boost tested/approved formulas → ranked results with reasons, suggested hydration actives, related raw material cards, and near-misses → open, compare, or duplicate to a project; query logged. Detail in Section 9.

**Example output screen.** Ranked cards each showing formula name + code + version, match score, type, claims, "why it matched", matched vs missing criteria, technical properties, warnings, and actions (view, compare, duplicate, export), with side panels for suggested actives and similar formulas. Illustrated with placeholder data in Section 10.

**Data import templates.** CSV/Excel templates with stable headers and required-field markers for raw materials, formulas, formula ingredients, formula phases, active profiles, suppliers, claims, tags, regulatory restrictions, ingredient incompatibilities, and stability tests. Full headers and example rows in Section 11.

**Development priorities.** (1) Lock the data model, vocabularies, and import templates against real files. (2) Build the data on-ramp — library + import + validation — so the database fills with clean data. (3) Ship the directory and detail pages for immediate value. (4) Deliver the explainable recommendation engine and tune it on real briefs. (5) Add the builder, admin/data-quality tools, and compliance checks. (6) Validate on real data with formulators, then launch internally to one team and iterate.
