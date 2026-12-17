import unittest

from iruka import matching
from iruka.text import SourceText, canon, overlap

from .helpers import VOCAB, domain


class Canon(unittest.TestCase):
    def test_canon(self):
        self.assertEqual(canon("The Blood-Thinners"), "blood thinner")
        self.assertEqual(canon("root_canal  (RCT)"), "root canal rct")
        self.assertEqual(canon("gas"), "gas")  # short tokens keep their "s"
        self.assertEqual(canon(None), "")


class Locate(unittest.TestCase):
    def test_exact_then_fold(self):
        src = SourceText("Takes  Coumadin\n5 mg. takes coumadin")
        self.assertEqual(src.locate("Coumadin"), ([(7, 15)], "exact"))
        occ, method = src.locate("takes coumadin 5 mg")
        self.assertEqual((occ, method), ([(0, 20)], "fold"))
        self.assertEqual(src.locate("warfarin"), ([], None))

    def test_every_occurrence_is_a_candidate(self):
        cands, _ = SourceText("pain on 36, pain on 37").resolve({"span": "pain"})
        self.assertEqual(cands, [((0, 4),), ((12, 16),)])

    def test_discontinuous_span(self):
        src = SourceText("crown on 46 and, later, on 47")
        cands, method = src.resolve({"span": ["crown", "on 47"]})
        self.assertEqual((cands, method), ([((0, 5), (24, 29))], "exact"))
        self.assertEqual(src.resolve({"span": ["crown", "on 48"]}), ([], None))

    def test_offsets_win_and_are_validated(self):
        src = SourceText("abcdef")
        self.assertEqual(src.resolve({"span": "zzz", "offsets": [[1, 3]]}), ([((1, 3),)], "offsets"))
        self.assertEqual(src.resolve({"offsets": [[4, 99]]}), ([], None))

    def test_overlap_uses_the_shorter_span(self):
        self.assertEqual(overlap(((0, 4),), ((0, 20),)), 1.0)
        self.assertEqual(overlap(((0, 10),), ((5, 15),)), 0.5)
        self.assertEqual(overlap(((0, 4),), ((4, 8),)), 0.0)
        self.assertEqual(overlap(((0, 5), (24, 29)), ((24, 29),)), 1.0)


class NameRules(unittest.TestCase):
    def rule(self, a, b, type_="medication", ids_a=(), ids_b=(), dom=None):
        return matching.name_rule(dom or domain(), type_, a, matching.id_set(ids_a), b, matching.id_set(ids_b))

    def test_concept_ids_beat_text(self):
        self.assertEqual(self.rule("x", "y", ids_a=["rx:1", "rx:2"], ids_b="rx:2"), "concept_id")

    def test_brand_equals_generic_through_the_vocabulary(self):
        self.assertEqual(self.rule("Coumadin", "warfarin"), "canonical")
        self.assertEqual(self.rule("allergy to Coumadin", "warfarin", "allergy"), "canonical")
        # the vocabulary only applies to its types
        self.assertIsNone(self.rule("Coumadin", "warfarin", "finding"))
        self.assertIsNone(self.rule("Coumadin", "warfarin", dom=domain(vocab=[])))

    def test_token_subset(self):
        self.assertEqual(self.rule("caries", "deep caries distal", "finding"), "token_subset")
        self.assertIsNone(self.rule("d", "vitamin d", "finding"))  # short tokens cannot carry a match
        self.assertEqual(self.rule("tooth 36", "tooth 36 fracture", "finding"), "token_subset")
        self.assertIsNone(self.rule("36", "tooth 36", "finding"))  # needs a token with a letter

    def test_a_single_letter_is_part_of_the_name(self):
        self.assertIsNone(self.rule("Vitamin A", "Vitamin D", "finding"))
        self.assertIsNone(self.rule("Hepatitis A", "Hepatitis B", "finding"))
        # the shorter name inside the longer one is still the lenient rule, and is counted as such
        self.assertEqual(self.rule("Hepatitis A", "Hepatitis", "finding"), "token_subset")

    def test_unnamed(self):
        self.assertEqual(self.rule(None, "  "), "both_unnamed")
        self.assertIsNone(self.rule(None, "warfarin"))

    def test_look_alikes_never_match(self):
        self.assertIsNone(self.rule("Plavix", "Paxil"))
        self.assertIsNone(self.rule("clopidogrel", "paroxetine"))

    def test_ambiguous_shorthand_is_not_rewritten(self):
        self.assertIsNone(self.rule("MS", "morphine"))

    def test_category_names(self):
        self.assertEqual(self.rule("blood thinners", "anticoagulant"), "canonical")
        self.assertIsNone(self.rule("blood thinner", "warfarin"))
        self.assertTrue(matching.is_underspecified(domain(), "medication", "blood thinner", "Coumadin"))
        self.assertFalse(matching.is_underspecified(domain(), "medication", "blood thinner", "clopidogrel"))


class VocabProblems(unittest.TestCase):
    def test_alias_under_two_entries_is_reported(self):
        vocab = {"entries": [{"canonical": "a drug", "aliases": ["zed"]}, {"canonical": "b drug", "aliases": ["zed"]},
                             {"canonical": "c drug", "aliases": ["cee", "cee"]}]}
        problems = [p for p in domain(vocab=[vocab]).problems() if "alias" in p]
        self.assertEqual(len(problems), 1)
        self.assertIn("'zed'", problems[0])

    def test_malformed_vocabulary_is_reported_not_fatal(self):
        vocab = {"entries": [{"aliases": ["x"]}, "nonsense"], "look_alikes": [["a", "b", "c"]], "categories": ["x"]}
        problems = " | ".join(domain(vocab=[vocab], safety={}).problems())
        for expect in ("entry 0 has no canonical form", "entry 1 has no canonical form", "pair of names",
                       "categories must be an object"):
            self.assertIn(expect, problems)

    def test_category_inherits_tags_whatever_the_case(self):
        vocab = {"entries": [{"canonical": "warfarin", "category": "Anticoagulant", "tags": ["high_risk"]}],
                 "categories": {"anticoagulant": ["blood thinner"]}}
        dom = domain(vocab=[vocab])
        self.assertEqual(dom.problems(), [])
        self.assertEqual(dom.vocabs[0].tags("blood thinners"), {"high_risk"})


class ConfigProblems(unittest.TestCase):
    def test_misspelled_keys_are_errors_at_every_level(self):
        dom = domain(polarity={"groups": {"POS": ["active"], "NEG": ["negated"]}, "negatve": "NEG"},
                     attributes={"tooth": {"compare": "set", "strick": True}},
                     safety={"critcal": [], "critical": [{"class": "x", "type": ["allergy"]}]})
        problems = " | ".join(dom.problems())
        for word in ("negatve", "strick", "critcal", "'type'"):
            self.assertIn(word, problems)

    def test_a_rule_tag_no_vocabulary_entry_carries_is_an_error(self):
        dom = domain(safety={"critical": [{"class": "x", "types": ["medication"], "tags": ["high-risk"]}]})
        self.assertTrue(any("high-risk" in p for p in dom.problems()))

    def test_a_rule_tag_only_in_another_types_vocabulary_is_an_error(self):
        other = {"version": "f", "applies_to": ["finding"], "entries": [{"canonical": "caries", "tags": ["t"]}]}
        dom = domain(vocab=[VOCAB, other], safety={"critical": [{"class": "x", "types": ["allergy"], "tags": ["t"]}]})
        self.assertTrue(any("'t'" in p for p in dom.problems()))
        dom = domain(vocab=[VOCAB, other], safety={"critical": [{"class": "x", "types": ["finding"], "tags": ["t"]}]})
        self.assertEqual(dom.problems(), [])

    def test_wrong_value_types_raise_a_config_error(self):
        from iruka.config import ConfigError
        for over in ({"attributes": {"n": {"compare": "number", "tolerance": "abc"}}}, {"attributes": ["tooth"]},
                     {"matching": {"tau_span": "half"}}, {"safety": {"gates": {"critical_recall_min": "0.9x"}}},
                     {"safety": {"critical": ["allergy"]}}):
            with self.assertRaises(ConfigError, msg=str(over)):
                domain(**over)


class Attributes(unittest.TestCase):
    def eq(self, how, a, b, tolerance=0):
        return matching.attr_equal(domain(), {"compare": how, "tolerance": tolerance}, a, b)

    def test_comparators(self):
        self.assertTrue(self.eq("set", ["36", 37], [37, 36]))
        self.assertTrue(self.eq("set", 36, [36]))
        self.assertFalse(self.eq("set", [36], [36, 37]))
        self.assertFalse(self.eq("set", 1, 1.5))
        self.assertTrue(self.eq("set", 2.0, "2"))
        self.assertTrue(self.eq("set", [1.0], ["1.0"]))
        self.assertTrue(self.eq("set", ["1.50"], [1.5]))
        self.assertFalse(self.eq("set", ["--3"], [3]))  # odd strings stay text, never a crash
        self.assertFalse(self.eq("set", ["\u00b2"], [2]))
        self.assertTrue(self.eq("date", "2026-03-02", "2026-03"))
        self.assertFalse(self.eq("date", "2026", "2026-03"))
        self.assertTrue(self.eq("number", "10.004", 10, tolerance=0.005))
        self.assertFalse(self.eq("number", "ten", 10))
        self.assertTrue(self.eq("canon", "Blue-Cross", "blue cross"))

    def test_empty_only_equals_empty(self):
        self.assertTrue(self.eq("set", None, []))
        self.assertFalse(self.eq("set", [36], None))
        self.assertFalse(self.eq("exact", None, "x"))


if __name__ == "__main__":
    unittest.main()
