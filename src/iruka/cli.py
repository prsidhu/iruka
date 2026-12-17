"""Command line.

  iruka check    --domain D [--gold G]                      validate the config, the vocabulary and the gold set
  iruka freeze   --domain D --gold G --out iruka.lock.json  pin the gold hash and the ruler digest
  iruka score    --domain D --gold G --pred P [--out-dir DIR] [--lock iruka.lock.json]
  iruka compare  A/scorecard.json B/scorecard.json          refuses when the ruler or the gold differ
  iruka review sheet --domain D --gold G --pred label=P ... --out-dir DIR
  iruka review tally --sheet S --key K
  iruka convert langextract --in F --out P [--role gold]    another tool's output as Iruka records

stdout carries counts and rates only. Text from your data goes only into files you ask for by name
(--detail-out, the review sheet).
"""

import argparse
import json
import os
import sys

from . import adapters, freeze, report, review
from .config import ConfigError, load_domain, load_json
from .scorecard import score

EXIT_OK, EXIT_GATE, EXIT_USAGE = 0, 1, 2


def _read_json_lines(path):
    """One JSON value per line, blank lines skipped."""
    out = []
    try:
        with open(path, encoding="utf-8-sig") as fh:
            for n, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError as e:
                    raise ConfigError("%s line %d is not valid JSON: %s" % (path, n, e.msg))
    except UnicodeDecodeError:
        raise ConfigError("%s is not UTF-8 text" % path)
    return out


def read_jsonl(path):
    """One record per line. Each must be an object, and its `facts`, when present, a list of objects."""
    out = []
    try:
        with open(path, encoding="utf-8-sig") as fh:
            for n, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError as e:
                    raise ConfigError("%s line %d is not valid JSON: %s" % (path, n, e.msg))
                facts = rec.get("facts") if isinstance(rec, dict) else None
                if not isinstance(rec, dict) or not isinstance(facts or [], list) \
                        or not all(isinstance(f, dict) for f in facts or []):
                    raise ConfigError("%s line %d: a record is an object whose facts is a list of objects" % (path, n))
                out.append(rec)
    except UnicodeDecodeError:
        raise ConfigError("%s is not UTF-8 text" % path)
    return out


def _write_json(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=2)
        fh.write("\n")


def _write_scorecard(path, card):
    """Like _write_json, with each per-document row of the `resample` block on one line."""
    rows = card["resample"]["rows"]
    marks = ["@row-%d@" % i for i in range(len(rows))]
    text = json.dumps({**card, "resample": {**card["resample"], "rows": marks}}, indent=2)
    for mark, row in zip(marks, rows):
        text = text.replace(json.dumps(mark), json.dumps(row), 1)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")


def _domain(args, use_vocab=True):
    domain = load_domain(args.domain, use_vocab=use_vocab)
    problems = domain.problems()
    if problems:
        raise ConfigError("the domain config has problems:\n  - " + "\n  - ".join(problems))
    return domain


def cmd_score(a):
    domain = _domain(a, use_vocab=not a.no_vocab)
    if a.lock:
        if a.no_vocab:
            raise ConfigError("--no-vocab changes the ruler, so it cannot be combined with --lock")
        moved = freeze.verify_lock(freeze.read_lock(a.lock), domain, a.gold)
        if moved:
            raise ConfigError("the ruler moved since %s was frozen:\n  - %s\nIf the change is intended, re-freeze "
                              "and re-score every model you compare." % (a.lock, "\n  - ".join(moved)))
    gold, preds = read_jsonl(a.gold), read_jsonl(a.pred)
    card, results = score(gold, preds, domain, gold_sha256=freeze.sha256_file(a.gold), run_label=a.label,
                          run_date=a.run_date, model_id=a.model_id, gpu_usd_per_hour=a.gpu_usd_per_hour,
                          with_results=True)
    paths = {}
    if a.out_dir:
        os.makedirs(a.out_dir, exist_ok=True)
        paths["json"] = os.path.join(a.out_dir, "scorecard.json")
        _write_scorecard(paths["json"], card)
        paths["md"] = os.path.join(a.out_dir, "scorecard.md")
        with open(paths["md"], "w", encoding="utf-8") as fh:
            fh.write(report.render_markdown(card))
    if a.detail_out:
        with open(a.detail_out, "w", encoding="utf-8") as fh:
            for row in report.detail_rows(results):
                fh.write(json.dumps(row) + "\n")
        paths["detail"] = a.detail_out
        print("note: %s holds spans and names from your data. Keep it out of version control." % a.detail_out,
              file=sys.stderr)
    print(json.dumps({"headline": card["headline"], "ruler_digest": card["meta"]["ruler_digest"][:12],
                      "outputs": paths}, indent=2))
    if a.enforce_gates:
        blind = [k for k, g in card["safety"]["gates"].items() if g["passed"] is None]
        if blind:
            print("warning: nothing to measure for %s; these gates neither passed nor failed" % ", ".join(blind),
                  file=sys.stderr)
    if a.enforce_gates and card["safety"]["gates_passed"] is False:
        failed = [k for k, g in card["safety"]["gates"].items() if g["passed"] is False]
        print("safety gates failed: %s" % ", ".join(failed), file=sys.stderr)
        return EXIT_GATE
    return EXIT_OK


def cmd_check(a):
    domain = load_domain(a.domain)
    problems = list(domain.problems())
    info = {"domain": domain.name, "ruler_digest": domain.digest()[:12], "types": len(domain.types),
            "vocabularies": len(domain.vocabs)}
    if a.gold and not problems:
        gold = read_jsonl(a.gold)
        ids = [r.get("id") for r in gold]
        if len(set(ids)) != len(ids):
            problems.append("gold: %d duplicate document ids" % (len(ids) - len(set(ids))))
        card, results = score(gold, [{"id": r.get("id"), "facts": r.get("facts")} for r in gold], domain,
                              with_results=True)
        hyg = card["hygiene"]
        info.update({"gold_documents": hyg["documents"], "gold_facts": hyg["gold_facts"],
                     "critical_gold_facts": card["safety"]["recall"]["critical_gold"]})
        if hyg["gold_ungrounded"]:
            problems.append("gold: %d facts have a span that is not in their document's text" % hyg["gold_ungrounded"])
        if hyg["gold_unknown_type"]:
            problems.append("gold: %d facts have a type that is not in the domain's types" % hyg["gold_unknown_type"])
        intents = {g["intent"] for res in results for g in res["gold"]}
        if domain.polarity_groups:
            loose = sorted(str(i) for i in intents if domain.group(i) is None)
            if loose:
                problems.append("gold: intents in no polarity group: %s" % ", ".join(loose))
        f1 = card["headline"]["strict_f1"]
        if hyg["gold_facts"] and f1 != 1.0 and not hyg["gold_ungrounded"] and not hyg["gold_unknown_type"]:
            problems.append("gold scored against itself gives strict F1 %s, not 1.0: two gold facts of one type "
                            "share a span and disagree, or a fact does not match itself" % report._f(f1))
        if a.show_ids:
            info["documents_with_ungrounded_gold"] = sorted(
                {str(res["id"]) for res in results for g in res["gold"] if not g["cands"]})
    print(json.dumps({"ok": not problems, "problems": problems, **info}, indent=2))
    return EXIT_OK if not problems else EXIT_USAGE


def cmd_freeze(a):
    domain = _domain(a)
    lock = freeze.make_lock(domain, a.gold, read_jsonl(a.gold), frozen_on=a.date, note=a.note)
    _write_json(a.out, lock)
    print(json.dumps({"frozen": a.out, **{k: lock[k] for k in ("gold_sha256", "ruler_digest", "scorer_version",
                                                               "gold_documents", "gold_facts")}}, indent=2))
    return EXIT_OK


def cmd_compare(a):
    ca, cb = load_json(a.a, "scorecard"), load_json(a.b, "scorecard")
    for path, card in ((a.a, ca), (a.b, cb)):
        if not isinstance(card, dict) or not isinstance(card.get("meta"), dict) \
                or not isinstance(card.get("headline"), dict) \
                or any(k not in card["meta"] for k in ("gold_sha256", "ruler_digest", "scorer_version", "run_label")) \
                or any(k not in card["headline"] for _, (_, k) in report.COMPARE_ROWS):
            raise ConfigError("%s is not an Iruka scorecard.json" % path)
    differ = report.comparable(ca, cb)
    if differ and not a.force:
        raise ConfigError("these scorecards are not comparable: %s differ. They were measured with different rulers "
                          "or on different gold sets. Re-score both under one lock (or pass --force to look anyway)."
                          % ", ".join(differ))
    if differ:
        print("warning: %s differ; the change column is not a like-for-like comparison\n" % ", ".join(differ))
    if a.resamples < 0:
        raise ConfigError("--resamples takes 0 (no intervals) or a positive number")
    print(report.render_compare(ca, cb, resamples=a.resamples, seed=a.seed))
    return EXIT_OK


def cmd_review_sheet(a):
    domain = _domain(a)
    sources = {}
    for spec in a.pred:
        label, sep, path = spec.partition("=")
        if not sep or not label or label == "gold":
            raise ConfigError("--pred takes label=path (the label 'gold' is reserved), got %r" % spec)
        sources[label] = read_jsonl(path)
    rows, key = review.build_sheet(domain, read_jsonl(a.gold), sources, n=a.n, seed=a.seed,
                                   disputed_only=not a.all, include_gold=not a.no_gold)
    os.makedirs(a.out_dir, exist_ok=True)
    sheet, keyp = os.path.join(a.out_dir, "review-sheet.csv"), os.path.join(a.out_dir, "review-key.json")
    review.write_sheet(sheet, rows)
    _write_json(keyp, key)
    print(json.dumps({"sheet": sheet, "key": keyp, "items_on_sheet": len(rows), "items_in_pool": key["items_in_pool"],
                      "sources": key["sources"]}, indent=2))
    print("note: the sheet holds document text. Give the reviewer the sheet only, never the key.", file=sys.stderr)
    return EXIT_OK


def cmd_review_tally(a):
    out = review.tally(a.sheet, load_json(a.key, "review key"))
    if a.out:
        _write_json(a.out, out)
    print(json.dumps(out, indent=2))
    if out["invalid_verdicts"]:
        print("iruka: %d verdicts are not one of %s; they are counted as invalid and left out of the error rate"
              % (out["invalid_verdicts"], " / ".join(review.VERDICTS)), file=sys.stderr)
        return EXIT_USAGE
    return EXIT_OK


def cmd_convert_langextract(a):
    type_map = {}
    for spec in a.type:
        cls, sep, typ = spec.partition("=")
        if not sep or not cls or not typ:
            raise ConfigError("--type takes class=type, got %r" % spec)
        type_map[cls] = typ
    try:
        records, counts = adapters.from_langextract(
            _read_json_lines(a.inp), role=a.role, name=a.name, intent_attr=a.intent_attr,
            concept_attr=a.concept_attr, type_map=type_map)
    except ConfigError as e:
        raise ConfigError("%s: %s" % (a.inp, e))
    with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({"wrote": a.out, "role": a.role, **counts}, indent=2))
    return EXIT_OK


def build_parser():
    ap = argparse.ArgumentParser(prog="iruka", description="Eval harness for LLM structured extraction.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sc = sub.add_parser("score", help="score predictions against gold")
    sc.add_argument("--domain", required=True)
    sc.add_argument("--gold", required=True)
    sc.add_argument("--pred", required=True)
    sc.add_argument("--out-dir", help="write scorecard.json and scorecard.md here")
    sc.add_argument("--label", help="a name for this run, shown on the scorecard")
    sc.add_argument("--lock", help="refuse to score if the gold or the ruler moved since this lock was frozen")
    sc.add_argument("--no-vocab", action="store_true", help="diagnostic: compare names as written")
    sc.add_argument("--model-id", help="price-table key; defaults to the records' model_id")
    sc.add_argument("--gpu-usd-per-hour", type=float, help="cost a self-hosted model by wall_ms")
    sc.add_argument("--detail-out", help="also write per-fact detail (holds your data's text) to this path")
    sc.add_argument("--enforce-gates", action="store_true", help="exit 1 when a safety gate fails")
    sc.add_argument("--run-date")
    sc.set_defaults(fn=cmd_score)

    ck = sub.add_parser("check", help="validate the domain config, the vocabulary and the gold set")
    ck.add_argument("--domain", required=True)
    ck.add_argument("--gold")
    ck.add_argument("--show-ids", action="store_true", help="list ids of documents with ungrounded gold facts")
    ck.set_defaults(fn=cmd_check)

    fz = sub.add_parser("freeze", help="pin the gold hash and the ruler digest in a lock file")
    fz.add_argument("--domain", required=True)
    fz.add_argument("--gold", required=True)
    fz.add_argument("--out", default="iruka.lock.json")
    fz.add_argument("--note")
    fz.add_argument("--date")
    fz.set_defaults(fn=cmd_freeze)

    cp = sub.add_parser("compare", help="two scorecards side by side")
    cp.add_argument("a")
    cp.add_argument("b")
    cp.add_argument("--force", action="store_true")
    cp.add_argument("--resamples", type=int, default=report.DEFAULT_RESAMPLES,
                    help="bootstrap resamples for the 95%% interval on each F1 change; 0 turns it off")
    cp.add_argument("--seed", type=int, default=report.DEFAULT_SEED, help="seed for the resampling")
    cp.set_defaults(fn=cmd_compare)

    rv = sub.add_parser("review", help="blind review").add_subparsers(dest="review_cmd", required=True)
    sh = rv.add_parser("sheet", help="write a review sheet with the sources hidden")
    sh.add_argument("--domain", required=True)
    sh.add_argument("--gold", required=True)
    sh.add_argument("--pred", action="append", default=[], metavar="LABEL=PATH")
    sh.add_argument("--out-dir", required=True)
    sh.add_argument("--n", type=int, help="sample this many items")
    sh.add_argument("--seed", type=int, default=0)
    sh.add_argument("--all", action="store_true", help="include facts every source agrees on")
    sh.add_argument("--no-gold", action="store_true", help="do not put the gold key's facts under review")
    sh.set_defaults(fn=cmd_review_sheet)
    tl = rv.add_parser("tally", help="per-source error rates from a filled-in sheet")
    tl.add_argument("--sheet", required=True)
    tl.add_argument("--key", required=True)
    tl.add_argument("--out")
    tl.set_defaults(fn=cmd_review_tally)

    cv = sub.add_parser("convert", help="another tool's output as Iruka records").add_subparsers(
        dest="convert_cmd", required=True)
    lx = cv.add_parser("langextract", help="a LangExtract JSONL file (save_annotated_documents)")
    lx.add_argument("--in", dest="inp", required=True, metavar="FILE")
    lx.add_argument("--out", required=True)
    lx.add_argument("--role", choices=["pred", "gold"], default="pred", help="gold keeps each document's text")
    lx.add_argument("--name", default="text", help="text (default), none, or attr:KEY")
    lx.add_argument("--intent-attr", metavar="KEY", help="the attribute that holds the intent")
    lx.add_argument("--concept-attr", metavar="KEY", help="the attribute that holds concept ids")
    lx.add_argument("--type", action="append", default=[], metavar="CLASS=TYPE",
                    help="rename an extraction class; repeatable")
    lx.set_defaults(fn=cmd_convert_langextract)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except (ConfigError, OSError) as e:
        print("iruka: %s" % e, file=sys.stderr)
        return EXIT_USAGE
