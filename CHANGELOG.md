# Changelog

## 0.1.0 (unreleased) — scorer 1.1.0

First cut.

Scorer 1.1.0 (before first release, after a code review):

- "a" is no longer a default stopword ("vitamin A" no longer equals "vitamin D").
- Clearance: a blanket clearance conflicts with any non-negative gold fact of its type; conflicts are
  limited to the prediction's own type; a clearance the gold also makes is never fabricated.
- An abstain on a gold fact another prediction already took is not "justified".
- The `set` comparator no longer truncates fractions.

- Span location, overlap matching, greedy and optimal one-to-one assignment.
- Tiered name matching with a pluggable vocabulary (aliases, categories, ambiguous terms, look-alikes).
- Polarity groups; `polarity_flip` separate from `wrong_intent`.
- Error taxonomy with drop, fabrication and mis-segmentation subtypes.
- Strict and located P/R/F1, per type, micro and macro.
- Safety block: critical recall, fabricated critical facts, fabricated clearances, gates.
- Abstention and calibration.
- Lock file (gold sha256 + ruler digest); `compare` refuses mismatched rulers.
- Blind review sheet and tally.
- Cost per 1,000 documents.
- Synthetic dental and invoice examples.
