"""Rates with intervals. Every rate in a scorecard carries its count, its n and a 95% Wilson interval,
because most safety rows have a small n and a bare percentage hides that."""

import math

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
