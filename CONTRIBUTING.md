# Contributing

Iruka is an eval harness for LLM structured extraction. It is Python 3.9+ and uses the standard
library only. Read `docs/concepts.md` for the scoring rules and `docs/design-decisions.md` before
reopening a design choice: most of them were argued once already, and the reasons are written down.

## Set up and test

```
uv venv .venv && uv pip install -e . --python .venv/bin/python     # or: python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m unittest                                       # run first, and before every commit
.venv/bin/python -m unittest tests.test_scoring                    # one file
python3 examples/dental/make_demo.py                               # rebuild the demo data
```

CI runs the tests on Linux (Python 3.9 to 3.15), Windows and macOS.

## Rules

1. **No real data.** Every note, name, vocabulary entry and number here is invented or public
   knowledge. Nothing from a private dataset, vocabulary or eval run goes in: not in code, fixtures,
   docs or commit messages.
   - `examples/bc5cdr` is the one place with real public data (the BC5CDR corpus, a US Government
     work). `build.py` downloads the corpus and `gold.jsonl` is git-ignored. Do not commit abstracts.
2. **Scorecards hold no source text.** `scorecard.json`, `scorecard.md` and stdout carry counts, rates
   and labels from the config only: no document ids, spans or names. Text goes only into files the
   user asks for by path (`--detail-out`, the review sheet). A test enforces this.
3. **No dependencies.** If a change seems to need a package, find the standard-library way or open an
   issue first.
4. **The ruler is frozen.** `tests/test_demo_and_cli.py` pins the demo's ruler digest.
   - Changed a scoring rule or a default constant: bump `SCORER_VERSION` in `src/iruka/version.py`,
     re-pin the digest, re-freeze `examples/dental/iruka.lock.json`, and note it in `CHANGELOG.md`.
   - Changed the demo config or vocabulary only: re-pin and re-freeze, with no version bump.
   - `__version__` is the package version and moves on any release.
5. **Demo files are generated.** Edit `examples/dental/make_demo.py` and run it. Do not hand-edit
   `gold.jsonl` or `pred.*.jsonl`; a test compares them to the builder's output.
6. **Numbers in the docs are real outputs.** The READMEs quote scores from committed scorecards. If a
   change moves them, re-run the commands and update the text. Tests check the BC5CDR numbers.
7. **Stay extraction-specific.** Not a general eval framework, not a de-identification tool, and no
   LLM judge in the scorer.
8. **Errors are sentences.** A bad config or input file exits 2 with a plain message, never a
   traceback.

## Code map

- `src/iruka/text.py`: canonicalization, span location, overlap
- `src/iruka/vocab.py`: the vocabulary layer (aliases, categories, ambiguous terms, look-alikes)
- `src/iruka/config.py`: the domain config, validation, the ruler digest
- `src/iruka/matching.py`: name rules, attribute comparators, greedy and optimal assignment
- `src/iruka/scoring.py`: per-document scoring: outcomes, error classes, safety flags
- `src/iruka/scorecard.py`: aggregation and the `score()` API
- `src/iruka/report.py`: Markdown, the compare table, opt-in detail rows
- `src/iruka/freeze.py`, `review.py`, `cost.py`, `stats.py`: lock files, blind review, cost, intervals
- `src/iruka/adapters.py`: other tools' output as Iruka records (LangExtract); shape changes only
- `src/iruka/cli.py`: `check`, `freeze`, `score`, `compare`, `review sheet|tally`, `convert langextract`

## Pull requests

Keep a change to one idea, add a test that fails without it, and add a line to `CHANGELOG.md`. A
change to scoring needs the version bump in rule 4 and a sentence on why in
`docs/design-decisions.md`.
