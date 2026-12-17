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

None of this is a leaderboard entry. Systems trained on BC5CDR score higher; this prompt has no
examples from it. The point is that the same 4,300 predictions read as 0.710, 0.765 or 0.801
depending on what you ask, and the scorecard shows all three with the reason for each gap.

## Reproduce it

```bash
python3 build.py        # downloads CDR_Data.zip (20 MB), writes gold.jsonl and the vocabulary
iruka check --domain domain.json --gold gold.jsonl
iruka score --domain domain.json --gold gold.jsonl --pred pred.haiku-5-5.jsonl --lock iruka.lock.json
iruka score --domain domain.json --gold gold.jsonl --pred pred.haiku-5-5.jsonl --no-vocab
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

| | |
|---|---|
| Model | `claude-haiku-5-5`, 17 December 2026 |
| Path | Claude Code print mode (`run_model.py --backend claude-code`): system prompt replaced with `prompt.txt`, tools off |
| Replies parsed | 500 of 500 |
| Reasoning | The model was free to reason before replying, and did on 141 of 500 abstracts |

Claude Code adds about 2,000 tokens of its own context to each call and caches the prompt, so the
token counts and the cost in the scorecard describe this path and not a plain API call. Treat them as
a record of the run, not as a price.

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
