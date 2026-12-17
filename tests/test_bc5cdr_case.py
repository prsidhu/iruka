"""The public-data case's builder and runner, on an invented two-document corpus. The real corpus is
downloaded by examples/bc5cdr/build.py and is never read here."""

import importlib.util
import json
import os
import unittest

from iruka import Domain, load_domain, score
from iruka.report import render_compare

from .helpers import ROOT

CASE = os.path.join(ROOT, "examples", "bc5cdr")


def load(name):
    spec = importlib.util.spec_from_file_location("bc5cdr_" + name, os.path.join(CASE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TITLE_1 = "Zarbitol and tremor."
BODY_1 = "Zarbitol (ZBT) caused Tremors. ZBT was stopped."
TITLE_2 = "Quenlar in gloomy mood."
BODY_2 = "Quenlar eased gloomy mood and low mood."


def corpus():
    one, two = TITLE_1 + " " + BODY_1, TITLE_2 + " " + BODY_2

    def at(text, word, nth=0):
        start = -1
        for _ in range(nth + 1):
            start = text.index(word, start + 1)
        return "%d\t%d\t%s" % (start, start + len(word), word)

    return "\n".join([
        "1|t|" + TITLE_1, "1|a|" + BODY_1,
        "1\t" + at(one, "Zarbitol") + "\tChemical\tD1",
        "1\t" + at(one, "tremor") + "\tDisease\tD9",
        "1\t" + at(one, "Zarbitol", 1) + "\tChemical\tD1",
        "1\t" + at(one, "ZBT") + "\tChemical\tD1",
        "1\t" + at(one, "Tremors") + "\tDisease\tD9",
        "1\t" + at(one, "ZBT", 1) + "\tChemical\tD1",
        "1\tCID\tD1\tD9",
        "",
        "2|t|" + TITLE_2, "2|a|" + BODY_2,
        "2\t" + at(two, "Quenlar") + "\tChemical\t-1",
        "2\t" + at(two, "gloomy mood") + "\tDisease\tD7",
        "2\t" + at(two, "Quenlar", 1) + "\tChemical\t-1",
        "2\t" + at(two, "gloomy mood", 1) + "\tDisease\tD7",
        "2\t" + at(two, "low mood") + "\tDisease\tD7|D8",
        "",
    ])


class Builder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = load("build")
        cls.docs = cls.build.parse_pubtator(corpus())

    def test_parse(self):
        self.assertEqual([d["id"] for d in self.docs], ["1", "2"])
        self.assertEqual(self.docs[0]["text"], TITLE_1 + " " + BODY_1)
        self.assertEqual(len(self.docs[0]["mentions"]), 6)  # the CID line is not a mention

    def test_an_offset_that_does_not_hold_its_mention_is_refused(self):
        with self.assertRaises(ValueError):
            self.build.parse_pubtator("1|t|Zarbitol.\n1|a|Text.\n1\t1\t9\tZarbitol\tChemical\tD1\n")

    def test_vocab_groups_names_the_way_the_scorer_compares_them(self):
        names = self.build.build_vocab(self.docs)
        self.assertEqual(names["chemical"], {"D1": ["zarbitol", "zbt"]})
        # "tremor" and "Tremors" are one name (written the longer way on a tie); no-id and composite
        # mentions teach nothing
        self.assertEqual(names["disease"], {"D7": ["gloomy mood"], "D9": ["tremors"]})
        files = self.build.vocab_files(names)
        self.assertEqual([(f["applies_to"], f["entries"]) for f in files],
                         [(["chemical"], [{"canonical": "zarbitol", "aliases": ["zbt"]}]), (["disease"], [])])

    def test_a_name_used_for_two_concepts_goes_to_the_one_that_used_it_more(self):
        docs = [{"id": "x", "text": "", "mentions": [(0, 0, "fits", "disease", "D1"), (0, 0, "fits", "disease", "D1"),
                                                      (0, 0, "fits", "disease", "D2"), (0, 0, "spells", "disease", "D2"),
                                                      (0, 0, "turns", "disease", "D3"), (0, 0, "turns", "disease", "D4")]}]
        self.assertEqual(self.build.build_vocab(docs)["disease"], {"D1": ["fits"], "D2": ["spells"]})

    def test_gold_is_one_fact_per_concept_and_scores_clean(self):
        gold = self.build.build_gold(self.docs)
        first = gold[0]["facts"]
        self.assertEqual([(f["type"], f["name"], f["concept_ids"], len(f["offsets"])) for f in first],
                         [("chemical", "zarbitol", ["D1"], 4), ("disease", "tremors", ["D9"], 2)])
        self.assertEqual(first[0]["span"], ["Zarbitol", "ZBT"])
        second = gold[1]["facts"]
        self.assertEqual([(f["name"], f.get("concept_ids")) for f in second],
                         [("quenlar", None), ("gloomy mood", ["D7"]), ("low mood", ["D7", "D8"])])
        domain = Domain({"name": "t", "types": ["chemical", "disease"],
                         "vocab": self.build.vocab_files(self.build.build_vocab(self.docs))})
        card = score(gold, [{"id": r["id"], "facts": r["facts"]} for r in gold], domain)
        self.assertEqual((card["headline"]["strict_f1"], card["hygiene"]["gold_ungrounded"]), (1.0, 0))
        # one mention and the abbreviation written out: found, and the vocabulary settles the name
        pred = [{"id": "1", "facts": [{"type": "chemical", "span": "ZBT", "name": "ZBT"}]}]
        card = score(gold[:1], pred, domain)
        self.assertEqual((card["primary"]["by_type"]["chemical"]["strict"]["tp"], card["headline"]["drops"]), (1, 1))


class Committed(unittest.TestCase):
    """What is in the repository agrees with itself. The gold file is not here, so nothing is re-scored."""

    def test_lock_scorecards_and_vocabulary_share_one_ruler(self):
        domain = load_domain(os.path.join(CASE, "domain.json"))
        with open(os.path.join(CASE, "iruka.lock.json"), encoding="utf-8") as fh:
            lock = json.load(fh)
        self.assertEqual(domain.problems(), [])
        self.assertEqual(lock["ruler_digest"], domain.digest())
        cards = os.path.join(CASE, "scorecards")
        for name in sorted(os.listdir(cards)):
            with open(os.path.join(cards, name, "scorecard.json"), encoding="utf-8") as fh:
                card = json.load(fh)
            self.assertEqual(card["meta"]["gold_sha256"], lock["gold_sha256"], name)
            self.assertEqual(len(card["resample"]["rows"]), lock["gold_documents"], name)
            if not card["meta"]["vocab_disabled"]:
                self.assertEqual(card["meta"]["ruler_digest"], lock["ruler_digest"], name)

    def test_readme_numbers_are_the_scorecards(self):
        def head(name):
            with open(os.path.join(CASE, "scorecards", name, "scorecard.json"), encoding="utf-8") as fh:
                h = json.load(fh)["headline"]
            return "%.3f" % h["strict_f1"], "%.3f" % h["located_f1"], h["name_only_misses"]

        for path in (os.path.join(CASE, "README.md"), os.path.join(ROOT, "README.md")):
            with open(path, encoding="utf-8") as fh:
                readme = fh.read()
            self.assertIn("| names compared as written (`--no-vocab`) | %s | %s | %d |" % head("haiku-5.5-no-vocab"),
                          readme)
            self.assertIn("| with the vocabulary | %s | %s | %d |" % head("haiku-5.5"), readme)


    def test_readme_compare_rows_are_what_compare_prints(self):
        def card(name):
            with open(os.path.join(CASE, "scorecards", name, "scorecard.json"), encoding="utf-8") as fh:
                return json.load(fh)

        with open(os.path.join(CASE, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        locked = render_compare(card("haiku-5.5"), card("qwen2.5-7b")).splitlines()
        for label in ("Strict F1", "Located F1"):
            row = next(line for line in locked if line.startswith("| %s |" % label))
            self.assertIn(row, readme)
        as_written = render_compare(card("haiku-5.5-no-vocab"), card("qwen2.5-7b-no-vocab")).splitlines()
        row = next(line for line in as_written if line.startswith("| Strict F1 |"))
        self.assertIn(row.replace("| Strict F1 |", "| names compared as written |"), readme)
        self.assertIn("paired bootstrap over 500 documents, 2000 resamples, seed 0", "\n".join(locked))


class Runner(unittest.TestCase):
    def test_reply_parsing(self):
        parse = load("run_model").parse_facts
        facts, ok = parse('Here you go:\n```json\n{"facts": [{"type": "chemical", "span": "ZBT", "name": "zarbitol"}, '
                          '{"type": "disease", "span": "", "name": "x"}, "junk", {"type": "disease", "span": "tremor"}]}\n```')
        self.assertTrue(ok)
        self.assertEqual(facts, [{"type": "chemical", "span": "ZBT", "name": "zarbitol"},
                                 {"type": "disease", "span": "tremor", "name": None}])
        for bad in ("no json here", '{"facts": 3}', '{"other": []}', ""):
            self.assertEqual(parse(bad), ([], False))


if __name__ == "__main__":
    unittest.main()
