# Design decisions

Short records of choices that someone will want to reopen. Each says what was chosen and what it costs.

**Deterministic rules, no model in the scorer.**
A scorer has to be the one fixed point. An LLM judge drifts with its own version, costs money per run
and cannot be pinned by a hash. Cost: rules cannot judge paraphrase or clinical equivalence beyond what
the vocabulary states. That is what the vocabulary and the blind review are for.

**Standard library only.**
An eval harness runs in CI, in notebooks and inside locked-down environments with sensitive data.
No dependencies means nothing to audit and nothing to break. Cost: no YAML config, no dataframe output.

**Outputs hold no source text.**
Scorecards are meant to be pasted into pull requests, chat and dashboards. If they could contain a
span, eventually one would. So the scorecard is built only from counts and from labels that come from
the config. Text appears only in files the user asks for by path: the detail file and the review sheet.
Cost: you need `--detail-out` to debug a specific miss.

**Overlap divides by the shorter span.**
See [concepts](concepts.md#2-overlap). Cost: a long prediction overlaps everything under it; `merge`
events and one-to-one assignment contain that.

**Greedy assignment is the default.**
It can be reproduced by hand from the documented sort order, which matters when you are arguing about
one fact. Optimal assignment is available. Cost: in dense overlaps greedy can leave a pair unmade.

**A paired-but-wrong fact is both a false negative and a false positive.**
The alternative, counting it once, makes precision and recall depend on an arbitrary choice of side.
Cost: one mistake moves both numbers. Located F1 and the error classes are there to show that.

**Abstains are outside precision and recall.**
An abstain is not a claim, so it is not a false positive, and the gold fact was not delivered, so it is
still a miss. Counting abstains as correct would reward a model for abstaining on everything. They get
their own block, and safety recall is reported both ways.

**An intent outside every polarity group flips.**
If the config does not say two intents share a polarity, the scorer does not assume it. `iruka check`
lists ungrouped intents in the gold so this is a config fix, not a surprise.

**Predictions with a type outside the schema are not scored.**
They cannot be assigned to a per-type row. They are counted in `hygiene.pred_invalid_type`. If that
number is not zero, fix the adapter or the extractor's schema before reading anything else.

**A gate with nothing to measure is "not evaluable", not a pass.**
A gold set with no critical facts cannot certify critical recall. `--enforce-gates` warns and exits 0 in
that case: failing would break CI for every domain slice that happens to hold no critical fact. A rule
that can never match (a tag no vocabulary entry carries) is caught earlier, by `iruka check`.

**No single-letter stopwords.**
"a" was a default stopword in the first draft. It made "vitamin A" equal "vitamin D". Short function
words are cheap to keep and expensive to drop.

**A review sheet is tied to its key.**
Item ids carry a hash of the sheet's contents, and `tally` refuses a sheet whose ids are not in the key.
Re-running `review sheet` into the same folder overwrites the key; without the tie, an old filled-in
sheet would be tallied against new sources with no warning. A verdict outside correct / wrong / unsure
is counted as invalid and makes `tally` exit non-zero, because a silently dropped judgement changes
the error rate.

**Rates carry Wilson intervals; an F1 change carries a seeded bootstrap interval.**
Wilson intervals are well defined for a proportion, so every rate has one. F1 is not a proportion, and
the question people ask of it is about a difference: is B better than A? `compare` answers with a
paired bootstrap over documents (2,000 resamples, 2.5th to 97.5th percentile). A bootstrap is random,
and this tool has to be repeatable, so the seed is fixed (0 unless you pass `--seed`) and the draws use
only `random.Random(seed).random()`, which gives the same sequence on every platform and supported
Python. A test pins the demo's interval. Cost: a single run's F1 still has no interval of its own, and
below 30 documents the interval is rough; `compare` says so.

**A scorecard carries per-document counts.**
The bootstrap needs each document's gold, predicted, strict and located counts. They sit in the
scorecard's `resample` block as rows of four numbers in gold order, with no ids. That keeps `compare`
a function of two scorecards. Cost: the scorecard grows by one short row per document, and someone
who holds the gold file can tell which row is which document. They could already score it themselves.

**Two version numbers.**
`__version__` is the package. `SCORER_VERSION` changes only when the same inputs could score
differently, and it is inside the ruler digest. A docs release does not invalidate anyone's lock file.

**The vocabulary is data, not code.**
A domain expert who does not write Python should be able to review and extend it, and it must be
hashable. The Python API takes the same structure inline if you want to build it in code.

## Not here yet

- An interval on a single run's F1, and intervals on changes other than strict and located F1.
- More than one accepted name on a gold fact. A document often names one thing two ways ("vancomycin
  (VCM)"), and today the key holds one of them; the rest has to go in the vocabulary. The BC5CDR case
  ran into this.
- Relation and nested-structure scoring. Facts are flat.
- A stemming rule for free-text names ("extraction" ~ "extract").
- Per-document breakdowns in the scorecard (they would need document ids).
- A gold hash for scorecards made through the Python API. Pass `gold_sha256` yourself; without it
  `compare` treats the scorecard as not comparable.
