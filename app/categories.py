"""Product categories — a shared registry used by the architect (to pick a base
system and any special intent) and by the editor (to decide which fields apply).

`fields` flags drive the UI: ph=False hides the pH target (anhydrous products),
spf=True shows an SPF target + UV-filter readout + a link to an SPF simulator.
`system` maps to an architect template; `intent` triggers special handling
(sunscreen UV-filter system, antiperspirant aluminium-salt active, etc.).
"""
from __future__ import annotations

from typing import Optional

CATEGORIES = [
    {"id": "cream_ow", "label": "Cream / lotion — O/W emulsion", "group": "Emulsion",
     "system": "OW", "fields": {"ph": True, "spf": False, "viscosity": True},
     "hint": "Water-continuous cream or lotion."},
    {"id": "rich_wo", "label": "Rich cream — W/O emulsion", "group": "Emulsion",
     "system": "WO", "fields": {"ph": True, "spf": False, "viscosity": True},
     "hint": "Oil-continuous, richer/occlusive."},
    {"id": "gel_cream", "label": "Gel-cream", "group": "Emulsion",
     "system": "gel_cream", "fields": {"ph": True, "spf": False, "viscosity": True},
     "hint": "Light emulsion gelled to a fresh feel."},
    {"id": "gel", "label": "Aqueous gel", "group": "Aqueous",
     "system": "aqueous", "fields": {"ph": True, "spf": False, "viscosity": True},
     "hint": "Water + gelling agent, oil-free."},
    {"id": "serum", "label": "Serum — aqueous", "group": "Aqueous",
     "system": "aqueous", "fields": {"ph": True, "spf": False, "viscosity": True},
     "hint": "Light active-led aqueous serum."},
    {"id": "toner", "label": "Toner / essence", "group": "Aqueous",
     "system": "aqueous", "fields": {"ph": True, "spf": False, "viscosity": False},
     "hint": "Low-viscosity aqueous."},
    {"id": "cleanser", "label": "Cleanser — surfactant", "group": "Wash",
     "system": "surfactant", "fields": {"ph": True, "spf": False, "viscosity": True},
     "hint": "Foaming/rinse-off surfactant system."},
    {"id": "oil", "label": "Face / body oil — anhydrous", "group": "Anhydrous",
     "system": "anhydrous_oil", "fields": {"ph": False, "spf": False, "viscosity": True},
     "hint": "Liquid emollient blend, water-free (no pH)."},
    {"id": "balm", "label": "Balm / butter — anhydrous", "group": "Anhydrous",
     "system": "anhydrous", "fields": {"ph": False, "spf": False, "viscosity": False},
     "hint": "Butters + waxes + oils, water-free (no pH)."},
    {"id": "stick", "label": "Stick — anhydrous", "group": "Anhydrous",
     "system": "anhydrous", "fields": {"ph": False, "spf": False, "viscosity": False},
     "hint": "Wax-structured anhydrous stick (no pH)."},
    {"id": "sunscreen_emulsion", "label": "Sunscreen — emulsion (O/W)", "group": "Sun",
     "system": "OW", "intent": "sunscreen", "fields": {"ph": True, "spf": True, "viscosity": True},
     "hint": "O/W sunscreen; UV-filter system + SPF."},
    {"id": "sunscreen_oil", "label": "Sunscreen — oil / stick (anhydrous)", "group": "Sun",
     "system": "anhydrous_oil", "intent": "sunscreen", "fields": {"ph": False, "spf": True, "viscosity": True},
     "hint": "Water-free sunscreen; oil-soluble/mineral filters (no pH)."},
    {"id": "antiperspirant_stick", "label": "Antiperspirant — stick (anhydrous)", "group": "Body",
     "system": "anhydrous", "intent": "antiperspirant", "fields": {"ph": False, "spf": False, "viscosity": False},
     "hint": "Anhydrous suspension stick; aluminium-salt active (no pH)."},
    {"id": "antiperspirant_rollon", "label": "Antiperspirant — roll-on (emulsion)", "group": "Body",
     "system": "OW", "intent": "antiperspirant", "fields": {"ph": True, "spf": False, "viscosity": True},
     "hint": "Emulsion roll-on with aluminium-salt active."},
    {"id": "deodorant", "label": "Deodorant", "group": "Body",
     "system": "OW", "intent": "deodorant", "fields": {"ph": True, "spf": False, "viscosity": True},
     "hint": "Odour-control actives, no aluminium salt."},
]

_BY_ID = {c["id"]: c for c in CATEGORIES}


def get_category(cid: Optional[str]) -> Optional[dict]:
    return _BY_ID.get(cid) if cid else None


def category_system(cid: Optional[str]) -> Optional[str]:
    c = get_category(cid)
    return c["system"] if c else None


def category_intent(cid: Optional[str]) -> Optional[str]:
    c = get_category(cid)
    return c.get("intent") if c else None
