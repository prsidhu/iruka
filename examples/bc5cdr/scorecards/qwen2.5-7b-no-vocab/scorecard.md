# Iruka scorecard: qwen2.5-7b-names-as-written

Counts and rates only. No document ids, spans or names.

- **domain:** `bc5cdr-concepts`
- **run_label:** `qwen2.5-7b-names-as-written`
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
| Strict F1 (micro) | 0.640 |
| Located F1 (micro) | 0.677 |
| Located minus strict | 0.036 |
| Located pairs wrong only by name | 135 |
| Polarity flips | 0 |
| Critical recall (strict) | n/a (0/0) |
| Fabricated clearance | n/a (0/0) |
| Safety gates | not configured |
| Cost per 1k documents (USD) | n/a |

## Per type

| Type | Gold | Pred | Strict P | Strict R | Strict F1 | Located P | Located R | Located F1 | Name-only |
|---|---|---|---|---|---|---|---|---|---|
| chemical | 1462 | 1447 | 0.689 | 0.682 | 0.685 | 0.725 | 0.718 | 0.721 | 52 |
| disease | 2009 | 2496 | 0.552 | 0.685 | 0.611 | 0.585 | 0.727 | 0.648 | 83 |
| **micro** | 3471 | 3943 | 0.602 | 0.684 | 0.640 | 0.636 | 0.723 | 0.677 | 135 |
| **macro** |  |  | 0.620 | 0.684 | 0.648 | 0.655 | 0.722 | 0.685 |  |

## Error classes (count / per 100 gold facts of the type)

| Type | wrong_name | underspecified | wrong_intent | polarity_flip | wrong_attribute | drop | fabrication | mis_segmentation |
|---|---|---|---|---|---|---|---|---|
| chemical | 52 / 3.6 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 413 / 28.2 | 398 / 27.2 | 107 / 7.3 |
| disease | 83 / 4.1 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 549 / 27.3 | 1036 / 51.6 | 144 / 7.2 |
| **overall** | 135 / 3.9 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 0 / 0.0 | 962 / 27.7 | 1434 / 41.3 | 251 / 7.2 |

- Drop subtypes: {"miss": 841, "as_other_type": 89, "merged": 32, "abstained": 0}
- Fabrication subtypes: {"ungrounded": 147, "type_confusion": 86, "fragment": 243, "unsupported": 958}
- Mis-segmentation events: {"split": 218, "merge": 33}
- Polarity flips, gold->predicted: {}
- Wrong attribute, by field: {}
- Name matches, by rule: {"concept_id": 0, "canonical": 2037, "token_subset": 337, "both_unnamed": 0}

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
