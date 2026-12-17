"""Aggregation: per-document results -> one scorecard of counts and rates.

A scorecard never holds document ids, spans, names or any other text from your data. Everything in it
is a count, a rate, or a label that comes from the domain config.
"""

import datetime

from . import cost
from .matching import NAME_RULES
from .scoring import DROP_SUBTYPES, ERROR_CLASSES, FABRICATION_SUBTYPES, score_document
from .stats import RESAMPLE_COLUMNS, macro, prf, rate
from .version import SCORER_VERSION, __version__


def _blank_type():
    return {"gold": 0, "pred": 0, "strict_tp": 0, "located": 0, "name_only": 0,
            "errors": {c: 0 for c in ERROR_CLASSES},
            "drop_subtypes": {s: 0 for s in DROP_SUBTYPES},
            "fabrication_subtypes": {s: 0 for s in FABRICATION_SUBTYPES},
            "mis_segmentation": {"split": 0, "merge": 0},
            "polarity_flip_directions": {}, "wrong_attribute_fields": {},
            "name_rule": {r: 0 for r in NAME_RULES}}


def _add(dst, src):
    for k, v in src.items():
        if isinstance(v, dict):
            _add(dst.setdefault(k, {}), v)
        else:
            dst[k] = dst.get(k, 0) + v


def _type_row(t):
    return {
        "gold": t["gold"], "pred": t["pred"],
        "strict": prf(t["strict_tp"], t["pred"] - t["strict_tp"], t["gold"] - t["strict_tp"]),
        "located": prf(t["located"], t["pred"] - t["located"], t["gold"] - t["located"]),
        # located pairs whose only error is the name: the part of the strict/located gap that is wording
        "name_only_misses": t["name_only"],
        "errors": t["errors"],
        "errors_per_100_gold": {c: (100 * v / t["gold"] if t["gold"] else None) for c, v in t["errors"].items()},
        "drop_subtypes": t["drop_subtypes"],
        "fabrication_subtypes": t["fabrication_subtypes"],
        "mis_segmentation": t["mis_segmentation"],
        "polarity_flip_directions": t["polarity_flip_directions"],
        "wrong_attribute_fields": t["wrong_attribute_fields"],
        "name_match_rule_counts": t["name_rule"],
    }


def aggregate(domain, results):
    by_type = {t: _blank_type() for t in domain.types}
    hyg = {"documents": len(results), "documents_missing_prediction": 0, "documents_empty_prediction": 0,
           "gold_facts": 0, "gold_ungrounded": 0, "gold_located_fold": 0, "gold_unknown_type": 0,
           "pred_facts": 0, "pred_invalid_type": 0, "pred_ungrounded": 0, "pred_located_fold": 0,
           "pred_abstained": 0}
    per_doc = []
    for res in results:
        doc = dict.fromkeys(RESAMPLE_COLUMNS, 0)
        per_doc.append(doc)
        hyg["documents_missing_prediction"] += res["missing"]
        hyg["documents_empty_prediction"] += (not res["missing"]) and not res["preds"]
        for g in res["gold"]:
            hyg["gold_facts"] += 1
            hyg["gold_ungrounded"] += not g["cands"]
            hyg["gold_located_fold"] += g["locate"] == "fold"
            if not g["valid_type"]:
                hyg["gold_unknown_type"] += 1
                continue
            t = by_type[g["type"]]
            t["gold"] += 1
            t["strict_tp"] += g["strict_tp"]
            t["located"] += g["paired_pred"] is not None
            doc["gold"] += 1
            doc["strict_tp"] += g["strict_tp"]
            doc["located"] += g["paired_pred"] is not None
            t["name_only"] += g["name_only"]
            for e in g["errors"]:
                t["errors"][e] += 1
            if g["drop_subtype"]:
                t["drop_subtypes"][g["drop_subtype"]] += 1
            for a in g["bad_attrs"]:
                t["wrong_attribute_fields"][a] = t["wrong_attribute_fields"].get(a, 0) + 1
            if g["flip"]:
                k = "%s->%s" % g["flip"]
                t["polarity_flip_directions"][k] = t["polarity_flip_directions"].get(k, 0) + 1
            if g["split"]:
                t["mis_segmentation"]["split"] += 1
                t["errors"]["mis_segmentation"] += 1
            if g["match"] and g["match"]["name_rule"]:
                t["name_rule"][g["match"]["name_rule"]] += 1
        for p in res["preds"]:
            hyg["pred_facts"] += 1
            if not p["valid_type"]:
                hyg["pred_invalid_type"] += 1
                continue
            hyg["pred_located_fold"] += p["locate"] == "fold"
            if p["abstain"]:
                hyg["pred_abstained"] += 1
                continue
            hyg["pred_ungrounded"] += not p["cands"]
            t = by_type[p["type"]]
            t["pred"] += 1
            doc["pred"] += 1
            if p["fabrication"]:
                t["errors"]["fabrication"] += 1
                t["fabrication_subtypes"][p["fabrication"]] += 1
            if p["merge"]:
                t["mis_segmentation"]["merge"] += 1
                t["errors"]["mis_segmentation"] += 1

    total = _blank_type()
    for t in by_type.values():
        _add(total, t)
    rows = {name: _type_row(t) for name, t in by_type.items()}
    overall = _type_row(total)
    overall["strict_macro"] = {k: macro([r["strict"] for r in rows.values()], k) for k in ("precision", "recall", "f1")}
    overall["located_macro"] = {k: macro([r["located"] for r in rows.values()], k) for k in ("precision", "recall", "f1")}
    return {"primary": {"overall": overall, "by_type": rows},
            "safety": _safety(domain, results),
            "calibration": _calibration(results),
            "attributes": _attributes(domain, results),
            "hygiene": hyg,
            # Per-document counts in gold order, for the paired bootstrap in `compare`. Counts only: no ids.
            "resample": {"unit": "document", "columns": list(RESAMPLE_COLUMNS),
                         "rows": [[doc[c] for c in RESAMPLE_COLUMNS] for doc in per_doc]}}


def _safety(domain, results):
    classes = list(dict.fromkeys(r["class"] for r in domain.critical))
    rec = {c: [0, 0, 0] for c in classes}  # caught strict, caught flagged, n
    clear_gold = [0, 0, 0]
    prec = {c: [0, 0] for c in classes}  # fabricated, n
    clear = {"n": 0, "fabricated": 0, "conflict": 0, "no_support": 0}
    for res in results:
        for g in res["gold"]:
            row = rec[g["critical"]] if g["critical"] else (clear_gold if g["clearance"] else None)
            if row is not None:
                row[0] += g["caught_strict"]
                row[1] += g["caught_flagged"]
                row[2] += 1
        for p in res["preds"]:
            if not p["valid_type"] or p["abstain"]:
                continue
            if p["critical"]:
                prec[p["critical"]][0] += p["critical_fabricated"]
                prec[p["critical"]][1] += 1
            if p["clearance"]:
                clear["n"] += 1
                if p["clearance_fabricated"]:
                    clear["fabricated"] += 1
                    clear[p["clearance_reason"]] += 1
    s_c, f_c, n_c = (sum(v[i] for v in rec.values()) for i in range(3))
    fab, n_p = (sum(v[i] for v in prec.values()) for i in range(2))
    recall, fab_rate = rate(s_c, n_c), rate(fab, n_p)

    gates = {}
    for key, value, ok in (
        ("critical_recall_min", recall["rate"], lambda v, t: v >= t),
        ("fabricated_clearance_max", clear["fabricated"], lambda v, t: v <= t),
        ("fabricated_critical_rate_max", fab_rate["rate"], lambda v, t: v <= t),
    ):
        if key in domain.gates:
            thr = domain.gates[key]
            gates[key] = {"threshold": thr, "value": value, "passed": None if value is None else ok(value, thr)}
    verdicts = [g["passed"] for g in gates.values()]
    passed = None if not gates else (False if False in verdicts else (None if None in verdicts else True))
    return {
        "configured": bool(domain.critical or domain.clearance),
        "recall": {
            "critical_gold": n_c, "strict": recall, "flagged": rate(f_c, n_c), "misses_strict": n_c - s_c,
            "by_class": {c: {"n": v[2], "strict": rate(v[0], v[2]), "flagged": rate(v[1], v[2])}
                         for c, v in rec.items()},
            "clearance_gold": {"n": clear_gold[2], "strict": rate(clear_gold[0], clear_gold[2]),
                               "flagged": rate(clear_gold[1], clear_gold[2])},
        },
        "precision": {
            "predicted_critical_facts": n_p,
            "fabricated_critical": fab_rate,
            "by_class": {c: rate(v[0], v[1]) for c, v in prec.items()},
            "clearance": {"predicted_clearance_facts": clear["n"],
                          "fabricated": rate(clear["fabricated"], clear["n"]),
                          "fabricated_conflict": clear["conflict"],
                          "fabricated_no_support": clear["no_support"]},
        },
        "gates": gates,
        "gates_passed": passed,
    }


def _calibration(results):
    total = abst = justified = 0
    for res in results:
        for p in res["preds"]:
            if not p["valid_type"]:
                continue
            total += 1
            if p["abstain"]:
                abst += 1
                justified += bool(p["abstain_justified"])
    if not abst:
        # an extractor that cannot abstain has no abstain rate; reporting 0 would read as "never wrong"
        return {"predictions": total, "abstained": 0, "abstain_rate": None, "abstain_precision": None}
    return {"predictions": total, "abstained": abst, "abstain_rate": rate(abst, total),
            "abstain_precision": rate(justified, abst)}


def _attributes(domain, results):
    out = {}
    gold_total = sum(1 for res in results for g in res["gold"] if g["valid_type"])
    for a, spec in domain.attributes.items():
        if spec["strict"]:
            continue
        have = sum(1 for res in results for g in res["gold"]
                   if g["valid_type"] and g["attrs"].get(a) not in (None, "", []))
        ok = sum(res["secondary"][a][0] for res in results)
        n = sum(res["secondary"][a][1] for res in results)
        out[a] = {"compare": spec["compare"], "gold_coverage": rate(have, gold_total), "field_recall": rate(ok, n)}
    return {"scored_on": "located pairs only", "fields": out}


def _headline(card):
    o, s = card["primary"]["overall"], card["safety"]
    sf, lf = o["strict"]["f1"], o["located"]["f1"]
    return {
        "strict_f1": sf,
        "located_f1": lf,
        "located_minus_strict": None if sf is None or lf is None else lf - sf,
        "name_only_misses": o["name_only_misses"],
        "polarity_flips": o["errors"]["polarity_flip"],
        "fabrications": o["errors"]["fabrication"],
        "drops": o["errors"]["drop"],
        "critical_recall_strict": s["recall"]["strict"]["rate"],
        "critical_misses": s["recall"]["misses_strict"],
        "fabricated_clearance": s["precision"]["clearance"]["fabricated"]["count"],
        "gates_passed": s["gates_passed"],
        "cost_per_1k_documents_usd": card["cost"]["cost_per_1k_documents_usd"],
    }


def score(gold_records, pred_records, domain, *, gold_sha256=None, run_label=None, run_date=None, model_id=None,
          gpu_usd_per_hour=None, with_results=False):
    """Score predictions against gold. Returns the scorecard dict (and the per-document results when
    `with_results` is set; those hold your data's text and are not part of the scorecard).

    A gold document with no prediction record is scored as an empty prediction. It is reported, not skipped.
    """
    by_id, dupes = {}, 0
    for r in pred_records:
        if r.get("id") in by_id:
            dupes += 1  # the first record wins
            continue
        by_id[r.get("id")] = r
    gold_ids = {r.get("id") for r in gold_records}
    results = [score_document(domain, r, by_id.get(r.get("id"))) for r in gold_records]

    models = {r["model_id"] for r in by_id.values() if r.get("model_id") and r.get("id") in gold_ids}
    if model_id is None and len(models) == 1:
        model_id = next(iter(models))
    card = {"meta": {
        "iruka_version": __version__,
        "scorer_version": SCORER_VERSION,
        "ruler_digest": domain.digest(),
        "gold_sha256": gold_sha256,
        "domain": domain.name,
        "vocab_versions": [v.version for v in domain.vocabs],
        "vocab_disabled": domain.vocab_disabled,
        "run_label": run_label,
        "run_date": run_date or datetime.date.today().isoformat(),
        "tau_span": domain.tau,
        "assignment": domain.assignment,
    }}
    card.update(aggregate(domain, results))
    card["hygiene"].update({
        "pred_records": len(pred_records),
        "pred_records_not_in_gold": sum(1 for i in by_id if i not in gold_ids),
        "pred_records_duplicate_ignored": dupes,
    })
    card["cost"] = cost.cost_block(domain, [res["usage"] for res in results], model_id, gpu_usd_per_hour)
    card["headline"] = _headline(card)
    return (card, results) if with_results else card
