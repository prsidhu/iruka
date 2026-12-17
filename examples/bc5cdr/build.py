"""Build the BC5CDR case: download the corpus, write gold.jsonl (the test set) and the two vocabulary
files (every name the annotators gave each concept, across the corpus).

    python3 build.py            # downloads CDR_Data.zip (20 MB) into ./data, then builds
    python3 build.py --zip PATH # use a copy you already have

Needs only Iruka itself. The corpus is not kept in this repository: gold.jsonl holds PubMed abstracts
and is rebuilt here, and iruka.lock.json pins the hash it must have.

BC5CDR marks every mention of a chemical or a disease with a MeSH id. This case scores one fact per
document per concept, the way an extractor reports them, so the mentions of one concept in one
abstract become one gold fact whose span is all of those mentions.
"""

import argparse
import collections
import hashlib
import io
import json
import os
import sys
import urllib.request
import zipfile

from iruka.text import canon

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://huggingface.co/datasets/bigbio/bc5cdr/resolve/main/CDR_Data.zip"
ZIP_SHA256 = "0a359a7f038d283a7b05b084fa73de014e7410e1f5d7034bf3fd01f016fc2444"
MEMBER = "CDR_Data/CDR.Corpus.v010516/CDR_%sSet.PubTator.txt"
TYPES = {"Chemical": "chemical", "Disease": "disease"}
VOCAB_VERSION = "bc5cdr-corpus-1"
MIN_NAME_LEN = 3  # one- and two-letter names ("li", "pg") are left out of the vocabulary: too easy to mistake


def parse_pubtator(text):
    """PubTator text -> [{"id", "text", "mentions": [(start, end, surface, type, concept)]}].

    A document is a title line, an abstract line and one line per mention. The text is the title, one
    space, the abstract; offsets count characters in it. Relation lines (CID) are skipped.
    """
    docs, doc = [], None
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if not line.strip():
            doc = None
            continue
        head = line.split("|", 2)
        if len(head) == 3 and head[1] in ("t", "a") and "\t" not in head[0]:
            if head[1] == "t":
                doc = {"id": head[0], "text": head[2], "mentions": []}
                docs.append(doc)
            elif doc is not None and doc["id"] == head[0]:
                doc["text"] += " " + head[2]
            continue
        parts = line.split("\t")
        if doc is None or len(parts) < 6 or parts[1] == "CID" or parts[4] not in TYPES:
            continue
        start, end = int(parts[1]), int(parts[2])
        if doc["text"][start:end] != parts[3]:
            raise ValueError("document %s: the mention at %d-%d is not the text at those offsets"
                             % (doc["id"], start, end))
        doc["mentions"].append((start, end, parts[3], TYPES[parts[4]], parts[5]))
    return docs


def fold(surface):
    return " ".join(surface.lower().split())


def _top(counter):
    """Most frequent; on a tie the longer, then the alphabetically first."""
    return sorted(counter.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))[0][0]


def _fullest(counter):
    """Longest; on a tie the more frequent, then the alphabetically first."""
    return sorted(counter.items(), key=lambda kv: (-len(kv[0]), -kv[1], kv[0]))[0][0]


def build_vocab(docs):
    """Concept id -> the names annotators marked with it.

    This is the ruler, not the model: it records which names the corpus itself treats as one concept,
    so it is built from all three sets. No model sees it.

    Names are grouped the way the scorer compares them (iruka.text.canon), so "seizure" and "Seizures"
    are one name. A concept's canonical name is its most frequent one; the others are its aliases. A
    name marked with two concepts goes to the one that used it more, and is left out when they tie.
    Mentions with no id (-1), composite mentions (two ids on one span) and names shorter than
    MIN_NAME_LEN are skipped.
    """
    out = {}
    for typ in sorted(set(TYPES.values())):
        uses = collections.defaultdict(collections.Counter)    # concept -> name key -> n
        owners = collections.defaultdict(collections.Counter)  # name key -> concept -> n
        written = collections.defaultdict(collections.Counter)  # name key -> as written -> n
        for doc in docs:
            for _, _, surface, t, concept in doc["mentions"]:
                key = canon(surface)
                if t == typ and len(key) >= MIN_NAME_LEN and concept != "-1" and "|" not in concept:
                    uses[concept][key] += 1
                    owners[key][concept] += 1
                    written[key][fold(surface)] += 1
        owned = collections.defaultdict(collections.Counter)
        for key, by in owners.items():
            ranked = sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))
            if len(ranked) == 1 or ranked[0][1] > ranked[1][1]:
                owned[ranked[0][0]][key] = uses[ranked[0][0]][key]
        out[typ] = {}
        for concept, keys in sorted(owned.items()):
            ordered = sorted(keys.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
            out[typ][concept] = [_top(written[key]) for key, _ in ordered]
    return out


def vocab_files(names):
    files = []
    for typ, concepts in names.items():
        entries = [{"canonical": fs[0], "aliases": fs[1:]} for _, fs in sorted(concepts.items()) if len(fs) > 1]
        files.append({"version": VOCAB_VERSION, "applies_to": [typ], "entries": entries})
    return files


def build_gold(docs):
    records = []
    for doc in docs:
        groups = collections.OrderedDict()
        for start, end, surface, typ, concept in sorted(doc["mentions"]):
            key = (typ, concept if concept != "-1" else "text:" + fold(surface))
            groups.setdefault(key, []).append((start, end, surface))
        facts = []
        for (typ, concept), ms in groups.items():
            # The name is the concept as this abstract writes it, in its longest form: "vancomycin", not
            # the "VCM" it is shortened to afterwards. No outside name is put in the key.
            fact = {"type": typ, "span": list(dict.fromkeys(s for _, _, s in ms)),
                    "offsets": [[s, e] for s, e, _ in ms],
                    "name": _fullest(collections.Counter(fold(s) for _, _, s in ms))}
            if not concept.startswith("text:"):
                fact["concept_ids"] = concept.split("|")
            facts.append(fact)
        records.append({"id": doc["id"], "text": doc["text"], "facts": facts})
    return records


def read_zip(path):
    with open(path, "rb") as fh:
        blob = fh.read()
    digest = hashlib.sha256(blob).hexdigest()
    if digest != ZIP_SHA256:
        sys.exit("build: %s is not the archive this case was built from (sha256 %s)" % (path, digest))
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return {s: parse_pubtator(z.read(MEMBER % s).decode("utf-8")) for s in ("Training", "Development", "Test")}


def write_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--zip", help="path to CDR_Data.zip; downloaded into ./data when left out")
    a = ap.parse_args(argv)
    path = a.zip or os.path.join(HERE, "data", "CDR_Data.zip")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print("downloading %s" % URL)
        urllib.request.urlretrieve(URL, path)
    sets = read_zip(path)
    names = build_vocab(sets["Training"] + sets["Development"] + sets["Test"])
    files = vocab_files(names)
    for f in files:
        write_json(os.path.join(HERE, "vocab.%s.json" % f["applies_to"][0]), f)
    gold = build_gold(sets["Test"])
    with open(os.path.join(HERE, "gold.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for rec in gold:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({"gold_documents": len(gold), "gold_facts": sum(len(r["facts"]) for r in gold),
                      "vocab_entries": {f["applies_to"][0]: len(f["entries"]) for f in files}}, indent=2))


if __name__ == "__main__":
    main()
