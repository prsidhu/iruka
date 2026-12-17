"""Iruka: an eval harness for LLM structured extraction.

    from iruka import load_domain, score
    card = score(gold_records, pred_records, load_domain("domain.json"))
"""

from .config import Domain, load_domain
from .scorecard import score
from .version import SCORER_VERSION, __version__

__all__ = ["Domain", "load_domain", "score", "SCORER_VERSION", "__version__"]
