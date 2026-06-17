# FormulaBase

A database-first formulation knowledge base and **explainable recommendation engine**
for cosmetic & personal-care R&D. You preload base formulas, raw materials, and actives;
the app lets you search, filter, compare, and get ranked recommendations of *existing*
formulas for a new brief. It **retrieves and ranks — it never invents**, and it is an
internal aid, not a substitute for a qualified formulator, regulatory review, or testing.

This is a runnable MVP: a FastAPI + SQLite backend implementing the schema and the
recommendation model, with a built-in web UI (no build step). It ships with a realistic
demo dataset so it works on first launch; you replace that with your own data via CSV
import whenever you're ready.

---

## Formulation intelligence (Design Architect)

The Architect doesn't just fill roles by category — it reasons about the formula as a
physical system. When it builds an emulsion it now:

- **HLB-matches the emulsifier system to the oil phase.** It computes the weighted
  *required HLB* of every oil/ester/butter placed, then blends a low- and high-HLB
  emulsifier to hit that target, dosed at ~22% of the oil load, with a fatty-alcohol
  consistency factor to build the lamellar gel network (O/W).
- **Builds broad-spectrum, pH-aware preservation.** It selects a system covering
  bacteria *and* mould/yeast, respects each preservative's pH ceiling (e.g. organic
  acids only work below ~pH 5–5.5), and flags gaps — always pointing back to a
  challenge test (ISO 11930).
- **Designs an emollient cascade.** Emollients are spread across spreading-value
  classes (light → cushiony → rich) for skin-feel, and a polar emollient is guaranteed
  when actives or UV filters need solubilising.
- **Notes active synergies and incompatibilities** (vitamin C + E + ferulic, niacinamide
  + zinc, ceramide + cholesterol, copper peptides vs acids, benzoyl peroxide vs retinol…).

All of this is surfaced in the "How this was generated" explanation. It is a bench
**starting point**, not a finished or safety-cleared formula — review every level and
run stability, compatibility, and regulatory checks. The depth of the match scales with
how richly your raw-material library is described (HLB is derived from INCI; supplier
values always win).

---

## Requirements

- **Python 3.10+**
- That's it. The database is SQLite (a file in `data/`), so there is no database server
  to install. Fonts load from Google Fonts in your browser when online; offline, the UI
  falls back to system fonts.

## Quick start

### macOS / Linux
```bash
./run.sh
```
This creates a virtual environment, installs dependencies, seeds the demo data, and starts
the server. Then open **http://127.0.0.1:8000**.

### Windows (or manual setup anywhere)
```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m app.seed              # load the demo dataset
uvicorn app.main:app --port 8000
```
Open **http://127.0.0.1:8000**.

> On first run the server also auto-seeds the demo data if the database is empty, so
> `uvicorn app.main:app` alone is enough to see it working.

---

## Loading your own data ("provide the data later")

You have two options, both using the same importer and the **same CSV templates**.

Blank, header-only templates are in **`data/templates/`**. Filled examples you can copy are
in **`data/demo/`**. Rules:

- List-type fields are **`;`-separated** (e.g. `functions = emulsifier;co-emulsifier`).
- Columns may be reordered; extra columns are ignored.
- Required fields: raw materials need `trade_name` + `inci_name`; formulas need
  `code` + `name` + `system_type`; ingredients need `formula_code` + `inci_name` + `percent_w_w`.
- Re-importing **updates** existing rows by their natural key (supplier by name, raw material
  by trade+INCI, formula by code), so imports are safe to repeat.

**Import in dependency order:**
`suppliers → claims → tags → raw_materials → active_profiles → formulas → formula_phases → formula_ingredients → regulatory_restrictions → ingredient_incompatibilities → stability_tests`

### Option A — in the app
Go to **Import Data** in the sidebar and upload each CSV. You'll see created/updated counts
and per-row validation errors.

### Option B — from a folder (bulk)
Drop your CSVs into a folder (same filenames as the templates) and run:
```python
python -c "from sqlmodel import Session; from app.database import engine, init_db; from app.importer import import_all_from_dir; init_db();
with Session(engine) as s: print(import_all_from_dir(s, 'path/to/your/csvs'))"
```

### Start from an empty database (no demo data)
```bash
rm data/formulabase.db
# then import your own CSVs via the Import page or Option B
```
To reload the demo data at any time: `python -m app.seed` (this resets the database).

---

## What's in the app

- **Dashboard** — library counts, status breakdown, average completeness, recent formulas.
- **Formulas** — searchable/filterable directory; click any row for the full record.
- **Formula detail** — phase-by-phase formula sheet with % w/w and subtotals, totals,
  manufacturing method, systems, claims/tags, testing status, and linked raw materials.
- **Guided Finder** — build a brief (product type, system, claims, skin/hair type, texture,
  pH, cost, naturalness, free-from exclusions, must-contain INCI) and get ranked,
  **explained** recommendations.
- **Raw Materials** — library with supplier, use levels, naturalness, cost, and "used in N".
  An **All / Actives-only** toggle filters the same tab to performance actives (raw materials
  with an active profile); each row opens its full card and active profile.
- **Projects** — your working layer: save a shortlist of candidate formulas (each with its
  own stage — candidate/shortlisted/selected/rejected — and a note), store the finder brief
  so you can re-run the search later, and keep project-level notes. The **Guided Finder is
  built into each project** — search from inside the project and the brief is saved to it
  automatically, with results you can add as candidates. Add formulas to a project
  with the **+ Project** button in the directory, finder results, or any formula page, or
  **+ Save to project** to save a whole result set with its brief. Everything persists in the
  database, so you can pick up where you left off after restarting.
- **Design a formula** (inside a project) — start a project, click **+ New design**, and build
  a draft formula in the editor: edit the header (name, code, system, pH target, claims,
  systems, method), then add ingredients from the raw-material library by phase with live
  %-total, and auto-computed natural-origin % and cost/kg.
- **Generate a formula (formula architect)** — in a project or the design editor, click
  **✨ Generate**, give a short brief (system, claims, skin type, naturalness, cost, free-from),
  and the architect **composes a complete, novel formula from your raw-material library** — it
  fills every functional role (emulsifier system, emollients, humectants, actives matched to
  your claims, preservative, chelator, pH adjuster) with real ingredients at sensible levels,
  balances the water phase to 100%, and **explains every choice**. It's a rule-based engine
  (no black-box generation, no invented ingredients or unsafe levels): a fully editable
  starting point you can then run the stability and regulatory checks on. See below.
- **Stability prediction** — on any formula or design, predict **pH**, **viscosity**, and the
  likely outcome of **centrifuge**, **heat-shock**, and **accelerated (40 C)** testing. It works
  by analogy to the most similar formulas in your library that have known results
  (k-nearest-neighbour), combined with formulation rules, and shows the predicted ranges, a
  verdict per test with reasons, an overall call, a confidence level, and the **evidence
  formulas** it leaned on. Grounded in your data — a decision aid, not a guarantee. Available
  as a **standalone Stability tab** (pick any formula/design) and embedded in every formula
  page and design.
- **Regulatory & claims** — on any formula or design, see which claims it qualifies for
  (**Vegan, COSMOS, ECOCERT, Natural**), which **markets** it is clear in, and which **raw
  materials are flagged** for specific countries (prohibited, over-limit, or restricted),
  each with the reason. Derived from your ingredient attributes and the restriction tables.
  Available as a **standalone Regulatory tab** and embedded in every formula page and design.
- **Compare** — up to four formulas side by side.
- **Import Data** — CSV upload per entity.

## The recommendation model (filter → score → rank)

1. **Filter** — hard filters build the candidate set: a *required* system type, free-from
   exclusions (silicone-, fragrance-, sulfate-, paraben-, PEG-, alcohol-free, detected from
   the actual ingredient INCI/category), must-contain ingredients, and hiding archived/draft.
2. **Score** — weighted fit on what you specified, with exact / partial / synonym matching
   (e.g. *moisturizing → hydrating*, *mattifying → sebum control*, *fast-absorbing →
   lightweight*): product type 20, system 15, claims 20, skin/hair 10, texture 10, pH 5,
   cost 5, naturalness 5. Quality **boosts** reward tested, complete, approved work
   (stability +5, challenge +3, documentation +5, approved +4, recent +2) but can't rescue a
   poor fit. The total is normalized to **0–100** with documented tie-breakers
   (status → completeness → recency).
3. **Explain** — every result carries matched criteria (with points), missing criteria,
   warnings (stability/challenge gaps, claims needing substantiation, ingredient
   incompatibilities, restricted ingredients), a plain-language rationale, suggested actives
   for the requested claims, and similar formulas.

The weights, synonym maps, and exclusion rules live at the top of **`app/recommend.py`**.

## How the stability predictor works

For a target formula (usually a design), the engine in **`app/predict.py`**:
1. Builds a feature view — system type, oil-phase %, emulsifier %, thickener %, occlusive
   load, presence of chelator/antioxidant/electrolyte-sensitive thickener, preservative pH
   windows, and the ingredient set.
2. Finds the most **similar existing formulas** (system type, product type, oil-% proximity,
   shared-ingredient Jaccard, rheology proximity) and predicts **pH** (similarity-weighted
   mean) and **viscosity** (similarity-weighted geometric mean) from their *known* values.
3. Produces a verdict for **centrifuge**, **heat shock**, and **accelerated (40 C)** by combining
   the neighbours' known pass/fail rate with formulation rules — e.g. high oil with lean
   emulsifier ⇒ separation risk; high butter/wax ⇒ recrystallisation on cycling; no chelator
   or antioxidant with an oil phase ⇒ accelerated-ageing risk; predicted pH outside the
   preservative window ⇒ preservation risk; electrolyte-sensitive thickener + ionic salts ⇒
   viscosity-collapse watch.
4. Returns predicted ranges, per-test reasons, an overall call, a confidence level, and the
   evidence formulas — clearly labelled as a prediction, not a guarantee. The rules are at the
   top of `app/predict.py`; regulatory logic and the market list are in `app/regulatory.py`.

## How the formula architect works

The generator in **`app/architect.py`** is a constructive expert system, not a lookup and not
generative AI. For each system type (O/W, gel-cream, aqueous, surfactant, anhydrous) it holds
a **skeleton** of functional roles — water, chelator, humectant, emulsifier, co-emulsifier,
emollients, antioxidant, actives, preservative, pH adjuster — each with a phase and a standard
use-level range. To build a formula it:
1. Filters the raw-material library by your **free-from** rules.
2. For every role, finds matching materials (by category/functions/INCI), **scores** them
   (prefers materials with defined use levels, and — when you ask — higher natural origin or
   lower cost), and picks the best one(s).
3. For **actives**, it matches your **claims** (and skin type) to each material's active
   profile and doses within the recommended range.
4. Chooses each level inside the role's range, **clamped to that material's own min/max**, then
   **balances water to 100%** (or normalises an anhydrous stick).
5. Records a rationale per ingredient and surfaces **warnings** (e.g. a required role with no
   candidate, or an oil phase with no antioxidant available).

Because it composes from roles rather than copying a stored formula, it can produce formulas
that aren't in your library — but it only ever uses **real ingredients at standard levels**, so
the output is a credible starting point. It is explicitly a draft to review and bench-test.

---

## Project structure

```
formulabase/
├─ run.sh                  # one-command setup + launch (macOS/Linux)
├─ requirements.txt
├─ app/
│  ├─ main.py              # FastAPI app: mounts /api + serves the web UI
│  ├─ database.py          # SQLite engine/session
│  ├─ models.py            # ORM models (schema)
│  ├─ recommend.py         # the recommendation engine (weights/synonyms/rules here)
│  ├─ importer.py          # CSV import pipeline (validation + upserts)
│  ├─ api.py               # all JSON endpoints
│  └─ seed.py              # reset + load demo data
├─ web/                    # single-page UI (index.html, app.js, styles.css)
└─ data/
   ├─ demo/                # realistic example dataset (filled CSVs)
   ├─ templates/           # blank header-only CSVs for your data
   └─ formulabase.db       # created on first run
```

## API (for scripting / integration)

`GET /api/stats` · `GET /api/meta` · `GET /api/formulas` (filters: `q, product_type,
system_type, status, claim, tag, sort`) · `GET /api/formulas/{id}` · `GET /api/raw-materials`
· `GET /api/raw-materials/{id}` · `GET /api/actives` · `POST /api/recommend` (JSON brief) ·
`POST /api/import/{entity}` (multipart CSV) · `GET|POST /api/projects` ·
`GET|PATCH|DELETE /api/projects/{id}` · `POST /api/projects/{id}/items` ·
`PATCH|DELETE /api/projects/{id}/items/{item_id}` · `POST /api/designs` ·
`PATCH|DELETE /api/formulas/{id}` · `POST /api/formulas/{id}/ingredients` ·
`PATCH|DELETE /api/formulas/{id}/ingredients/{ing_id}` · `POST /api/predict/stability` ·
`POST /api/regulatory/evaluate`. Interactive docs at `/docs`.

## Notes & scope

- **Modeling.** Structural relationships (formula → phase → ingredient → raw material,
  raw material → supplier, active profile → raw material) use real foreign keys.
  Multi-valued descriptive fields (claims, tags, skin types, functions) are stored as JSON
  arrays for MVP simplicity; the recommendation logic treats them as sets. A full
  version-history table and multi-tenant auth/RBAC are part of the broader blueprint and are
  intentionally out of this single-lab MVP.
- **Compliance/substantiation flags are decision aids,** generated from rule tables — they do
  not assert regulatory compliance.
- **Scale.** Filtering/scoring runs in Python over the candidate set, which is ideal for an
  internal library (hundreds–low thousands of formulas). At larger scale this moves into
  indexed SQL / a search service as described in the blueprint.
```

## Formulation intelligence (what the architect knows)

The generator is rule-based and library-grounded — it only ever uses your own raw materials, and explains every pick. Built-in chemistry:

- **pH engine** — intersects the pH windows of every active and preservative chosen (niacinamide 5–7, pure vitamin C ≤3.6, AHAs 3.5–4.5, retinoids 5–6.5, organic-acid preservatives ≤5.4, …) with the product default, writes the target window onto the design, and warns on true conflicts. Vitamin-C derivatives are recognised as such.
- **Incompatibility rules** — avobenzone + octinoxate photoinstability, retinoid + strong acids, cationic vs anionic, pure vitamin C + niacinamide pH tension.
- **Electrolyte awareness** — antiperspirant salts (and other strong electrolytes) automatically exclude carbomer/acrylate-class rheology and pick tolerant thickeners.
- **Sunscreen engine** — market-aware palettes and caps (EU Annex VI / US OTC monograph / Global intersection), molecule-level dedupe, avobenzone auto-stabilisation, water-resistance film former, mineral-only mode, and SPF-target dosing that spends a practical ≤32% filter budget on the most efficient filters while keeping UVA-PF ≥ ⅓ SPF.
- **In-silico SPF / UVA-PF estimate** — indicative only (±30%+). Use the BASF Sunscreen Simulator for a spectral estimate; label claims require ISO 24444 / ISO 24443 testing.
- **Manufacturing method** — auto-written per system (phase temperatures, homogenisation, cool-down additions <40 °C, pH adjustment step) and saved onto the design's phases.
- **3-variant compare** — one brief, three strategies (EU / US / Mineral for sunscreens; Balanced / Max-natural / Lean-cost otherwise), side by side with estimates and watch-outs.

Everything it outputs is a starting point for the bench, not a result.

## v3 — performance build
The raw-materials screen used to run one database query per ingredient (2,600+ queries per page) and ship the whole library to the browser on every keystroke. v3 fixes this properly:
- Paginated, server-filtered `/api/raw-materials` (100 rows per page, `q`/`category`/`actives_only` on the server)
- One-shot actives lookup instead of per-row queries; in-process library cache shared with the formula architect
- SQLite WAL mode + tuned pragmas; gzip on large JSON responses
- The UI swaps to a loading state instantly on navigation, and the materials table loads in pages with a "Load more" button
- `start.bat` — double-click to launch the server and open the browser (Windows)

Measured on the reference machine: materials page 0.62 s / 900 KB → 0.12 s / 39 KB (≈10 ms once warm); 3-variant architect compare ≈0.2 s.

Updating from v2: extract v3 to a new folder, copy your old `data` folder into it (keeps your imported library and saved formulas), then run `start.bat`.
