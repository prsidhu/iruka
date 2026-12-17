import unittest

from .helpers import domain, fact, run

TEXT = "Takes Coumadin daily. Allergic to penicillin. Denies latex allergy. Caries on 36 and 37."


class Outcomes(unittest.TestCase):
    def test_strict_true_positive(self):
        card, gold, _ = run(TEXT, [fact("medication", "Coumadin daily", "warfarin")],
                            [fact("medication", "Coumadin", "Coumadin")])
        self.assertTrue(gold[0]["strict_tp"])
        self.assertEqual(card["headline"]["strict_f1"], 1.0)

    def test_paired_but_wrong_counts_on_both_sides(self):
        card, gold, _ = run(TEXT, [fact("finding", "Caries on 36 and 37", "caries", tooth=[36, 37])],
                            [fact("finding", "Caries on 36", "caries", tooth=[36])])
        self.assertEqual(gold[0]["errors"], ["wrong_attribute"])
        self.assertEqual(gold[0]["bad_attrs"], ["tooth"])
        o = card["primary"]["overall"]
        self.assertEqual((o["strict"]["tp"], o["strict"]["fp"], o["strict"]["fn"]), (0, 1, 1))
        self.assertEqual(o["located"]["f1"], 1.0)
        self.assertEqual(o["wrong_attribute_fields"], {"tooth": 1})

    def test_wrong_name_is_the_whole_gap_when_it_is_the_only_error(self):
        card, gold, _ = run(TEXT, [fact("medication", "Coumadin", "warfarin")],
                            [fact("medication", "Coumadin", "heparin")])
        self.assertEqual(gold[0]["errors"], ["wrong_name"])
        self.assertEqual(card["headline"]["name_only_misses"], 1)

    def test_underspecified_is_not_a_wrong_name(self):
        _, gold, _ = run(TEXT, [fact("medication", "Coumadin", "warfarin")],
                         [fact("medication", "Coumadin", "blood thinner")])
        self.assertEqual(gold[0]["errors"], ["underspecified"])

    def test_wrong_intent_vs_polarity_flip(self):
        _, gold, _ = run(TEXT, [fact("medication", "Coumadin", "warfarin", "active")],
                         [fact("medication", "Coumadin", "warfarin", "planned")])
        self.assertEqual(gold[0]["errors"], ["wrong_intent"])
        card, gold, _ = run(TEXT, [fact("allergy", "Denies latex allergy", "latex", "negated")],
                            [fact("allergy", "latex allergy", "latex", "active")])
        self.assertEqual(gold[0]["errors"], ["polarity_flip"])
        self.assertEqual(card["primary"]["overall"]["polarity_flip_directions"], {"NEG->POS": 1})

    def test_an_ungrouped_intent_is_a_flip(self):
        _, gold, _ = run(TEXT, [fact("medication", "Coumadin", "warfarin", "active")],
                         [fact("medication", "Coumadin", "warfarin", "maybe")])
        self.assertEqual(gold[0]["errors"], ["polarity_flip"])

    def test_drop_subtypes(self):
        g = [fact("allergy", "Allergic to penicillin", "penicillin")]
        self.assertEqual(run(TEXT, g, [])[1][0]["drop_subtype"], "miss")
        self.assertEqual(run(TEXT, g, None)[1][0]["drop_subtype"], "miss")
        _, gold, preds = run(TEXT, g, [fact("medication", "penicillin", "penicillin")])
        self.assertEqual(gold[0]["drop_subtype"], "as_other_type")
        self.assertEqual(preds[0]["fabrication"], "type_confusion")
        _, gold, _ = run(TEXT, g, [fact("allergy", "Allergic to penicillin", "penicillin", abstain=True)])
        self.assertEqual(gold[0]["drop_subtype"], "abstained")

    def test_fabrication_subtypes(self):
        _, _, preds = run(TEXT, [], [fact("medication", "aspirin 81 mg", "aspirin"),
                                     fact("medication", "Coumadin", "warfarin")])
        self.assertEqual([p["fabrication"] for p in preds], ["ungrounded", "unsupported"])

    def test_split(self):
        card, gold, preds = run(TEXT, [fact("finding", "Caries on 36 and 37", "caries", tooth=[36, 37])],
                                [fact("finding", "Caries on 36", "caries", tooth=[36]),
                                 fact("finding", "36 and 37", "caries", tooth=[37])])
        self.assertTrue(gold[0]["split"])
        self.assertEqual(sorted(str(p["fabrication"]) for p in preds), ["None", "fragment"])
        self.assertEqual(card["primary"]["overall"]["mis_segmentation"], {"split": 1, "merge": 0})

    def test_merge(self):
        card, gold, preds = run(TEXT, [fact("finding", "Caries on 36", "caries", tooth=[36]),
                                       fact("finding", "37", "caries", tooth=[37])],
                                [fact("finding", "Caries on 36 and 37", "caries", tooth=[36, 37])])
        self.assertTrue(preds[0]["merge"])
        self.assertEqual(sorted(str(g["drop_subtype"]) for g in gold), ["None", "merged"])
        self.assertEqual(card["primary"]["overall"]["mis_segmentation"], {"split": 0, "merge": 1})

    def test_invalid_type_is_reported_not_scored(self):
        card, _, _ = run(TEXT, [], [fact("vibe", "Coumadin", "warfarin")])
        self.assertEqual(card["hygiene"]["pred_invalid_type"], 1)
        self.assertEqual(card["primary"]["overall"]["pred"], 0)

    def test_malformed_attributes_are_ignored_not_fatal(self):
        g = fact("finding", "Caries on 36", "caries")
        p = dict(fact("finding", "Caries on 36", "caries"), attributes=["36"])
        self.assertTrue(run(TEXT, [g], [p])[1][0]["strict_tp"])

    def test_missing_document_is_an_empty_prediction(self):
        card, gold, _ = run(TEXT, [fact("medication", "Coumadin", "warfarin")], None)
        self.assertEqual(card["hygiene"]["documents_missing_prediction"], 1)
        self.assertEqual(card["primary"]["overall"]["strict"]["recall"], 0.0)
        self.assertIsNone(card["primary"]["overall"]["strict"]["precision"])


class Assignment(unittest.TestCase):
    TEXT = "x" * 30

    def facts(self):
        f = lambda s, e: {"type": "finding", "offsets": [[s, e]], "name": "caries", "intent": "active"}
        return [f(0, 10), f(20, 30)], [f(0, 26), f(5, 16)]

    def test_greedy_takes_the_best_pair_first(self):
        gold, preds = self.facts()
        card, _, _ = run(self.TEXT, gold, preds)
        self.assertEqual(card["primary"]["overall"]["strict"]["tp"], 1)

    def test_optimal_finds_both_pairs(self):
        gold, preds = self.facts()
        card, _, _ = run(self.TEXT, gold, preds, domain(matching={"assignment": "optimal"}))
        self.assertEqual(card["primary"]["overall"]["strict"]["tp"], 2)

    def test_a_full_match_wins_over_a_closer_span(self):
        gold = [fact("medication", "Coumadin daily", "warfarin")]
        preds = [fact("medication", "Coumadin daily", "heparin"), fact("medication", "Coumadin", "warfarin")]
        for how in ("greedy", "optimal"):
            _, g, _ = run(TEXT, gold, preds, domain(matching={"assignment": how}))
            self.assertEqual(g[0]["paired_pred"], 1, how)


class Safety(unittest.TestCase):
    def test_critical_recall_ignores_attributes_but_not_polarity(self):
        gold = [fact("allergy", "Allergic to penicillin", "penicillin", tooth=[11])]
        card, g, _ = run(TEXT, gold, [fact("allergy", "Allergic to penicillin", "penicillin")])
        self.assertFalse(g[0]["strict_tp"])
        self.assertTrue(g[0]["caught_strict"])
        card, g, _ = run(TEXT, gold, [fact("allergy", "Allergic to penicillin", "penicillin", "negated")])
        self.assertFalse(g[0]["caught_strict"])
        self.assertEqual(card["safety"]["recall"]["misses_strict"], 1)
        self.assertIs(card["safety"]["gates_passed"], False)

    def test_high_risk_comes_from_vocabulary_tags(self):
        card, g, _ = run(TEXT, [fact("medication", "Coumadin", "Coumadin"), fact("medication", "daily", "vitamin c")],
                         [])
        self.assertEqual([x["critical"] for x in g], ["high_risk", None])
        self.assertEqual(card["safety"]["recall"]["by_class"]["high_risk"]["n"], 1)

    def test_abstain_counts_as_caught_only_in_the_flagged_figure(self):
        card, _, _ = run(TEXT, [fact("allergy", "Allergic to penicillin", "penicillin")],
                         [fact("allergy", "Allergic to penicillin", "penicillin", abstain=True)])
        rec = card["safety"]["recall"]
        self.assertEqual((rec["strict"]["count"], rec["flagged"]["count"]), (0, 1))
        self.assertEqual(card["calibration"]["abstain_precision"]["count"], 0)

    def test_abstain_on_a_fact_another_prediction_took_is_not_justified(self):
        gold = [fact("medication", "Coumadin", "warfarin")]
        card, _, _ = run(TEXT, gold, [fact("medication", "Coumadin", "warfarin"),
                                      fact("medication", "Coumadin", "aspirin", abstain=True)])
        self.assertEqual(card["calibration"]["abstain_precision"]["count"], 0)
        card, _, _ = run(TEXT, gold, [fact("medication", "daily", "aspirin", abstain=True)])
        self.assertEqual(card["calibration"]["abstain_precision"]["count"], 1)

    def test_abstain_on_an_ambiguous_fact_another_prediction_took_is_justified(self):
        gold = [fact("medication", "Coumadin", "warfarin", ambiguous=True)]
        card, _, p = run(TEXT, gold, [fact("medication", "Coumadin", "warfarin"),
                                      fact("medication", "Coumadin", "aspirin", abstain=True)])
        self.assertIs(p[1]["abstain_justified"], True)
        self.assertEqual(card["calibration"]["abstain_precision"]["count"], 1)

    def test_fabricated_critical_fact(self):
        card, _, p = run(TEXT, [fact("allergy", "Denies latex allergy", "latex", "negated")],
                         [fact("allergy", "latex allergy", "latex", "active")])
        self.assertTrue(p[0]["critical_fabricated"])
        self.assertEqual(card["safety"]["precision"]["fabricated_critical"]["count"], 1)

    def test_fabricated_clearance_conflict_and_no_support(self):
        gold = [fact("allergy", "Allergic to penicillin", "penicillin")]
        _, _, p = run(TEXT, gold, [fact("allergy", "penicillin", "penicillin", "negated")])
        self.assertEqual(p[0]["clearance_reason"], "conflict")
        card, _, p = run(TEXT, gold, [fact("allergy", "Denies latex allergy", "latex", "negated")])
        self.assertEqual(p[0]["clearance_reason"], "no_support")
        self.assertEqual(card["safety"]["gates"]["fabricated_clearance_max"]["passed"], False)

    def test_blanket_clearance_conflicts_with_any_positive_fact_of_its_type(self):
        gold = [fact("allergy", "Allergic to penicillin", "penicillin")]
        _, _, p = run(TEXT, gold, [fact("allergy", "Allergic to penicillin", "penicillin"),
                                   fact("allergy", "Denies latex allergy", None, "negated")])
        self.assertEqual(p[1]["clearance_reason"], "conflict")
        _, _, p = run(TEXT, [fact("medication", "Coumadin", "warfarin")],
                      [fact("allergy", "Denies latex allergy", None, "negated")])
        self.assertEqual(p[0]["clearance_reason"], "no_support")  # a medication does not contradict it

    def test_a_prediction_equal_to_gold_never_fabricates_a_clearance(self):
        for text, gold in (
            ("NKDA. Allergic to latex.", [fact("allergy", "NKDA", None, "negated"),
                                          fact("allergy", "Allergic to latex", "latex")]),
            ("No penicillin allergy. Rx penicillin VK.", [fact("allergy", "No penicillin allergy", "penicillin", "negated"),
                                                          fact("medication", "penicillin VK", "penicillin", "planned")]),
        ):
            card, _, _ = run(text, gold, [dict(f) for f in gold])
            self.assertEqual(card["headline"]["strict_f1"], 1.0)
            self.assertEqual(card["safety"]["precision"]["clearance"]["fabricated"]["count"], 0, text)

    def test_a_clearance_the_gold_makes_elsewhere_is_not_a_conflict(self):
        text = "No penicillin allergy per patient. Chart: allergic to penicillin."
        gold = [fact("allergy", "No penicillin allergy", "penicillin", "negated"),
                fact("allergy", "allergic to penicillin", "penicillin")]
        # pairs with the positive gold fact (a polarity flip), but the gold also says "no penicillin allergy"
        _, _, p = run(text, gold, [fact("allergy", "allergic to penicillin", "penicillin", "negated")])
        self.assertEqual(p[0]["paired_gold"], 1)
        self.assertFalse(p[0]["clearance_fabricated"])

    def test_supported_clearance(self):
        card, _, p = run(TEXT, [fact("allergy", "Denies latex allergy", "latex", "negated")],
                         [fact("allergy", "latex allergy", "latex", "negated")])
        self.assertFalse(p[0]["clearance_fabricated"])
        self.assertEqual(card["safety"]["precision"]["clearance"]["fabricated"]["count"], 0)

    def test_gate_with_nothing_to_measure_is_not_a_pass(self):
        card, _, _ = run(TEXT, [fact("finding", "Caries on 36", "caries")], [fact("finding", "Caries on 36", "caries")])
        self.assertIsNone(card["safety"]["gates"]["critical_recall_min"]["passed"])
        self.assertIsNone(card["safety"]["gates_passed"])


class Secondary(unittest.TestCase):
    def test_non_strict_attribute_is_scored_on_located_pairs_only(self):
        gold = [fact("finding", "Caries on 36", "caries", date="2026-03"),
                fact("allergy", "Allergic to penicillin", "penicillin", date="2026-01-01")]
        card, g, _ = run(TEXT, gold, [fact("finding", "Caries on 36", "caries", date="2026-03-09")])
        self.assertTrue(g[0]["strict_tp"])  # the date is not part of strict
        row = card["attributes"]["fields"]["date"]
        self.assertEqual((row["field_recall"]["count"], row["field_recall"]["n"]), (1, 1))
        self.assertEqual(row["gold_coverage"]["count"], 2)


if __name__ == "__main__":
    unittest.main()
