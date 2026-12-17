# Worked example: synthetic clinical notes

Ten invented dental chart notes, a gold key, and two prediction files with errors planted on purpose.
**Nothing here is real.** No patient, clinic or chart was used. The vocabulary is a handful of
public brand and generic names and is not a clinical reference.

| File | What it is |
|---|---|
| `domain.json` | Types, polarity groups, attributes, safety rules, gates, prices |
| `vocab.drugs.json`, `vocab.conditions.json` | The vocabulary layer |
| `gold.jsonl` | 10 notes, 54 facts, 13 of them critical |
| `pred.hosted-large.jsonl` | A strong model that copies names as written |
| `pred.small-student.jsonl` | A small model with one of each error in the taxonomy |
| `iruka.lock.json` | The frozen gold hash and ruler digest |
| `make_demo.py` | Builds the three JSONL files. Each planted error is one commented line. |

## 1. The vocabulary trap

```bash
iruka score --domain domain.json --gold gold.jsonl --pred pred.hosted-large.jsonl --no-vocab
iruka score --domain domain.json --gold gold.jsonl --pred pred.hosted-large.jsonl
```

Strict F1 goes from 0.704 to 0.944. Located F1 stays at 0.981. `name_only_misses` goes from 13 to 0.
The model wrote "Coumadin", "HTN" and "blood thinners" where the key has "warfarin", "hypertension"
and "anticoagulant". With the vocabulary, the four errors left are the four that were planted: a wrong
intent, a wrong tooth, a drop and a fabrication.

## 2. The model that looks fine on average

```bash
iruka score --domain domain.json --gold gold.jsonl --pred pred.small-student.jsonl \
            --gpu-usd-per-hour 1.2 --out-dir out/small-student --enforce-gates
```

Strict F1 is 0.811, which reads like "a bit worse". The exit code is 1. Open
`out/small-student/scorecard.md`:

- 2 polarity flips, one in each direction. `POS->NEG` turned a reported allergy into "no allergy".
- Critical recall 8 of 13.
- 1 fabricated clearance (`conflict`: the gold says the opposite).
- Drops: 2 true misses, 1 filed under another type, 1 merged into a neighbour, 1 abstained.
- Fabrications: 1 span that is not in the note, 1 type confusion, 1 fragment from a split.

Then read `make_demo.py` and match each line to its row.

## 3. Blind review

```bash
iruka review sheet --domain domain.json --gold gold.jsonl \
      --pred a=pred.hosted-large.jsonl --pred b=pred.small-student.jsonl --out-dir out/review
```

27 disputed facts out of 67 distinct proposals, with no column saying who proposed what.
