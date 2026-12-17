# Changelog

## 0.1.0 (unreleased) — scorer 1.2.0

First cut.

- The package is published as `iruka-eval` (the name `iruka` is taken on PyPI). The import name and the
  command are still `iruka`.
- `iruka convert langextract` reads a LangExtract JSONL file as Iruka predictions or gold. Example in
  `examples/langextract`. No scoring change.
- CI runs on Linux (Python 3.9, 3.11, 3.13, 3.15), Windows and macOS.
- `iruka compare` puts a 95% interval on the strict and located F1 change: a paired bootstrap over
  documents with a fixed seed (`--resamples`, `--seed`). Scorecards carry per-document counts in a new
  `resample` block for it; a scorecard written before this has no intervals until it is re-scored. No
  scoring change.
- README: a "How it compares" section.
- `examples/bc5cdr`: a case on public data with real output from two models. The corpus is downloaded
  by its `build.py`, not kept here.
- `scorecard.json` keeps each document's row of the `resample` block on one line.

Scorer 1.1.0 (before first release, after a code review):

- "a" is no longer a default stopword ("vitamin A" no longer equals "vitamin D").
- Clearance: a blanket clearance conflicts with any non-negative gold fact of its type; conflicts are
  limited to the prediction's own type; a clearance the gold also makes is never fabricated.
- An abstain on a gold fact another prediction already took is not "justified".
- The `set` comparator no longer truncates fractions.

Scorer 1.2.0 (before first release, after a second code review):

- `set` comparator: a number written as text is read as a number ("1.0" equals 1.0); other text such as
  "--3" or "²" stays text instead of crashing the scorer.
- Clearance: a clearance the gold makes anywhere in the document (same type, same name) is never a
  conflict, even when the prediction pairs with a different gold fact.
- An abstain on a gold fact marked `ambiguous` is justified even when another prediction took that fact.

Other fixes from that review (no scoring change):

- `review tally` skips blank rows that spreadsheet tools add at the end of a sheet.
- The review sheet places a repeated `span` at the occurrence another source pins down, so the same fact
  is not listed twice.
- `iruka check` looks for a safety rule's tags only in the vocabulary each of its types reads from.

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
