# Iruka scorecard: qwen2.5-7b

Counts and rates only. No document ids, spans or names.

- **domain:** `bc5cdr-concepts`
- **run_label:** `qwen2.5-7b`
- **run_date:** `2026-12-17`
- **scorer_version:** `1.2.0`
- **ruler_digest:** `dd2db5158b5626d401fc75f955dfbf5706f69f72f7e4c2a00d8a15526d75728d`
- **gold_sha256:** `fff5fe16680f14bf27cffbabe4b18149c60e35a8a87aee95bbb4ad0e2aff54af`
- **tau_span:** `0.5`
- **assignment:** `greedy`
- **vocab_versions:** `['bc5cdr-corpus-1', 'bc5cdr-corpus-1']`

## Headline

| Metric | Value |
|---|---|
| Strict F1 (micro) | 0.665 |
| Located F1 (micro) | 0.677 |
| Located minus strict | 0.012 |
| Located pairs wrong only by name | 43 |
| Polarity flips | 0 |
| Critical recall (strict) | n/a (0/0) |
| Fabricated clearance | n/a (0/0) |
| Safety gates | not configured |
| Cost per 1k documents (USD) | n/a |

## Per type

| Type | Gold | Pred | Strict P | Strict R | Strict F1 | Located P | Located R | Located F1 | Name-only |
|---|---|---|---|---|---|---|---|---|---|
| chemical | 1462 | 1447 | 0.709 | 0.702 | 0.705 | 0.724 | 0.717 | 0.721 | 22 |
| disease | 2009 | 2496 | 0.577 | 0.716 | 0.639 | 0.585 | 0.727 | 0.648 | 21 |
| **micro** | 3471 | 3943 | 0.625 | 0.710 | 0.665 | 0.636 | 0.723 | 0.677 | 43 |
| **macro** |  |  | 0.643 | 0.709 | 0.672 | 0.655 | 0.722 | 0.684 |  |

## Error classes (count / per 100 gold facts of the type)

| Type | wrong_name | underspecified | wrong_intent | polarity_flip | wrong_attribute | drop | fabrication | mis_segmentation |
|---|---|---|---|---|---|---|---|---|
| chemical | 22 / 1.5 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 414 / 28.3 | 399 / 27.3 | 109 / 7.5 |
| disease | 21 / 1.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 549 / 27.3 | 1036 / 51.6 | 144 / 7.2 |
| **overall** | 43 / 1.2 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 963 / 27.7 | 1435 / 41.3 | 253 / 7.3 |

- Drop subtypes: {"miss": 841, "as_other_type": 89, "merged": 33, "abstained": 0}
- Fabrication subtypes: {"ungrounded": 147, "type_confusion": 86, "fragment": 244, "unsupported": 958}
- Mis-segmentation events: {"split": 219, "merge": 34}
- Polarity flips, gold->predicted: {}
- Wrong attribute, by field: {}
- Name matches, by rule: {"concept_id": 0, "canonical": 2166, "token_subset": 299, "both_unnamed": 0}

## Calibration

- predictions: 3943, abstained: 0
- abstain rate: n/a
- abstain precision: n/a

## Cost

- documents_scored: 500
- documents_with_usage: 500
- model_id: "qwen2.5-7b-instruct-4bit"
- cost_basis: null
- prices_as_of: "2026-12-17"
- cost_per_1k_documents_usd: null
- mean_per_document: {"input_tokens": 624.53, "output_tokens": 249.622, "cache_read_tokens": 0.0, "cache_write_tokens": 0.0, "wall_ms": 9291.608}
- note: "model id not in the domain's price table"

## Hygiene

- documents: 500
- documents_missing_prediction: 0
- documents_empty_prediction: 11
- gold_facts: 3471
- gold_ungrounded: 0
- gold_located_fold: 0
- gold_unknown_type: 0
- pred_facts: 3943
- pred_invalid_type: 0
- pred_ungrounded: 147
- pred_located_fold: 109
- pred_abstained: 0
- pred_records: 500
- pred_records_not_in_gold: 0
- pred_records_duplicate_ignored: 0
