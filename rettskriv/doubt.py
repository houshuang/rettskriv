"""Doubts: the words a modernised paragraph may have wrong, each with its possible readings.

The engine decides every word deterministically. Some decisions rest on the word alone
where the right answer needs the sentence: which form of a verb an old -ede, -er or -e
ending stands for (mærkede: merket or merkede), which of two readings a form has (sig:
seg or si), whether a capital is a name, and old forms left as printed because nobody
gave them a target. A doubt records the word, its current output and the choices, so a
later pass (a model with the sentence in front of it) can choose, and a build can apply
the stored choice. Without stored choices the output is the engine's own.

Kinds:
  inflection  the output is a verb form or participle; choices are the forms of the same
              verb that the old ending can stand for
  reading     the lexicon has more than one reading for the form, or the engine found two
  capital     a capital mid-sentence in a book that capitalises nouns, kept or lowered
  open        an old form left as printed with no reading to offer: needs a written answer
"""
from __future__ import annotations

import pickle
from functools import lru_cache

from .bank import CACHE, SOURCES, coarse
from .text import Token

# which verb forms an old ending can stand for
# (mærkede: merket or the adjective merkede; de sidde: sitter, vil sidde: sitte; old -te, -de
# and -et were past and participle only: havde, kaldt, mærket)
ENDING_FORMS = (
    (("ede",), {"verb:pret", "verb:perf-part", "adj:part"}),
    (("te", "de"), {"verb:pret"}),
    (("et",), {"verb:perf-part", "adj:part"}),
    (("er",), {"verb:pres", "verb:imp"}),
    (("e",), {"verb:inf", "verb:pres"}),
)
NOT_VERB = {"adj", "adv", "det", "pron", "prep", "konj", "sbu"}
VERBISH = {"verb:inf", "verb:pres", "verb:pret", "verb:imp", "verb:perf-part", "verb:pass", "adj:part"}
UNSURE = {"lexicon-nomatch", "ambiguous", "pending", "archaic-unresolved"}


@lru_cache(maxsize=None)
def paradigms(lang: str) -> tuple[dict[str, frozenset[int]], dict[int, dict[str, frozenset[str]]]]:
    """form -> verb lemma ids, and lemma id -> {form: coarse tags}, verbs only."""
    cache = CACHE / f"verbs-{lang}.pickle"
    source = SOURCES[lang]
    if cache.exists() and (not source.exists() or cache.stat().st_mtime >= source.stat().st_mtime):
        with open(cache, "rb") as handle:
            return pickle.load(handle)
    lemmas: dict[str, set[int]] = {}
    forms: dict[int, dict[str, set[str]]] = {}
    with open(source, encoding="latin-1") as handle:
        next(handle)
        for line in handle:
            cols = line.rstrip("\r\n").split("\t")
            if len(cols) < 4:
                continue
            tag = coarse(cols[3])
            if tag not in VERBISH:
                continue
            lemma, form = int(cols[1]), cols[2].lower()
            lemmas.setdefault(form, set()).add(lemma)
            forms.setdefault(lemma, {}).setdefault(form, set()).add(tag)
    result = ({f: frozenset(ids) for f, ids in lemmas.items()},
              {i: {f: frozenset(t) for f, t in fs.items()} for i, fs in forms.items()})
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(cache, "wb") as handle:
        pickle.dump(result, handle, protocol=pickle.HIGHEST_PROTOCOL)
    return result


def inflections(old: str, out: str, lang: str, bank=None) -> list[str]:
    """Forms of out's verb that old's ending can stand for, out first; [] when out is no
    verb form or the ending offers no alternative."""
    low, out_low = old.lower(), out.lower()
    allowed = next((tags for endings, tags in ENDING_FORMS if low.endswith(endings)), None)
    if allowed is None or " " in out_low:
        return []
    lemma_of, forms_of = paradigms(lang)
    if bank is not None and bank.tags(out_low) & NOT_VERB:
        return []  # like, vår: another word class shares the form
    choices = []
    for lemma in sorted(lemma_of.get(out_low, ())):
        for form, tags in sorted(forms_of[lemma].items()):
            if tags & allowed and form not in choices:
                choices.append(form)
    if out_low not in choices or len(choices) < 2:
        return []
    return [out_low] + [c for c in choices if c != out_low]


def readings(engine, token: Token) -> list[str]:
    """Distinct readings the lexicon or the rules offer for token, printed form included."""
    low = token.lower
    found = []
    for entry in engine.lexicon.get(low, []):
        target = low if entry.keep else entry.target
        if target not in found:
            found.append(target)
    found += [c for c in engine.choices.get(low, []) if c not in found]
    reason = token.reason.split(":")[0]
    if reason == "ambiguous" or token.reason.startswith("ambiguous"):
        rule = engine.rule_target(low)
        if isinstance(rule, str) and rule.startswith("ambiguous:"):
            found += [c for c in rule.split(":", 1)[1].split("|") if c not in found]
    elif reason in UNSURE:
        rule = engine.rule_target(low)
        if isinstance(rule, tuple) and rule[0] not in found:
            found.append(rule[0])
    if engine.lang == "nno" and low.endswith("a"):
        # landsmål wrote the present plural like the infinitive (dei segja: seier)
        lemma_of, forms_of = paradigms("nno")
        for c in list(found):
            for lemma in sorted(lemma_of.get(c, ())):
                if "verb:inf" in forms_of[lemma].get(c, ()):
                    found += [f for f, tags in sorted(forms_of[lemma].items())
                              if "verb:pres" in tags and f not in found]
        if engine.bank.common(low):
            # an a-infinitive valid today (vinna, spørja) stays: no need for the e-infinitive
            found = [c for c in found if c == low or not any(
                "verb:inf" in forms_of[lemma].get(c, ()) for lemma in lemma_of.get(c, ()))]
    if low not in found:
        found.append(low)
    return found if len(found) > 1 else []


def capital_doubt(engine, t: Token, out: str, reason: str, lowered: bool) -> bool:
    """A lowered capital is doubtful where the word can be a name (the bank or modern
    usage writes it capitalised); a kept one where the word is a plain common word."""
    low = out.lower()
    if lowered:
        upper = engine.archaism.modern(low[:1].upper() + low[1:])
        return "prop" in engine.bank.tags(low) or (upper > 0 and upper >= 0.1 * engine.archaism.modern(low))
    if reason == "name" or low in engine.names or t.text in engine.names:
        return False
    return engine.bank.common(low)


def doubts(engine, tokens: list[Token]) -> list[dict]:
    """Every doubtful word token of one modernised text, with its kind and choices."""
    found = []
    for t in tokens:
        if not t.word or t.upper or len(t.text) < 2:
            continue
        reason = t.reason.split(":")[0]
        out = t.out if t.out is not None else t.text
        entry = None
        noun = "subst" in engine.bank.tags(out) and (
            (engine.nouncaps and t.capitalised and not t.initial) or t.lower.endswith("er"))  # moder: mor, not morer
        if reason not in ("name", "short", "literal") and not noun:
            choices = inflections(t.text, out, engine.lang, engine.bank) if out.lower() != t.lower or reason in ("lexicon", "grammar", "rule") else []
            if choices:
                entry = ("inflection", choices)
        if entry is None and reason not in ("name", "short"):
            choices = readings(engine, t) if (reason in UNSURE or t.lower in engine.choices
                                              or len({e.target for e in engine.lexicon.get(t.lower, [])}) > 1) else []
            if choices:
                entry = ("reading", choices)
        if entry is None and out == t.text and reason in ("lexicon-keep", "unknown", "pending") and t.lower not in engine.bank:
            entry = ("open", [t.lower])
        if entry is None and engine.nouncaps and t.capitalised and not t.initial and reason not in ("short",):
            lowered = out[:1].islower()
            if capital_doubt(engine, t, out, reason, lowered):
                low_out = out[:1].lower() + out[1:]
                up_out = out[:1].upper() + out[1:]
                entry = ("capital", [out, low_out if not lowered else up_out])
        if entry is None:
            continue
        kind, choices = entry
        if kind != "capital" and t.capitalised and choices:
            choices = [c[:1].upper() + c[1:] if out[:1].isupper() else c for c in choices]
        found.append({"at": t.start, "from": t.text, "to": out, "why": t.reason, "kind": kind, "choices": choices})
    return found
