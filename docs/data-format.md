# Data and config reference

## Records

Gold and predictions are JSONL: one JSON object per line, one line per document.

### Gold record

| Field | Type | Notes |
|---|---|---|
| `id` | string | Joins gold to predictions. Unique. |
| `text` | string | The source text. Every span is located in it. |
| `facts` | list | See below. |

### Prediction record

| Field | Type | Notes |
|---|---|---|
| `id` | string | A gold `id`. A gold document with no record is scored as an empty prediction. If an id repeats, the first record wins and the rest are counted in hygiene. |
| `facts` | list | Same shape as gold facts. |
| `usage` | object, optional | `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `wall_ms`. |
| `model_id` | string, optional | Key into the domain's price table. |

### Fact

| Field | Type | Notes |
|---|---|---|
| `type` | string | One of the domain's `types`. A prediction with another type is counted in hygiene and left out of scoring. |
| `span` | string, or list of strings | The text the fact rests on. A list is a discontinuous span. |
| `offsets` | `[[start, end], ...]`, optional | Character offsets into `text`. When present they are used and `span` is not searched for. |
| `name` | string or null | What the fact is about. Null for facts that name nothing ("no known allergies"). |
| `intent` | string or null | The fact's status. Leave it out if your domain has none. |
| `concept_ids` | list of strings, optional | Any shared ids (RxNorm, SNOMED, SKUs). A shared id matches names outright. |
| `attributes` | object, optional | Extra fields, compared as the domain config says. |
| `abstain` | bool, predictions only | The extractor found it and would not commit. |
| `ambiguous` | bool, gold only | Marks a gold fact a careful reader could label two ways. An abstain on it is "justified". |

How a span is located:

1. Exact substring. Every occurrence is a candidate, and the best-overlapping one is used.
2. If that fails: ignore case, treat any run of whitespace as one space.
3. If that fails, the fact is **ungrounded**. An ungrounded prediction never matches and is a
   `fabrication/ungrounded`. An ungrounded *gold* fact is a problem in your gold: `iruka check` fails on it.

## Converting from LangExtract

`iruka convert langextract --in FILE --out FILE` reads the JSONL that LangExtract's
`save_annotated_documents` writes and writes Iruka records.

| Flag | Does |
|---|---|
| `--role pred` (default) or `gold` | `gold` keeps each document's `text` |
| `--name text` (default), `none`, `attr:KEY` | the fact's name: the extracted text, nothing, or one attribute |
| `--intent-attr KEY` | the attribute that holds the intent |
| `--concept-attr KEY` | the attribute that holds one concept id or a list |
| `--type CLASS=TYPE` | rename an extraction class; repeatable |

`extraction_class` becomes `type`, `extraction_text` becomes `span`, and `char_interval` becomes
`offsets`. An extraction with no interval keeps its span and has no offsets, so the scorer looks for
the text itself. Attributes not used by a flag pass through as `attributes`. stdout reports counts only.
Example: [examples/langextract](../examples/langextract/).

## Domain config

```jsonc
{
  "name": "my-domain",
  "types": ["medication", "allergy"],

  "polarity": {                       // optional
    "groups": {"POS": ["active", "planned"], "NEG": ["negated"], "CONTRA": ["contraindicated"]},
    "negative": "NEG"                 // the group that means "absent / safe"; needed for clearance rules
  },

  "matching": {                       // all optional; defaults shown
    "tau_span": 0.5,
    "assignment": "greedy",           // or "optimal"
    "stopwords": ["an", "the", "of", "for", "on", "with", "and"],
    "plural_min_len": 3,              // a trailing "s" is dropped from tokens longer than this
    "min_subset_token_len": 3         // token-subset rule: minimum length of a non-numeric token
  },

  "attributes": {
    "tooth": {"compare": "set", "strict": true},
    "date":  {"compare": "date"},     // strict defaults to false
    "amount": {"compare": "number", "strict": true, "tolerance": 0.005}
  },

  "vocab": ["vocab.drugs.json"],      // file paths (relative to this file) or inline objects

  "safety": {
    "critical": [
      {"class": "allergy", "types": ["allergy"], "intents": ["active"]},
      {"class": "high_risk", "types": ["medication"], "intents": ["active"], "tags": ["high_risk"]}
    ],
    "clearance": [{"types": ["allergy"]}],
    "gates": {"critical_recall_min": 0.98, "fabricated_clearance_max": 0, "fabricated_critical_rate_max": 0.01}
  },

  "pricing": {
    "as_of": "2026-01-01",
    "models": {"my-model": {"in": 1.0, "out": 5.0, "cache_read": 0.1, "cache_write": 1.25}}
  }
}
```

Unknown keys are errors at every level, and a safety rule whose `tags` appear on no vocabulary entry is
an error too, so a typo cannot silently turn a setting off. Files are read and written as UTF-8.

### Attribute comparators

| `compare` | Equal when |
|---|---|
| `exact` | the JSON values are equal |
| `canon` | equal after canonicalization (case, punctuation, stopwords, plurals) |
| `set` | equal as sets; a scalar is a one-item set; `"36"` and `36` are the same item |
| `date` | ISO strings; the prediction is at least as precise as gold and agrees on gold's prefix |
| `number` | equal as numbers within `tolerance` |

Empty only equals empty: if gold has no value, a prediction that supplies one is wrong.

A **strict** attribute is part of the strict match, and a mismatch is a `wrong_attribute`. A
**non-strict** attribute is reported in its own block, on located pairs only, as gold coverage and
field recall. Use non-strict for fields you want to watch without letting them move the headline.

### Safety rules

A `critical` rule matches a fact when every condition it states holds: `types`, `intents`, and `tags`
(the fact's name carries one of these vocabulary tags). The first matching rule gives the fact its
class. Rules apply to gold facts (for recall) and to predicted facts (for precision).

A `clearance` rule marks claims that something is absent or safe: a fact whose intent is in the
`negative` polarity group and that matches the rule's `types` and `tags`.

A predicted clearance is **fabricated** when:

- `conflict`: a gold fact of the same type names the same thing and is not negative. A clearance that
  names nothing ("no known allergies") conflicts with *any* non-negative gold fact of its type.
- `no_support`: no negative gold fact pairs with it or names the same thing.

A clearance the gold also makes is never fabricated, even when the document contradicts itself.

### Vocabulary file

```jsonc
{
  "version": "1.0.0",
  "applies_to": ["medication", "allergy"],   // empty or missing: all types
  "entries": [
    {"canonical": "warfarin", "aliases": ["coumadin", "jantoven"],
     "category": "anticoagulant", "tags": ["high_risk"]}
  ],
  "categories": {"anticoagulant": ["blood thinner"]},
  "ambiguous": ["ms", "mtx"],
  "look_alikes": [["plavix", "paxil"]],
  "drop_words": ["allergy", "allergic", "to", "hcl"]
}
```

- **entries**: every alias is rewritten to its canonical form before names are compared. Matching is
  on whole tokens, longest alias first, so "Coumadin 5 mg" becomes "warfarin 5 mg".
- **categories**: names that mean a class, not an item. A category carries every tag of its members.
  A prediction that names only the category of the gold item is `underspecified`, not `wrong_name`.
- **ambiguous**: single tokens that are never rewritten, because the name alone cannot say what they mean.
- **look_alikes**: pairs that must never compare equal. `iruka check` fails if one does, and the
  token-subset rule is skipped for them.
- **drop_words**: removed from names before comparison ("penicillin allergy" = "penicillin").

A domain can have several vocabularies. Each type uses the first one that applies to it.

## Scorecard

`scorecard.json` has these blocks:

| Block | Holds |
|---|---|
| `meta` | scorer version, ruler digest, gold sha256, run label and date, τ, assignment |
| `headline` | the dozen numbers worth a glance |
| `primary.overall`, `primary.by_type` | strict and located P/R/F1, error classes and subtypes, name-rule counts |
| `safety` | critical recall by class, fabricated critical facts, clearances, gates |
| `calibration` | abstain rate and abstain precision (`null` when the extractor never abstains) |
| `attributes` | non-strict attributes: gold coverage and field recall |
| `cost` | cost per 1,000 documents and mean usage |
| `hygiene` | missing documents, ungrounded facts, invalid types, duplicate records |
| `resample` | per-document counts (`gold`, `pred`, `strict_tp`, `located`) in gold order, no ids; `compare` resamples them |

Read `hygiene` first. A surprising score is often a join problem.
