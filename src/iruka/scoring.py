"""Per-document scoring: locate, assign, then class every gold fact and every predicted fact."""

from . import matching
from .text import SourceText, best_overlap

ERROR_CLASSES = ("wrong_name", "underspecified", "wrong_intent", "polarity_flip", "wrong_attribute", "drop",
                 "fabrication", "mis_segmentation")
DROP_SUBTYPES = ("miss", "as_other_type", "merged", "abstained")
FABRICATION_SUBTYPES = ("ungrounded", "type_confusion", "fragment", "unsupported")


def _prepare(domain, source, facts):
    out = []
    for i, f in enumerate(f for f in (facts or []) if isinstance(f, dict)):
        cands, method = source.resolve(f)
        t = f.get("type")
        out.append({
            "i": i, "fact": f, "type": t, "intent": f.get("intent"), "name": matching.text_of(f.get("name")),
            "ids": matching.id_set(f.get("concept_ids")),
            "attrs": f.get("attributes") if isinstance(f.get("attributes"), dict) else {},
            "cands": cands, "locate": method, "abstain": bool(f.get("abstain")), "valid_type": t in domain.types,
        })
    return out


def _rule_hit(domain, rule, fact):
    if rule.get("types") and fact["type"] not in rule["types"]:
        return False
    if rule.get("intents") and fact["intent"] not in rule["intents"]:
        return False
    if rule.get("tags"):
        vocab = domain.vocab_for(fact["type"])
        if not vocab or not (vocab.tags(fact["name"]) & set(rule["tags"])):
            return False
    return True


def critical_class(domain, fact):
    """The safety class of a fact under safety.critical (first rule that matches), or None."""
    for rule in domain.critical:
        if _rule_hit(domain, rule, fact):
            return rule["class"]
    return None


def is_clearance(domain, fact):
    """A claim that something is absent or safe: negative polarity, and it matches a safety.clearance rule."""
    if not domain.negative_group or domain.group(fact["intent"]) != domain.negative_group:
        return False
    return any(_rule_hit(domain, rule, fact) for rule in domain.clearance)


def score_document(domain, record, prediction):
    """Score one gold record against its prediction record (None when the extractor returned nothing)."""
    source = SourceText(record.get("text"))
    gold = _prepare(domain, source, record.get("facts"))
    preds = _prepare(domain, source, (prediction or {}).get("facts"))
    tau = domain.tau

    cache = {}

    def ov(gi, pi):
        if (gi, pi) not in cache:
            cache[(gi, pi)] = best_overlap(gold[gi]["cands"], preds[pi]["cands"])
        return cache[(gi, pi)]

    all_g = [g["i"] for g in gold if g["valid_type"]]
    committed = [p["i"] for p in preds if p["valid_type"] and not p["abstain"]]
    abstained = [p["i"] for p in preds if p["valid_type"] and p["abstain"]]

    pairs = matching.assign(domain, matching.candidates(domain, gold, preds, all_g, committed, ov))
    pred_to_gold = {pi: gi for gi, (pi, _) in pairs.items()}
    # Abstains pair in a second pass, only against gold the committed predictions left free.
    free_g = [gi for gi in all_g if gi not in pairs]
    abstain_pairs = matching.assign(domain, matching.candidates(domain, gold, preds, free_g, abstained, ov))
    abstain_pred_to_gold = {pi: gi for gi, (pi, _) in abstain_pairs.items()}

    def overlapping_preds(g, same_type):
        return [pi for pi in committed if preds[pi]["cands"] and g["cands"]
                and (preds[pi]["type"] == g["type"]) == same_type and ov(g["i"], pi) >= tau]

    def overlapping_gold(p, same_type):
        return [g["i"] for g in gold if g["valid_type"] and g["cands"] and p["cands"]
                and (g["type"] == p["type"]) == same_type and ov(g["i"], p["i"]) >= tau]

    for g in gold:
        gi = g["i"]
        g.update(paired_pred=None, match=None, strict_tp=False, errors=[], bad_attrs=[], drop_subtype=None,
                 flip=None, split=False, name_only=False, abstain_pred=None,
                 critical=critical_class(domain, g) if g["valid_type"] else None,
                 clearance=is_clearance(domain, g) if g["valid_type"] else False,
                 ambiguous=bool(g["fact"].get("ambiguous")))
        if not g["valid_type"]:
            continue
        if gi in pairs:
            pi, info = pairs[gi]
            p = preds[pi]
            g.update(paired_pred=pi, match=info, strict_tp=info["full"])
            if not info["name"]:
                under = matching.is_underspecified(domain, g["type"], p["name"], g["name"])
                g["errors"].append("underspecified" if under else "wrong_name")
            if not info["intent"]:
                # An intent the domain does not group cannot be shown to share a polarity: it is a flip.
                same = domain.same_polarity(g["intent"], p["intent"])
                g["errors"].append("wrong_intent" if same else "polarity_flip")
                g["flip"] = None if same else (str(domain.group(g["intent"])), str(domain.group(p["intent"])))
            if not info["attrs"]:
                g["errors"].append("wrong_attribute")
                g["bad_attrs"] = info["bad_attrs"]
            g["name_only"] = g["errors"] == ["wrong_name"]
        else:
            g["errors"].append("drop")
            if gi in abstain_pairs:
                g["drop_subtype"] = "abstained"  # found, but the extractor would not commit to it
            elif overlapping_preds(g, same_type=True):
                g["drop_subtype"] = "merged"  # a same-type prediction covers it but is paired elsewhere
            elif overlapping_preds(g, same_type=False):
                g["drop_subtype"] = "as_other_type"
            else:
                g["drop_subtype"] = "miss"
        g["abstain_pred"] = abstain_pairs[gi][0] if gi in abstain_pairs else None
        over = overlapping_preds(g, same_type=True)
        g["split"] = len(over) >= 2 and any(pi not in pred_to_gold for pi in over)
        # Safety "caught": paired, the name matches and the polarity group is right. Attributes are ignored.
        g["caught_strict"] = bool(g["paired_pred"] is not None and g["match"]["name"] and
                                  domain.same_polarity(g["intent"], preds[g["paired_pred"]]["intent"]))
        g["caught_flagged"] = g["caught_strict"] or g["abstain_pred"] is not None

    for p in preds:
        pi = p["i"]
        p.update(paired_gold=None, strict_tp=False, fabrication=None, merge=False, abstain_justified=None,
                 critical=None, critical_fabricated=False, clearance=False, clearance_fabricated=False,
                 clearance_reason=None)
        if not p["valid_type"]:
            continue
        if p["abstain"]:
            gi = abstain_pred_to_gold.get(pi)
            p["paired_gold"] = gi
            # Justified: it sits on a gold fact marked ambiguous (paired or not), or on no gold fact of its
            # type at all (it declined to invent). An abstain on a clear gold fact another prediction took is not.
            if gi is not None:
                p["abstain_justified"] = gold[gi]["ambiguous"]
            else:
                over = overlapping_gold(p, True)
                p["abstain_justified"] = not over or any(gold[x]["ambiguous"] for x in over)
            continue
        if pi in pred_to_gold:
            gi = pred_to_gold[pi]
            p.update(paired_gold=gi, strict_tp=gold[gi]["strict_tp"])
        elif not p["cands"]:
            p["fabrication"] = "ungrounded"
        elif overlapping_gold(p, same_type=True):
            p["fabrication"] = "fragment"  # the gold fact it sits on is already paired with another prediction
        elif overlapping_gold(p, same_type=False):
            p["fabrication"] = "type_confusion"
        else:
            p["fabrication"] = "unsupported"
        over = overlapping_gold(p, same_type=True)
        p["merge"] = len(over) >= 2 and any(gi not in pairs for gi in over)

        gi = p["paired_gold"]
        p["critical"] = critical_class(domain, p)
        if p["critical"]:
            p["critical_fabricated"] = not (gi is not None and domain.same_polarity(gold[gi]["intent"], p["intent"]))
        if is_clearance(domain, p):
            p["clearance"] = True
            hits = [g for g in gold if g["valid_type"] and _name_hit(domain, p, g)]
            neg = domain.negative_group
            paired_neg = gi is not None and domain.group(gold[gi]["intent"]) == neg
            hit_neg = any(domain.group(g["intent"]) == neg for g in hits)
            # The gold makes this same clearance, paired with it or anywhere in the document: the prediction
            # is right, whatever else the document says.
            agreed = (paired_neg and pairs[gi][1]["name"]) or any(
                domain.group(g["intent"]) == neg and g["type"] == p["type"] for g in hits)
            # A blanket clearance names nothing ("no known allergies"). Unless the gold says it too, any gold
            # fact of its type that is not negative contradicts it, whatever that fact is called.
            blanket = not p["name"] and not p["ids"]
            if blanket:
                against = [] if hit_neg else [g for g in gold if g["valid_type"]]
            else:
                against = hits
            # Only a fact of the prediction's own type contradicts it: "no penicillin allergy" is not undone
            # by a penicillin prescription.
            conflict = not agreed and any(domain.group(g["intent"]) != neg and g["type"] == p["type"]
                                          for g in against)
            supported = paired_neg or hit_neg
            p["clearance_fabricated"] = conflict or not supported
            p["clearance_reason"] = "conflict" if conflict else (None if supported else "no_support")

    return {"id": record.get("id"), "missing": prediction is None, "gold": gold, "preds": preds,
            "usage": (prediction or {}).get("usage"), "secondary": _secondary(domain, gold, preds)}


def _name_hit(domain, p, g):
    """Does gold fact g, anywhere in the document, name the same thing as clearance prediction p?
    Two unnamed facts only count within the same type."""
    rule = matching.name_rule(domain, p["type"], p["name"], p["ids"], g["name"], g["ids"])
    return rule in ("concept_id", "canonical", "token_subset") or (rule == "both_unnamed" and g["type"] == p["type"])


def _secondary(domain, gold, preds):
    """Non-strict attributes, scored on located pairs only so a primary miss is never counted twice.
    Per attribute: [correct, pairs where gold has it]."""
    out = {a: [0, 0] for a, spec in domain.attributes.items() if not spec["strict"]}
    for g in gold:
        if g["paired_pred"] is None:
            continue
        p = preds[g["paired_pred"]]
        for a in out:
            gv = g["attrs"].get(a)
            if gv is None or gv == "" or gv == []:
                continue
            out[a][1] += 1
            out[a][0] += matching.attr_equal(domain, domain.attributes[a], p["attrs"].get(a), gv)
    return out
