"""Formulation knowledge: the ingredient *properties* and selection logic that turn
the architect from a role-filler into something a formulator trusts.

Everything here is keyed on INCI substrings (lower-cased) and uses standard literature
values (Griffin HLB, required-HLB tables, emollient spreading values, preservative
spectra). Anything not in a table falls back to a class-based estimate so the engine
never breaks on an unknown raw material — it just reasons a little more coarsely and
says so. None of this asserts a finished, safe product: it is a decision aid, and the
output is a starting point for the bench.
"""
from typing import List, Optional, Tuple, Callable
from app.recommend import _norm


# --------------------------------------------------------------------------- #
# 1. HLB — matching the emulsifier system to the oil phase                     #
# --------------------------------------------------------------------------- #
# Griffin HLB of common O/W and W/O emulsifiers (literature values).
EMULSIFIER_HLB = {
    # high-HLB O/W
    "polysorbate 20": 16.7, "polysorbate 21": 13.3, "polysorbate 40": 15.6,
    "polysorbate 60": 14.9, "polysorbate 65": 10.5, "polysorbate 80": 15.0, "polysorbate 85": 11.0,
    "peg-100 stearate": 18.8, "peg-40 stearate": 16.9, "peg-40 hydrogenated castor oil": 13.0,
    "peg-7 glyceryl cocoate": 10.0, "peg-20 methyl glucose sesquistearate": 15.0,
    "ceteareth-20": 15.7, "ceteareth-25": 16.0, "ceteareth-12": 12.9, "ceteareth-6": 10.3,
    "ceteth-20": 15.7, "ceteth-10": 12.9, "steareth-20": 15.3, "steareth-21": 15.5,
    "steareth-10": 12.4, "steareth-2": 4.9, "oleth-20": 15.3, "oleth-10": 12.4, "oleth-2": 4.9,
    "laureth-23": 16.9, "laureth-4": 9.7,
    "potassium cetyl phosphate": 12.0, "cetyl phosphate": 12.0,
    "sodium stearoyl glutamate": 14.0, "sodium cetearyl sulfate": 14.0, "sodium lauryl sulfate": 40.0,
    "cetearyl glucoside": 11.0, "coco-glucoside": 11.5, "lauryl glucoside": 11.5,
    "arachidyl glucoside": 11.0, "decyl glucoside": 11.5, "myristyl glucoside": 11.0,
    "glyceryl stearate citrate": 10.0, "sucrose stearate": 15.0, "sucrose laurate": 15.0,
    "polyglyceryl-10 laurate": 15.0, "polyglyceryl-10 stearate": 12.0, "polyglyceryl-4 caprate": 13.5,
    "polyglyceryl-6 stearate": 11.0, "polyglyceryl-3 methylglucose distearate": 12.0,
    "hydrogenated lecithin": 7.0,
    # low-HLB (oil-phase / W/O / co-emulsifiers)
    "glyceryl stearate": 3.8, "glyceryl oleate": 3.3, "glyceryl laurate": 5.2,
    "sorbitan stearate": 4.7, "sorbitan oleate": 4.3, "sorbitan laurate": 8.6,
    "sorbitan palmitate": 6.7, "sorbitan isostearate": 4.6, "sorbitan sesquioleate": 3.7,
    "sorbitan olivate": 4.7, "sorbitan trioleate": 1.8,
    "lecithin": 4.0, "cetyl peg/ppg-10/1 dimethicone": 5.0, "peg-10 dimethicone": 5.0,
    "lauryl peg-9 polydimethylsiloxyethyl dimethicone": 4.5,
    "polyglyceryl-3 polyricinoleate": 1.5, "pgpr": 1.5,
    "polyglyceryl-2 dipolyhydroxystearate": 5.0, "polyglyceryl-4 isostearate": 5.0,
    "polyglyceryl-3 diisostearate": 4.0, "polyglyceryl-6 polyricinoleate": 3.0,
    "methyl glucose dioleate": 5.0, "methyl glucose sesquistearate": 6.6,
    "glyceryl stearate se": 11.0,  # self-emulsifying (anionic-boosted) acts high
    "cetearyl olivate": 5.0, "sorbitan stearate (and) sucrose cocoate": 6.0,
}

# Required HLB to emulsify a given oil O/W (standard tables; rounded).
REQUIRED_HLB = {
    "caprylic/capric triglyceride": 5.0, "coco-caprylate": 6.0, "coco-caprylate/caprate": 6.0,
    "dicaprylyl carbonate": 6.0, "dicaprylyl ether": 6.0,
    "isopropyl myristate": 11.5, "isopropyl palmitate": 11.5, "isopropyl isostearate": 11.5,
    "isononyl isononanoate": 11.0, "ethylhexyl palmitate": 11.0, "ethylhexyl stearate": 11.0,
    "cetearyl ethylhexanoate": 11.0, "cetyl ethylhexanoate": 11.0, "triethylhexanoin": 11.0,
    "c12-15 alkyl benzoate": 13.0, "alkyl benzoate": 13.0,
    "mineral oil": 10.5, "paraffinum liquidum": 10.5, "petrolatum": 7.5, "petroleum": 7.5,
    "squalane": 12.0, "squalene": 12.0, "isohexadecane": 11.5, "isododecane": 11.5, "hydrogenated polyisobutene": 11.0,
    "dimethicone": 5.0, "cyclopentasiloxane": 7.5, "cyclohexasiloxane": 7.5, "phenyl trimethicone": 7.0,
    "cetyl alcohol": 15.0, "stearyl alcohol": 15.5, "cetearyl alcohol": 15.3, "behenyl alcohol": 15.5,
    "shea butter": 8.0, "butyrospermum": 8.0, "cocoa butter": 6.0, "theobroma": 6.0,
    "mango butter": 8.0, "mangifera": 8.0, "cupuacu": 7.0,
    "jojoba": 6.5, "simmondsia": 6.5, "olive oil": 7.0, "olea europaea": 7.0,
    "sunflower": 7.0, "helianthus": 7.0, "argan": 7.0, "argania": 7.0, "avocado": 7.5, "persea": 7.5,
    "sweet almond": 7.0, "prunus amygdalus": 7.0, "grape seed": 7.0, "vitis vinifera": 7.0,
    "coconut oil": 8.0, "cocos nucifera": 8.0, "castor oil": 14.0, "ricinus": 14.0,
    "rosehip": 7.0, "rosa": 7.0, "marula": 7.0, "sclerocarya": 7.0, "macadamia": 7.0,
    "beeswax": 9.0, "cera alba": 9.0, "candelilla": 14.5, "carnauba": 12.0,
    "lanolin": 10.0, "stearic acid": 15.0, "palmitic acid": 15.0, "myristic acid": 16.0,
    "ozokerite": 8.0, "microcrystalline wax": 9.5, "cera microcristallina": 9.5,
}


def hlb_of(inci: str) -> Optional[float]:
    n = _norm(inci)
    for kw, v in EMULSIFIER_HLB.items():
        if kw in n:
            return v
    # fall back by class so unknown emulsifiers still get a sensible value
    if any(k in n for k in ["glucoside", "phosphate", "glutamate", "sucrose", "-eth-", "eth-2", "peg-",
                            "polyglyceryl-10", "polyglyceryl-6", "sodium "]):
        return 12.0
    if any(k in n for k in ["pgpr", "polyricinoleate", "dipolyhydroxystearate", "dimethicone",
                            "sorbitan oleate", "sorbitan stearate", "sorbitan isostearate", "lecithin",
                            "glyceryl oleate", "glyceryl stearate"]):
        return 4.5
    return None


def required_hlb_of(inci: str) -> float:
    n = _norm(inci)
    for kw, v in REQUIRED_HLB.items():
        if kw in n:
            return v
    # class fallbacks
    if any(k in n for k in ["alcohol"]) and any(k in n for k in ["cetyl", "stearyl", "cetearyl", "behenyl"]):
        return 15.0
    if "acid" in n and any(k in n for k in ["stearic", "palmitic", "myristic", "lauric"]):
        return 15.0
    if any(k in n for k in ["wax", "cera"]):
        return 9.5
    if any(k in n for k in ["dimethicone", "siloxane", "silicone"]):
        return 6.0
    if any(k in n for k in ["butter", "butyrospermum", "mangifera", "theobroma"]):
        return 7.5
    if any(k in n for k in ["benzoate"]):
        return 13.0
    if any(k in n for k in ["mineral", "paraffinum", "squalane", "isohexadecane", "isododecane",
                            "polyisobutene", "hydrocarbon"]):
        return 11.0
    if any(k in n for k in ["caprylic/capric", "triglyceride", "carbonate"]):
        return 5.5
    if any(k in n for k in ["myristate", "palmitate", "stearate", "isononanoate", "ethylhexanoate",
                            "laurate", "ester", "caprylate"]):
        return 11.0
    if "oil" in n or any(k in n for k in ["seed", "fruit", "kernel"]):
        return 7.0  # vegetable oils cluster around 7
    return 9.0  # neutral default


def required_hlb_of_oil_phase(oil_pairs: List[Tuple[str, float]]) -> Optional[float]:
    """oil_pairs = [(inci, pct), ...] for everything in the oil phase that needs
    emulsifying. Returns the weighted-average required HLB."""
    tot = sum(p for _, p in oil_pairs if p)
    if tot <= 0:
        return None
    return round(sum(required_hlb_of(i) * p for i, p in oil_pairs) / tot, 1)


def _emulsifier_score(v: dict, score: Callable) -> float:
    return score(v)


def pick_emulsifier_system(candidates: List[dict], required_hlb: float, oil_load: float,
                           score: Callable, prefer_pair: bool = True):
    """Pick an O/W emulsifier system that *matches* the oil phase's required HLB.

    Returns (picks, meta). picks = [{"v","pct","role","hlb","rationale"}].
    meta = {"required_hlb","achieved_hlb","note","warnings"}.
    """
    warnings: List[str] = []
    # tag every candidate with an HLB
    tagged = []
    for v in candidates:
        h = hlb_of(v["inci"])
        if h is None:
            h = 12.0  # assume O/W if we truly can't tell
            v = dict(v, _hlb_guessed=True)
        tagged.append((v, h))
    if not tagged:
        return [], {"required_hlb": required_hlb, "achieved_hlb": None,
                    "note": "No emulsifier found in the library.", "warnings":
                    ["No emulsifier available — the emulsion will not form. Add an O/W emulsifier to the library."]}

    total_emuls = round(max(3.0, min(7.0, 0.22 * oil_load)), 1) if oil_load else 4.5
    lows = sorted([t for t in tagged if t[1] < required_hlb], key=lambda t: -t[1])
    highs = sorted([t for t in tagged if t[1] >= required_hlb], key=lambda t: t[1])

    picks = []
    achieved = None
    if prefer_pair and lows and highs:
        # choose the pair that brackets the target, preferring well-scoring materials
        # and a non-extreme blend fraction
        best = None
        for (va, ha) in lows[:4]:
            for (vb, hb) in highs[:4]:
                if hb - ha < 1e-6:
                    continue
                frac_b = (required_hlb - ha) / (hb - ha)
                if not (0.05 <= frac_b <= 0.95):
                    penalty = 2.0
                else:
                    penalty = 0.0
                quality = score(va) + score(vb) - penalty * 50
                if best is None or quality > best[0]:
                    best = (quality, va, ha, vb, hb, frac_b)
        _, va, ha, vb, hb, frac_b = best
        pct_b = round(total_emuls * frac_b, 2)
        pct_a = round(total_emuls - pct_b, 2)
        achieved = round((pct_a * ha + pct_b * hb) / total_emuls, 1)
        picks.append({"v": va, "pct": pct_a, "role": "Emulsifier (low-HLB)", "hlb": ha,
                      "rationale": f"Low-HLB partner (HLB {ha}); with the high-HLB emulsifier this blends to "
                                   f"HLB ≈ {achieved} to match the oil phase's required HLB of {required_hlb}."})
        picks.append({"v": vb, "pct": pct_b, "role": "Emulsifier (high-HLB)", "hlb": hb,
                      "rationale": f"High-HLB partner (HLB {hb}); blend fraction set so the system lands at "
                                   f"HLB ≈ {achieved} (oil phase requires ≈ {required_hlb})."})
        note = (f"Emulsifier system HLB-matched to the oil phase: required ≈ {required_hlb}, "
                f"achieved ≈ {achieved} from a {pct_a}% + {pct_b}% blend. Total emulsifier {total_emuls}% "
                f"(~22% of the {oil_load:.0f}% oil load).")
    else:
        # single best emulsifier closest to target
        v, h = min(tagged, key=lambda t: (abs(t[1] - required_hlb), -score(t[0])))
        picks.append({"v": v, "pct": total_emuls, "role": "Emulsifier", "hlb": h,
                      "rationale": f"Closest single emulsifier (HLB {h}) to the oil phase's required HLB "
                                   f"of {required_hlb}. A second emulsifier on the other side of {required_hlb} "
                                   f"would let you dial the match exactly."})
        achieved = h
        note = (f"Single emulsifier (HLB {h}) vs required ≈ {required_hlb}. Pairing a low- and high-HLB "
                f"emulsifier around the target gives a more robust emulsion.")
        if abs(h - required_hlb) > 3:
            warnings.append(f"Only emulsifiers on one side of the required HLB ({required_hlb}) were available, "
                            f"so the match is approximate (using HLB {h}). Add an emulsifier near HLB {required_hlb} "
                            f"to the library for a stable match.")
    if any(p["v"].get("_hlb_guessed") for p in picks):
        warnings.append("An emulsifier's HLB wasn't in the knowledge base, so it was estimated — verify the HLB "
                        "from the supplier and re-check the blend ratio.")
    return picks, {"required_hlb": required_hlb, "achieved_hlb": achieved, "note": note, "warnings": warnings}


# --------------------------------------------------------------------------- #
# 2. Emollients — spreading cascade + polarity                                 #
# --------------------------------------------------------------------------- #
# Spreading value classes (sensory): fast/dry -> light -> medium -> rich/heavy.
_SPREAD = {
    "fast": ["cyclopentasiloxane", "cyclohexasiloxane", "isododecane", "dimethicone 1", "isohexadecane",
             "c13-16 isoparaffin", "dicaprylyl ether"],
    "light": ["c12-15 alkyl benzoate", "alkyl benzoate", "isopropyl myristate", "isopropyl palmitate",
              "dicaprylyl carbonate", "coco-caprylate", "isoamyl laurate", "isononyl isononanoate",
              "neopentanoate", "ethylhexyl pelargonate", "diethylhexyl carbonate", "propylheptyl caprylate"],
    "medium": ["caprylic/capric triglyceride", "ethylhexyl palmitate", "cetearyl ethylhexanoate",
               "ethylhexyl stearate", "triethylhexanoin", "dimethicone", "jojoba", "simmondsia",
               "ppg-3 benzyl ether ethylhexanoate", "squalane"],
    "rich": ["castor", "ricinus", "shea", "butyrospermum", "cocoa", "theobroma", "mango", "mangifera",
             "avocado", "persea", "olive", "olea", "lanolin", "petrolatum", "mineral oil", "paraffinum",
             "beeswax", "cera alba", "butter", "phytosteryl", "isostearyl isostearate"],
}
# polar emollients dissolve polar actives and most organic UV filters (and keep
# avobenzone from recrystallising); nonpolar (hydrocarbons/silicones) do not.
_POLAR_MARKERS = ["benzoate", "carbonate", "myristate", "palmitate", "stearate", "isononanoate",
                  "ethylhexanoate", "laurate", "caprylate", "triglyceride", "dicaprylyl carbonate",
                  "neopentanoate", "castor", "ricinus", "pelargonate", "succinate", "citrate", "adipate"]
_NONPOLAR_MARKERS = ["dimethicone", "siloxane", "isododecane", "isohexadecane", "mineral oil",
                     "paraffinum", "squalane", "isoparaffin", "polyisobutene", "petrolatum"]


def emollient_class(inci: str) -> str:
    n = _norm(inci)
    for cls in ("fast", "light", "medium", "rich"):
        if any(kw in n for kw in _SPREAD[cls]):
            return cls
    if "oil" in n or any(k in n for k in ["seed", "kernel", "fruit"]):
        return "rich"
    if "ester" in n:
        return "light"
    return "medium"


def is_polar_emollient(inci: str) -> bool:
    n = _norm(inci)
    if any(k in n for k in _NONPOLAR_MARKERS):
        return False
    return any(k in n for k in _POLAR_MARKERS)


def pick_emollient_cascade(candidates: List[dict], target_oil: float, score: Callable,
                           need_solvent: bool = False):
    """Build an emollient blend across spreading classes (light->medium->rich) so the
    skin-feel is designed rather than random, ensuring at least one polar/solvent
    emollient when actives or UV filters need carrying.

    Returns (picks, meta). picks = [{"v","pct","role","rationale"}].
    """
    if not candidates:
        return [], {"note": "No emollient found in the library.", "warnings": []}
    by_class = {"fast": [], "light": [], "medium": [], "rich": []}
    for v in candidates:
        by_class[emollient_class(v["inci"])].append(v)
    for cls in by_class:
        by_class[cls].sort(key=lambda v: -score(v))

    # desired cascade depends on how much oil we're carrying
    if target_oil <= 6:
        plan = ["light", "medium"]
    elif target_oil <= 14:
        plan = ["light", "medium", "rich"]
    else:
        plan = ["light", "medium", "medium", "rich"]

    chosen = []
    used_ids = set()

    def take(cls):
        for v in by_class.get(cls, []):
            if v["id"] not in used_ids:
                used_ids.add(v["id"]); return v
        return None

    for cls in plan:
        v = take(cls) or take("medium") or take("light") or take("rich")
        if v:
            chosen.append((v, cls))

    # guarantee a polar/solvent emollient if actives/filters must dissolve
    if need_solvent and not any(is_polar_emollient(v["inci"]) for v, _ in chosen):
        polar = next((v for v in candidates if v["id"] not in used_ids and is_polar_emollient(v["inci"])), None)
        if polar:
            used_ids.add(polar["id"]); chosen.append((polar, "light"))

    if not chosen:
        return [], {"note": "No emollient selected.", "warnings": []}

    # distribute the oil load: lighter esters carry more of the % for slip; rich less
    weight = {"fast": 1.0, "light": 1.4, "medium": 1.2, "rich": 0.8}
    wsum = sum(weight[c] for _, c in chosen)
    picks = []
    label = {"fast": "dry-touch", "light": "light/quick-spreading", "medium": "cushiony", "rich": "rich/occlusive"}
    for v, cls in chosen:
        pct = round(max(1.0, target_oil * weight[cls] / wsum), 2)
        polar = is_polar_emollient(v["inci"])
        why = (f"{label[cls].capitalize()} emollient — placed in the spreading cascade for balanced skin-feel"
               + ("; polar, so it also helps solubilise the actives/UV filters." if polar and need_solvent else "."))
        picks.append({"v": v, "pct": pct, "role": "Emollient", "rationale": why, "_class": cls})
    classes = ", ".join(dict.fromkeys(c for _, c in chosen))
    meta = {"note": f"Emollient cascade ({classes}) for a designed skin-feel.", "warnings": []}
    if need_solvent and not any(is_polar_emollient(v["inci"]) for v, _ in chosen):
        meta["warnings"].append("No polar emollient available to solubilise the actives/UV filters — organic "
                                "filters or vitamin-C esters may crystallise. Add a polar ester (e.g. C12-15 "
                                "alkyl benzoate, dicaprylyl carbonate) to the library.")
    return picks, meta


# --------------------------------------------------------------------------- #
# 3. Preservation — broad-spectrum, pH-aware, hurdle-conscious                 #
# --------------------------------------------------------------------------- #
# covers: which organisms each component meaningfully controls.
# kind: 'active' (true preservative), 'booster' (multifunctional/aids), 'diol'
# (glycol that contributes via low water activity at higher %).
PRESERVATIVES = [
    {"kw": "phenoxyethanol", "covers": {"bacteria", "yeast"}, "ph_max": None, "dose": (0.7, 1.0),
     "kind": "active", "natural": False, "note": "broad vs bacteria/yeast, weak vs mould — pair with a mould-active"},
    {"kw": "benzyl alcohol", "covers": {"bacteria", "yeast", "mould"}, "ph_max": None, "dose": (0.5, 1.0),
     "kind": "active", "natural": True, "note": "nature-identical broad-spectrum; often blended with organic acids"},
    {"kw": "ethylhexylglycerin", "covers": {"bacteria"}, "ph_max": None, "dose": (0.3, 0.5),
     "kind": "booster", "natural": False, "note": "deodorant-active booster; lifts the main preservative"},
    {"kw": "caprylyl glycol", "covers": {"bacteria", "yeast"}, "ph_max": None, "dose": (0.3, 0.6),
     "kind": "booster", "natural": True, "note": "multifunctional humectant/booster"},
    {"kw": "glyceryl caprylate", "covers": {"yeast", "mould"}, "ph_max": None, "dose": (0.3, 0.8),
     "kind": "booster", "natural": True, "note": "monolaurin-type, supports anti-fungal coverage"},
    {"kw": "glyceryl undecylenate", "covers": {"mould", "yeast"}, "ph_max": None, "dose": (0.3, 0.8),
     "kind": "booster", "natural": True},
    {"kw": "dehydroacetic acid", "covers": {"mould", "yeast"}, "ph_max": 6.0, "dose": (0.3, 0.6),
     "kind": "active", "natural": False, "note": "good vs mould; works below pH 6"},
    {"kw": "sodium dehydroacetate", "covers": {"mould", "yeast"}, "ph_max": 6.0, "dose": (0.3, 0.6),
     "kind": "active", "natural": False},
    {"kw": "potassium sorbate", "covers": {"mould", "yeast"}, "ph_max": 5.5, "dose": (0.2, 0.4),
     "kind": "active", "natural": True, "note": "anti-fungal; only active in its acid form below ~pH 5.5"},
    {"kw": "sorbic acid", "covers": {"mould", "yeast"}, "ph_max": 5.5, "dose": (0.1, 0.2), "kind": "active", "natural": True},
    {"kw": "sodium benzoate", "covers": {"bacteria", "yeast"}, "ph_max": 5.0, "dose": (0.2, 0.5),
     "kind": "active", "natural": True, "note": "needs pH < 5 to work"},
    {"kw": "benzoic acid", "covers": {"bacteria", "yeast"}, "ph_max": 5.0, "dose": (0.1, 0.2), "kind": "active", "natural": True},
    {"kw": "sodium anisate", "covers": {"mould", "yeast"}, "ph_max": 5.0, "dose": (0.3, 0.6), "kind": "active", "natural": True},
    {"kw": "anisic acid", "covers": {"mould", "yeast"}, "ph_max": 5.0, "dose": (0.2, 0.4), "kind": "active", "natural": True},
    {"kw": "sodium levulinate", "covers": {"bacteria"}, "ph_max": 5.5, "dose": (0.3, 0.8), "kind": "active", "natural": True},
    {"kw": "levulinic acid", "covers": {"bacteria"}, "ph_max": 5.5, "dose": (0.2, 0.5), "kind": "active", "natural": True},
    {"kw": "chlorphenesin", "covers": {"bacteria", "mould", "yeast"}, "ph_max": None, "dose": (0.2, 0.3), "kind": "active", "natural": False},
    {"kw": "iodopropynyl butylcarbamate", "covers": {"mould", "yeast"}, "ph_max": None, "dose": (0.05, 0.1), "kind": "active", "natural": False},
    {"kw": "pentylene glycol", "covers": {"bacteria"}, "ph_max": None, "dose": (3.0, 5.0), "kind": "diol", "natural": True,
     "note": "multifunctional diol; at 3-5% lowers water activity to support preservation"},
    {"kw": "1,2-hexanediol", "covers": {"bacteria", "yeast"}, "ph_max": None, "dose": (0.5, 1.0), "kind": "diol", "natural": False},
    {"kw": "propanediol", "covers": set(), "ph_max": None, "dose": (3.0, 5.0), "kind": "diol", "natural": True},
    {"kw": "p-anisic", "covers": {"mould", "yeast"}, "ph_max": 5.0, "dose": (0.3, 0.6), "kind": "active", "natural": True},
]


def classify_preservative(inci: str) -> Optional[dict]:
    n = _norm(inci)
    for p in PRESERVATIVES:
        if p["kw"] in n:
            return p
    return None


def build_preservation(candidates: List[dict], ph_hi: Optional[float], score: Callable,
                       prefer_natural: bool = False):
    """Assemble a broad-spectrum system (bacteria + mould/yeast), respecting each
    component's pH ceiling and using the chelator/low-water-activity hurdle in the
    rationale. Returns (picks, meta)."""
    warnings: List[str] = []
    tagged = []
    for v in candidates:
        p = classify_preservative(v["inci"])
        if p:
            tagged.append((v, p))
    if not tagged:
        return [], {"note": "No recognised preservative in the library.",
                    "warnings": ["No preservative found — any water-containing product MUST be preserved. "
                                 "Add a broad-spectrum preservative to the library."], "covers": set()}

    ph = ph_hi if ph_hi is not None else 5.5

    def effective(p) -> bool:
        return p["ph_max"] is None or ph <= p["ph_max"] + 0.01

    def gives(p):
        return p["covers"] if effective(p) else set()

    # rank: prefer effective-at-pH, then 'active' over booster/diol, then natural pref, then score
    def rank(t):
        v, p = t
        return (
            0 if effective(p) else 1,
            {"active": 0, "diol": 1, "booster": 2}[p["kind"]],
            0 if (prefer_natural and p["natural"]) else 1,
            -score(v),
        )

    tagged.sort(key=rank)

    picks = []
    covered = set()
    used_ids = set()

    # 1) take the best main active(s) to cover bacteria
    for v, p in tagged:
        if "bacteria" in gives(p) and "bacteria" not in covered:
            picks.append((v, p)); used_ids.add(v["id"]); covered |= gives(p); break
    # 2) ensure mould coverage
    if "mould" not in covered:
        for v, p in tagged:
            if v["id"] in used_ids:
                continue
            if "mould" in gives(p):
                picks.append((v, p)); used_ids.add(v["id"]); covered |= gives(p); break
    # 3) ensure yeast coverage
    if "yeast" not in covered:
        for v, p in tagged:
            if v["id"] in used_ids:
                continue
            if "yeast" in gives(p):
                picks.append((v, p)); used_ids.add(v["id"]); covered |= gives(p); break
    # 4) add one booster if present and we only have a single component
    if len(picks) < 2:
        for v, p in tagged:
            if v["id"] in used_ids:
                continue
            if p["kind"] in ("booster", "diol"):
                picks.append((v, p)); used_ids.add(v["id"]); covered |= gives(p); break

    out = []
    for v, p in picks:
        lo, hi = p["dose"]
        pct = round((lo + hi) / 2, 2)
        kind_label = {"active": "Preservative", "booster": "Preservative booster", "diol": "Multifunctional diol"}[p["kind"]]
        bits = []
        if p.get("note"):
            bits.append(p["note"])
        if not effective(p):
            bits.append(f"NOTE: only works below pH {p['ph_max']}, but the formula sits near pH {ph:.1f} — "
                        f"it will under-perform here.")
            warnings.append(f"{v['inci']} needs pH ≤ {p['ph_max']} to preserve, but the target pH is ~{ph:.1f}. "
                            f"Use a pH-independent system (e.g. phenoxyethanol/benzyl alcohol) or lower the pH.")
        out.append({"v": v, "pct": pct, "role": kind_label,
                    "rationale": (kind_label + " — " + "; ".join(bits)) if bits else kind_label +
                    " selected for broad-spectrum cover."})

    miss = {"bacteria", "mould", "yeast"} - covered
    if miss:
        warnings.append("Preservation may not be broad-spectrum — no effective cover for "
                        + "/".join(sorted(miss)) + " at this pH. Add a suitable component "
                        "(e.g. a sorbate/benzoate/dehydroacetic acid for mould, or a diol like "
                        "pentylene glycol), and confirm with a challenge test (ISO 11930).")
    note = ("Broad-spectrum cover (" + ", ".join(sorted(covered)) + ") "
            "— efficacy assumes a chelator and good manufacturing hygiene; confirm with a challenge test.")
    return out, {"note": note, "warnings": warnings, "covers": covered}
