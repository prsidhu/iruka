"""Read another tool's output into Iruka records. Shape changes only: nothing here scores anything.

LangExtract (github.com/google/langextract) saves one JSON object per document:

    {"document_id": "...", "text": "...",
     "extractions": [{"extraction_class": "medication", "extraction_text": "Coumadin",
                      "char_interval": {"start_pos": 18, "end_pos": 26},
                      "alignment_status": "match_exact", "attributes": {"status": "active"}}]}

Each extraction becomes one fact: the class is the type, the text is the span, and the character
interval becomes `offsets`. An extraction LangExtract could not place has no interval; it keeps its
span, and the scorer decides whether that text is in the document.
"""

from .config import ConfigError

NAME_FROM_TEXT, NAME_NONE, NAME_ATTR = "text", "none", "attr:"


def _name_source(name):
    if name in (NAME_FROM_TEXT, NAME_NONE):
        return name, None
    if isinstance(name, str) and name.startswith(NAME_ATTR) and name[len(NAME_ATTR):]:
        return NAME_ATTR, name[len(NAME_ATTR):]
    raise ConfigError("--name takes text, none or attr:KEY, got %r" % (name,))


def _offsets(ext, where):
    iv = ext.get("char_interval")
    if iv is None:
        return None
    if not isinstance(iv, dict):
        raise ConfigError("%s: char_interval is not an object" % where)
    start, end = iv.get("start_pos"), iv.get("end_pos")
    if start is None or end is None:
        return None
    if isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, int) or not isinstance(end, int):
        raise ConfigError("%s: char_interval positions are not whole numbers" % where)
    return [[start, end]]


def _one_text(value, key, where):
    """An attribute used as a name or an intent must be one piece of text. LangExtract allows lists."""
    if isinstance(value, list) and len(value) == 1:
        value = value[0]
    if value is None or isinstance(value, str):
        return value
    raise ConfigError("%s: attribute %r is not a single piece of text, so it cannot be a name or an intent"
                      % (where, key))


def from_langextract(records, role="pred", name=NAME_FROM_TEXT, intent_attr=None, concept_attr=None,
                     type_map=None):
    """LangExtract documents -> (Iruka records, counts).

    role          "pred" leaves the text out; "gold" keeps it (a gold record needs its text).
    name          "text": the fact's name is the extracted text. "none": facts have no name.
                  "attr:KEY": the name is that attribute, and null when the extraction lacks it.
    intent_attr   the attribute that holds the fact's intent.
    concept_attr  the attribute that holds one concept id or a list of them.
    type_map      {extraction_class: iruka type}; classes not listed keep their name.

    Attributes used for the name, the intent or the concept ids are taken out of `attributes`; the rest
    pass through unchanged.
    """
    if role not in ("pred", "gold"):
        raise ConfigError("--role takes pred or gold, got %r" % (role,))
    source, name_key = _name_source(name)
    type_map = type_map or {}
    out, seen = [], set()
    counts = {"documents": 0, "facts": 0, "facts_without_offsets": 0}
    for n, rec in enumerate(records, 1):
        where = "document %d" % n
        if not isinstance(rec, dict):
            raise ConfigError("%s is not a JSON object" % where)
        doc_id = rec.get("document_id")
        if not isinstance(doc_id, str) or not doc_id:
            raise ConfigError("%s has no document_id" % where)
        if doc_id in seen:
            raise ConfigError("%s repeats a document_id an earlier document used" % where)
        seen.add(doc_id)
        extractions = rec.get("extractions") or []
        if not isinstance(extractions, list):
            raise ConfigError("%s: extractions is not a list" % where)
        facts = []
        for m, ext in enumerate(extractions, 1):
            at = "%s, extraction %d" % (where, m)
            if not isinstance(ext, dict):
                raise ConfigError("%s is not a JSON object" % at)
            cls, text = ext.get("extraction_class"), ext.get("extraction_text")
            if not isinstance(cls, str) or not cls:
                raise ConfigError("%s has no extraction_class" % at)
            if not isinstance(text, str):
                raise ConfigError("%s has no extraction_text" % at)
            attrs = ext.get("attributes") or {}
            if not isinstance(attrs, dict):
                raise ConfigError("%s: attributes is not an object" % at)
            attrs = dict(attrs)
            fact = {"type": type_map.get(cls, cls), "span": text}
            offsets = _offsets(ext, at)
            if offsets:
                fact["offsets"] = offsets
            else:
                counts["facts_without_offsets"] += 1
            if source == NAME_FROM_TEXT:
                fact["name"] = text
            elif source == NAME_NONE:
                fact["name"] = None
            else:
                fact["name"] = _one_text(attrs.pop(name_key, None), name_key, at)
            if intent_attr:
                fact["intent"] = _one_text(attrs.pop(intent_attr, None), intent_attr, at)
            if concept_attr:
                ids = attrs.pop(concept_attr, None)
                if ids is not None:
                    fact["concept_ids"] = [str(i) for i in (ids if isinstance(ids, list) else [ids])]
            if attrs:
                fact["attributes"] = attrs
            facts.append(fact)
        new = {"id": doc_id}
        if role == "gold":
            if not isinstance(rec.get("text"), str):
                raise ConfigError("%s has no text, and a gold record needs it" % where)
            new["text"] = rec["text"]
        new["facts"] = facts
        out.append(new)
        counts["documents"] += 1
        counts["facts"] += len(facts)
    return out, counts
