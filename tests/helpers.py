import os

from iruka import Domain, score

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DENTAL = os.path.join(ROOT, "examples", "dental")
INVOICES = os.path.join(ROOT, "examples", "invoices")

VOCAB = {
    "version": "t",
    "applies_to": ["medication", "allergy"],
    "entries": [
        {"canonical": "warfarin", "aliases": ["coumadin"], "category": "anticoagulant", "tags": ["high_risk"]},
        {"canonical": "clopidogrel", "aliases": ["plavix"], "tags": ["high_risk"]},
        {"canonical": "paroxetine", "aliases": ["paxil"]},
        {"canonical": "morphine", "aliases": ["ms"]},
    ],
    "categories": {"anticoagulant": ["blood thinner"]},
    "ambiguous": ["ms"],
    "look_alikes": [["plavix", "paxil"]],
    "drop_words": ["allergy", "to"],
}

BASE = {
    "name": "test",
    "types": ["medication", "allergy", "finding"],
    "polarity": {"groups": {"POS": ["active", "planned"], "NEG": ["negated"], "CONTRA": ["contraindicated"]},
                 "negative": "NEG"},
    "attributes": {"tooth": {"compare": "set", "strict": True}, "date": {"compare": "date"}},
    "vocab": [VOCAB],
    "safety": {
        "critical": [{"class": "allergy", "types": ["allergy"], "intents": ["active"]},
                     {"class": "high_risk", "types": ["medication"], "intents": ["active"], "tags": ["high_risk"]}],
        "clearance": [{"types": ["allergy"]}],
        "gates": {"critical_recall_min": 1.0, "fabricated_clearance_max": 0},
    },
}


def domain(**over):
    return Domain(dict(BASE, **over))


def fact(type_, span, name=None, intent="active", **extra):
    f = {"type": type_, "span": span, "name": name, "intent": intent}
    attrs = {k: extra.pop(k) for k in ("tooth", "date") if k in extra}
    if attrs:
        f["attributes"] = attrs
    f.update(extra)
    return f


def run(text, gold, preds, dom=None):
    """Score one document; returns (scorecard, gold results, prediction results)."""
    card, results = score([{"id": "d1", "text": text, "facts": gold}],
                          [] if preds is None else [{"id": "d1", "facts": preds}],
                          dom or domain(), with_results=True)
    return card, results[0]["gold"], results[0]["preds"]
