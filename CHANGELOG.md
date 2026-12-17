# Changelog

## 0.1.0 (unreleased) — scorer 1.0.0

First cut.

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
