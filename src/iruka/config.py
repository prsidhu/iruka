"""The domain config: everything that makes the scorer yours, in one JSON file.

It is also the ruler. `Domain.digest()` hashes the scorer version together with every setting and every
vocabulary entry, so any change to how facts are matched shows up as a different digest.
"""

import hashlib
import json
import os

from .text import DEFAULT_PLURAL_MIN_LEN, DEFAULT_STOPWORDS, canon
from .version import SCORER_VERSION
from .vocab import Vocab

TOP_KEYS = {"name", "description", "types", "polarity", "matching", "attributes", "vocab", "safety", "pricing"}
MATCHING_DEFAULTS = {
    "tau_span": 0.5,
    "assignment": "greedy",
    "stopwords": list(DEFAULT_STOPWORDS),
    "plural_min_len": DEFAULT_PLURAL_MIN_LEN,
    "min_subset_token_len": 3,
}
COMPARATORS = ("exact", "canon", "set", "date", "number")
GATE_KEYS = ("critical_recall_min", "fabricated_clearance_max", "fabricated_critical_rate_max")


class ConfigError(ValueError):
    pass


def load_json(path, what="file"):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return json.load(fh)
    except UnicodeDecodeError:
        raise ConfigError("%s %s is not UTF-8 text" % (what, path))
    except json.JSONDecodeError as e:
        raise ConfigError("%s %s is not valid JSON (line %d: %s)" % (what, path, e.lineno, e.msg))


def _obj(data, key):
    v = data.get(key)
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise ConfigError("%s must be a JSON object" % key)
    return v


def _num(value, what, cast=float):
    if isinstance(value, bool):
        raise ConfigError("%s must be a number, got %r" % (what, value))
    try:
        return cast(value)
    except (TypeError, ValueError):
        raise ConfigError("%s must be a number, got %r" % (what, value))


POLARITY_KEYS = {"groups", "negative"}
SAFETY_KEYS = {"critical", "clearance", "gates"}
ATTRIBUTE_KEYS = {"compare", "strict", "tolerance"}
RULE_KEYS = {"critical": {"class", "types", "intents", "tags"}, "clearance": {"types", "tags"}}


class Domain:
    def __init__(self, data, base_dir=None, use_vocab=True):
        if not isinstance(data, dict):
            raise ConfigError("a domain config is a JSON object")
        self.data = data
        self.name = data.get("name", "unnamed")
        self.types = tuple(data.get("types") or ())

        if not isinstance(data.get("types") or [], list):
            raise ConfigError("types must be a list of type names")
        pol = _obj(data, "polarity")
        self.polarity_groups = {g: tuple(v) for g, v in _obj(pol, "groups").items()}
        self.negative_group = pol.get("negative")
        self._group = {i: g for g, intents in self.polarity_groups.items() for i in intents}

        m = dict(MATCHING_DEFAULTS, **_obj(data, "matching"))
        self.matching = m
        self.tau = _num(m["tau_span"], "matching.tau_span")
        self.assignment = m["assignment"]
        if not isinstance(m["stopwords"], list):
            raise ConfigError("matching.stopwords must be a list of words")
        self.stopwords = frozenset(m["stopwords"])
        self.plural_min_len = _num(m["plural_min_len"], "matching.plural_min_len", int)
        self.min_subset_token_len = _num(m["min_subset_token_len"], "matching.min_subset_token_len", int)

        self.attributes = {}
        for name, spec in _obj(data, "attributes").items():
            if not isinstance(spec, dict):
                raise ConfigError('attribute %r must be an object like {"compare": "set", "strict": true}' % name)
            self.attributes[name] = {"compare": spec.get("compare", "exact"), "strict": bool(spec.get("strict", False)),
                                     "tolerance": _num(spec.get("tolerance", 0), "attribute %r tolerance" % name)}

        self.vocabs = []
        self._vocab_payload = []
        for v in (_as_list(data.get("vocab")) if use_vocab else []):
            if isinstance(v, str):
                v = load_json(os.path.join(base_dir or ".", v), "vocabulary")
            if not isinstance(v, dict):
                raise ConfigError("a vocabulary is a JSON object")
            self._vocab_payload.append(v)
            self.vocabs.append(Vocab(v, self.canon))
        self.vocab_disabled = not use_vocab and bool(data.get("vocab"))

        safety = _obj(data, "safety")
        for kind in ("critical", "clearance"):
            rules = safety.get(kind) or []
            if not isinstance(rules, list) or not all(isinstance(r, dict) for r in rules):
                raise ConfigError("safety.%s must be a list of rule objects" % kind)
        self.critical = list(safety.get("critical") or ())
        self.clearance = list(safety.get("clearance") or ())
        self.gates = {k: (_num(v, "safety.gates.%s" % k) if k in GATE_KEYS else v)
                      for k, v in _obj(safety, "gates").items()}
        self.pricing = _obj(data, "pricing")

    # -- behaviour ---------------------------------------------------------------------------

    def canon(self, s):
        return canon(s, self.stopwords, self.plural_min_len)

    def vocab_for(self, fact_type):
        for v in self.vocabs:
            if not v.applies_to or fact_type in v.applies_to:
                return v
        return None

    def group(self, intent):
        """Polarity group of an intent, or None when the domain does not group it."""
        return self._group.get(intent)

    def same_polarity(self, a, b):
        """Equal intents, or two intents of one polarity group."""
        return a == b or (self.group(a) is not None and self.group(a) == self.group(b))

    # -- the ruler ---------------------------------------------------------------------------

    def payload(self):
        return {
            "scorer_version": SCORER_VERSION,
            "types": list(self.types),
            "polarity": {"groups": {g: list(v) for g, v in self.polarity_groups.items()},
                         "negative": self.negative_group},
            "matching": {k: (sorted(v) if k == "stopwords" else v) for k, v in self.matching.items()},
            "attributes": self.attributes,
            "vocab": self._vocab_payload,
            "safety": {"critical": self.critical, "clearance": self.clearance, "gates": self.gates},
            "pricing": self.pricing,
        }

    def digest(self):
        return hashlib.sha256(json.dumps(self.payload(), sort_keys=True).encode()).hexdigest()

    # -- validation --------------------------------------------------------------------------

    def problems(self):
        """Everything wrong with the config, as plain sentences. Empty when it is fine."""
        out = ["unknown top-level key %r" % k for k in sorted(set(self.data) - TOP_KEYS)]
        if not self.types:
            out.append("types is empty: list the fact types your schema allows")
        for k in set(self.data.get("matching") or {}) - set(MATCHING_DEFAULTS):
            out.append("matching: unknown key %r" % k)
        if not 0 < self.tau <= 1:
            out.append("matching.tau_span must be in (0, 1]")
        if self.assignment not in ("greedy", "optimal"):
            out.append("matching.assignment must be 'greedy' or 'optimal'")
        seen = {}
        for g, intents in self.polarity_groups.items():
            for i in intents:
                if i in seen:
                    out.append("intent %r is in two polarity groups (%s, %s)" % (i, seen[i], g))
                seen[i] = g
        if self.negative_group and self.negative_group not in self.polarity_groups:
            out.append("polarity.negative %r is not one of polarity.groups" % self.negative_group)
        for k in sorted(set(self.data.get("polarity") or {}) - POLARITY_KEYS):
            out.append("polarity: unknown key %r" % k)
        for k in sorted(set(self.data.get("safety") or {}) - SAFETY_KEYS):
            out.append("safety: unknown key %r" % k)
        for name, spec in self.attributes.items():
            if spec["compare"] not in COMPARATORS:
                out.append("attribute %r: compare must be one of %s" % (name, ", ".join(COMPARATORS)))
            for k in sorted(set(self.data["attributes"][name]) - ATTRIBUTE_KEYS):
                out.append("attribute %r: unknown key %r" % (name, k))
        def tags_for(rule):
            # At scoring time a fact's tags come only from vocab_for(its type), so look only there.
            vs = {id(v): v for v in (self.vocab_for(t) for t in (rule.get("types") or self.types)) if v}
            return {t for v in vs.values() for t in v.all_tags}
        for kind, rules in (("critical", self.critical), ("clearance", self.clearance)):
            for i, r in enumerate(rules):
                if kind == "critical" and not r.get("class"):
                    out.append("safety.critical[%d] needs a class name" % i)
                for k in sorted(set(r) - RULE_KEYS[kind]):
                    out.append("safety.%s[%d]: unknown key %r" % (kind, i, k))
                # a tag no vocabulary entry carries can never match: the rule would be silently off
                known_tags = tags_for(r) if r.get("tags") and not self.vocab_disabled else set()
                for t in (r.get("tags") or ()) if not self.vocab_disabled else ():
                    if t not in known_tags:
                        out.append("safety.%s[%d]: tag %r is on no vocabulary entry for the rule's types "
                                   "(a type reads its tags from the first vocabulary that applies to it)"
                                   % (kind, i, t))
                for t in r.get("types") or ():
                    if t not in self.types:
                        out.append("safety.%s[%d]: type %r is not in types" % (kind, i, t))
                for it in r.get("intents") or ():
                    if self.polarity_groups and it not in seen:
                        out.append("safety.%s[%d]: intent %r is in no polarity group" % (kind, i, it))
        if self.clearance and not self.negative_group:
            out.append("safety.clearance needs polarity.negative: the group that means 'absent' or 'safe'")
        for k in set(self.gates) - set(GATE_KEYS):
            out.append("safety.gates: unknown key %r" % k)
        for v in self.vocabs:
            out.extend(v.problems())
            for t in v.applies_to:
                if t not in self.types:
                    out.append("vocab applies_to type %r, which is not in types" % t)
        return out


def _as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def load_domain(path, use_vocab=True):
    """Load a domain config. Vocabulary files are resolved relative to the config file."""
    data = load_json(path, "domain config")
    if not isinstance(data, dict):
        raise ConfigError("%s: a domain config is a JSON object" % path)
    return Domain(data, base_dir=os.path.dirname(os.path.abspath(path)), use_vocab=use_vocab)
