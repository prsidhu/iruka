import contextlib
import csv
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest

from iruka import freeze, load_domain, review, score
from iruka.cli import main, read_jsonl
from iruka.config import Domain

from .helpers import BASE, DENTAL, INVOICES


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def dental(name):
    return os.path.join(DENTAL, name)


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.domain = load_domain(dental("domain.json"))
        cls.gold = read_jsonl(dental("gold.jsonl"))
        cls.cards = {m: score(cls.gold, read_jsonl(dental("pred.%s.jsonl" % m)), cls.domain)
                     for m in ("hosted-large", "small-student")}

    def test_committed_data_matches_the_builder(self):
        spec = importlib.util.spec_from_file_location("make_demo", dental("make_demo.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        mod.HERE = tmp
        mod.main()
        for name in ("gold.jsonl", "pred.hosted-large.jsonl", "pred.small-student.jsonl"):
            with open(os.path.join(tmp, name)) as a, open(dental(name)) as b:
                self.assertEqual(a.read(), b.read(), name)

    def test_gold_and_config_are_clean(self):
        self.assertEqual(self.domain.problems(), [])
        code, out, _ = cli("check", "--domain", dental("domain.json"), "--gold", dental("gold.jsonl"))
        self.assertEqual(code, 0, out)

    def test_hosted_large_has_exactly_its_planted_errors(self):
        o = self.cards["hosted-large"]["primary"]["overall"]
        self.assertEqual({k: v for k, v in o["errors"].items() if v},
                         {"wrong_intent": 1, "wrong_attribute": 1, "drop": 1, "fabrication": 1})
        self.assertIs(self.cards["hosted-large"]["safety"]["gates_passed"], True)

    def test_small_student_has_exactly_its_planted_errors(self):
        card = self.cards["small-student"]
        o = card["primary"]["overall"]
        self.assertEqual(o["errors"], {"wrong_name": 1, "underspecified": 1, "wrong_intent": 0, "polarity_flip": 2,
                                       "wrong_attribute": 2, "drop": 5, "fabrication": 3, "mis_segmentation": 2})
        self.assertEqual(o["drop_subtypes"], {"miss": 2, "as_other_type": 1, "merged": 1, "abstained": 1})
        self.assertEqual(o["fabrication_subtypes"], {"ungrounded": 1, "type_confusion": 1, "fragment": 1,
                                                     "unsupported": 0})
        self.assertEqual(card["safety"]["recall"]["misses_strict"], 5)
        self.assertEqual(card["safety"]["precision"]["clearance"]["fabricated_conflict"], 1)
        self.assertIs(card["safety"]["gates_passed"], False)

    def test_without_the_vocabulary_a_good_model_looks_bad(self):
        plain = score(self.gold, read_jsonl(dental("pred.hosted-large.jsonl")),
                      load_domain(dental("domain.json"), use_vocab=False))
        with_vocab = self.cards["hosted-large"]
        self.assertEqual(plain["headline"]["name_only_misses"], 13)
        self.assertEqual(with_vocab["headline"]["name_only_misses"], 0)
        self.assertEqual(plain["headline"]["located_f1"], with_vocab["headline"]["located_f1"])
        self.assertLess(plain["headline"]["strict_f1"], with_vocab["headline"]["strict_f1"] - 0.2)
        self.assertNotEqual(plain["meta"]["ruler_digest"], with_vocab["meta"]["ruler_digest"])

    def test_scorecard_holds_no_text_from_the_data(self):
        blob = json.dumps(self.cards["small-student"]).lower()
        for rec in self.gold:
            self.assertNotIn(rec["id"], blob)
            for f in rec["facts"]:
                if len(f["span"]) > 12:
                    self.assertNotIn(f["span"].lower(), blob)
        for word in ("coumadin", "warfarin", "penicillin", "jantoven"):
            self.assertNotIn(word, blob)

    def test_invoices_domain(self):
        card = score(read_jsonl(os.path.join(INVOICES, "gold.jsonl")), read_jsonl(os.path.join(INVOICES, "pred.jsonl")),
                     load_domain(os.path.join(INVOICES, "domain.json")))
        o = card["primary"]["overall"]
        self.assertEqual({k: v for k, v in o["errors"].items() if v}, {"wrong_attribute": 2, "drop": 1})
        self.assertEqual(o["wrong_attribute_fields"], {"amount": 1, "date": 1})
        self.assertEqual((o["name_match_rule_counts"]["canonical"], o["name_match_rule_counts"]["token_subset"]), (4, 1))
        self.assertFalse(card["safety"]["configured"])
        self.assertEqual(card["attributes"]["fields"]["currency"]["field_recall"]["count"], 1)


class Freeze(unittest.TestCase):
    def test_example_ruler_is_pinned(self):
        """The discipline, applied to this repo: changing the demo config, its vocabulary or any scoring
        default moves this digest. If you meant to, bump SCORER_VERSION (for scorer changes) and re-pin."""
        self.assertEqual(load_domain(dental("domain.json")).digest(), PINNED_DEMO_DIGEST)

    def test_digest_moves_with_anything_that_changes_a_score(self):
        base = Domain(BASE).digest()
        self.assertEqual(base, Domain(json.loads(json.dumps(BASE))).digest())
        self.assertNotEqual(base, Domain(dict(BASE, matching={"tau_span": 0.6})).digest())
        vocab = json.loads(json.dumps(BASE["vocab"]))
        vocab[0]["entries"][0]["aliases"].append("jantoven")
        self.assertNotEqual(base, Domain(dict(BASE, vocab=vocab)).digest())
        self.assertEqual(base, Domain(dict(BASE, name="renamed", description="x")).digest())

    def test_lock_round_trip_and_refusal(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        gold, lock = os.path.join(tmp, "gold.jsonl"), os.path.join(tmp, "iruka.lock.json")
        shutil.copy(dental("gold.jsonl"), gold)
        self.assertEqual(cli("freeze", "--domain", dental("domain.json"), "--gold", gold, "--out", lock)[0], 0)
        args = ("score", "--domain", dental("domain.json"), "--gold", gold, "--pred",
                dental("pred.hosted-large.jsonl"), "--lock", lock)
        self.assertEqual(cli(*args)[0], 0)
        with open(gold, "a") as fh:
            fh.write(json.dumps({"id": "extra", "text": "", "facts": []}) + "\n")
        code, _, err = cli(*args)
        self.assertEqual(code, 2)
        self.assertIn("the gold file changed", err)
        self.assertEqual(cli(*args, "--no-vocab")[0], 2)


class Cli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def score(self, model, *extra):
        out = os.path.join(self.tmp, model)
        code, stdout, _ = cli("score", "--domain", dental("domain.json"), "--gold", dental("gold.jsonl"), "--pred",
                              dental("pred.%s.jsonl" % model), "--label", model, "--out-dir", out, *extra)
        return code, stdout, out

    def test_score_writes_a_scorecard_and_stdout_is_text_free(self):
        code, stdout, out = self.score("hosted-large")
        self.assertEqual(code, 0)
        self.assertNotIn("Coumadin", stdout)
        self.assertEqual(sorted(os.listdir(out)), ["scorecard.json", "scorecard.md"])
        with open(os.path.join(out, "scorecard.md")) as fh:
            self.assertIn("Strict F1", fh.read())

    def test_enforce_gates(self):
        self.assertEqual(self.score("small-student")[0], 0)
        self.assertEqual(self.score("small-student", "--enforce-gates")[0], 1)
        self.assertEqual(self.score("hosted-large", "--enforce-gates")[0], 0)

    def test_detail_is_opt_in(self):
        detail = os.path.join(self.tmp, "d.jsonl")
        self.score("small-student", "--detail-out", detail)
        rows = read_jsonl(detail)
        self.assertTrue(any(r.get("severity") == "CRITICAL" for r in rows))

    def test_compare_refuses_different_rulers(self):
        _, _, a = self.score("hosted-large")
        _, _, b = self.score("small-student")
        code, out, _ = cli("compare", os.path.join(a, "scorecard.json"), os.path.join(b, "scorecard.json"))
        self.assertEqual(code, 0)
        self.assertIn("Critical recall", out)
        _, _, c = self.score("small-student", "--no-vocab")
        code, _, err = cli("compare", os.path.join(a, "scorecard.json"), os.path.join(c, "scorecard.json"))
        self.assertEqual(code, 2)
        self.assertIn("not comparable", err)

    def test_bad_config_is_explained(self):
        path = os.path.join(self.tmp, "domain.json")
        with open(path, "w") as fh:
            json.dump(dict(BASE, typs=["x"], matching={"assignment": "magic"}), fh)
        code, out, _ = cli("check", "--domain", path)
        self.assertEqual(code, 2)
        problems = json.loads(out)["problems"]
        self.assertTrue(any("typs" in p for p in problems))
        self.assertTrue(any("assignment" in p for p in problems))

    def test_broken_files_give_a_sentence_not_a_traceback(self):
        path = os.path.join(self.tmp, "domain.json")
        for body, expect in (("{bad", "not valid JSON"), (json.dumps(dict(BASE, attributes={"tooth": "set"})), "tooth")):
            with open(path, "w") as fh:
                fh.write(body)
            code, _, err = cli("check", "--domain", path)
            self.assertEqual(code, 2)
            self.assertIn(expect, err)
        code, _, err = cli("compare", path, path)
        self.assertEqual(code, 2)
        with open(path, "w") as fh:
            fh.write('{"meta": {}, "headline": {}}')
        self.assertEqual(cli("compare", path, path)[0], 2)
        self.assertEqual(cli("compare", self.tmp, path)[0], 2)  # a directory
        with open(path, "w") as fh:
            fh.write('["not a record"]\n')
        code, _, err = cli("score", "--domain", dental("domain.json"), "--gold", path, "--pred", path)
        self.assertEqual(code, 2)
        self.assertIn("a record is an object", err)

    def test_scorecards_without_a_gold_hash_do_not_compare(self):
        from iruka import report
        card = score(read_jsonl(dental("gold.jsonl")), [], load_domain(dental("domain.json")))
        self.assertEqual(report.comparable(card, card), ["gold_sha256"])


class Review(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.args = ("review", "sheet", "--domain", dental("domain.json"), "--gold", dental("gold.jsonl"),
                     "--pred", "a=" + dental("pred.hosted-large.jsonl"),
                     "--pred", "b=" + dental("pred.small-student.jsonl"), "--out-dir", self.tmp, "--seed", "7")

    def rows(self):
        with open(os.path.join(self.tmp, "review-sheet.csv"), newline="") as fh:
            return list(csv.DictReader(fh))

    def test_sheet_hides_sources_and_is_deterministic(self):
        self.assertEqual(cli(*self.args)[0], 0)
        first = self.rows()
        self.assertTrue(first)
        self.assertEqual(set(first[0]), set(review.SHEET_COLUMNS))
        for row in first:
            self.assertNotIn("hosted", json.dumps(row))
            self.assertEqual(row["verdict"], "")
        cli(*self.args)
        self.assertEqual(first, self.rows())
        with open(os.path.join(self.tmp, "review-key.json")) as fh:
            key = json.load(fh)
        # disputed only: no item was proposed by every source
        self.assertTrue(all(len(i["sources"]) < 3 for i in key["items"].values()))
        self.assertLess(key["items_on_sheet"], key["items_in_pool"])

    def test_offset_only_facts_stay_distinct_and_show_their_text(self):
        gold = [{"id": "1", "text": "aaaa bbbb =SUM(A1)", "facts": [
            {"type": "finding", "offsets": [[0, 4]], "name": "x", "intent": "active"},
            {"type": "finding", "offsets": [[5, 9]], "name": "x", "intent": "active"},
            {"type": "finding", "span": "=SUM(A1)", "name": "=1+1", "intent": "active"}]}]
        rows, _ = review.build_sheet(Domain(BASE), gold, {"m": []}, disputed_only=False)
        self.assertEqual(sorted(r["span"] for r in rows), ["'=SUM(A1)", "aaaa", "bbbb"])
        self.assertIn("'=1+1", [r["name"] for r in rows])

    def test_offsets_and_span_on_the_same_text_are_one_item(self):
        text = "Takes Coumadin daily."
        gold = [{"id": "1", "text": text, "facts": [
            {"type": "medication", "span": "Coumadin", "offsets": [[6, 14]], "name": "warfarin", "intent": "active"}]}]
        model = [{"id": "1", "facts": [{"type": "medication", "span": "coumadin", "name": "Coumadin",
                                        "intent": "active", "attributes": ["junk"]}]}]
        rows, key = review.build_sheet(Domain(BASE), gold, {"m": model}, disputed_only=False)
        self.assertEqual(len(rows), 1)
        self.assertEqual(list(key["items"].values())[0]["sources"], ["gold", "m"])

    def test_a_repeated_span_collapses_with_offsets_at_a_later_mention(self):
        text = "ibuprofen 400 mg. Stop ibuprofen."
        gold = [{"id": "1", "text": text, "facts": [
            {"type": "medication", "offsets": [[23, 32]], "name": "ibuprofen", "intent": "active"}]}]
        model = [{"id": "1", "facts": [{"type": "medication", "span": "ibuprofen", "name": "ibuprofen",
                                        "intent": "active"}]}]
        rows, key = review.build_sheet(Domain(BASE), gold, {"m": model}, disputed_only=False)
        self.assertEqual(len(rows), 1)
        self.assertEqual(list(key["items"].values())[0]["sources"], ["gold", "m"])

    def filled(self, verdicts, bom=False):
        cli(*self.args)
        rows = self.rows()
        for row, v in zip(rows, verdicts):
            row["verdict"] = v
        sheet = os.path.join(self.tmp, "filled.csv")
        review.write_sheet(sheet, rows)
        if bom:
            with open(sheet, encoding="utf-8") as fh:
                body = fh.read()
            with open(sheet, "w", encoding="utf-8-sig", newline="") as fh:
                fh.write(body)
        return sheet, os.path.join(self.tmp, "review-key.json")

    def test_tally_reads_a_sheet_saved_from_excel(self):
        sheet, key = self.filled(["wrong", "correct"], bom=True)
        code, out, _ = cli("review", "tally", "--sheet", sheet, "--key", key)
        self.assertEqual(code, 0)
        self.assertEqual(sum(s["correct"] + s["wrong"] for s in json.loads(out)["sources"].values()) > 0, True)

    def test_unknown_verdicts_are_counted_and_flagged(self):
        sheet, key = self.filled(["wrong", "incorrect"])
        code, out, err = cli("review", "tally", "--sheet", sheet, "--key", key)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["invalid_verdicts"], 1)
        self.assertIn("invalid", err)

    def test_tally_skips_blank_rows_a_spreadsheet_adds(self):
        sheet, key = self.filled(["wrong", "correct"])
        with open(sheet, "a", newline="", encoding="utf-8") as fh:
            fh.write(",,,,,,,,,\r\n,,,,,,,,,\r\n")
        code, out, _ = cli("review", "tally", "--sheet", sheet, "--key", key)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["rows"], len(self.rows()))

    def test_tally_refuses_a_key_from_another_sheet(self):
        sheet, key = self.filled(["wrong"])
        cli(*self.args[:-2], "--seed", "8")  # re-running overwrites the key in the same folder
        code, _, err = cli("review", "tally", "--sheet", sheet, "--key", key)
        self.assertEqual(code, 2)
        self.assertIn("different key", err)
        for bad in ("{}", "[1]"):
            with open(key, "w") as fh:
                fh.write(bad)
            self.assertEqual(cli("review", "tally", "--sheet", sheet, "--key", key)[0], 2)

    def test_tally(self):
        cli(*self.args, "--all")
        rows = self.rows()
        with open(os.path.join(self.tmp, "review-key.json")) as fh:
            key = json.load(fh)
        for row in rows:  # a reviewer who sides with the gold key every time
            row["verdict"] = "correct" if "gold" in key["items"][row["item_id"]]["sources"] else "wrong"
        sheet = os.path.join(self.tmp, "review-sheet.csv")
        review.write_sheet(sheet, rows)
        code, out, _ = cli("review", "tally", "--sheet", sheet, "--key", os.path.join(self.tmp, "review-key.json"))
        res = json.loads(out)["sources"]
        self.assertEqual(code, 0)
        self.assertEqual(res["gold"]["wrong"], 0)
        self.assertEqual(res["gold"]["correct"], 54)
        self.assertGreater(res["b"]["error_rate"]["rate"], res["a"]["error_rate"]["rate"])
        self.assertNotIn("note-01", out)


PINNED_DEMO_DIGEST = "2b5770ae920dc7c04f87c43314a326dd4060f674b0bdaa36964d51308d578cb7"


if __name__ == "__main__":
    unittest.main()
