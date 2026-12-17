# Iruka scorecard: haiku-5.5-names-as-written

Counts and rates only. No document ids, spans or names.

- **domain:** `bc5cdr-concepts`
- **run_label:** `haiku-5.5-names-as-written`
- **run_date:** `2026-12-17`
- **scorer_version:** `1.2.0`
- **ruler_digest:** `ef94516d35ac691727102b59a29fe48399d74427c4dfa514d124c2eb6438d7a9`
- **gold_sha256:** `fff5fe16680f14bf27cffbabe4b18149c60e35a8a87aee95bbb4ad0e2aff54af`
- **tau_span:** `0.5`
- **assignment:** `greedy`
- **vocab_versions:** `[]`
- **vocabulary disabled for this run** (`--no-vocab`): names are compared as written

## Headline

| Metric | Value |
|---|---|
| Strict F1 (micro) | 0.710 |
| Located F1 (micro) | 0.801 |
| Located minus strict | 0.091 |
| Located pairs wrong only by name | 354 |
| Polarity flips | 0 |
| Critical recall (strict) | n/a (0/0) |
| Fabricated clearance | n/a (0/0) |
| Safety gates | not configured |
| Cost per 1k documents (USD) | 0.2853 |

## Per type

| Type | Gold | Pred | Strict P | Strict R | Strict F1 | Located P | Located R | Located F1 | Name-only |
|---|---|---|---|---|---|---|---|---|---|
| chemical | 1462 | 1948 | 0.624 | 0.831 | 0.713 | 0.697 | 0.929 | 0.796 | 143 |
| disease | 2009 | 2352 | 0.656 | 0.768 | 0.708 | 0.746 | 0.873 | 0.804 | 211 |
| **micro** | 3471 | 4300 | 0.641 | 0.795 | 0.710 | 0.724 | 0.897 | 0.801 | 354 |
| **macro** |  |  | 0.640 | 0.800 | 0.710 | 0.721 | 0.901 | 0.800 |  |

## Error classes (count / per 100 gold facts of the type)

| Type | wrong_name | underspecified | wrong_intent | polarity_flip | wrong_attribute | drop | fabrication | mis_segmentation |
|---|---|---|---|---|---|---|---|---|
| chemical | 143 / 9.8 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 104 / 7.1 | 590 / 40.4 | 136 / 9.3 |
| disease | 211 / 10.5 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 255 / 12.7 | 598 / 29.8 | 192 / 9.6 |
| **overall** | 354 / 10.2 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 359 / 10.3 | 1188 / 34.2 | 328 / 9.4 |

- Drop subtypes: {"miss": 314, "as_other_type": 18, "merged": 27, "abstained": 0}
- Fabrication subtypes: {"ungrounded": 4, "type_confusion": 28, "fragment": 329, "unsupported": 827}
- Mis-segmentation events: {"split": 300, "merge": 28}
- Polarity flips, gold->predicted: {}
- Wrong attribute, by field: {}
- Name matches, by rule: {"concept_id": 0, "canonical": 2420, "token_subset": 338, "both_unnamed": 0}

## Calibration

- predictions: 4300, abstained: 0
- abstain rate: n/a
- abstain precision: n/a

## Cost

- documents_scored: 500
- documents_with_usage: 500
- model_id: "claude-haiku-5-5"
- cost_basis: "tokens"
- prices_as_of: "2026-12-17"
- cost_per_1k_documents_usd: 0.2853483
- mean_per_document: {"input_tokens": 2.0, "output_tokens": 509.456, "cache_read_tokens": 3042.03, "cache_write_tokens": 0.0, "wall_ms": 10423.746}
- note: null

## Hygiene

- documents: 500
- documents_missing_prediction: 0
- documents_empty_prediction: 0
- gold_facts: 3471
- gold_ungrounded: 0
- gold_located_fold: 0
- gold_unknown_type: 0
- pred_facts: 4300
- pred_invalid_type: 0
- pred_ungrounded: 4
- pred_located_fold: 9
- pred_abstained: 0
- pred_records: 500
- pred_records_not_in_gold: 0
- pred_records_duplicate_ignored: 0
