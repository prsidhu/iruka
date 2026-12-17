import json
import os
import tempfile
import unittest

from iruka import load_domain, score
from iruka.adapters import from_langextract
from iruka.cli import read_jsonl
from iruka.config import ConfigError

from .helpers import ROOT
from .test_demo_and_cli import cli

LX = os.path.join(ROOT, "examples", "langextract")


def doc(**over):
    base = {"document_id": "d1", "text": "Takes Coumadin daily.",
            "extractions": [{"extraction_class": "drug", "extraction_text": "Coumadin",
                             "char_interval": {"start_pos": 6, "end_pos": 14}, "alignment_status": "match_exact",
                             "attributes": {"generic": "warfarin", "status": "active", "rxnorm": "11289",
                                            "dose": "5 mg"}}]}
    base.update(over)
    return base


class LangExtract(unittest.TestCase):
    def test_example_converts_and_scores_as_its_readme_says(self):
        with tempfile.TemporaryDirectory() as tmp:
            pred = os.path.join(tmp, "pred.jsonl")
            code, out, _ = cli("convert", "langextract", "--in", os.path.join(LX, "extractions.jsonl"),
                               "--out", pred, "--name", "attr:name", "--intent-attr", "status")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["facts_without_offsets"], 1)
            card = score(read_jsonl(os.path.join(LX, "gold.jsonl")), read_jsonl(pred),
                         load_domain(os.path.join(LX, "domain.json")))
        head = card["headline"]
        self.assertEqual((round(head["strict_f1"], 3), round(head["located_f1"], 3)), (0.769, 0.923))
        self.assertEqual((head["polarity_flips"], head["fabrications"]), (1, 1))
        self.assertEqual(card["primary"]["overall"]["fabrication_subtypes"]["ungrounded"], 1)

    def test_stdout_holds_counts_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, out, _ = cli("convert", "langextract", "--in", os.path.join(LX, "extractions.jsonl"),
                            "--out", os.path.join(tmp, "p.jsonl"))
        for word in ("Coumadin", "penicillin", "note-1"):
            self.assertNotIn(word, out)

    def test_attributes_are_routed(self):
        (rec,), counts = from_langextract([doc()], name="attr:generic", intent_attr="status",
                                          concept_attr="rxnorm", type_map={"drug": "medication"})
        self.assertEqual(rec, {"id": "d1", "facts": [{
            "type": "medication", "span": "Coumadin", "offsets": [[6, 14]], "name": "warfarin",
            "intent": "active", "concept_ids": ["11289"], "attributes": {"dose": "5 mg"}}]})
        self.assertEqual(counts, {"documents": 1, "facts": 1, "facts_without_offsets": 0})

    def test_name_sources(self):
        self.assertEqual(from_langextract([doc()])[0][0]["facts"][0]["name"], "Coumadin")
        self.assertIsNone(from_langextract([doc()], name="none")[0][0]["facts"][0]["name"])
        self.assertIsNone(from_langextract([doc()], name="attr:absent")[0][0]["facts"][0]["name"])

    def test_a_list_valued_attribute_is_a_name_only_when_it_holds_one_item(self):
        def with_attrs(**attrs):
            return [doc(extractions=[dict(doc()["extractions"][0], attributes=attrs)])]

        fact = from_langextract(with_attrs(generic=["warfarin"], status=["active"]), name="attr:generic",
                                intent_attr="status")[0][0]["facts"][0]
        self.assertEqual((fact["name"], fact["intent"]), ("warfarin", "active"))
        with self.assertRaises(ConfigError):
            from_langextract(with_attrs(generic=["warfarin", "coumadin"]), name="attr:generic")
        with self.assertRaises(ConfigError):
            from_langextract(with_attrs(status=["active", "planned"]), intent_attr="status")
        # a list is fine where a list is meant
        fact = from_langextract(with_attrs(teeth=["36", "37"]))[0][0]["facts"][0]
        self.assertEqual(fact["attributes"], {"teeth": ["36", "37"]})

    def test_gold_role_keeps_the_text_and_pred_drops_it(self):
        self.assertEqual(from_langextract([doc()], role="gold")[0][0]["text"], "Takes Coumadin daily.")
        self.assertNotIn("text", from_langextract([doc()])[0][0])
        with self.assertRaises(ConfigError):
            from_langextract([doc(text=None)], role="gold")

    def test_no_interval_means_no_offsets_and_null_extractions_mean_no_facts(self):
        ext = dict(doc()["extractions"][0], char_interval=None, attributes=None)
        (rec,), counts = from_langextract([doc(extractions=[ext])])
        self.assertNotIn("offsets", rec["facts"][0])
        self.assertEqual(counts["facts_without_offsets"], 1)
        self.assertEqual(from_langextract([doc(extractions=None)])[0][0]["facts"], [])

    def test_bad_input_is_a_sentence(self):
        for bad in ([doc(document_id=None)], [doc(), doc()], ["text"], [doc(extractions=[{"extraction_text": "x"}])],
                    [doc(extractions=[dict(doc()["extractions"][0], char_interval={"start_pos": "a", "end_pos": 3})])]):
            with self.assertRaises(ConfigError):
                from_langextract(bad)
        with self.assertRaises(ConfigError):
            from_langextract([doc()], name="attr:")
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "in.jsonl")
            with open(src, "w", encoding="utf-8") as fh:
                fh.write('{"document_id": "d1", "extractions": [{}]}\n')
            code, out, err = cli("convert", "langextract", "--in", src, "--out", os.path.join(tmp, "o.jsonl"))
            self.assertEqual((code, out), (2, ""))
            self.assertIn("extraction_class", err)
            self.assertNotIn("Traceback", err)
            self.assertFalse(os.path.exists(os.path.join(tmp, "o.jsonl")))


if __name__ == "__main__":
    unittest.main()
