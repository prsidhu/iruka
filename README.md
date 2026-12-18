# Iruka

**An eval harness for LLM structured extraction.** It answers "is my change actually better?" for
systems that pull typed facts out of text, and it tells you *what kind* of wrong each miss is.

Named for the teacher who grades you honestly.

Python 3.9+, standard library only. Scorecards are counts and rates: they never echo your source text.

## Your extraction eval is lying to you

You change a prompt, or swap a big hosted model for a small one you own, and F1 moves two points. Is
the model worse, or is the ruler bent? For extraction the ruler bends in quiet ways:

- **The model wrote "Coumadin" and the gold key says "warfarin".** A string-equal scorer marks a
  correct extraction wrong. Do this across every brand name and abbreviation and a good model looks
  mediocre.
- **"No latex allergy" was extracted as a latex allergy.** A flat scorer counts that as one near-miss,
  the same as a wrong date. It is the opposite claim.
- **The model found the right span and got one field wrong.** Was that a miss? If you can't separate
  "didn't find it" from "found it, worded it differently", you can't tell a model problem from a
  measurement problem.
- **The gold key is wrong**, and the reviewer who checked it knew which answer was the key.
- **Someone fixed the scorer last Tuesday**, so this week's number and last week's number were
  measured with different rulers.

Each of these looks like a model problem until you fix the scorer and the points come back without
touching the model. Iruka is the scorer with those fixes built in.

Here is the first trap on the bundled demo. Same predictions, same gold. The only change is whether
the scorer knows that a brand and its generic are one drug:

| | Strict F1 | Located F1 | Located pairs wrong only by name |
|---|---|---|---|
| names compared as written (`--no-vocab`) | 0.704 | 0.981 | 13 |
| with the vocabulary layer | 0.944 | 0.981 | 0 |

Located F1 did not move: the model found the same facts both times. Twenty-four points of strict F1
were wording.

The demo is invented, so here is the same trap on public data: Claude Haiku 5.5 on the 500 test
abstracts of BC5CDR, a public corpus of chemicals and diseases.

| | Strict F1 | Located F1 | Located pairs wrong only by name |
|---|---|---|---|
| names compared as written (`--no-vocab`) | 0.710 | 0.801 | 354 |
| with the vocabulary | 0.765 | 0.801 | 140 |

Five and a half points of strict F1 (95% interval 4.7 to 6.4) were wording. The ruler also changes
how far apart two models look: a small open model trails Haiku by 6.9 points when names are compared
as written and by 10.0 with the vocabulary. The predictions, the scorecards and the steps to rebuild
them are in [examples/bc5cdr](https://github.com/prsidhu/iruka/tree/main/examples/bc5cdr/).

## What Iruka is, and is not

It is a scorer for **span-grounded, typed fact extraction**: each fact has a type, a span in the
source text, usually a name, often an intent (is it present, absent, planned, ruled out?) and some
attributes. Clinical notes, contracts, invoices, resumes, support tickets.

- It is **not a general eval framework.** General-purpose eval tools cover classification, QA and
  RAG well; for extraction they tend to leave the scorer to you or to an LLM judge. Iruka is that
  scorer, deterministic, with no model in the loop.
- It is **not a de-identification tool.** It keeps your text out of its own outputs. It does not
  scrub your data.
- It **does not run your model.** It reads a file of predictions.

## How it compares

Three open-source neighbours, and where each fits better than Iruka. The other columns are taken from
each project's README in December 2026, not from running them.

| | Iruka | [nervaluate](https://github.com/MantisAI/nervaluate) | [stickler](https://github.com/awslabs/stickler) | [ExtractBench](https://github.com/ContextualAI/extract-bench) |
|---|---|---|---|---|
| Input | typed facts with spans | entity spans or tags | nested JSON objects | PDF to JSON by schema |
| Main use | scoring your own data | scoring your own data | scoring your own data | a benchmark of 35 documents, with an evaluation suite |
| Name matching | curated vocabulary, never-match pairs | none: type and span only | exact, edit distance, fuzzy, embeddings or an LLM | exact, fuzzy or an LLM |
| Negation and polarity | its own axis, with direction | no | no | no |
| Nested objects and arrays | no: facts are flat | no | yes, with field weights | yes |
| A model inside the scorer | never | never | optional | optional |
| Pinned ruler, blind gold review | yes | no | no | no |

- Your facts are grounded in text and a wrong polarity is costly: Iruka.
- You only need span and type agreement for NER: nervaluate is smaller and well known.
- Your output is a nested document with no spans, such as an invoice object: stickler.
- You want to rank extractors on a shared public set: ExtractBench.

## Quickstart

```bash
pip install iruka-eval      # no dependencies; the command is `iruka`

git clone https://github.com/prsidhu/iruka && cd iruka/examples/dental   # the demo files
iruka check  --domain domain.json --gold gold.jsonl
iruka score  --domain domain.json --gold gold.jsonl --pred pred.hosted-large.jsonl \
             --label hosted-large --lock iruka.lock.json --out-dir out/hosted-large
iruka score  --domain domain.json --gold gold.jsonl --pred pred.small-student.jsonl \
             --label small-student --lock iruka.lock.json --gpu-usd-per-hour 1.2 --out-dir out/small-student
iruka compare out/hosted-large/scorecard.json out/small-student/scorecard.json
```

```
| Metric                      | hosted-large | small-student | Change | 95% interval     |
| Strict F1                   | 0.944        | 0.811         | -0.133 | [-0.195, -0.068] |
| Located F1                  | 0.981        | 0.925         | -0.057 | [-0.098, -0.018] |
| Polarity flips              | 0            | 2             | +2     |                  |
| Critical recall (strict)    | 1.000        | 0.615         | -0.385 |                  |
| Fabricated clearance        | 0            | 1             | +1     |                  |
| Safety gates                | pass         | FAIL          |        |                  |
| Cost per 1k documents (USD) | 8.617        | 0.145         | -8.473 |                  |
```

(Seven of the twelve rows. The interval is a paired bootstrap over documents with a fixed seed; the
demo has ten documents, so `compare` also prints that the interval is rough.)

The small model is sixty times cheaper and thirteen points behind on strict F1. That is not the
reason it can't ship. It can't ship because it turned an allergy into "no allergy", and the scorecard
says so on its own line. (All demo data is invented. See [examples/dental](https://github.com/prsidhu/iruka/tree/main/examples/dental/).)

From Python:

```python
from iruka import load_domain, score

card = score(gold_records, pred_records, load_domain("domain.json"))
card["headline"]["strict_f1"]
```

### Inputs

Two JSONL files, one record per document. Full reference: [docs/data-format.md](https://github.com/prsidhu/iruka/blob/main/docs/data-format.md).

```jsonc
// gold.jsonl
{"id": "note-01", "text": "Pt reports taking Coumadin 5 mg daily...",
 "facts": [{"type": "medication", "span": "Coumadin 5 mg daily", "name": "warfarin", "intent": "active"}]}

// pred.jsonl  (no text; spans are located in the gold record's text)
{"id": "note-01",
 "facts": [{"type": "medication", "span": "Coumadin", "name": "Coumadin", "intent": "active"}],
 "usage": {"input_tokens": 880, "output_tokens": 340}}
```

### Outputs

- `scorecard.json`, `scorecard.md`: counts, rates and 95% intervals. No document ids, spans or names.
- stdout: the headline numbers.
- Per-fact detail, for debugging, only when you ask for it by path (`--detail-out`). That file holds
  your data; treat it accordingly.

## Core concepts

Anyone can write an F1. These are the decisions underneath it. Longer version, with the reasoning:
[docs/concepts.md](https://github.com/prsidhu/iruka/blob/main/docs/concepts.md).

**Matching.** A predicted fact and a gold fact are a candidate pair when they have the same type and
their spans overlap by at least τ (default 0.5) of the *shorter* span, so a tight span inside a
generous one still pairs. Spans are located in the text, not trusted: a predicted span that is not in
the document can never match. Pairs are assigned one-to-one, greedy by default, optimal (Hungarian) on
request. Discontinuous spans and explicit offsets are supported.

**Name normalization.** Two names match by the first rule that holds: a shared concept id, both
unnamed, equal after canonicalization, or token-subset. Canonicalization runs through a **pluggable
vocabulary**: aliases to canonical forms, category names, words to ignore, shorthand too ambiguous to
rewrite, and look-alike pairs that must never match. The scorecard says how many matches came from
each rule, so you can see how much you are leaning on the lenient ones.

**Polarity is its own axis.** Intents are grouped (say POS, NEG, CONTRA). A wrong intent inside a
group ("planned" for "completed") is `wrong_intent`. A wrong intent across groups is a
`polarity_flip`, always reported with its direction.

**Strict vs located.** *Strict* needs the name, the intent and every strict attribute right.
*Located* needs only the type and the span. The gap between them is how much of your "miss" count is
facts the model found and filled in differently, and `name_only_misses` says how much of that gap is
wording alone.

**Safety weighting.** You say which facts are critical (by type, intent and vocabulary tag) and which
claims are *clearances* ("no known allergies"). Iruka reports recall on the critical facts, how many
predicted critical facts are fabricated, and fabricated clearances: a "safe" claim the gold
contradicts or does not support. Each can be a gate with a threshold, and `--enforce-gates` turns a
failed gate into a non-zero exit for CI.

**Abstention.** A prediction can be marked `abstain`. It leaves precision and recall (the gold fact
it covers is still a miss) and is scored separately: how often the model abstains, and how often it
was right to.

## The error taxonomy

The diagnostic part. Per type, as counts and as rates per 100 gold facts:

| Class | Meaning | Subtypes |
|---|---|---|
| `wrong_name` | paired; the names do not match by any rule | |
| `underspecified` | paired; gold names an item, the prediction names only its category | |
| `wrong_intent` | paired; intent differs inside one polarity group | |
| `polarity_flip` | paired; intent differs across polarity groups | direction, e.g. `NEG->POS` |
| `wrong_attribute` | paired; a strict attribute differs | by field |
| `drop` | gold fact with no committed prediction | `miss`, `as_other_type`, `merged`, `abstained` |
| `fabrication` | prediction with no gold fact | `ungrounded`, `type_confusion`, `fragment`, `unsupported` |
| `mis_segmentation` | one fact predicted as several, or several as one | `split`, `merge` |

A paired-but-wrong fact is a strict false negative *and* a strict false positive, and it is classed
by every field that fails. "Extracted as another type" shows up on both sides: a `drop/as_other_type`
and a `fabrication/type_confusion`.

## Gold-set discipline

**Freeze the ruler.**

```bash
iruka freeze --domain domain.json --gold gold.jsonl --out iruka.lock.json
iruka score  ... --lock iruka.lock.json
```

The lock pins the gold file's hash and the **ruler digest**: one hash over the scorer version, the
whole domain config and every vocabulary entry. `score --lock` refuses to run if either moved, and
`compare` refuses two scorecards with different digests. A score can then only change because the
predictions changed. When you do improve the ruler, re-freeze and re-score every model you compare.

**Review blind.**

```bash
iruka review sheet --domain domain.json --gold gold.jsonl \
      --pred a=pred.hosted-large.jsonl --pred b=pred.small-student.jsonl --out-dir review/
# a human fills in the "verdict" column: correct / wrong / unsure
iruka review tally --sheet review/review-sheet.csv --key review/review-key.json
```

The sheet lists facts with their source hidden. Identical proposals collapse into one row, rows are
shuffled with a seed, and the mapping back to sources lives in a key file the reviewer never sees.
The gold key is one of the sources on purpose: a reviewer who can see which answer is the key sides
with the key, and a non-blind check will tell you your gold is cleaner than it is. The tally gives an
error rate per source, gold included, with an interval.

## Adapting to your domain

Everything domain-specific is one JSON file. Nothing in the scorer knows about teeth.

1. List your `types`.
2. Group your intents under `polarity` (or leave it out if your facts have no intent).
3. Declare `attributes` and which are strict (`set`, `date`, `number`, `canon`, `exact` comparators).
4. Write a vocabulary for the types whose names have synonyms. Start small: run with `--no-vocab`,
   look at `name_only_misses`, read the detail file, add the aliases you find.
5. Optionally declare `safety` rules and gates, and a `pricing` table.
6. `iruka check`, then `iruka freeze`.

[examples/invoices](https://github.com/prsidhu/iruka/tree/main/examples/invoices/) is the same scorer on invoices, with no intents and no
safety block. [examples/bc5cdr](https://github.com/prsidhu/iruka/tree/main/examples/bc5cdr/) is a public corpus with real model output.
Config reference: [docs/data-format.md](https://github.com/prsidhu/iruka/blob/main/docs/data-format.md).

### Already using LangExtract?

[LangExtract](https://github.com/google/langextract) grounds each extraction to a character span and
saves a JSONL file. Iruka reads that file as predictions:

```bash
iruka convert langextract --in extraction_results.jsonl --out pred.jsonl --intent-attr status
iruka score --domain domain.json --gold gold.jsonl --pred pred.jsonl
```

Worked example: [examples/langextract](https://github.com/prsidhu/iruka/tree/main/examples/langextract/).

## FAQ and design decisions

**Why no LLM judge?** A judge is another model whose errors you now have to measure. A deterministic
scorer gives the same answer every run, costs nothing and can be pinned by a hash. Use a judge for
the things rules cannot express, after you have this baseline.

**Why greedy assignment by default?** You can check it by hand, and on ordinary documents it agrees
with the optimal assignment. Set `"assignment": "optimal"` when many same-type facts share spans.

**Why is the overlap denominator the shorter span?** Annotators and models disagree about span
boundaries far more than about facts. A boundary rule that punishes a longer span turns a style
difference into a miss.

**Why are safety recall figures so wide?** Because n is small, and every rate is printed with its
count and a Wilson interval so you see that. If your gold has thirty critical facts, you cannot
claim 98% recall from it, and the scorecard will not let you pretend.

**Is a two-point change real?** `iruka compare` puts a 95% interval on each F1 change: it redraws the
documents 2,000 times, scores both runs on each draw, and reports the middle 95% of the differences.
If the interval includes 0, the gold set cannot tell the two runs apart. The seed is fixed, so the
interval is the same on every run.

**A gate says "not evaluable".** There was nothing to measure (no critical gold facts, say). That is
reported as neither pass nor fail.

More: [docs/design-decisions.md](https://github.com/prsidhu/iruka/blob/main/docs/design-decisions.md).

## Development

```bash
python -m unittest          # no dependencies
python examples/dental/make_demo.py   # rebuild the demo data
```

The demo's ruler digest is pinned in the tests, so a change to a scoring default fails CI until
`SCORER_VERSION` is bumped and the digest re-pinned. The repo is held to its own rule.

The rules for a change are in [CONTRIBUTING.md](https://github.com/prsidhu/iruka/blob/main/CONTRIBUTING.md). To report a security problem, see
[SECURITY.md](https://github.com/prsidhu/iruka/blob/main/SECURITY.md).

## License

MIT. See [LICENSE](https://github.com/prsidhu/iruka/blob/main/LICENSE).
