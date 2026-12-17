# Scoring LangExtract output

[LangExtract](https://github.com/google/langextract) extracts facts and grounds each one to a character
span. It does not score them against a gold set. `iruka convert langextract` reads the file it saves
and writes Iruka prediction records, so the scorer can do that part.

Three invented notes. `extractions.jsonl` was written by LangExtract 1.7.2's own
`save_annotated_documents` from hand-made extractions; no model was called.

```bash
iruka convert langextract --in extractions.jsonl --out pred.jsonl --name attr:name --intent-attr status
iruka check --domain domain.json --gold gold.jsonl
iruka score --domain domain.json --gold gold.jsonl --pred pred.jsonl
```

| Strict F1 | Located F1 | Polarity flips | Fabrications |
|---|---|---|---|
| 0.769 | 0.923 | 1 | 1 |

What it shows:

- "Coumadin" and "Plavix" match the gold's "warfarin" and "clopidogrel" through the vocabulary.
- "Denies latex allergy" came back as an active allergy: one `polarity_flip`, `NEG->POS`.
- One extraction has no character interval, because its text is not in the note (LangExtract's
  README says this happens when a model copies from a few-shot example). It is scored as a
  `fabrication/ungrounded`. `convert` counts these as `facts_without_offsets`.

## How an extraction becomes a fact

| LangExtract | Iruka |
|---|---|
| `document_id` | `id` |
| `extraction_class` | `type` (rename with `--type CLASS=TYPE`) |
| `extraction_text` | `span` |
| `char_interval` | `offsets`; left out when LangExtract found no interval |
| an attribute you pick | `name` (`--name attr:KEY`), `intent` (`--intent-attr KEY`), `concept_ids` (`--concept-attr KEY`) |
| every other attribute | `attributes` |

`--name` defaults to `text`: the extracted text is the name. Use `attr:KEY` when your prompt asks for
a normalized name, and `none` for domains whose facts name nothing.

To write a gold file from extractions you have checked by hand, add `--role gold`. It keeps each
document's text.
