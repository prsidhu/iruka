"""Cost per 1,000 documents, next to quality.

Prediction records may carry `usage`:
    {"input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "wall_ms"}

Token prices come from the domain config, so they are dated and part of the ruler:
    "pricing": {"as_of": "2026-01-01",
                "models": {"my-model": {"in": 1.0, "out": 5.0, "cache_read": 0.1, "cache_write": 1.25}}}
(USD per million tokens.) A self-hosted model is costed by wall time instead: --gpu-usd-per-hour.
"""

USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "wall_ms")
PRICE_FIELDS = (("input_tokens", "in"), ("output_tokens", "out"), ("cache_read_tokens", "cache_read"),
                ("cache_write_tokens", "cache_write"))


def cost_block(domain, usages, model_id=None, gpu_usd_per_hour=None):
    """usages: one entry per scored document (None when it carried no usage)."""
    present = [u for u in usages if u]
    out = {"documents_scored": len(usages), "documents_with_usage": len(present), "model_id": model_id,
           "cost_basis": None, "prices_as_of": domain.pricing.get("as_of"), "cost_per_1k_documents_usd": None,
           "mean_per_document": None, "note": None}
    if not present:
        out["note"] = "no usage recorded"
        return out
    out["mean_per_document"] = {f: sum((u.get(f) or 0) for u in present) / len(present) for f in USAGE_FIELDS}
    if gpu_usd_per_hour is not None:
        out["cost_basis"] = "gpu_hour"
        out["gpu_usd_per_hour"] = gpu_usd_per_hour
        costs = [(u.get("wall_ms") or 0) / 3_600_000 * gpu_usd_per_hour for u in present]
    else:
        prices = (domain.pricing.get("models") or {}).get(model_id)
        if prices is None:
            out["note"] = "model id not in the domain's price table"
            return out
        out["cost_basis"] = "tokens"
        costs = [sum((u.get(f) or 0) * prices.get(k, 0) for f, k in PRICE_FIELDS) / 1e6 for u in present]
    out["cost_per_1k_documents_usd"] = 1000 * sum(costs) / len(costs)
    return out
