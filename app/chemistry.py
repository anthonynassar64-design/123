"""Formulation chemistry knowledge — pH windows, incompatibilities, electrolytes.

Encodes widely published formulation guidance as explicit, explainable rules.
Indicative engineering guidance, not a substitute for bench work.
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from app.recommend import _norm

# (inci keyword, lo, hi, note) — pH window where the material is effective/stable
# NOTE: order matters — derivative keywords must precede their parent (e.g. ethyl ascorbic before ascorbic acid)
ACTIVE_PH_WINDOWS = [
    ("ethyl ascorbic", 4.0, 6.5, "stabilised vitamin C derivative, mildly acidic"),
    ("sodium ascorbyl phosphate", 6.0, 7.5, "SAP is stable near neutral"),
    ("magnesium ascorbyl phosphate", 6.0, 7.5, "MAP is stable near neutral"),
    ("ascorbyl glucoside", 5.0, 7.0, "vitamin C derivative, mildly acidic to neutral"),
    ("ascorbyl tetraisopalmitate", 4.0, 7.0, "oil-soluble vitamin C derivative, broad pH"),
    ("ascorbyl", 5.0, 7.0, "vitamin C derivative"),
    ("ascorbic acid", 3.0, 3.6, "pure vitamin C needs acidic pH (≤3.6) to penetrate and stay reduced"),
    ("niacinamide", 5.0, 7.0, "below ~pH 5 niacinamide slowly hydrolyses to nicotinic acid (flushing)"),
    ("glycolic acid", 3.5, 4.5, "AHA needs acidic pH for free-acid efficacy"),
    ("lactic acid", 3.5, 4.8, "AHA needs acidic pH for free-acid efficacy"),
    ("mandelic acid", 3.5, 4.5, "AHA needs acidic pH"),
    ("salicylic acid", 3.0, 4.0, "BHA effective at low pH; solubility is the constraint"),
    ("gluconolactone", 3.5, 5.5, "PHA, mildly acidic"),
    ("retinol", 5.0, 6.5, "retinoids degrade fast at acidic pH"),
    ("retinal", 5.0, 6.5, "retinoids degrade fast at acidic pH"),
    ("retinyl", 5.0, 6.5, "retinoid ester, keep mid pH"),
    ("bakuchiol", 4.5, 7.0, "retinol alternative, broad"),
    ("peptide", 4.0, 7.0, "peptides hydrolyse at pH extremes"),
    ("azelaic", 4.5, 5.5, "azelaic derivatives work mildly acidic"),
    ("arbutin", 4.0, 6.5, "below 4 arbutin can release hydroquinone"),
    ("tranexamic acid", 4.0, 6.5, "stable mildly acidic"),
    ("phenylbenzimidazole sulfonic acid", 6.0, 7.5, "PBSA must be neutralised (TEA/NaOH) to dissolve"),
    ("zinc oxide", 6.0, 8.0, "ZnO buffers the system to neutral/alkaline and fights acidic targets"),
]

# preservation systems and the pH ceiling where they still work
PRESERVATIVE_PH_WINDOWS = [
    ("benzoate", 3.0, 5.4, "organic-acid preservation needs pH ≤ ~5.4"),
    ("benzoic acid", 3.0, 5.4, "organic acid, needs acidic pH"),
    ("sorbate", 3.0, 5.4, "organic acid, needs acidic pH"),
    ("sorbic acid", 3.0, 5.4, "organic acid, needs acidic pH"),
    ("anisate", 3.0, 5.5, "organic acid type"),
    ("levulinate", 3.5, 5.5, "organic acid type"),
    ("dehydroacetic", 3.0, 6.0, "works up to ~pH 6"),
    ("phenoxyethanol", 3.0, 9.0, "broad pH tolerance"),
    ("benzyl alcohol", 3.0, 7.0, "broad, slightly reduced above 7"),
    ("chlorphenesin", 3.0, 8.0, "broad"),
    ("ethylhexylglycerin", 3.0, 12.0, "booster, pH independent"),
    ("caprylyl glycol", 3.0, 12.0, "multifunctional, pH independent"),
    ("glyceryl caprylate", 3.0, 8.0, "multifunctional"),
]

DEFAULT_PH = {
    "leaveon": (4.7, 5.5),
    "cleanser": (4.5, 6.0),
    "sunscreen": (5.0, 7.0),
}

# strong electrolyte sources that crash carbomer/acrylate rheology
ELECTROLYTE_KEYWORDS = [
    "chlorohydrate", "aluminum zirconium", "aluminium zirconium", "sesquichlorohydrate",
    "aluminum chloride", "potassium alum", "aluminum potassium sulfate",
    "sodium chloride", "magnesium sulfate", "magnesium chloride", "calcium chloride",
    "sodium pca", "zinc oxide",
]
ELECTROLYTE_SENSITIVE_THICKENER_KEYWORDS = [
    "carbomer", "carbopol", "acrylates/c10-30", "acrylates crosspolymer", "polyacrylate",
    "sodium polyacrylate", "acryloyldimethyl taurate", "acryloyldimethyltaurate", "polyacrylamide",
]

CATIONIC_KEYWORDS = ["behentrimonium", "cetrimonium", "polyquaternium", "guar hydroxypropyltrimonium"]
ANIONIC_KEYWORDS = ["sodium lauryl sulfate", "sodium laureth sulfate", "sulfosuccinate", "sarcosinate", "carbomer"]

# explicit pairwise incompatibilities (keyword_a, keyword_b, note, exclude_keywords_for_a)
INCOMPATIBLE_PAIRS = [
    ("butyl methoxydibenzoylmethane", "ethylhexyl methoxycinnamate",
     "avobenzone is photo-destabilised by octinoxate — do not combine", []),
    ("retin", "glycolic acid", "retinoids + strong AHA in one formula: irritation and clashing pH windows", []),
    ("retin", "lactic acid", "retinoids + strong AHA in one formula: irritation and clashing pH windows", []),
    ("retin", "salicylic acid", "retinoid + BHA in one formula: irritation and clashing pH windows", []),
    ("ascorbic acid", "niacinamide",
     "pure vitamin C needs pH ≤3.6 while niacinamide prefers ≥5 — use a vitamin C derivative instead",
     ["ethyl", "ascorbyl", "phosphate", "glucoside", "palmit"]),
    ("copper tripeptide", "ascorbic", "copper peptides are oxidised/inactivated by direct vitamin C — separate them (e.g. AM/PM)", []),
    ("copper tripeptide", "glycolic acid", "copper peptides are destabilised by strong acids — keep them apart", []),
    ("copper tripeptide", "retin", "copper peptides and retinoids are usually separated to avoid mutual destabilisation", []),
    ("benzoyl peroxide", "retin", "benzoyl peroxide oxidises retinol — do not combine in one product", []),
    ("benzoyl peroxide", "ascorbic", "benzoyl peroxide oxidises vitamin C — keep them in separate products", []),
    ("benzoyl peroxide", "tripeptide", "benzoyl peroxide oxidises peptides — do not combine", []),
]

# Positive pairings worth surfacing to the formulator.
SYNERGIES = [
    (["ascorbic"], ["tocopher"],
     "Vitamin C + vitamin E regenerate each other — a classic antioxidant duo (add ferulic acid to stabilise it further)"),
    (["ferulic"], ["ascorbic", "tocopher"],
     "Ferulic acid stabilises a vitamin C/E system and broadens UV-induced free-radical protection"),
    (["niacinamide"], ["zinc"],
     "Niacinamide + zinc complement each other for oil control and blemish-prone skin"),
    (["retin", "retinol", "retinal"], ["bakuchiol"],
     "Retinol + bakuchiol can be paired so bakuchiol buffers some retinoid irritation"),
    (["retin", "retinol", "retinal"], ["peptide"],
     "Retinoid + peptides is a common anti-ageing pairing (introduce gradually for tolerance)"),
    (["ceramide"], ["cholesterol"],
     "Ceramides + cholesterol (+ a fatty acid) rebuild the barrier best near a 3:1:1 lipid ratio"),
    (["hyaluron"], ["glycerin"],
     "Hyaluronic acid + glycerin layer humectants of different sizes for multi-depth hydration"),
    (["caffeine"], ["niacinamide"],
     "Caffeine + niacinamide is a common pairing for puffiness and tone in eye/under-eye products"),
    (["panthenol"], ["allantoin", "bisabolol", "centella"],
     "Panthenol with allantoin/bisabolol/centella reinforces a soothing, barrier-supporting story"),
]


def is_electrolyte_source(inci: str) -> bool:
    n = _norm(inci or "")
    return any(k in n for k in ELECTROLYTE_KEYWORDS)


def is_electrolyte_sensitive_thickener(inci: str, category: str = "", flagged: bool = False) -> bool:
    if flagged:
        return True
    n = _norm((inci or "") + " " + (category or ""))
    return any(k in n for k in ELECTROLYTE_SENSITIVE_THICKENER_KEYWORDS)


def compute_ph_window(inci_list: List[str], product_kind: str = "leaveon"):
    """Intersect the pH windows of everything in the formula with the product default.
    Returns (lo, hi, notes, conflicts). lo/hi are None when the windows don't overlap."""
    d_lo, d_hi = DEFAULT_PH.get(product_kind, DEFAULT_PH["leaveon"])
    constraints: List[tuple] = []
    notes: List[str] = []
    for inci in inci_list:
        n = _norm(inci or "")
        for kw, wlo, whi, note in ACTIVE_PH_WINDOWS + PRESERVATIVE_PH_WINDOWS:
            if kw in n:
                constraints.append((wlo, whi, inci))
                notes.append(f"{inci}: pH {wlo}–{whi} ({note})")
                break
    conflicts: List[str] = []
    if not constraints:
        # nothing in the formula demands a pH — fall back to the product-type default
        return round(d_lo, 1), round(d_hi, 1), notes, conflicts
    # 1) intersect the *ingredient* windows — these are hard requirements
    cur_lo, cur_hi = constraints[0][0], constraints[0][1]
    for wlo, whi, name in constraints[1:]:
        new_lo, new_hi = max(cur_lo, wlo), min(cur_hi, whi)
        if new_lo > new_hi:
            conflicts.append(f"“{name}” needs pH {wlo}–{whi}, which doesn't overlap the rest ({cur_lo:.1f}–{cur_hi:.1f})")
            continue  # keep going so we report every clash
        cur_lo, cur_hi = new_lo, new_hi
    if conflicts:
        return None, None, notes, conflicts
    # 2) the product-type default is a soft prior: narrow to it when compatible,
    #    otherwise the ingredients win and we just note the unusual range
    s_lo, s_hi = max(cur_lo, d_lo), min(cur_hi, d_hi)
    if s_lo <= s_hi:
        cur_lo, cur_hi = s_lo, s_hi
    else:
        side = "below" if cur_hi < d_lo else "above"
        notes.append(f"Target sits {side} the typical {product_kind} range ({d_lo}–{d_hi}) — driven by the actives; acceptable, but confirm skin tolerance.")
    return round(cur_lo, 1), round(cur_hi, 1), notes, conflicts


def incompatibility_warnings(inci_list: List[str]) -> List[str]:
    norm = [( _norm(x or ""), x) for x in inci_list]
    out: List[str] = []
    for a_kw, b_kw, note, a_excl in INCOMPATIBLE_PAIRS:
        a_hit = next((orig for n, orig in norm if a_kw in n and not any(e in n for e in a_excl)), None)
        b_hit = next((orig for n, orig in norm if b_kw in n), None)
        if a_hit and b_hit:
            out.append(f"{a_hit} + {b_hit}: {note}.")
    cat = next((orig for n, orig in norm if any(k in n for k in CATIONIC_KEYWORDS)), None)
    ani = next((orig for n, orig in norm if any(k in n for k in ANIONIC_KEYWORDS)), None)
    if cat and ani:
        out.append(f"{cat} (cationic) + {ani} (anionic) can complex/precipitate — keep charges consistent.")
    return out


def synergy_notes(inci_list: List[str]) -> List[str]:
    """Positive pairings present in the formula (returned as plain guidance, not warnings)."""
    norm = [_norm(x or "") for x in inci_list]
    out: List[str] = []
    for a_kws, b_kws, note in SYNERGIES:
        if any(any(a in n for n in norm) for a in a_kws) and any(any(b in n for n in norm) for b in b_kws):
            out.append(note)
    return out
