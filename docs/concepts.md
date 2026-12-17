# Concepts

The rules, in the order the scorer applies them, and why each is the way it is.

## 1. Locate

Every span, gold and predicted, is searched for in the document text. Nothing is taken on trust.

This is the cheapest hallucination check there is. A predicted fact whose span is not in the
document cannot have been read from the document. It never matches anything, and it is reported as
`fabrication/ungrounded`.

A span can occur more than once ("pain" twice in one note). Every occurrence is kept, and the pair of
occurrences that overlaps best is used. Without this, the scorer picks the first occurrence and calls
a correct fact about the second one a miss.

## 2. Overlap

```
overlap(A, B) = |A ∩ B| / min(|A|, |B|)
```

Two facts are a **candidate pair** when their types are equal and overlap ≥ τ (default 0.5).

The denominator is the shorter span. Gold says "Coumadin 5 mg daily", the model says "Coumadin":
overlap is 1.0. Span boundaries are a matter of annotation style. A rule that divides by the union
(Jaccard) or demands exact boundaries turns a style difference into a miss, and you will spend a week
tuning prompts to move boundaries that never mattered.

The cost is that a very long predicted span overlaps everything inside it. That is caught later, as a
`merge` event.

## 3. Compare fields

For each candidate pair:

**Name**, by the first rule that holds:

1. `concept_id`: the two sides share an id.
2. `both_unnamed`: neither has a name.
3. `canonical`: equal after canonicalization. Lowercase, punctuation to spaces, stopwords out,
   plural "s" off, then the vocabulary rewrites aliases and removes drop-words.
4. `token_subset`: every token of the shorter name is in the longer one ("caries" in "deep distal
   caries"). The shorter name needs a real word, and short tokens do not count, so "d" does not match
   "vitamin d".

Rule 4 is lenient on purpose and the scorecard counts how often it fired. If most of your matches
come from it, your gold names are long free text and your name score means less than it looks.

**Intent**: equal or not.

**Strict attributes**: each compared by its declared comparator.

## 4. Assign

Each gold fact pairs with at most one prediction and the reverse. Candidate pairs are ranked by
(full match, name, intent, attributes, overlap) and taken greedily.

Ranking by correctness before overlap matters. If two predictions sit on one gold fact, the one that
got the fields right should get the pair, even if the other's span is a closer fit. Otherwise a
correct prediction is recorded as a fabrication and a wrong one as the match.

`"assignment": "optimal"` solves the same problem as a maximum-weight matching. It differs from
greedy only when same-type facts share spans densely.

Abstained predictions are assigned in a second pass, against whatever gold the committed predictions
left free.

## 5. Class every fact

| Situation | Strict | Class |
|---|---|---|
| paired, all fields right | TP | |
| paired, something wrong | FN and FP | one class per failing field |
| gold, unpaired | FN | `drop` |
| prediction, unpaired | FP | `fabrication` |

Paired-but-wrong counts on both sides because both things are true: the gold fact was not produced
correctly, and the prediction asserts something the gold does not.

**Why `polarity_flip` is separate from `wrong_intent`.** "Planned" for "completed" is a detail.
"Active" for "negated" is the opposite claim. A scorer that files both under "intent mismatch" tells
you the model is 96% right when 1% of its output says the reverse of the source. Flips are counted
on their own, with direction, because `NEG->POS` (inventing a problem) and `POS->NEG` (erasing one)
have different costs.

**Why `underspecified` is separate from `wrong_name`.** "Blood thinner" for "warfarin" is not wrong,
it is vague. It usually has a different fix (the model needs to commit, or the note really did only
say "blood thinner" and the gold is over-specific).

**Drop subtypes** say where the gold fact went: `as_other_type` (something of another type sits on
its span), `merged` (a same-type prediction covers it but was paired to a neighbour), `abstained`,
or a true `miss`.

**Fabrication subtypes** say where the prediction came from: `ungrounded` (span not in the text),
`type_confusion` (it sits on a gold fact of another type), `fragment` (it sits on a gold fact that
another prediction already took, the usual sign of a split), or `unsupported` (it sits on nothing).

**Mis-segmentation** is counted as events and does not change P/R (the drops and fabrications it
causes are already counted): `split` is a gold fact under two or more predictions with one left
over; `merge` is a prediction over two or more gold facts with one left over.

## 6. Strict and located

- **Strict F1**: pairs with every field right.
- **Located F1**: pairs, full stop.

Read them together:

| Strict | Located | What it means |
|---|---|---|
| low | low | The model is not finding the facts. A real recall or precision problem. |
| low | high | The model finds them and fills them in differently. Look at the error classes. |
| low | high, and `name_only_misses` is most of the gap | Probably your vocabulary, not your model. |

The third row is the one that costs teams weeks.

## 7. Safety

Average F1 treats a missed allergy and a missed recall interval the same. So you declare which facts
are **critical**, and the scorecard reports on them alone:

- **Critical recall.** A critical gold fact is *caught* when a prediction pairs with it, the name
  matches and the polarity group is right. Attributes are ignored here: a caught allergy with the
  wrong date is still caught. Two figures: strict (an abstain is a miss) and flagged (an abstain
  counts, because a human will be asked).
- **Fabricated critical facts.** A predicted critical fact with no gold pair of the same polarity.
- **Fabricated clearance.** A predicted "this is absent / safe" claim that the gold contradicts
  (`conflict`) or simply does not support (`no_support`). This is the most dangerous output an
  extractor has: it tells the reader to stop looking.

Each has an optional **gate**. Gates are separate from the headline so that a model cannot buy its
way past a safety failure with good average quality.

## 8. Freeze

Three things decide a score: the predictions, the gold and the ruler. To learn anything about the
first you must hold the other two still.

- The gold file is pinned by its sha256.
- The ruler is pinned by a digest over the scorer version, every config value and every vocabulary
  entry.
- Every scorecard carries both. `compare` will not put two scorecards side by side unless both match.

When you improve the ruler (and you will: a new alias, a corrected gold label), that is a new ruler.
Re-freeze, re-score every model, and compare within the new one.

## 9. Review blind

Gold sets have errors. The usual way to find them, showing a reviewer the gold label next to the
model's and asking who is right, is biased toward the gold: it is labelled as the answer.

`iruka review sheet` removes the labels. Each distinct proposed fact is one row; what proposed it
(the gold key, model A, model B) is in a separate key file. By default only **disputed** facts are
listed, the ones the sources do not all agree on, since that is where the errors in every source
are. `iruka review tally` then gives each source an error rate, the gold key included.

Run it before you trust a gold set, and again whenever a model "regresses" on facts you believed
were settled.

## 10. Compare two runs

`iruka compare a/scorecard.json b/scorecard.json` prints the two side by side, and refuses when the
gold hash, the ruler digest or the scorer version differ.

A change in F1 comes with a 95% interval, because a gold set is a sample. With other documents the
change would have come out a little different, and the interval says how different.

1. Draw as many documents as the gold set has, at random, with repeats.
2. Score both runs on that same draw and take B's F1 minus A's.
3. Do this 2,000 times. The interval runs from the 2.5th to the 97.5th percentile of those differences.

Both runs are scored on the same draw each time. A hard document pulls both runs down together, so it
does not widen the interval on their difference. If the interval includes 0, this gold set does not show
that one run is better.

The draws start from a fixed seed (`--seed`, default 0), so the same two scorecards always give the
same interval. `--resamples 0` turns it off. With fewer than 30 documents the table says the interval is
rough. Intervals are given for strict F1 and located F1; the count rows have none.
