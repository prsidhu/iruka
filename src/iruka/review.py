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
import hashlib
import json
import random
import sys

from .config import ConfigError
from .matching import text_of
from .stats import rate
from .text import SourceText, fold

SHEET_COLUMNS = ("item_id", "document_text", "type", "span", "name", "intent", "attributes", "verdict",
                 "corrected", "notes")
VERDICTS = ("correct", "wrong", "unsure")


def _attrs(fact):
    a = fact.get("attributes")
    return a if isinstance(a, dict) else {}


def _what(domain, doc_id, fact):
    """Everything that makes two proposals the same fact except where it sits: type, name, intent and
    strict attributes."""
    vocab = domain.vocab_for(fact.get("type"))
    name = text_of(fact.get("name"))
    key = (vocab.key(name) if vocab else domain.canon(name)) if name else ""
    strict = {a: _attrs(fact).get(a) for a, s in domain.attributes.items() if s["strict"]}
    return (str(doc_id), str(fact.get("type")), key, str(fact.get("intent")),
            json.dumps(strict, sort_keys=True, default=str))


def _signatures(domain, source, doc_id, facts):
    """One signature per fact. Two proposals are the same fact when they sit on the same text and agree on
    _what(). Location is the resolved position, so a fact given by `offsets` and one given by `span`
    collapse when they point at the same characters.

    A `span` that occurs more than once could sit at any of its occurrences. It takes the first one that a
    same-`_what` proposal pins down (by offsets or a span that occurs once), else its first occurrence."""
    resolved = []
    pinned = {}
    for f in facts:
        what = _what(domain, doc_id, f)
        cands, _ = source.resolve(f)
        resolved.append((what, cands, f))
        if len(cands) == 1:
            pinned.setdefault(what, set()).add(json.dumps(cands[0]))
    out = []
    for what, cands, f in resolved:
        if cands:
            locs = [json.dumps(c) for c in cands]
            where = next((w for w in locs if w in pinned.get(what, ())), locs[0])
        else:
            span = f.get("span")
            where = fold(" | ".join(span) if isinstance(span, (list, tuple)) else str(span or ""))[0].strip()
        out.append(what[:2] + (where,) + what[2:])
    return out


def _span_text(source, fact):
    """What the reviewer reads as the span: the text under `offsets` when given, else the span as written."""
    if fact.get("offsets"):
        cands, _ = source.resolve(fact)
        if cands:
            return " ... ".join(source.text[s:e] for s, e in cands[0])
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

    Item ids carry a short sheet id, a hash of the seed, the ruler and the listed facts. A sheet can
    therefore only be tallied against the key it was made with.
    """
    labels = (["gold"] if include_gold else []) + list(sources)
    by_source = {label: {r.get("id"): r for r in recs} for label, recs in sources.items()}
    items = {}
    for rec in gold_records:
        doc_id = rec.get("id")
        source = SourceText(rec.get("text"))
        proposals = [("gold", rec.get("facts") or [])] if include_gold else []
        proposals += [(label, (by_source[label].get(doc_id) or {}).get("facts") or []) for label in sources]
        flat = [(label, f) for label, facts in proposals for f in facts
                if isinstance(f, dict) and not f.get("abstain")]
        for (label, f), sig in zip(flat, _signatures(domain, source, doc_id, [f for _, f in flat])):
            item = items.setdefault(sig, {"doc_id": doc_id, "source": source, "fact": f, "sources": []})
            if label not in item["sources"]:
                item["sources"].append(label)
    order = sorted(items)
    if disputed_only:
        order = [s for s in order if len(items[s]["sources"]) < len(labels)]
    random.Random(seed).shuffle(order)
    if n is not None:
        order = order[:n]
    sheet_id = hashlib.sha256(json.dumps([seed, labels, domain.digest(), order]).encode()).hexdigest()[:6]
    rows, key_items = [], {}
    for i, sig in enumerate(order, 1):
        it = items[sig]
        item_id = "R-%s-%04d" % (sheet_id, i)
        f = it["fact"]
        rows.append({"item_id": item_id, "document_text": _cell(it["source"].text), "type": _cell(f.get("type")),
                     "span": _cell(_span_text(it["source"], f)), "name": _cell(f.get("name")),
                     "intent": _cell(f.get("intent")),
                     "attributes": json.dumps(_attrs(f), sort_keys=True),
                     "verdict": "", "corrected": "", "notes": ""})
        key_items[item_id] = {"doc_id": it["doc_id"], "sources": it["sources"]}
    key = {"sheet_id": sheet_id, "seed": seed, "sources": labels, "disputed_only": disputed_only,
           "ruler_digest": domain.digest(), "items_in_pool": len(items), "items_on_sheet": len(rows),
           "items": key_items}
    return rows, key


def write_sheet(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SHEET_COLUMNS)
        w.writeheader()
        w.writerows(rows)


def tally(sheet_path, key):
    """Per-source verdict counts. error_rate = wrong / (correct + wrong); unsure and blank are left out.

    A verdict that is not correct / wrong / unsure is counted as `invalid`, never dropped silently.
    Raises ConfigError when the sheet and the key do not belong together.
    """
    if not isinstance(key, dict) or not isinstance(key.get("items"), dict) or not isinstance(key.get("sources"), list):
        raise ConfigError("the key file is not a review-key.json written by `iruka review sheet`")
    counts = {label: {v: 0 for v in (*VERDICTS, "invalid", "unreviewed")} for label in key["sources"]}
    unknown = rows = invalid = 0
    csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))  # a sheet repeats whole documents; the default cap is 128 KB
    try:
        # utf-8-sig: a sheet saved from Excel as "CSV UTF-8" starts with a byte-order mark
        with open(sheet_path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            missing = {"item_id", "verdict"} - set(reader.fieldnames or ())
            if missing:
                raise ConfigError("%s has no %s column" % (sheet_path, " or ".join(sorted(missing))))
            for row in reader:
                # Spreadsheet tools often save trailing rows of empty cells (",,,,"): not a review row.
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue
                rows += 1
                item = key["items"].get(row.get("item_id"))
                if item is None:
                    unknown += 1
                    continue
                verdict = (row.get("verdict") or "").strip().lower()
                if not verdict:
                    verdict = "unreviewed"
                elif verdict not in VERDICTS:
                    verdict = "invalid"
                    invalid += 1
                for label in item.get("sources") or ():
                    if label in counts:
                        counts[label][verdict] += 1
    except (csv.Error, UnicodeDecodeError) as e:
        raise ConfigError("%s could not be read as a CSV sheet: %s" % (sheet_path, e))
    if unknown:
        raise ConfigError("%d of %d rows in %s are not in this key: the sheet was made with a different key "
                          "(a sheet's item ids start with R-<sheet id>; this key is for R-%s)"
                          % (unknown, rows, sheet_path, key.get("sheet_id")))
    out = {"sheet_id": key.get("sheet_id"), "sources": {}, "rows": rows, "invalid_verdicts": invalid,
           "disputed_only": key.get("disputed_only")}
    for label, c in counts.items():
        judged = c["correct"] + c["wrong"]
        out["sources"][label] = dict(c, error_rate=rate(c["wrong"], judged))
    return out
