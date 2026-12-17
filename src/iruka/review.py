"""Blind review.

When a reviewer knows which answer is the gold key and which is the model, they side with the key.
So the review sheet hides the source: every fact any source proposed becomes one row, identical
proposals collapse into one row, the rows are shuffled, and the mapping back to sources goes into a
separate key file the reviewer never sees. The gold key is one of the sources, which is how you find
out how wrong your gold is.

    sheet  -> review-sheet.csv (give to the reviewer; holds document text)
              review-key.json  (keep back)
    tally  -> per-source error rates from the filled-in sheet. Counts and rates only.
"""

import csv
import json
import random

from .matching import text_of
from .stats import rate
from .text import SourceText, fold

SHEET_COLUMNS = ("item_id", "document_text", "type", "span", "name", "intent", "attributes", "verdict",
                 "corrected", "notes")
VERDICTS = ("correct", "wrong", "unsure")


def _signature(domain, doc_id, fact):
    span = fact.get("span")
    span = " | ".join(span) if isinstance(span, (list, tuple)) else (span or "")
    vocab = domain.vocab_for(fact.get("type"))
    name = text_of(fact.get("name"))
    key = (vocab.key(name) if vocab else domain.canon(name)) if name else ""
    strict = {a: (fact.get("attributes") or {}).get(a) for a, s in domain.attributes.items() if s["strict"]}
    return (str(doc_id), str(fact.get("type")), fold(span)[0].strip(), json.dumps(fact.get("offsets")), key,
            str(fact.get("intent")), json.dumps(strict, sort_keys=True, default=str))


def _span_text(text, fact):
    """What the reviewer reads as the span: the text under `offsets` when given, else the span as written."""
    if fact.get("offsets"):
        cands, _ = SourceText(text).resolve(fact)
        if cands:
            return " ... ".join(text[s:e] for s, e in cands[0])
    span = fact.get("span")
    return " ... ".join(span) if isinstance(span, (list, tuple)) else span


def _cell(v):
    """Spreadsheets run a cell that starts with = + - @ as a formula. Text from documents and models is
    not trusted, so such a cell gets a leading apostrophe."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def build_sheet(domain, gold_records, sources, n=None, seed=0, disputed_only=True, include_gold=True):
    """sources: {label: prediction records}. Returns (rows, key).

    disputed_only keeps the facts the sources do not all agree on: that is where the errors are, in the
    models and in the gold. Sampling is seeded, so the same inputs give the same sheet.
    """
    labels = (["gold"] if include_gold else []) + list(sources)
    by_source = {label: {r.get("id"): r for r in recs} for label, recs in sources.items()}
    items = {}
    for rec in gold_records:
        doc_id = rec.get("id")
        proposals = [("gold", rec.get("facts") or [])] if include_gold else []
        proposals += [(label, (by_source[label].get(doc_id) or {}).get("facts") or []) for label in sources]
        for label, facts in proposals:
            for f in facts:
                if f.get("abstain"):
                    continue
                sig = _signature(domain, doc_id, f)
                item = items.setdefault(sig, {"doc_id": doc_id, "text": rec.get("text") or "", "fact": f,
                                              "sources": []})
                if label not in item["sources"]:
                    item["sources"].append(label)
    pool = [items[s] for s in sorted(items)]
    if disputed_only:
        pool = [it for it in pool if len(it["sources"]) < len(labels)]
    random.Random(seed).shuffle(pool)
    if n is not None:
        pool = pool[:n]
    rows, key_items = [], {}
    for i, it in enumerate(pool, 1):
        item_id = "R%04d" % i
        f = it["fact"]
        rows.append({"item_id": item_id, "document_text": _cell(it["text"]), "type": _cell(f.get("type")),
                     "span": _cell(_span_text(it["text"], f)), "name": _cell(f.get("name")),
                     "intent": _cell(f.get("intent")),
                     "attributes": json.dumps(f.get("attributes") or {}, sort_keys=True),
                     "verdict": "", "corrected": "", "notes": ""})
        key_items[item_id] = {"doc_id": it["doc_id"], "sources": it["sources"]}
    key = {"seed": seed, "sources": labels, "disputed_only": disputed_only, "ruler_digest": domain.digest(),
           "items_in_pool": len(items), "items_on_sheet": len(rows), "items": key_items}
    return rows, key


def write_sheet(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=SHEET_COLUMNS)
        w.writeheader()
        w.writerows(rows)


def tally(sheet_path, key):
    """Per-source verdict counts. error_rate = wrong / (correct + wrong); unsure and blank are left out."""
    counts = {label: {v: 0 for v in (*VERDICTS, "unreviewed")} for label in key["sources"]}
    unknown = 0
    with open(sheet_path, newline="") as fh:
        for row in csv.DictReader(fh):
            item = key["items"].get(row.get("item_id"))
            if item is None:
                unknown += 1
                continue
            verdict = (row.get("verdict") or "").strip().lower()
            verdict = verdict if verdict in VERDICTS else "unreviewed"
            for label in item["sources"]:
                counts[label][verdict] += 1
    out = {"sources": {}, "rows_not_in_key": unknown, "disputed_only": key.get("disputed_only")}
    for label, c in counts.items():
        judged = c["correct"] + c["wrong"]
        out["sources"][label] = dict(c, error_rate=rate(c["wrong"], judged))
    return out
