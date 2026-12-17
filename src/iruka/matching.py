"""Field rules and the one-to-one assignment of predicted facts to gold facts."""

import re

NAME_RULES = ("concept_id", "canonical", "token_subset", "both_unnamed")


def text_of(v):
    return v if isinstance(v, str) and v.strip() else None


def id_set(v):
    if v is None:
        return frozenset()
    if isinstance(v, (str, int)):
        v = [v]
    return frozenset(str(x).strip() for x in v if x is not None and str(x).strip())


# --------------------------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------------------------

def name_rule(domain, fact_type, pred_name, pred_ids, gold_name, gold_ids):
    """Do two names mean the same thing? Returns the first rule that says yes, or None.

    1. concept_id    the two sides share a concept id (RxNorm, SNOMED, a SKU, your own ids).
    2. both_unnamed  neither side has a name ("no known allergies" names nothing).
    3. canonical     equal after canonicalization: canon(), then the type's vocabulary rewrites every
                     alias to its canonical form and removes drop_words.
    4. token_subset  the tokens of the shorter name are all in the longer one. The shorter name needs a
                     token with a letter, and each of its non-numeric tokens must be at least
                     matching.min_subset_token_len long. Never applies to a look-alike pair.
    """
    if pred_ids and gold_ids and (pred_ids & gold_ids):
        return "concept_id"
    pn, gn = text_of(pred_name), text_of(gold_name)
    if not pn and not gn:
        return "both_unnamed"
    if not pn or not gn:
        return None
    vocab = domain.vocab_for(fact_type)
    key = vocab.key if vocab else domain.canon
    ka, kb = key(pn), key(gn)
    if ka and ka == kb:
        return "canonical"
    if vocab and vocab.is_look_alike(pn, gn):
        return None
    ta, tb = set(ka.split()), set(kb.split())
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    n = domain.min_subset_token_len
    if short and short <= long_ and all(t.isdigit() or len(t) >= n for t in short) \
            and any(any(c.isalpha() for c in t) for t in short):
        return "token_subset"
    return None


def is_underspecified(domain, fact_type, pred_name, gold_name):
    """Gold names a specific item and the prediction names only its category
    ("blood thinner" for "warfarin"). A weaker error than a wrong name: reported as its own class."""
    vocab = domain.vocab_for(fact_type)
    if not vocab or not text_of(pred_name) or not text_of(gold_name):
        return False
    if not vocab.is_category_name(pred_name) or vocab.is_category_name(gold_name):
        return False
    return vocab.key(pred_name) in vocab.categories(gold_name)


# --------------------------------------------------------------------------------------------
# Attributes
# --------------------------------------------------------------------------------------------

def _empty(v):
    return v is None or v == "" or v == [] or v == {}


# A plain decimal number written as text: "36", "-3", "1.0", ".5". ASCII digits only, so "²" stays text.
_NUMERIC = re.compile(r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def _as_set(v):
    out = set()
    for x in (v if isinstance(v, (list, tuple, set)) else [v]):
        if isinstance(x, bool):
            out.add(str(x).lower())
        elif isinstance(x, int) or (isinstance(x, float) and x.is_integer()):
            out.add(int(x))
        elif isinstance(x, float):
            out.add(x)
        else:
            s = str(x).strip().lower()
            if _NUMERIC.fullmatch(s):
                n = float(s)
                out.add(int(n) if n.is_integer() else n)
            else:
                out.add(s)
    return out


def attr_equal(domain, spec, pred_value, gold_value):
    """Compare one attribute. Empty only equals empty.

    exact   ==
    canon   equal after canon()
    set     equal as sets (a scalar is a one-item set; "36" and 36 are the same item)
    date    ISO strings: the prediction must be at least as precise as gold and agree on gold's prefix
            (gold "2026-03" accepts "2026-03-02", rejects "2026")
    number  equal as numbers, within `tolerance`
    """
    if _empty(pred_value) and _empty(gold_value):
        return True
    if _empty(pred_value) or _empty(gold_value):
        return False
    how = spec["compare"]
    if how == "canon":
        return domain.canon(pred_value) == domain.canon(gold_value)
    if how == "set":
        return _as_set(pred_value) == _as_set(gold_value)
    if how == "date":
        p, g = str(pred_value), str(gold_value)
        return len(p) >= len(g) and p[:len(g)] == g
    if how == "number":
        try:
            return abs(float(pred_value) - float(gold_value)) <= spec["tolerance"]
        except (TypeError, ValueError):
            return False
    return pred_value == gold_value


def compare(domain, pred, gold):
    """Field-by-field verdict for one candidate pair of prepared facts."""
    rule = name_rule(domain, gold["type"], pred["name"], pred["ids"], gold["name"], gold["ids"])
    bad = [a for a, spec in domain.attributes.items()
           if spec["strict"] and not attr_equal(domain, spec, pred["attrs"].get(a), gold["attrs"].get(a))]
    intent_ok = pred["intent"] == gold["intent"]
    return {"name_rule": rule, "name": rule is not None, "intent": intent_ok, "attrs": not bad,
            "bad_attrs": bad, "full": rule is not None and intent_ok and not bad}


# --------------------------------------------------------------------------------------------
# Assignment
# --------------------------------------------------------------------------------------------

def candidates(domain, gold, preds, g_idx, p_idx, overlap_of):
    """Every (gold, prediction) pair of equal type whose spans overlap at >= tau."""
    out = []
    for gi in g_idx:
        g = gold[gi]
        if not g["cands"]:
            continue
        for pi in p_idx:
            p = preds[pi]
            if not p["cands"] or p["type"] != g["type"]:
                continue
            ov = overlap_of(gi, pi)
            if ov < domain.tau:
                continue
            info = compare(domain, p, g)
            info["overlap"] = ov
            out.append((gi, pi, info))
    return out


def assign(domain, cands):
    """One-to-one assignment. Returns {gold_index: (pred_index, info)}.

    greedy   candidate pairs sorted by (full match, name, intent, attributes, overlap) descending, ties
             by gold order then prediction order; take each pair whose two facts are both still free.
    optimal  maximum-weight bipartite assignment (Hungarian) over the same candidates, with the weight
             1000*full + 100*name + 10*intent + 5*attributes + overlap + 1.

    Both are deterministic. Greedy is the default: it is easy to explain and to check by hand, and on
    real notes the two rarely differ. Use optimal when facts of one type sit densely on shared spans.
    """
    if domain.assignment == "optimal":
        return _assign_optimal(cands)
    order = sorted(cands, key=lambda c: (-c[2]["full"], -c[2]["name"], -c[2]["intent"], -c[2]["attrs"],
                                         -c[2]["overlap"], c[0], c[1]))
    used_g, used_p, out = set(), set(), {}
    for gi, pi, info in order:
        if gi in used_g or pi in used_p:
            continue
        used_g.add(gi)
        used_p.add(pi)
        out[gi] = (pi, info)
    return out


def _weight(info):
    return 1000 * info["full"] + 100 * info["name"] + 10 * info["intent"] + 5 * info["attrs"] + info["overlap"] + 1


def _assign_optimal(cands):
    if not cands:
        return {}
    gs = sorted({c[0] for c in cands})
    ps = sorted({c[1] for c in cands})
    gpos, ppos = {g: i for i, g in enumerate(gs)}, {p: i for i, p in enumerate(ps)}
    size = max(len(gs), len(ps))
    weights = [[0.0] * size for _ in range(size)]
    infos = {}
    for gi, pi, info in cands:
        weights[gpos[gi]][ppos[pi]] = _weight(info)
        infos[(gi, pi)] = info
    out = {}
    for r, c in _hungarian_max(weights):
        if r < len(gs) and c < len(ps) and (gs[r], ps[c]) in infos:
            out[gs[r]] = (ps[c], infos[(gs[r], ps[c])])
    return out


def _hungarian_max(weights):
    """Maximum-weight perfect matching on a square matrix, O(n^3). Returns [(row, col)]."""
    n = len(weights)
    inf = float("inf")
    u, v, p, way = [0.0] * (n + 1), [0.0] * (n + 1), [0] * (n + 1), [0] * (n + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [inf] * (n + 1)
        used = [False] * (n + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], inf, 0
            for j in range(1, n + 1):
                if used[j]:
                    continue
                cur = -weights[i0 - 1][j - 1] - u[i0] - v[j]
                if cur < minv[j]:
                    minv[j], way[j] = cur, j0
                if minv[j] < delta:
                    delta, j1 = minv[j], j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
    return [(p[j] - 1, j - 1) for j in range(1, n + 1)]
