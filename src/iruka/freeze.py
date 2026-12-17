"""Freeze the ruler.

A lock file pins the three things that decide a score besides the model: the gold set (sha256 of the
file), the ruler (digest of the scorer version, the domain config and every vocabulary entry) and the
scorer version itself. `iruka score --lock` refuses to run when any of them has moved, so a score can
only change because the predictions changed.
"""

import datetime
import hashlib
import json

from .version import SCORER_VERSION

LOCK_FIELDS = ("gold_sha256", "ruler_digest", "scorer_version")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_lock(domain, gold_path, gold_records, frozen_on=None, note=None):
    return {
        "gold_sha256": sha256_file(gold_path),
        "ruler_digest": domain.digest(),
        "scorer_version": SCORER_VERSION,
        "domain": domain.name,
        "gold_documents": len(gold_records),
        "gold_facts": sum(len(r.get("facts") or []) for r in gold_records),
        "frozen_on": frozen_on or datetime.date.today().isoformat(),
        "note": note,
    }


def read_lock(path):
    from .config import load_json
    return load_json(path, "lock file")


def verify_lock(lock, domain, gold_path):
    """Returns a list of plain-language mismatches. Empty means the ruler has not moved."""
    now = {"gold_sha256": sha256_file(gold_path), "ruler_digest": domain.digest(), "scorer_version": SCORER_VERSION}
    why = {
        "gold_sha256": "the gold file changed",
        "ruler_digest": "the domain config or a vocabulary changed",
        "scorer_version": "the installed scorer version differs",
    }
    return ["%s: %s (locked %s, now %s)" % (k, why[k], str(lock.get(k))[:12], str(now[k])[:12])
            for k in LOCK_FIELDS if lock.get(k) != now[k]]
