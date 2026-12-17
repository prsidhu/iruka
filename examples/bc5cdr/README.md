# A public-data case: BC5CDR

The other examples are invented. This one is real: a public corpus, real model output, and numbers
anyone can reproduce. It asks one question of the scorer. **How much of a model's "miss" count is
the model, and how much is the ruler?**

[BC5CDR](https://biocreative.bioinformatics.udel.edu/tasks/biocreative-v/track-3-cdr/) is 1,500 PubMed
abstracts in which annotators marked every chemical and disease and gave each a MeSH id. The corpus is
a United States Government work in the public domain; cite Li et al., *Database* 2016. The abstracts
are not copied into this repository. `build.py` downloads the corpus and rebuilds the gold file, and
`iruka.lock.json` pins the hash that file must have.

## The setup

- **Gold.** The 500 test abstracts. An extractor reports each chemical or disease once per document,
  so the mentions of one concept in one abstract are one gold fact: 3,471 facts, 1,462 chemicals and
  2,009 diseases. A fact's span is all of its mentions. Its name is the concept as that abstract
  writes it, in its longest form ("vancomycin", not the "VCM" it is shortened to afterwards).
- **Prompt.** [`prompt.txt`](prompt.txt): list each chemical and disease once, with one mention
  copied from the text and its standard name. One invented example. No model saw a BC5CDR
  annotation, the guidelines or the vocabulary.
- **Vocabulary.** Every name the annotators gave each MeSH id across the corpus: 950 concepts that
  have more than one name, with 2,122 other names between them. It is the corpus's own statement of which names are one thing.
  One- and two-letter names are left out.

## 1. The same predictions under two rulers

Claude Haiku 5.5, scored twice. The only change is whether the scorer knows that two names are one
concept.

| | Strict F1 | Located F1 | Located pairs wrong only by name |
|---|---|---|---|
| names compared as written (`--no-vocab`) | 0.710 | 0.801 | 354 |
| with the vocabulary | 0.765 | 0.801 | 140 |

Located F1 did not move, because the model found the same facts both times. Strict F1 moved 5.5
points, with a 95% interval of 4.7 to 6.4, and none of it is a change in the model. Name-only misses
fell by 214: pairs where the model had the concept and wrote it differently from the key, such as
"sodium chloride" for "NaCl", "levodopa" for "L-dopa" and "heart failure" for "cardiac failure".

`iruka compare` will not print those two rows side by side unless you pass `--force`: they were
measured with different rulers, and it says so.

## 2. What is left is not all model error either

With the vocabulary, 140 located pairs still differ only by name. Reading them:

- Spelling: "necrotising fasciitis" and "necrotizing fasciitis", "sulphonylureas" and "sulfonylureas".
- Names the corpus never wrote out: "L-NAME" and "NG-nitro-L-arginine methyl ester".
- Real disagreements: the key says "weakness" and the model says "hemiparesis".

The scorer does not guess which is which. It reports them on their own line, so the gap between
strict (0.765) and located (0.801) is a range you can inspect, not a number to argue about.
`iruka review sheet` turns exactly these rows into a blind sheet for a person to settle.

The ruler can also be too kind, and the scorecard shows that as well. Of 2,973 name matches, 256 came
from the lenient token-subset rule, which accepts "B-cell malignancy" for "malignancies". That count is
printed so you can see how much of the score rests on it.

## 3. Where the errors are

The model was given no annotation guidelines, and the error classes show it:

| | Count | Per 100 gold facts |
|---|---|---|
| Fabrication: `unsupported` | 827 | 23.8 |
| Fabrication: `fragment` | 328 | 9.4 |
| Drop: `miss` | 314 | 9.0 |
| Wrong name | 140 | 4.0 |
| Fabrication: `type_confusion` | 28 | 0.8 |
| Fabrication: `ungrounded` | 4 | 0.1 |

- **`unsupported`** is the model listing things the annotators did not mark, such as "oxidative
  stress", "saline", "placebo" and "mortality". Most of that is a difference in what counts as a chemical
  or a disease, which a guideline in the prompt would narrow. It is why precision (0.724 located) is
  far below recall (0.897).
- **`fragment`** is one concept reported twice, as "5-FU" and again as "fluorouracil". The scorer
  pairs one with the gold fact and classes the other as a split: 328 fragments across 301 gold facts.
  A flat scorer would count each as an unrelated false positive.
- **`ungrounded`** is 4 spans out of 4,300 that are not in the abstract.

## 4. Two models, and a gap that depends on the ruler

The same prompt on a small open model, Qwen2.5-7B-Instruct, run on a laptop. `iruka compare` on the
two scorecards, both under the lock:

| Metric | haiku-5.5 | qwen2.5-7b | Change | 95% interval |
|---|---|---|---|---|
| Strict F1 | 0.765 | 0.665 | -0.100 | [-0.117, -0.084] |
| Located F1 | 0.801 | 0.677 | -0.125 | [-0.140, -0.109] |
| Name-only misses | 140 | 43 | -97 | |
| Fabrications | 1187 | 1435 | +248 | |
| Drops | 358 | 963 | +605 | |

(Five of the twelve rows. The intervals are a paired bootstrap over the 500 documents, 2,000
resamples, seed 0.)

The small model is ten points behind, and the interval is nowhere near zero. Now score both with
names compared as written:

| Ruler | haiku-5.5 | qwen2.5-7b | Change | 95% interval |
|---|---|---|---|---|
| names compared as written | 0.710 | 0.640 | -0.069 | [-0.087, -0.053] |
| with the vocabulary | 0.765 | 0.665 | -0.100 | [-0.117, -0.084] |

A string-equal scorer puts the gap at 6.9 points. It is 10.0. The naive ruler hides a third of the
difference, because it punishes the model that did what the prompt asked. The prompt asks for a
standard name. Haiku wrote one: its name differs from its span in 31% of facts. Qwen mostly copied
the span: its name differs in 10%. Copying the text agrees with a key written from the text, so a
string comparison rewards it.

The error classes say what kind of worse the small model is:

| | haiku-5.5 | qwen2.5-7b |
|---|---|---|
| Drop: `miss` | 314 | 841 |
| Fabrication: `ungrounded` (span not in the abstract) | 4 | 147 |
| Fabrication: `type_confusion` (a chemical filed as a disease, or the reverse) | 28 | 86 |
| Replies that were not valid JSON | 0 of 500 | 11 of 500 |

It misses more than twice as many facts, and it writes spans that are not in the text 147 times
against 4. Those are two different problems with two different fixes, and neither shows in one F1.
An unparsed reply is scored as an empty prediction for that abstract.

None of this is a leaderboard entry. Systems trained on BC5CDR score higher; this prompt has no
examples from it. The point is that the same 4,300 predictions read as 0.710, 0.765 or 0.801
depending on what you ask, and the scorecard shows all three with the reason for each gap. And the
gap between two models read as 6.9 points or 10.0, depending on the ruler.

## Reproduce it

```bash
python3 build.py        # downloads CDR_Data.zip (20 MB), writes gold.jsonl and the vocabulary
iruka check --domain domain.json --gold gold.jsonl
iruka score --domain domain.json --gold gold.jsonl --pred pred.haiku-5-5.jsonl --lock iruka.lock.json
iruka score --domain domain.json --gold gold.jsonl --pred pred.haiku-5-5.jsonl --no-vocab
iruka compare scorecards/haiku-5.5/scorecard.json scorecards/qwen2.5-7b/scorecard.json
```

The lock refuses to score if your rebuilt gold file or vocabulary differs from the one used here. The
scorecards behind every number above are in [`scorecards/`](scorecards/).

To run a model yourself:

```bash
export ANTHROPIC_API_KEY=...
python3 run_model.py --backend anthropic --model claude-haiku-5-5 --out pred.mine.jsonl
```

`run_model.py` also speaks to any OpenAI-compatible server (`--backend openai --base-url ...`). Models
are not deterministic, so a new run will not match the committed file fact for fact.

## How the committed predictions were made

| | Haiku | Qwen |
|---|---|---|
| Model | `claude-haiku-5-5` | `mlx-community/Qwen2.5-7B-Instruct-4bit`, the base model quantized to 4 bits |
| Run on | 17 December 2026 | 17 December 2026, an Apple M1 Pro laptop |
| Path | Claude Code print mode (`--backend claude-code`): system prompt replaced with `prompt.txt`, tools off | `mlx_lm` server (`--backend openai`), temperature 0 |
| Replies parsed | 500 of 500 | 489 of 500 |
| Reasoning | Free to reason before replying; did on 141 of 500 abstracts | None |
| Time | 10.4 s per abstract | 9.3 s per abstract, 1.3 hours in all |

A larger or unquantized 7B, or one fine-tuned on the task, would score differently. This is one small
model as it comes, not a verdict on small models.

Claude Code adds about 2,000 tokens of its own context to each call and caches the prompt, so the
token counts and the cost in the Haiku scorecard describe this path and not a plain API call. Treat
them as a record of the run, not as a price. The Qwen run has no cost figure: it ran on a laptop.

## Files

| File | What it is |
|---|---|
| `build.py` | Downloads the corpus, writes `gold.jsonl` and the vocabulary files |
| `domain.json` | Two types, the vocabulary, a price table |
| `vocab.chemical.json`, `vocab.disease.json` | The vocabulary, built by `build.py` |
| `iruka.lock.json` | The gold hash and ruler digest every score here was measured under |
| `prompt.txt`, `run_model.py` | The prompt and the runner |
| `pred.*.jsonl` | Model output: spans and names, with token usage |
| `scorecards/` | Counts and rates only |
