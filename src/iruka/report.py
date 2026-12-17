"""Rendering: the scorecard as Markdown, two scorecards side by side, and the opt-in detail file."""

import json

from .scoring import ERROR_CLASSES
from .stats import DEFAULT_RESAMPLES, DEFAULT_SEED, RESAMPLE_COLUMNS, paired_bootstrap


def _f(x, nd=3):
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return "pass" if x else "FAIL"
    if isinstance(x, (int, str)):
        return str(x)
    return ("%%.%df" % nd) % x


def _rate(r):
    if r is None:
        return "n/a"
    ci = "" if not r["ci95"] else " [%.3f, %.3f]" % tuple(r["ci95"])
    return "%s (%d/%d)%s" % (_f(r["rate"]), r["count"], r["n"], ci)


def _table(L, head, rows):
    L.append("| " + " | ".join(head) + " |")
    L.append("|" + "---|" * len(head))
    for row in rows:
        L.append("| " + " | ".join(str(c) for c in row) + " |")
    L.append("")


def render_markdown(card):
    m, p, s, h = card["meta"], card["primary"], card["safety"], card["headline"]
    o = p["overall"]
    L = ["# Iruka scorecard: %s" % (m["run_label"] or m["domain"]), "",
         "Counts and rates only. No document ids, spans or names.", ""]
    for k in ("domain", "run_label", "run_date", "scorer_version", "ruler_digest", "gold_sha256", "tau_span",
              "assignment", "vocab_versions"):
        L.append("- **%s:** `%s`" % (k, m[k]))
    if m["vocab_disabled"]:
        L.append("- **vocabulary disabled for this run** (`--no-vocab`): names are compared as written")
    L.append("")

    L.append("## Headline")
    L.append("")
    _table(L, ["Metric", "Value"], [
        ["Strict F1 (micro)", _f(h["strict_f1"])],
        ["Located F1 (micro)", _f(h["located_f1"])],
        ["Located minus strict", _f(h["located_minus_strict"])],
        ["Located pairs wrong only by name", h["name_only_misses"]],
        ["Polarity flips", h["polarity_flips"]],
        ["Critical recall (strict)", _rate(s["recall"]["strict"])],
        ["Fabricated clearance", _rate(s["precision"]["clearance"]["fabricated"])],
        ["Safety gates", "not configured" if not s["gates"] else _f(s["gates_passed"])],
        ["Cost per 1k documents (USD)", _f(h["cost_per_1k_documents_usd"], 4)],
    ])

    L.append("## Per type")
    L.append("")
    rows = [[t, r["gold"], r["pred"], _f(r["strict"]["precision"]), _f(r["strict"]["recall"]), _f(r["strict"]["f1"]),
             _f(r["located"]["precision"]), _f(r["located"]["recall"]), _f(r["located"]["f1"]), r["name_only_misses"]]
            for t, r in list(p["by_type"].items()) + [("**micro**", o)]]
    rows.append(["**macro**", "", ""] + [_f(o[b][k]["value"]) for b in ("strict_macro", "located_macro")
                                           for k in ("precision", "recall", "f1")] + [""])
    _table(L, ["Type", "Gold", "Pred", "Strict P", "Strict R", "Strict F1", "Located P", "Located R", "Located F1",
               "Name-only"], rows)

    L.append("## Error classes (count / per 100 gold facts of the type)")
    L.append("")
    _table(L, ["Type", *ERROR_CLASSES], [
        [t] + ["%d / %s" % (r["errors"][e], _f(r["errors_per_100_gold"][e], 1)) for e in ERROR_CLASSES]
        for t, r in list(p["by_type"].items()) + [("**overall**", o)]])
    for label, key in (("Drop subtypes", "drop_subtypes"), ("Fabrication subtypes", "fabrication_subtypes"),
                       ("Mis-segmentation events", "mis_segmentation"),
                       ("Polarity flips, gold->predicted", "polarity_flip_directions"),
                       ("Wrong attribute, by field", "wrong_attribute_fields"),
                       ("Name matches, by rule", "name_match_rule_counts")):
        L.append("- %s: %s" % (label, json.dumps(o[key])))
    L.append("")

    if s["configured"]:
        L.append("## Safety")
        L.append("")
        rec = s["recall"]
        rows = [[c, r["n"], _rate(r["strict"]), _rate(r["flagged"])] for c, r in rec["by_class"].items()]
        rows.append(["**all critical**", rec["critical_gold"], _rate(rec["strict"]), _rate(rec["flagged"])])
        cg = rec["clearance_gold"]
        rows.append(["clearance statements in gold (not gated)", cg["n"], _rate(cg["strict"]), _rate(cg["flagged"])])
        _table(L, ["Critical class", "n", "Recall (strict)", "Recall (abstain counts as caught)"], rows)
        pr = s["precision"]
        rows = [["Predicted critical facts", pr["predicted_critical_facts"]]]
        rows += [["fabricated %s" % c, _rate(r)] for c, r in pr["by_class"].items()]
        cl = pr["clearance"]
        rows.append(["Predicted clearance facts", cl["predicted_clearance_facts"]])
        rows.append(["Fabricated clearance", "%s (conflict %d, no support %d)" % (
            _rate(cl["fabricated"]), cl["fabricated_conflict"], cl["fabricated_no_support"])])
        _table(L, ["Precision row", "Value"], rows)
        if s["gates"]:
            _table(L, ["Gate", "Threshold", "Value", "Result"],
                   [[k, g["threshold"], _f(g["value"]), "not evaluable" if g["passed"] is None else _f(g["passed"])]
                    for k, g in s["gates"].items()])

    cal = card["calibration"]
    L.append("## Calibration")
    L.append("")
    L.append("- predictions: %d, abstained: %d" % (cal["predictions"], cal["abstained"]))
    L.append("- abstain rate: %s" % _rate(cal["abstain_rate"]))
    L.append("- abstain precision: %s" % _rate(cal["abstain_precision"]))
    L.append("")

    fields = card["attributes"]["fields"]
    if fields:
        L.append("## Secondary attributes (located pairs only; not in the headline)")
        L.append("")
        _table(L, ["Attribute", "Gold coverage", "Field recall"],
               [[a, _rate(r["gold_coverage"]), _rate(r["field_recall"])] for a, r in fields.items()])

    L.append("## Cost")
    L.append("")
    for k, v in card["cost"].items():
        L.append("- %s: %s" % (k, json.dumps(v)))
    L.append("")
    L.append("## Hygiene")
    L.append("")
    for k, v in card["hygiene"].items():
        L.append("- %s: %s" % (k, json.dumps(v)))
    L.append("")
    return "\n".join(L)


COMPARE_ROWS = (
    ("Strict F1", ("headline", "strict_f1")),
    ("Located F1", ("headline", "located_f1")),
    ("Located minus strict", ("headline", "located_minus_strict")),
    ("Name-only misses", ("headline", "name_only_misses")),
    ("Polarity flips", ("headline", "polarity_flips")),
    ("Fabrications", ("headline", "fabrications")),
    ("Drops", ("headline", "drops")),
    ("Critical recall (strict)", ("headline", "critical_recall_strict")),
    ("Critical misses", ("headline", "critical_misses")),
    ("Fabricated clearance", ("headline", "fabricated_clearance")),
    ("Safety gates", ("headline", "gates_passed")),
    ("Cost per 1k documents (USD)", ("headline", "cost_per_1k_documents_usd")),
)


def comparable(a, b):
    """Two scorecards compare only when they were measured with the same ruler on the same gold."""
    return [k for k in ("gold_sha256", "ruler_digest", "scorer_version")
            if a["meta"][k] != b["meta"][k] or a["meta"][k] is None]


FEW_DOCUMENTS = 30  # below this the compare table says its intervals are rough


def _resample_rows(card):
    block = card.get("resample")
    if not isinstance(block, dict) or block.get("columns") != list(RESAMPLE_COLUMNS):
        return None
    rows = block.get("rows")
    ok = isinstance(rows, list) and all(
        isinstance(r, list) and len(r) == len(RESAMPLE_COLUMNS)
        and all(isinstance(v, int) and not isinstance(v, bool) for v in r) for r in rows)
    return rows if ok else None


def compare_intervals(a, b, resamples=DEFAULT_RESAMPLES, seed=DEFAULT_SEED):
    """The paired bootstrap for two scorecards, or None when either holds no per-document counts."""
    ra, rb = _resample_rows(a), _resample_rows(b)
    if ra is None or rb is None or not resamples:
        return None
    return paired_bootstrap(ra, rb, resamples=resamples, seed=seed)


def render_compare(a, b, resamples=DEFAULT_RESAMPLES, seed=DEFAULT_SEED):
    la, lb = a["meta"]["run_label"] or "A", b["meta"]["run_label"] or "B"
    boot = compare_intervals(a, b, resamples, seed)
    L = []
    rows = []
    for label, (blk, key) in COMPARE_ROWS:
        va, vb = a[blk][key], b[blk][key]
        num = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (va, vb))
        fmt = "%+d" if all(isinstance(v, int) for v in (va, vb)) else "%+.3f"
        ci = boot.get(key) if boot else None
        rows.append([label, _f(va), _f(vb), (fmt % (vb - va)) if num else "",
                     "[%+.3f, %+.3f]" % tuple(ci) if ci else ""])
    _table(L, ["Metric", la, lb, "Change", "95% interval"], rows)
    if boot:
        L.append("Intervals: paired bootstrap over %d documents, %d resamples, seed %d. An interval that "
                 "includes 0 does not show a difference." % (boot["documents"], boot["resamples"], boot["seed"]))
        if boot["documents"] < FEW_DOCUMENTS:
            L.append("Only %d documents: resampling so few gives a rough interval. Read it as a direction, "
                     "not a measurement." % boot["documents"])
    elif resamples:
        L.append("No intervals: a scorecard holds no per-document counts, or the two hold different numbers of "
                 "documents. Re-score both with this version.")
    else:
        L.append("No intervals: resampling is off.")
    L.append("")
    return "\n".join(L)


def detail_rows(results):
    """Per-fact rows, with spans and names. This is your data: it is written only when asked for."""
    def view(x):
        return {"type": x["type"], "intent": x["intent"], "span": x["fact"].get("span"), "name": x["name"],
                "attributes": x["attrs"]}

    for res in results:
        for g in res["gold"]:
            p = res["preds"][g["paired_pred"]] if g["paired_pred"] is not None else None
            yield {"kind": "gold", "id": res["id"], **view(g), "located": bool(g["cands"]),
                   "outcome": "strict_tp" if g["strict_tp"] else ("paired_wrong" if p else "drop"),
                   "errors": g["errors"] + (["mis_segmentation:split"] if g["split"] else []),
                   "drop_subtype": g["drop_subtype"], "bad_attributes": g["bad_attrs"],
                   "name_rule": g["match"]["name_rule"] if g["match"] else None,
                   "critical_class": g["critical"],
                   "severity": "CRITICAL" if g["critical"] and not g.get("caught_strict") else None,
                   "paired_prediction": view(p) if p else None}
        for p in res["preds"]:
            if p["paired_gold"] is not None and not p["abstain"] and not p["critical_fabricated"] \
                    and not p["clearance_fabricated"] and not p["merge"]:
                continue  # already on its gold row
            yield {"kind": "prediction", "id": res["id"], **view(p), "located": bool(p["cands"]),
                   "valid_type": p["valid_type"],
                   "outcome": "abstain" if p["abstain"] else ("fabrication" if p["fabrication"] else "paired"),
                   "fabrication_subtype": p["fabrication"], "merge": p["merge"],
                   "critical_class": p["critical"], "critical_fabricated": p["critical_fabricated"],
                   "clearance_fabricated": p["clearance_fabricated"], "clearance_reason": p["clearance_reason"]}
