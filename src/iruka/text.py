"""Text helpers: name canonicalization, span location and span overlap."""

import unicodedata

# No single letters: "vitamin a" and "hepatitis a" are names, and dropping the letter makes them match "vitamin d".
DEFAULT_STOPWORDS = ("an", "the", "of", "for", "on", "with", "and")
DEFAULT_PLURAL_MIN_LEN = 3


def canon(s, stopwords=frozenset(DEFAULT_STOPWORDS), plural_min_len=DEFAULT_PLURAL_MIN_LEN):
    """NFKC, lowercase, punctuation -> space (digits kept), whitespace collapsed, stopwords dropped,
    trailing plural "s" removed from tokens longer than `plural_min_len`.

    Punctuation becomes a space, it is not deleted, so snake_case and hyphenated names split into tokens.
    """
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", str(s)).lower()
    s = "".join(ch if (ch.isalnum() or ch.isspace()) else " " for ch in s)
    toks = [t for t in s.split() if t not in stopwords]
    toks = [t[:-1] if len(t) > plural_min_len and t.endswith("s") else t for t in toks]
    return " ".join(toks)


def fold(text):
    """Lowercase + every whitespace run -> one space. Returns (folded, map folded index -> original index)."""
    out, idx = [], []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            j = i
            while j < n and text[j].isspace():
                j += 1
            out.append(" ")
            idx.append(i)
            i = j
        else:
            for c in ch.lower():
                out.append(c)
                idx.append(i)
            i += 1
    return "".join(out), idx


def _find_all(hay, needle):
    res, start = [], hay.find(needle)
    while start != -1:
        res.append(start)
        start = hay.find(needle, start + 1)
    return res


class SourceText:
    """One document's text, with span location."""

    def __init__(self, text):
        self.text = text or ""
        self._folded = None

    def locate(self, span):
        """Every occurrence of `span` as (start, end), and how it was found: 'exact', 'fold' or None.

        Exact first. If that fails, retry ignoring case and treating any whitespace run as one space.
        """
        if not span or not isinstance(span, str):
            return [], None
        occ = [(s, s + len(span)) for s in _find_all(self.text, span)]
        if occ:
            return occ, "exact"
        fspan = fold(span)[0].strip()
        if not fspan:
            return [], None
        if self._folded is None:
            self._folded = fold(self.text)
        folded, idx = self._folded
        occ = [(idx[s], idx[s + len(fspan) - 1] + 1) for s in _find_all(folded, fspan)]
        return (occ, "fold") if occ else ([], None)

    def resolve(self, fact):
        """Where a fact sits in the text.

        Returns (candidates, method). Each candidate is a tuple of disjoint (start, end) intervals: one
        way the fact's span can be laid on the text. An empty list means the fact is ungrounded.

        - `offsets` [[start, end], ...] win when present: one candidate, taken as given.
        - `span` as a string: one candidate per occurrence (the scorer uses the best-overlapping one).
        - `span` as a list of strings (a discontinuous span): one candidate. Each part takes its first
          occurrence at or after the end of the previous part, else its first occurrence. If any part
          cannot be found, the whole fact is ungrounded.
        """
        offsets = fact.get("offsets")
        if offsets:
            try:
                ivs = [(int(s), int(e)) for s, e in offsets]
            except (TypeError, ValueError):
                return [], None
            if any(s < 0 or e > len(self.text) or s >= e for s, e in ivs):
                return [], None
            return [_normalize(ivs)], "offsets"
        span = fact.get("span")
        if isinstance(span, str):
            occ, method = self.locate(span)
            return [(o,) for o in occ], method
        if isinstance(span, (list, tuple)) and span:
            ivs, methods, pos = [], set(), 0
            for part in span:
                occ, method = self.locate(part)
                if not occ:
                    return [], None
                ivs.append(next((o for o in occ if o[0] >= pos), occ[0]))
                methods.add(method)
                pos = ivs[-1][1]
            return [_normalize(ivs)], ("exact" if methods == {"exact"} else "fold")
        return [], None


def _normalize(intervals):
    """Sorted, merged, disjoint intervals."""
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return tuple(out)


def _size(ivs):
    return sum(e - s for s, e in ivs)


def overlap(a, b):
    """|A ∩ B| / min(|A|, |B|) for two interval tuples.

    The min-length denominator means a short span inside a longer one still counts as fully overlapping.
    """
    inter = 0
    for s1, e1 in a:
        for s2, e2 in b:
            inter += max(0, min(e1, e2) - max(s1, s2))
    denom = min(_size(a), _size(b))
    return inter / denom if inter > 0 and denom > 0 else 0.0


def best_overlap(cands_a, cands_b):
    return max((overlap(a, b) for a in cands_a for b in cands_b), default=0.0)
