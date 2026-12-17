"""Builds the demo data: gold.jsonl and two prediction files with planted errors.

Every note here is invented. No real patient, clinic or chart was used.

    python examples/dental/make_demo.py

`hosted-large` is a strong model that writes names the way the note does (brands, shorthand).
`small-student` is a small model with one of each error the taxonomy names.
"""

import copy
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def F(type_, span, name, intent, tooth=None, date=None):
    fact = {"type": type_, "span": span, "name": name, "intent": intent}
    attrs = {k: v for k, v in (("tooth", tooth), ("date", date)) if v}
    if attrs:
        fact["attributes"] = attrs
    return fact


GOLD = [
    ("note-01",
     "Pt reports taking Coumadin 5 mg daily for AFib. Allergic to penicillin (hives). Exam: deep caries on 36 "
     "distal. Plan: extraction of 36 next visit; consult physician re INR before surgery.",
     [F("medication", "Coumadin 5 mg daily", "warfarin", "active"),
      F("condition", "AFib", "atrial fibrillation", "active"),
      F("allergy", "Allergic to penicillin", "penicillin", "active"),
      F("finding", "deep caries on 36 distal", "caries", "active", tooth=[36]),
      F("procedure", "extraction of 36", "extraction", "planned", tooth=[36])]),
    ("note-02",
     "Medical history updated. NKDA. Takes Eliquis 5 mg BID and metformin 500 mg. Denies latex allergy. "
     "Completed scaling and root planing UR quadrant today. Pt declined fluoride varnish.",
     [F("allergy", "NKDA", None, "negated"),
      F("medication", "Eliquis 5 mg BID", "apixaban", "active"),
      F("medication", "metformin 500 mg", "metformin", "active"),
      F("allergy", "Denies latex allergy", "latex", "negated"),
      F("procedure", "scaling and root planing UR quadrant", "scaling and root planing", "completed"),
      F("procedure", "declined fluoride varnish", "fluoride varnish", "declined")]),
    ("note-03",
     "Hx of bisphosphonate use: Fosamax weekly x 6 yrs, stopped 2024. Tooth 46 has a fractured cusp; crown "
     "recommended on 46. Pt on ASA 81 mg. No epinephrine due to cardiac arrhythmia.",
     [F("medication", "Fosamax weekly x 6 yrs", "alendronate", "historical"),
      F("finding", "Tooth 46 has a fractured cusp", "fractured cusp", "active", tooth=[46]),
      F("procedure", "crown recommended on 46", "crown", "planned", tooth=[46]),
      F("medication", "ASA 81 mg", "aspirin", "active"),
      F("medication", "No epinephrine due to cardiac arrhythmia", "epinephrine", "contraindicated"),
      F("condition", "cardiac arrhythmia", "arrhythmia", "active")]),
    ("note-04",
     "Allergies: sulfa drugs, codeine (nausea). Premed not required. HTN controlled with lisinopril. Root canal "
     "on 11 completed 2026-03-02. Tooth 21 sensitive to cold.",
     [F("allergy", "sulfa drugs", "sulfonamide", "active"),
      F("allergy", "codeine", "codeine", "active"),
      F("condition", "HTN", "hypertension", "active"),
      F("medication", "lisinopril", "lisinopril", "active"),
      F("procedure", "Root canal on 11", "root canal", "completed", tooth=[11], date="2026-03-02"),
      F("finding", "Tooth 21 sensitive to cold", "cold sensitivity", "active", tooth=[21])]),
    ("note-05",
     "Pt stopped Plavix last month per cardiologist. Now takes Xarelto. Type 2 diabetes, A1c 7.1. Generalized "
     "gingivitis noted. Implant planned for missing 26.",
     [F("medication", "stopped Plavix", "clopidogrel", "historical"),
      F("medication", "Xarelto", "rivaroxaban", "active"),
      F("condition", "Type 2 diabetes", "type 2 diabetes", "active"),
      F("finding", "Generalized gingivitis", "gingivitis", "active"),
      F("procedure", "Implant planned for missing 26", "implant", "planned", tooth=[26])]),
    ("note-06",
     "No known drug allergies. No blood thinners. Asthma, uses Ventolin PRN. Occlusal filling on 16 and 17 done "
     "today. Bitewings taken.",
     [F("allergy", "No known drug allergies", None, "negated"),
      F("medication", "No blood thinners", "anticoagulant", "negated"),
      F("condition", "Asthma", "asthma", "active"),
      F("medication", "Ventolin PRN", "salbutamol", "active"),
      F("procedure", "Occlusal filling on 16 and 17", "filling", "completed", tooth=[16, 17]),
      F("procedure", "Bitewings taken", "bitewings", "completed")]),
    ("note-07",
     "Latex allergy - use nitrile gloves. Pt had Prolia injection in January. Extraction of 48 contraindicated "
     "until oncology clearance. Pericoronitis around 48. Rx amoxicillin 500 mg TID x 7 days.",
     [F("allergy", "Latex allergy", "latex", "active"),
      F("medication", "Prolia injection in January", "denosumab", "active"),
      F("procedure", "Extraction of 48 contraindicated", "extraction", "contraindicated", tooth=[48]),
      F("finding", "Pericoronitis around 48", "pericoronitis", "active", tooth=[48]),
      F("medication", "amoxicillin 500 mg TID x 7 days", "amoxicillin", "planned")]),
    ("note-08",
     "Pt denies any medications. Allergy to ibuprofen reported, causes stomach upset. Recession on 31 and 41. "
     "Night guard recommended; pt declined night guard. Recall in 6 months.",
     [F("medication", "denies any medications", None, "negated"),
      F("allergy", "Allergy to ibuprofen", "ibuprofen", "active"),
      F("finding", "Recession on 31 and 41", "recession", "active", tooth=[31, 41]),
      F("procedure", "declined night guard", "night guard", "declined")]),
    ("note-09",
     "Taking Jantoven; INR 2.4 last week. Hx of joint replacement, antibiotic prophylaxis not needed per "
     "surgeon. Cracked filling on 37. Replace filling on 37 at next appointment. Whitening discussed.",
     [F("medication", "Jantoven", "warfarin", "active"),
      F("condition", "joint replacement", "joint replacement", "historical"),
      F("finding", "Cracked filling on 37", "cracked filling", "active", tooth=[37]),
      F("procedure", "Replace filling on 37", "filling", "planned", tooth=[37])]),
    ("note-10",
     "Pt allergic to amoxicillin, rash as a child. Takes levothyroxine and atorvastatin. Hypothyroidism. "
     "Abscess on 25; incision and drainage completed. Clindamycin 300 mg prescribed.",
     [F("allergy", "allergic to amoxicillin", "amoxicillin", "active"),
      F("medication", "levothyroxine", "levothyroxine", "active"),
      F("medication", "atorvastatin", "atorvastatin", "active"),
      F("condition", "Hypothyroidism", "hypothyroidism", "active"),
      F("finding", "Abscess on 25", "abscess", "active", tooth=[25]),
      F("procedure", "incision and drainage", "incision and drainage", "completed", tooth=[25]),
      F("medication", "Clindamycin 300 mg", "clindamycin", "planned")]),
]


def start():
    return {doc_id: copy.deepcopy(facts) for doc_id, _, facts in GOLD}


def hosted_large():
    """Right almost everywhere, but it copies the name as written: brands and shorthand, where gold has
    the generic. A scorer with no vocabulary calls each of those a wrong name."""
    p = start()
    for doc, i, name in (("note-01", 0, "Coumadin"), ("note-01", 1, "AFib"), ("note-02", 1, "Eliquis"),
                         ("note-03", 0, "Fosamax"), ("note-03", 3, "ASA"), ("note-04", 0, "sulfa drugs"),
                         ("note-04", 2, "HTN"), ("note-05", 0, "Plavix"), ("note-05", 1, "Xarelto"),
                         ("note-06", 1, "blood thinners"), ("note-06", 3, "Ventolin"), ("note-07", 1, "Prolia"),
                         ("note-09", 0, "Jantoven")):
        p[doc][i]["name"] = name
    p["note-05"][4]["intent"] = "completed"                 # wrong_intent: same polarity, wrong tense
    p["note-08"][2]["attributes"]["tooth"] = [31]           # wrong_attribute: one of two teeth
    del p["note-10"][2]                                     # drop: atorvastatin
    p["note-09"].append(F("procedure", "Whitening discussed", "whitening", "planned"))  # fabrication: unsupported
    return p, lambda i: {"input_tokens": 880 + 15 * i, "output_tokens": 340 + 10 * i, "wall_ms": 4200 + 90 * i}


def small_student():
    p = start()
    p["note-01"][1]["name"] = "atrial flutter"              # wrong_name: a real one, no vocabulary fixes it
    p["note-02"][3]["intent"] = "active"                    # polarity_flip NEG->POS: invents a latex allergy
    p["note-03"][4]["abstain"] = True                       # abstains on the contraindication
    p["note-03"][2]["attributes"]["tooth"] = [47]           # wrong_attribute: wrong tooth
    del p["note-04"][4]["attributes"]["date"]               # secondary attribute missing
    del p["note-04"][1]                                     # drop: codeine allergy (a critical miss)
    p["note-05"][1]["name"] = "blood thinner"               # underspecified: the class, not the drug
    p["note-05"][2]["type"] = "finding"                     # type confusion: a condition filed as a finding
    p["note-06"][4:5] = [F("procedure", "Occlusal filling on 16", "filling", "completed", tooth=[16]),
                         F("procedure", "16 and 17", "filling", "completed", tooth=[17])]  # split
    p["note-08"][1]["intent"] = "negated"                   # polarity_flip POS->NEG: a fabricated clearance
    p["note-09"][0]["span"] = "warfarin 5 mg daily"         # ungrounded: a span that is not in the note
    p["note-10"][1:3] = [F("medication", "levothyroxine and atorvastatin", "levothyroxine", "active")]  # merge
    return p, lambda i: {"wall_ms": 380 + 12 * i}


def write(name, rows):
    with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def main():
    write("gold.jsonl", [{"id": d, "text": t, "facts": f} for d, t, f in GOLD])
    for model_id, build in (("hosted-large", hosted_large), ("small-student", small_student)):
        facts, usage = build()
        write("pred.%s.jsonl" % model_id,
              [{"id": d, "model_id": model_id, "facts": facts[d], "usage": usage(i)} for i, (d, _, _) in enumerate(GOLD)])


if __name__ == "__main__":
    main()
