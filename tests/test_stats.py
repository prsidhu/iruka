import copy
import json
import os
import tempfile
import unittest

from iruka import load_domain, score
from iruka.cli import read_jsonl
from iruka.report import compare_intervals, render_compare
from iruka.stats import RESAMPLE_COLUMNS, paired_bootstrap

from .helpers import DENTAL
from .test_demo_and_cli import cli


def rows(n, gold, pred, tp):
    return [[gold, pred, tp, tp] for _ in range(n)]


class Bootstrap(unittest.TestCase):
    def test_same_seed_same_interval_and_the_seed_matters(self):
        a = [[4, 4, i % 4, min(4, i % 4 + 1)] for i in range(40)]
        b = [[4, 5, (i * 7) % 5 % 4, 3] for i in range(40)]
        first = paired_bootstrap(a, b, resamples=300, seed=7)
        self.assertEqual(first, paired_bootstrap(a, b, resamples=300, seed=7))
        self.assertNotEqual(first["strict_f1"], paired_bootstrap(a, b, resamples=300, seed=8)["strict_f1"])

    def test_identical_runs_give_zero(self):
        a = [[3, 3, i % 3, 3] for i in range(25)]
        out = paired_bootstrap(a, a, resamples=200)
        self.assertEqual((out["strict_f1"], out["located_f1"]), ([0.0, 0.0], [0.0, 0.0]))

    def test_a_run_that_is_better_on_every_document_excludes_zero(self):
        out = paired_bootstrap(rows(50, 4, 4, 2), rows(50, 4, 4, 3), resamples=200)
        lo, hi = out["strict_f1"]
        self.assertGreater(lo, 0)
        self.assertAlmostEqual(lo, 0.25)
        self.assertAlmostEqual(hi, 0.25)

    def test_the_draw_is_paired(self):
        # B beats A by one fact on every document, but documents differ a lot in size. Unpaired draws
        # would give a wide interval around the difference; paired draws keep it positive.
        a = [[g, g, g // 2, g // 2] for g in (2, 20, 4, 40, 6, 60) * 5]
        b = [[g, g, g // 2 + 1, g // 2 + 1] for g in (2, 20, 4, 40, 6, 60) * 5]
        self.assertGreater(paired_bootstrap(a, b, resamples=400)["strict_f1"][0], 0)

    def test_nothing_to_resample(self):
        self.assertIsNone(paired_bootstrap([], []))
        self.assertIsNone(paired_bootstrap(rows(3, 1, 1, 1), rows(4, 1, 1, 1)))
        empty = paired_bootstrap(rows(5, 0, 0, 0), rows(5, 0, 0, 0), resamples=50)
        self.assertEqual((empty["resamples_used"], empty["strict_f1"]), (0, None))


class CompareIntervals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        domain = load_domain(os.path.join(DENTAL, "domain.json"))
        gold = read_jsonl(os.path.join(DENTAL, "gold.jsonl"))
        cls.cards = {m: score(gold, read_jsonl(os.path.join(DENTAL, "pred.%s.jsonl" % m)), domain,
                              gold_sha256="x", run_label=m) for m in ("hosted-large", "small-student")}

    def test_per_document_counts_add_up_to_the_scorecard(self):
        for card in self.cards.values():
            block, o = card["resample"], card["primary"]["overall"]
            self.assertEqual(block["columns"], list(RESAMPLE_COLUMNS))
            self.assertEqual(len(block["rows"]), card["hygiene"]["documents"])
            gold, pred, tp, located = (sum(r[i] for r in block["rows"]) for i in range(4))
            self.assertEqual((gold, pred, tp, located),
                             (o["gold"], o["pred"], o["strict"]["tp"], o["located"]["tp"]))

    def test_demo_intervals_are_pinned(self):
        # The same numbers on every platform and Python version: the README quotes them.
        out = compare_intervals(self.cards["hosted-large"], self.cards["small-student"])
        self.assertEqual(["%+.3f" % v for v in out["strict_f1"]], ["-0.195", "-0.068"])
        self.assertEqual(["%+.3f" % v for v in out["located_f1"]], ["-0.098", "-0.018"])

    def test_compare_table_says_what_it_did(self):
        a, b = self.cards["hosted-large"], self.cards["small-student"]
        text = render_compare(a, b)
        self.assertIn("| Strict F1 | 0.944 | 0.811 | -0.133 | [-0.195, -0.068] |", text)
        self.assertIn("paired bootstrap over 10 documents, 2000 resamples, seed 0", text)
        self.assertIn("Only 10 documents", text)
        self.assertIn("resampling is off", render_compare(a, b, resamples=0))
        old = copy.deepcopy(b)
        del old["resample"]
        self.assertIn("No intervals", render_compare(a, old))
        short = copy.deepcopy(b)
        short["resample"]["rows"].pop()
        self.assertIn("No intervals", render_compare(a, short))
        bad = copy.deepcopy(b)
        bad["resample"]["rows"][0][0] = "4"
        self.assertIn("No intervals", render_compare(a, bad))

    def test_scorecard_file_keeps_one_document_per_line_and_reads_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, _ = cli("score", "--domain", os.path.join(DENTAL, "domain.json"), "--gold",
                             os.path.join(DENTAL, "gold.jsonl"), "--pred",
                             os.path.join(DENTAL, "pred.small-student.jsonl"), "--out-dir", tmp)
            with open(os.path.join(tmp, "scorecard.json"), encoding="utf-8") as fh:
                text = fh.read()
        self.assertEqual(json.loads(text)["resample"], self.cards["small-student"]["resample"])
        self.assertEqual(sum(1 for line in text.splitlines() if line.strip().startswith("[")), 10)

    def test_cli_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, card in self.cards.items():
                paths.append(os.path.join(tmp, name + ".json"))
                with open(paths[-1], "w", encoding="utf-8") as fh:
                    json.dump(card, fh)
            code, out, _ = cli("compare", *paths, "--resamples", "200", "--seed", "3")
            self.assertEqual(code, 0)
            self.assertIn("200 resamples, seed 3", out)
            code, out, err = cli("compare", *paths, "--resamples", "-1")
            self.assertEqual((code, out), (2, ""))
            self.assertIn("--resamples", err)


if __name__ == "__main__":
    unittest.main()
