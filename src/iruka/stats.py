"""Rates with intervals. Every rate in a scorecard carries its count, its n and a 95% Wilson interval,
because most safety rows have a small n and a bare percentage hides that.

The difference between two runs gets a paired bootstrap over documents, with a fixed seed."""

import math
import random

WILSON_Z = 1.959963984540054


def wilson(k, n, z=WILSON_Z):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


def rate(k, n):
    return {"count": k, "n": n, "rate": (k / n if n else None), "ci95": wilson(k, n)}


def prf(tp, fp, fn):
    """F1 = 2TP / (2TP + FP + FN). A side with nothing to divide by is None, never 0."""
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f,
            "precision_ci95": wilson(tp, tp + fp), "recall_ci95": wilson(tp, tp + fn)}


def macro(rows, key):
    vals = [r[key] for r in rows if r[key] is not None]
    return {"value": (sum(vals) / len(vals) if vals else None), "types_counted": len(vals)}


RESAMPLE_COLUMNS = ("gold", "pred", "strict_tp", "located")
DEFAULT_RESAMPLES, DEFAULT_SEED = 2000, 0


def paired_bootstrap(rows_a, rows_b, resamples=DEFAULT_RESAMPLES, seed=DEFAULT_SEED):
    """A 95% interval on (F1 of B) - (F1 of A), strict and located, by resampling documents.

    `rows_a` and `rows_b` are per-document counts in the same document order, one row per document in
    RESAMPLE_COLUMNS order. Each resample draws len(rows) documents with replacement and scores both runs
    on that same draw, so a hard document counts against both. The interval runs from the 2.5th to the
    97.5th percentile of the resampled differences.

    The draws come from random.Random(seed).random() alone, which gives the same sequence on every
    platform and Python version this package supports: same inputs, same interval.
    """
    n = len(rows_a)
    if n != len(rows_b) or not n or resamples < 1:
        return None
    docs = [(a[2], a[3], a[0] + a[1], b[2], b[3], b[0] + b[1]) for a, b in zip(rows_a, rows_b)]
    rng = random.Random(seed)
    diffs = {"strict_f1": [], "located_f1": []}
    for _ in range(resamples):
        sa = la = da = sb = lb = db = 0
        for _ in range(n):
            d = docs[int(rng.random() * n)]
            sa += d[0]; la += d[1]; da += d[2]; sb += d[3]; lb += d[4]; db += d[5]
        if da and db:  # F1 needs something to divide by on both sides
            diffs["strict_f1"].append(2 * sb / db - 2 * sa / da)
            diffs["located_f1"].append(2 * lb / db - 2 * la / da)
    out = {"unit": "document", "documents": n, "resamples": resamples, "seed": seed,
           "resamples_used": len(diffs["strict_f1"])}
    for key, vals in diffs.items():
        vals.sort()
        m = len(vals)
        out[key] = None if not m else [vals[int(0.025 * (m - 1))], vals[int(math.ceil(0.975 * (m - 1)))]]
    return out
