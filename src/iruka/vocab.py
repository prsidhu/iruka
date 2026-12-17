"""The pluggable vocabulary layer.

A vocabulary says which written forms mean the same thing ("Coumadin" = "warfarin"), which forms name
a whole category instead of one item ("blood thinners"), which shorthand is too ambiguous to rewrite,
and which look-alike pairs must never compare equal. Without one, a scorer marks a correct extraction
wrong because the model and the gold key spelled it differently.

File format (JSON):

    {
      "version": "1.0.0",
      "applies_to": ["medication", "allergy"],
      "entries": [
        {"canonical": "warfarin", "aliases": ["coumadin", "jantoven"],
         "category": "anticoagulant", "tags": ["high_risk"]}
      ],
      "categories": {"anticoagulant": ["blood thinner", "anticoagulant"]},
      "ambiguous": ["ms", "mtx"],
      "look_alikes": [["plavix", "paxil"]],
      "drop_words": ["allergy", "allergic", "to", "hcl"]
    }
"""

VOCAB_KEYS = {"version", "applies_to", "entries", "categories", "ambiguous", "look_alikes", "drop_words",
              "description"}
ENTRY_KEYS = {"canonical", "aliases", "category", "tags"}


def text_ok(v):
    return isinstance(v, str) and bool(v.strip())


class Vocab:
    def __init__(self, data, canon):
        self.data = data
        self._canon = canon
        self.version = str(data.get("version", "0"))
        self.applies_to = tuple(data.get("applies_to") or ())
        self.ambiguous = frozenset(canon(a) for a in data.get("ambiguous") or ())
        self.drop_words = frozenset(t for w in data.get("drop_words") or () for t in canon(w).split())
        self._shape = []  # shape problems found while loading; reported by problems()
        pairs = data.get("look_alikes") or ()
        self.look_alikes = tuple(tuple(p) for p in pairs if isinstance(p, (list, tuple)) and len(p) == 2)
        if len(self.look_alikes) != len(pairs):
            self._shape.append("vocab: every look_alikes item must be a pair of names")
        categories = data.get("categories") or {}
        if not isinstance(categories, dict):
            self._shape.append('vocab: categories must be an object like {"anticoagulant": ["blood thinner"]}')
            categories = {}
        self.category_names = frozenset(canon(c) for c in categories)
        # alias token tuple -> (replacement tokens, tags, category)
        self._index = {}
        self._clashes = []
        entries = []
        for i, e in enumerate(data.get("entries") or ()):
            if isinstance(e, dict) and text_ok(e.get("canonical")):
                entries.append(e)
            else:
                self._shape.append("vocab: entry %d has no canonical form" % i)
        self.all_tags = frozenset(t for e in entries for t in e.get("tags") or ())
        for e in entries:
            target = canon(e["canonical"]).split()
            for alias in [e["canonical"], *(e.get("aliases") or ())]:
                self._add(alias, target, frozenset(e.get("tags") or ()), e.get("category"))
        for cat, aliases in categories.items():
            # a category carries every tag of its members: "no blood thinners" clears a high-risk class
            tags = frozenset(t for e in entries if e.get("category") and canon(e["category"]) == canon(cat)
                             for t in e.get("tags") or ())
            for alias in [cat, *(aliases or ())]:
                self._add(alias, canon(cat).split(), tags, cat)
        self._maxlen = max((len(k) for k in self._index), default=1)

    def _add(self, alias, target, tags, category):
        key = tuple(self._canon(alias).split())
        # ambiguous shorthand is never rewritten: context decides what it means, a name cannot
        if not key or (len(key) == 1 and key[0] in self.ambiguous):
            return
        prev = self._index.setdefault(key, (target, tags, category))
        if prev[0] != target:
            self._clashes.append((alias, " ".join(prev[0]), " ".join(target)))

    def _scan(self, name):
        """Greedy longest-alias scan over canon tokens. Returns (rewritten tokens, hits)."""
        toks = self._canon(name).split()
        out, hits, i = [], [], 0
        while i < len(toks):
            for n in range(min(self._maxlen, len(toks) - i), 0, -1):
                hit = self._index.get(tuple(toks[i:i + n]))
                if hit:
                    out.extend(hit[0])
                    hits.append(hit)
                    i += n
                    break
            else:
                out.append(toks[i])
                i += 1
        return out, hits

    def canonical(self, name):
        """canon(name) with every known alias rewritten to its canonical form."""
        return " ".join(self._scan(name)[0]) if name else ""

    def key(self, name):
        """The comparison key: canonical(name) with drop_words removed (kept when nothing else is left)."""
        toks = self._scan(name)[0] if name else []
        kept = [t for t in toks if t not in self.drop_words]
        return " ".join(kept or toks)

    def tags(self, name):
        return frozenset(t for hit in (self._scan(name)[1] if name else ()) for t in hit[1])

    def categories(self, name):
        """Categories of every entry the name hits ("Eliquis 5 mg" -> {"anticoagulant"})."""
        return frozenset(self._canon(h[2]) for h in (self._scan(name)[1] if name else ()) if h[2])

    def is_category_name(self, name):
        """True when the whole name is a category, not a specific item ("blood thinners")."""
        return bool(name) and self.key(name) in self.category_names

    def is_look_alike(self, a, b):
        ka, kb = self._canon(a), self._canon(b)
        return any({self._canon(x), self._canon(y)} == {ka, kb} for x, y in self.look_alikes)

    def problems(self):
        out = list(self._shape)
        for k in set(self.data) - VOCAB_KEYS:
            out.append("vocab: unknown key %r" % k)
        for i, e in enumerate(self.data.get("entries") or ()):
            if not isinstance(e, dict):
                continue
            for k in set(e) - ENTRY_KEYS:
                out.append("vocab: entry %d has unknown key %r" % (i, k))
            cat = e.get("category")
            if cat and self._canon(cat) not in self.category_names:
                out.append("vocab: entry %r uses category %r, which is not under categories" % (e.get("canonical"), cat))
        for alias, first, second in self._clashes:
            out.append("vocab: alias %r is listed under both %r and %r; the first wins" % (alias, first, second))
        for a, b in self.look_alikes:
            if self.key(a) == self.key(b):
                out.append("vocab: look-alike pair %r / %r compares equal" % (a, b))
        return out
