"""The modernising engine.

Principle: same word, modern form. A word is changed only when its modern form is
certain; otherwise it is left exactly as printed. Leaving a word as printed is
always allowed, changing it to a different word never is.

Order for each word:
1. Curated lexicon rows for the form (possibly conditioned on context).
2. A protected name: left as printed.
3. A form the modern bank allows: left as printed, apart from the case of a
   capitalised noun. If the form is archaic (its use collapsed after 1910), it is
   reported, because only the lexicon may decide it.
4. Respelling rules: exactly one non-archaic bank form reachable at any depth, or
   nothing. (Preferring the shallowest made ræd "red" where it is "redd".) A rule
   result is applied only if its chain is trusted (data/trusted-chains.json: audit
   precision >= 99.5%); otherwise it is "pending", left as printed until an audit
   puts the form in the lexicon.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from dataclasses import dataclass, field

from . import lexicon as lexmod
from .archaism import Archaism
from .bank import Bank
from .rules import NEEDS, OBLIGATORY, candidates
from .text import OPENERS, Token, apply_case, join, offset_map, tokenise

TITLES = {
    "hr", "herr", "fru", "frue", "frøken", "frk", "jomfru", "madame", "monsieur", "kong", "dronning",
    "prins", "prinsesse", "hertug", "greve", "grev", "jarl", "baron", "sankt", "st", "pastor", "præst",
    "prest", "provst", "prost", "biskop", "bisp", "doktor", "dr", "professor", "prof", "kaptajn", "kaptein", "kaptejn",
    "lieutenant", "løitnant", "løjtnant", "løytnant", "general", "oberst", "major", "sogneprest", "sognepræst",
    "kapellan", "skipper", "kjøbmand", "kjøpmann", "lensmand", "lensmann", "fogd", "foged", "amtmand",
}
ABBREVIATED_TITLES = {"hr", "frk", "dr", "prof", "st"}
SUBJECTS = {"jeg", "du", "han", "hun", "vi", "man", "der", "som", "hvo", "hvem", "hvilken", "og", "eller", "men"}
OBJECTS = {"sig", "ham", "hende", "dem", "os", "mig", "dig", "eder", "det", "op", "ud", "ind", "ned", "af",
           "paa", "til", "frem", "hen", "bort", "over", "med", "ikke", "ei", "atter", "igjen", "nu", "da", "saa"}
DETERMINERS = {"den", "det", "de", "denne", "dette", "disse", "min", "mit", "mine", "din", "dit", "dine", "sin",
               "sit", "sine", "hans", "hendes", "dens", "dets", "vor", "vort", "vore", "eders", "deres", "hin",
               "hint", "hine", "alle", "begge", "mange", "nogle", "de", "en", "et", "saa", "meget", "mest", "mere"}
PLURAL_SUBJECTS = {"vi", "de"}
# after these a participle in -ede cannot be an adjective (objects, or the subject
# after an inverted verb: "Dermed tørrede han")
PRONOUN_OBJECTS = {"sig", "ham", "hende", "dem", "os", "mig", "dig", "eder", "jeg", "du", "han", "hun", "vi", "man"}

ROOT = Path(__file__).resolve().parent.parent
NAME_SHARE = 0.5
NAME_NOTE = re.compile(r"\bname", re.I)
PRINTED_NOTE = re.compile(r"^as printed\b", re.I)  # kept with aa too: the å form reads as another word today
# kept spellings whose capital usually means God or Scripture (den himmelske Faders, i Bibelen)
SACRED_KEPT = {"fader", "faderen", "faders", "faderens", "sønnen", "sønnens", "herres", "frelsers",
               "bibelen", "bibelens", "skriften", "skriftens", "almægtige"}
PARTICLES = {"prep", "adv", "konj", "sbu", "interj"}
PATRONYMIC = ("søn", "sen", "son", "datter", "dotter", "døtter")
ROMAN = re.compile(r"[IVXLCDM]+")
BREAK = re.compile(r"[,.;:!?()«»\"“”—–\-\d]")
# Capitalised mid-sentence in a book that capitalises nouns, these still are what they say.
CAPITAL_FUNCTION_WORDS = {"i", "de", "dem", "deres", "eder", "eders", "jeg"}
MODALS = {"kan", "skal", "vil", "maa", "må", "kunde", "skulde", "vilde", "maatte", "måtte", "kunne", "skulle",
          "ville", "bør", "tør", "lod", "lade", "fik", "fikk", "monne", "gad", "turde", "burde"}

# Tags too rare to block a reading: letters as symbols, abbreviations, interjections.
MINOR_TAGS = frozenset({"symb", "fork", "interj"})
# first names ending in -s that are not genitives
FIRST_NAMES_IN_S = {"mogens", "hans", "klaus", "claus", "nils", "niels", "lars", "mons", "jens", "anders",
                    "vincents", "markus", "magnus", "thomas", "tomas", "andreas", "jonas", "elias", "mathias",
                    "matias", "tobias", "nikolaus", "paulus", "petrus", "julius", "ambrosius", "erasmus"}
BIBLE_BOOKS = {"Mos", "Jos", "Dom", "Sam", "Kong", "Kg", "Krøn", "Esr", "Neh", "Est", "Job", "Ps", "Psalm",
               "Ordspr", "Præd", "Pred", "Es", "Esai", "Jer", "Ez", "Ezech", "Dan", "Hos", "Joel", "Am", "Mik",
               "Hab", "Zach", "Sak", "Mal", "Tob", "Sir", "Visd", "Makk", "Matth", "Matt", "Mat", "Mark", "Marc",
               "Luk", "Luc", "Joh", "Ap", "Apg", "Rom", "Kor", "Cor", "Gal", "Ef", "Eph", "Fil", "Phil", "Kol",
               "Col", "Thess", "Tess", "Tim", "Tit", "Hebr", "Ebr", "Jak", "Pet", "Petr", "Jud", "Aab", "Åp"}
# modern forms written in lower case wherever the old one had a capital
ALWAYS_LOWER = {"fader", "eks"}
KEEP_CAPITAL = {"gud", "guds", "herren", "herrens", "herre", "vorherre", "vorherres", "jesus", "jesu", "kristus", "kristi",
                "christus", "christi", "de", "dem", "deres", "frelseren", "frelserens",
                "høieste", "høiestes", "høyeste", "høyestes", "almægtige", "allmektige",  # den Høiestes Kraft: God
                "stortinget", "stortingets", "odelstinget", "odelstingets"}  # the parliament


@dataclass
class Result:
    text: str
    tokens: list[Token]
    changes: list[dict] = field(default_factory=list)
    flags: Counter = field(default_factory=Counter)

    def map_offset(self, offset: int) -> int:
        return self._map(offset)



def spelling_only(printed: str, out: str) -> bool:
    """out differs from printed only by aa written å and a lowered first letter."""
    for base in (printed, printed.replace("AA", "Å").replace("Aa", "Å").replace("aa", "å")):
        if out == base or (out[1:] == base[1:] and out[:1] == base[:1].lower()):
            return True
    return False

class Engine:
    passive = False  # StrictEngine reads passive verb forms as their own tag

    def __init__(self, lang: str = "nob"):
        self.lang = lang
        self.bank = Bank(lang, passive=self.passive)
        self.lexicon = lexmod.load(lang)
        self.choices = lexmod.choices(lang)
        self.archaism = Archaism(lang)
        self.names: set[str] = set()
        self.lowered: set[str] = set()
        self.nouncaps = False
        self.year: int | None = None
        trusted = ROOT / "data" / "trusted-chains.json"
        self.trusted = set(json.loads(trusted.read_text()).get(lang, [])) if trusted.exists() else set()
        self.obligatory = {r.name for r in OBLIGATORY[lang]}
        self._cand: dict[str, tuple[str, tuple[str, ...]] | str] = {}
        self._attribution = False

    # -- book-level context -------------------------------------------------

    def learn_book(self, texts: list[str]) -> None:
        """Book-level context: whether nouns are capitalised, and which capitalised
        forms occur in a name context anywhere in the book (those are protected)."""
        self.names = set()
        self.lowered = set()
        capital = lower = 0
        for text in texts:
            for token in self.tokenise(text):
                if token.word and not token.capitalised:
                    self.lowered.add(token.text)
                if token.word and not token.initial and self.bank.tags(token.lower) == {"subst"}:
                    if token.capitalised:
                        capital += 1
                    else:
                        lower += 1
        self.nouncaps = capital > lower
        for text in texts:
            tokens = [t for t in self.tokenise(text) if t.word]
            for i, token in enumerate(tokens):
                if not token.capitalised:
                    continue
                prev = tokens[i - 1] if i else None
                nxt = tokens[i + 1] if i + 1 < len(tokens) else None
                if prev is not None and prev.lower in TITLES and not token.initial and token.lower not in self.lexicon:
                    self.names.add(token.text)
                # a surname after a first name (Mogens Svale, Vincents Lunge), even if it is
                # also a common word; not after Jesu, Guds and the like
                if (
                    prev is not None and not token.initial and prev.capitalised
                    and token.lower not in self.lexicon
                    and self.proper_name(prev.text) and prev.lower not in KEEP_CAPITAL
                    and (not prev.lower.endswith(("s", "u")) or prev.lower in FIRST_NAMES_IN_S)
                ):
                    self.names.add(token.text)
                # next to a known proper name (Jonas Lie, Ole Berg): a full name
                # (only for forms that are no known word: «Jesu Hænder» makes no name of Hænder)
                for other in (prev, nxt):
                    if other is not None and other.capitalised and self.proper_name(other.text):
                        if not self.bank.common(token.lower) and token.lower not in self.lexicon:
                            self.names.add(token.text)
                if self.proper_name(token.text):
                    self.names.add(token.text)

    def proper_name(self, text: str) -> bool:
        """Only a name in the bank, and no old spelling the lexicon turns into a common
        word: «Af», «Øie», «Fjeld» are modern surnames, but in these books av, øye, fjell
        (a verse line opening «Af Hjertet» made a name of Hjertet for the whole book)."""
        return self.bank.proper_only(text) and not any(
            not e.keep and any(self.bank.common(t) for t in e.target.split())
            for e in self.lexicon.get(text.lower(), [])
        )

    # -- per word ---------------------------------------------------------

    def rule_target(self, low: str):
        """The unique non-archaic bank respelling of low, or a reason string."""
        if low in self._cand:
            return self._cand[low]
        found = {}
        for level in candidates(low, self.lang):
            for cand, chain in level.items():
                if cand != low and self.bank.common(cand) and not self.archaism.archaic(cand) and all(
                    NEEDS[step] & self.bank.tags(cand) for step in chain if step in NEEDS
                ):
                    found[cand] = chain
        if len(found) == 1:
            result = next(iter(found.items()))
        elif found:
            result = "ambiguous:" + "|".join(sorted(found))
        else:
            result = "unknown"
        self._cand[low] = result
        return result

    @staticmethod
    def neighbours(tokens: list[Token], i: int, words: list[int]):
        """The previous and next word, or None when punctuation stands between."""
        pos = words.index(i)
        prev = nxt = None
        if pos > 0 and not BREAK.search("".join(t.text for t in tokens[words[pos - 1] + 1 : i])):
            prev = tokens[words[pos - 1]]
        if pos + 1 < len(words) and not BREAK.search("".join(t.text for t in tokens[i + 1 : words[pos + 1]])):
            nxt = tokens[words[pos + 1]]
        return prev, nxt

    def neighbour_form(self, other: Token) -> str:
        """A neighbour's modern form; one still undecided (deferred to the second pass)
        is looked up without context."""
        if other.out is not None:
            return other.out.lower()
        return self.modern_lower(other.lower) or other.lower

    def matches(self, entry: lexmod.Entry, tokens: list[Token], i: int, words: list[int]) -> bool:
        token = tokens[i]
        prev, nxt = self.neighbours(tokens, i, words)
        pos = words.index(i)
        before_prev = tokens[words[pos - 2]] if prev is not None and pos > 1 else None
        for key, values in entry.when:
            if key == "before" and not (self.year and self.year < int(next(iter(values)))):
                return False
            if key == "nouncaps" and not self.nouncaps:
                return False
            if key == "nonouncaps" and self.nouncaps:
                return False
            if key == "cap" and not token.capitalised:
                return False
            if key == "lower" and token.capitalised:
                return False
            if key == "mid" and token.initial:
                return False
            if key == "initial" and not token.initial:
                return False
            if key == "prev2":
                if before_prev is None or before_prev.lower not in values:
                    return False
                continue
            if key == "prevbreak" and (prev is not None or pos == 0 or token.initial):
                return False  # punctuation, not a sentence start, before the word ("Ja, sig")
            if key == "nextend":
                if nxt is None or not nxt.lower.endswith(tuple(values)):
                    return False
                continue
            if key == "nextlower":
                if pos + 1 >= len(words) or tokens[words[pos + 1]].capitalised:
                    return False
                continue
            if key == "notprev2":
                if before_prev is not None and before_prev.lower in values:
                    return False
                continue
            if key in ("nextany", "nextbreak"):
                pos = words.index(i)
                if pos + 1 >= len(words) or tokens[words[pos + 1]].lower not in values:
                    return False
                if key == "nextbreak" and nxt is not None:
                    return False  # nextbreak needs punctuation between ("ved, at")
                continue
            if key in ("prev", "notprev", "prevout", "prevtags", "prevhas"):
                other = prev
            elif key in ("next", "notnext", "nextout", "nexttags", "nexthas"):
                other = nxt
            else:
                continue
            if key.startswith("not"):
                if other is not None and other.lower in values:
                    return False
                continue
            if other is None:
                return False
            if key in ("prev", "next") and other.lower not in values:
                return False
            if key in ("prevout", "nextout") and self.neighbour_form(other) not in values:
                return False
            if key in ("prevhas", "nexthas"):
                tags = (self.bank.syntax_tags(self.neighbour_form(other)) if token.lower in {"at", "aa"} and "verb:inf" in values
                        else self.bank.tags(self.neighbour_form(other)))
                if not tags & values:
                    return False
            if key in ("prevtags", "nexttags"):
                tags = (self.bank.syntax_tags(self.neighbour_form(other)) if token.lower in {"at", "aa"} and "verb:inf" in values
                        else self.bank.tags(self.neighbour_form(other))) - MINOR_TAGS
                if self.nouncaps and not other.capitalised:
                    tags -= {"subst"}
                if not tags or not tags <= values:
                    return False
        return True

    # -- grammar: inflections that need the neighbouring words ------------------

    def modern_lower(self, low: str) -> str | None:
        """The modern form of a lower-case word by lexicon, bank or rules, without context."""
        rows = self.lexicon.get(low, [])
        if len(rows) == 1 and not rows[0].when:
            if rows[0].keep:
                return low if self.bank.common(low) else None
            return rows[0].target
        if rows:
            return None
        if self.bank.common(low) and not self.archaism.archaic(low):
            return low
        target = self.rule_target(low)
        return target[0] if isinstance(target, tuple) else None

    def weak_past(self, low: str) -> str | None:
        """Modern past tense of an old weak past in -ede: svarede -> svarte, kastede -> kastet."""
        if self.lang != "nob" or not low.endswith("ede") or len(low) < 6:
            return None
        infinitive = self.modern_lower(low[:-2])
        if not infinitive or "verb:inf" not in self.bank.tags(infinitive):
            return None
        stem = infinitive[:-1] if infinitive.endswith("e") else infinitive
        forms = [f for f in (stem + "et", stem + "te", stem + "de") if "verb:pret" in self.bank.tags(f)]
        if not forms:
            return None
        return max(forms, key=lambda f: self.archaism.freq.get(f, (0.0, 0.0))[1])

    def plural_present(self, low: str) -> str | None:
        """Modern present of an old plural present (vi komme -> vi kommer)."""
        if self.lang != "nob":
            return None
        infinitive = self.modern_lower(low)
        if not infinitive:
            return None
        tags = self.bank.tags(infinitive) - MINOR_TAGS
        if self.nouncaps:
            tags -= {"subst"}
        # an -e form that can also be an adjective (åpne) is checked in context
        if not tags or not tags <= {"verb:inf", "verb:imp", "adj"} or "verb:inf" not in tags:
            return None
        present = infinitive + "r"
        return present if "verb:pres" in self.bank.tags(present) else None

    def grammar_candidate(self, low: str) -> bool:
        # a curated or audited row for an -ede form is the answer (legede is lekte, not leget)
        past = self.weak_past(low) is not None and low not in self.lexicon
        rows = self.lexicon.get(low, [])
        # an unconditional keep says the form has two readings (lede: lead or search)
        kept = len(rows) == 1 and rows[0].keep and not rows[0].when
        return past or (self.plural_present(low) is not None and not kept)

    def grammar(self, tokens: list[Token], i: int, words: list[int]) -> bool:
        token = tokens[i]
        low = token.lower
        pos = words.index(i)
        prev_token, next_token = self.neighbours(tokens, i, words)
        prev = prev_token.lower if prev_token is not None else None
        nxt = next_token.lower if next_token is not None else None
        past = self.weak_past(low) if low not in self.lexicon else None
        if past:
            respelled = self.modern_lower(low)
            # begrundede has two modern forms (begrunnede, begrunnet), so no single respelling:
            # the participle built from the past form tells whether it can be an adjective
            participle = past[:-2] + "ede" if past.endswith("et") else None
            adjective = any(form and "adj:part" in self.bank.tags(form) for form in (respelled, participle))
            verb_context = prev in SUBJECTS or nxt in OBJECTS
            if not adjective or nxt in PRONOUN_OBJECTS or (verb_context and prev not in DETERMINERS):
                token.out = self.case(token, past)
                token.reason = "grammar:weak-past"
                return True
            return False
        present = self.plural_present(low)
        after = next_token
        inverted = after is not None and (after.lower == "vi" or after.text == "I") and prev not in MODALS
        subject = prev in PLURAL_SUBJECTS or (prev == "i" and prev_token.text == "I")
        if present and "adj" in self.bank.tags(self.modern_lower(low) or "") and nxt not in PRONOUN_OBJECTS:
            return False  # de aabne Døre (the open doors) against de aabne sig (they open)
        if present and (inverted or subject):
            before = tokens[words[pos - 2]].lower if subject and pos > 1 else None
            # "skulle vi have", "fik de gaa": after an inverted verb the verb is an infinitive
            if before in MODALS or self.bank.tags(before or "") & {"verb:pres", "verb:pret"}:
                return False
            if prev == "de" and before in {"alle", "og", "for", "af", "med", "til", "paa"}:
                return False
            token.out = self.case(token, present)
            token.reason = "grammar:plural-present"
            return True
        return False

    def noun_reading(self, low: str) -> bool:
        """Whether the old form or any modern form found for it can be a noun or name."""
        forms = {low}
        for entry in self.lexicon.get(low, []):
            if not entry.keep:
                forms.update(entry.target.split())
        target = self.rule_target(low)
        if isinstance(target, tuple):
            forms.add(target[0])
        elif target.startswith("ambiguous:"):
            forms.update(target.split(":", 1)[1].split("|"))
        unknown = all(not self.bank.tags(f) for f in forms)
        return unknown or any(self.bank.tags(f) & {"subst", "prop"} for f in forms)

    def tokenise(self, text: str, verse: bool = False) -> list[Token]:
        """Tokens, with a capitalised noun after a measure (16 Al. Uldtøi) read as
        continuing the sentence; any other word there starts one (Spd. Dette kan)."""
        tokens = tokenise(text, verse=verse)
        for t in tokens:
            if t.meta.get("after_unit"):
                tags = self.bank.tags(t.lower)
                # old spellings are unknown to the bank: in a measure list they are wares
                if (not tags or "subst" in tags) and not tags & {"pron", "det", "adv", "konj", "sbu", "prep"}:
                    t.initial = False
        return tokens

    def case(self, token: Token, target: str) -> str:
        """Case for a modern form: initial capitals stay, noun capitals go."""
        if token.upper:
            return target.upper()
        if not token.capitalised:
            return target
        if token.initial:
            return target[:1].upper() + target[1:]
        low = target.lower()
        if low in ALWAYS_LOWER:
            return low  # f. Ex. → f. eks.
        capital = target[:1].upper() + target[1:]
        # in a book that writes nouns in lower case, a capital mid-sentence marks a name
        if not self.nouncaps and token.lower not in CAPITAL_FUNCTION_WORDS:
            return capital
        if token.text in self.names or token.lower in KEEP_CAPITAL or low in KEEP_CAPITAL:
            return capital
        readings = self.bank.tags(low) - {"fork", "symb"}
        if readings and readings <= PARTICLES:
            # only nouns had capitals: on a preposition, adverb or conjunction a capital marks
            # the start of a verse line run into prose (Landstad's hymns: «raaber: O Naadesol!
            # Jeg for din Stol Og høie Himmelthrone») or a missed sentence start, so it stays
            return capital
        tags = self.bank.tags(low)
        if not tags and low.endswith("s") and len(low) > 3:
            # the bank has no genitives: Kongens, Landets take the tags of Kongen, Landet
            base = self.bank.tags(low[:-1])
            if "subst" in base and "prop" not in base:
                tags = base
        if "prop" in tags and not (tags - {"prop"}):
            return capital
        if not tags:
            # unknown to the bank (genitives, compounds): lower only a respelled word
            return low if token.lower != low else capital
        # a name if modern text writes the form capitalised at least half as often as
        # lower case (Mose, Laban, Lee score above 1; nouns 0.01–0.15, from sentence starts)
        # names keep their spelling: a respelled word is a common word and loses its capital
        pairs = [(capital, low), (token.text, token.lower)] if token.lower == low else []
        for upper_form, lower_form in pairs:
            upper_use = self.archaism.modern(upper_form)
            if upper_use > 0 and upper_use >= NAME_SHARE * self.archaism.modern(lower_form):
                return capital
        if token.lower == low and "prop" in tags and capital not in self.archaism.freq:
            return capital
        return low

    def is_name(self, other: Token) -> bool:
        """A capitalised word the book or the bank knows as a name (Jens, Peder), the
        genitive of one (Vincents) or a patronymic (Knutssøn)."""
        if not other.capitalised or other.lower in CAPITAL_FUNCTION_WORDS:
            return False
        text = other.text
        if text in self.names or self.bank.proper_only(text) or "prop" in self.bank.tags(text):
            return True
        if text.endswith("s") and len(text) > 3 and "prop" in self.bank.tags(text[:-1]):
            return True
        return not self.bank.common(other.lower) and any(
            other.lower.endswith(s) and len(other.lower) > len(s) + 2 for s in PATRONYMIC
        )

    def in_name(self, prev: Token | None, nxt: Token | None, token: Token | None = None) -> bool:
        """Whether a capitalised word belongs to a name: it follows a name or a title
        (Peder Kjæmpe, Knutssøn Baat, Hr. Lund) or precedes a patronymic (Mord Valgardssøn).
        After the genitive of a name (Olafs Sønner, Guds Ord) only a word that is no common
        word counts; a first name in -s (Vincents Lunge) is no genitive."""
        def name(other: Token | None) -> bool:
            if other is None:
                return False
            if other.lower in TITLES and token is not None and not token.initial:
                return True
            if not self.is_name(other):
                return False
            genitive = (
                other.text.endswith("s") and other.lower not in FIRST_NAMES_IN_S
                and other.text not in self.names and "prop" not in self.bank.tags(other.text)
            )
            return not (genitive and token is not None and self.common_word(token.lower))

        def patronymic(other: Token | None) -> bool:
            return (
                other is not None and other.capitalised and not self.bank.common(other.lower)
                and any(other.lower.endswith(s) and len(other.lower) > len(s) + 2 for s in PATRONYMIC)
            )

        return name(prev) or patronymic(nxt)

    def one_respelling(self, low: str) -> bool:
        """An old spelling the lexicon respells one way, whatever its capital: an adjective
        used as a noun (de Smaa, Noget, det Bedste) is that word, not a name."""
        rows = self.lexicon.get(low, [])
        if len(rows) != 1 or rows[0].keep or rows[0].when:
            return False
        # a capitalised verb is a noun we do not know (Tage: roofs, not ta)
        tags = {t.split(":")[0] for t in self.bank.tags(rows[0].target)} - {"symb", "fork"}
        return bool(tags) and tags != {"verb"}

    def common_word(self, low: str) -> bool:
        """A common word in modern text or in an old spelling the lexicon respells as one
        (naade: nåde), so «Guds Naade» is no name."""
        return self.bank.common(low) or any(
            not e.keep and not e.when and any(self.bank.common(t) for t in e.target.split())
            for e in self.lexicon.get(low, []))

    def kept_noun_capital(self, token: Token, entry, entries) -> bool:
        """Whether a word whose spelling the lexicon keeps (lykkens, livets, himlen) drops its
        noun capital. Only when nothing argues for keeping it: the form is valid modern
        bokmål as printed (troe, ræven, syndernes are not: lowering them makes a new error),
        no other row reads it as another word (anden → annen), its note names no name
        (Dag, Liv, Half), the bank knows it only as a common noun, and modern text does not
        write it capitalised (Kongen, Lien)."""
        low = token.lower
        if (
            not self.nouncaps or token.initial or token.upper or token.text != token.text[:1] + low[1:]
            or token.text in self.names or low in KEEP_CAPITAL or low in SACRED_KEPT
            or any(not e.keep for e in entries) or entry.kind == "name" or NAME_NOTE.search(entry.note or "")
        ):
            return False
        tags, base = self.bank.tags(low), low
        if not tags and low.endswith("s") and len(low) > 3:
            # a genitive: the base's noun and name readings decide (livet is also a participle)
            base = low[:-1]
            tags = self.bank.tags(base) & {"subst", "prop"}
        if tags != {"subst"} or self.archaism.archaic(base) or self.old_family(base):
            return False
        upper_use = self.archaism.modern(base[:1].upper() + base[1:])
        return not (upper_use > 0 and upper_use >= NAME_SHARE * self.archaism.modern(base))

    def old_family(self, low: str) -> bool:
        """Whether a form belongs to a word the lexicon or the rules respell (billeder: billede
        → bilde; sprogets: sproget → språket; gut → gutt): an old spelling, even where the
        bank also lists it."""
        stems = {low: None}
        for ending in ("ene", "ers", "er", "et", "en", "e", "s"):
            if low.endswith(ending) and len(low) - len(ending) >= 3:
                stem = low[: -len(ending)]
                for form in (stem, stem + "e", stem + "et", stem + "en"):
                    stems.setdefault(form, stem)
        for form, stem in stems.items():
            # naboe → nabo says nothing about naboen: the row's target is the stem itself
            if any(not e.keep and e.target != form and e.target != stem for e in self.lexicon.get(form, [])):
                return True
            if isinstance(self.rule_target(form), tuple):
                return True
        return False

    def hyphen_parts(self, tokens: list[Token]) -> None:
        """The part after a hyphen in a place or person name stays as printed (Hardanger-Fjeld,
        not Hardanger-fjell); the Holy Spirit keeps its capital (Hellig-Ånd, Hellig Ånd), and
        so does Vor Herre."""
        for i in range(len(tokens) - 2):
            first, gap, part = tokens[i], tokens[i + 1], tokens[i + 2]
            if not (first.word and gap.text in ("-", " ") and part.word and first.capitalised and part.capitalised):
                continue
            if part.upper or first.out is None or part.out is None:
                continue
            if gap.text == "-" and self.is_name(first):
                part.out, part.reason = part.text, "name"
            elif first.lower == "hellig" and part.lower.startswith(("aand", "ånd")):
                part.out = part.out[:1].upper() + part.out[1:]
            elif gap.text == " " and first.lower in ("vor", "vår") and part.lower in ("herre", "herres", "frelser", "frelsers"):
                first.out = first.out[:1].upper() + first.out[1:]  # Vor Herre: a name for God
        self.syllables(tokens)

    def syllables(self, tokens: list[Token]) -> None:
        """A word split into syllables for reading (Drik-ker, for-stan-dig, Øv-rig-hed) stays
        as printed: its parts are no words, and respelling them (drikk-ker) makes nonsense."""
        i = 0
        while i < len(tokens):
            chain = [i]
            while (chain[-1] + 2 < len(tokens) and tokens[chain[-1]].word and tokens[chain[-1] + 1].text == "-"
                   and tokens[chain[-1] + 2].word):
                chain.append(chain[-1] + 2)
            if len(chain) >= 2 and all(len(tokens[k].text) <= 4 for k in chain):
                joined = "".join(tokens[k].lower for k in chain)
                # two words joined by a hyphen (lige-som, ud-af) are a compound, not syllables
                parted = len(chain) >= 3 or any(not self.bank.common(tokens[k].lower) and not any(
                    not e.keep for e in self.lexicon.get(tokens[k].lower, [])) for k in chain)
                # a row that is a name (Letpaataa) or writes a hyphen (abc-bok) is no single word
                listed = any("-" not in e.target and not NAME_NOTE.search(e.note or "") for e in self.lexicon.get(joined, []))
                if parted and (self.bank.common(joined) or listed):
                    for k in chain:
                        tokens[k].out, tokens[k].reason = tokens[k].text, "literal"
            i = chain[-1] + 1

    @staticmethod
    def literal(tokens: list[Token], i: int) -> bool:
        """A Roman numeral (VII), a word glued to a number (2net) or the first part of a
        suspended compound (Nord- og Syd-): never a word to respell."""
        token = tokens[i]
        if token.upper and ROMAN.fullmatch(token.text):
            return True
        before = tokens[i - 1].text if i > 0 else ""
        if before[-1:].isdigit():
            return True
        after = tokens[i + 1].text if i + 1 < len(tokens) else ""
        last = i + 2 >= len(tokens)
        return after.startswith("-") and (after[1:2].isspace() or (after == "-" and last))

    def decide(self, tokens: list[Token], i: int, words: list[int], second_pass: bool) -> bool:
        """Set tokens[i].out. Returns False if the decision needs the second pass."""
        token = tokens[i]
        low = token.lower
        if self._attribution and token.capitalised and not token.initial and not token.upper:
            token.out = token.text
            token.reason = "name"
            return True
        if token.text in BIBLE_BOOKS and i + 1 < len(tokens) and re.match(r"\.?\s*\d", tokens[i + 1].text):
            # a book of the Bible abbreviated before a number (Ps. 50, 2 Makk. 3, Luk 15)
            token.out = token.text
            token.reason = "literal"
            return True
        # Abbreviated titles contain a sentence-looking period; do not respell
        # the following name merely because sentence detection marked it initial.
        if (token.capitalised and low not in TITLES and i >= 2
                and tokens[i - 2].lower in ABBREVIATED_TITLES):
            gap = tokens[i - 1].text
            if re.fullmatch(r"\s*\.\s*", gap):
                token.out, token.reason = token.text, "name"
                return True
        if token.text == "I" and (prev := self.neighbours(tokens, i, words)[0]) is not None and self.is_name(prev):
            # Otto I, Christian I: a numeral after a name, not the pronoun
            token.out = token.text
            token.reason = "literal"
            return True
        if (
            i + 2 < len(tokens) and tokens[i + 1].text == "-" and tokens[i + 2].word
            and token.capitalised and self.is_name(tokens[i + 2])
        ):
            # the first part of a hyphenated name (Gange-Rolf)
            token.out = token.text
            token.reason = "name"
            return True
        if self.literal(tokens, i):
            token.out = token.text
            token.reason = "literal"
            return True
        if (
            not self.nouncaps and token.capitalised and not token.initial and not token.upper
            and low not in CAPITAL_FUNCTION_WORDS and low not in KEEP_CAPITAL
        ):
            # a book that writes nouns in lower case: a capital mid-sentence is a name
            token.out = token.text
            token.reason = "name"
            return True
        if (
            self.nouncaps and token.capitalised and not token.initial and not token.upper
            and low not in CAPITAL_FUNCTION_WORDS and low not in KEEP_CAPITAL
            and self.in_name(*self.neighbours(tokens, i, words), token)
        ):
            # next to a name or patronymic: part of a name (Peder Kjæmpe, Mord Valgardssøn)
            token.out = token.text
            token.reason = "name"
            return True
        if (
            self.nouncaps and token.capitalised and not token.initial and not token.upper
            and low not in CAPITAL_FUNCTION_WORDS and low not in KEEP_CAPITAL
            and not self.noun_reading(low) and not self.one_respelling(low)
        ):
            # capitalised mid-sentence but no noun or name reading: a noun we do not know
            # (Hun = the female, Grim, Trofast); leave it as printed
            token.out = token.text
            token.reason = "name"
            return True
        if self.lang == "nob" and (not token.capitalised or token.initial) and self.grammar_candidate(low):
            if not second_pass:
                return False
            if self.grammar(tokens, i, words):
                return True
        entries = self.lexicon.get(low)
        if entries:
            if not second_pass and any(e.contextual for e in entries):
                return False
            for entry in entries:
                if self.matches(entry, tokens, i, words):
                    if (entry.keep and not entry.when and not self.bank.common(low) and entry.origin.startswith("audit")
                            and not self.genitive_of_name(token)
                            and (base := self.genitive_base(low)) and base + "s" != low):
                        # audit rows kept many genitives whole; the noun decides (Sygdommens: sykdommens)
                        token.out = self.case(token, base + "s")
                        token.reason = f"genitive:{entry.line}"
                    elif entry.keep:
                        compound = (i > 0 and tokens[i - 1].text == "-") or (i + 1 < len(tokens) and tokens[i + 1].text == "-")
                        lowered = not compound and self.kept_noun_capital(token, entry, entries)
                        token.out = self.letters(token, low if lowered else token.text, entry)
                        token.reason = f"lexicon-keep:{entry.line}"
                    else:
                        token.out = self.case(token, entry.target)
                        token.reason = f"lexicon:{entry.line}"
                    return True
            token.out = token.text
            token.reason = "lexicon-nomatch"
            return True
        if token.text in self.names or self.bank.proper_only(token.text):
            token.out = token.text
            token.reason = "name"
            return True
        if len(low) == 1 or "'" in low or "’" in low:
            token.out = token.text
            token.reason = "short"
            return True
        if self.bank.common(low):
            if self.archaism.archaic(low):
                token.out, token.reason = token.text, "archaic-unresolved"
            else:
                token.out, token.reason = self.case(token, token.text), "modern"
            return True
        target = self.rule_target(low)
        if isinstance(target, tuple):
            signature = "+".join(sorted(set(target[1]) - self.obligatory)) or "obligatory"
            if signature not in self.trusted:
                # measured below the trust bar: left as printed until audited
                token.out = token.text
                token.reason = "pending"
                token.meta["candidates"] = target[0]
                return True
            token.out = self.case(token, target[0])
            token.reason = "rule:" + "+".join(target[1])
        elif target == "unknown" and not self.genitive_of_name(token) and (base := self.genitive_base(low)):
            token.out = self.case(token, base + "s")
            token.reason = "genitive"
        else:
            token.out = self.letters(token, token.text) if target == "unknown" else token.text
            token.reason = target.split(":")[0]
            if target.startswith("ambiguous"):
                token.meta["candidates"] = target.split(":", 1)[1]
        return True

    def letters(self, token: Token, out: str, entry=None) -> str:
        """aa as å in a word kept whole (maaske: måske, paany: påny), as the 1938 spelling
        did for every word. Not in names (Aasmund, Bjerregaard, Aarhus), and not where the
        å form is another modern word (laag: låg is a lid, not low)."""
        if "aa" not in out.lower() or not self.lang == "nob":
            return out
        if token.capitalised and (token.text in self.names or self.bank.proper_only(token.text)
                                  or self.genitive_of_name(token)):
            return out
        if entry is not None and (NAME_NOTE.search(entry.note or "") or PRINTED_NOTE.search(entry.note or "")
                                  or entry.origin == "homograph"):
            # a homograph row keeps the form for its other reading (vaaged: våget or våket)
            return out
        new = out.replace("AA", "Å").replace("Aa", "Å").replace("aa", "å")
        if self.bank.common(new.lower()):
            return out
        if token.capitalised:
            # a capital may be a name (Baard, Myklegaard): only a form the book also writes
            # in lower case, or modern text writes mostly in lower case, is a word
            title = new[:1] + new[1:].lower()
            if token.lower not in self.lowered and self.archaism.modern(new.lower()) <= self.archaism.modern(title):
                return out
        return new

    def genitive_of_name(self, token: Token) -> bool:
        """A capitalised genitive the bank does not know as a name but modern text writes
        mostly capitalised, whole or without its s (Baals, Idas, Bragernes)."""
        if not token.capitalised:
            return False
        if token.text in self.names or token.text[:-1] in self.names:
            return True
        for form in (token.text, token.text[:-1]):
            low = form.lower()
            if low in self.lexicon or isinstance(self.rule_target(low), tuple):
                continue  # an old spelling (Riget, Moderen) is rare in modern text in either case
            upper, lower = self.archaism.modern(form), self.archaism.modern(low)
            if upper > 0 and upper >= 5 * lower:
                return True
        return False

    def genitive_base(self, low: str) -> str | None:
        """The modern form of a genitive's noun, decided as surely as the noun alone would
        be (Sygdommens: sykdommen, Mænds: menn); None for anything else ending in -s."""
        if not low.endswith("s") or len(low) < 4 or low.endswith("ss"):
            return None
        base = low[:-1]
        rows = self.lexicon.get(base, [])
        if rows:
            if len(rows) != 1 or rows[0].when:
                return None
            modern = base if rows[0].keep else rows[0].target
        elif self.bank.common(base) and not self.archaism.archaic(base):
            modern = base
        else:
            target = self.rule_target(base)
            if not isinstance(target, tuple) or ("+".join(sorted(set(target[1]) - self.obligatory)) or "obligatory") not in self.trusted:
                return None
            modern = target[0]
        tags = self.bank.tags(modern)
        # holdtes, sloges: passive past, not genitives (slo is also a noun); a definite
        # noun is a genitive whatever else its modern form can be (Rigets: riket is also a verb)
        definite = base.endswith(("en", "et", "ne"))
        if " " in modern or "subst" not in tags or (not definite and any(t.startswith(("verb", "adj", "adv")) for t in tags)):
            return None
        return modern

    def modernise(self, text: str, verse: bool = False, attribution: bool = False,
                  decided: dict | None = None, run_in: bool = False, dialect: bool = False,
                  protected: list[tuple[int, int]] | None = None, *, resolver=None) -> Result:
        """attribution: a source line («Af Børnevennen», «(Af Maanedskriftet „Minerva“)»),
        whose capitals mid-line are names and titles: those stay as printed.
        decided: stored answers to doubts, offset -> (printed, engine output, choice, kind);
        one applies only while the word and the engine's output are still what it answered.
        run_in: verse printed as one paragraph, where a capital after a comma, colon or
        semicolon starts a line («Og Satan Hjertet klemmer, Veed Loven ingen Trøst»).
        dialect: a text spelling out a local dialect keeps its words; only aa as å and a
        noun's lowered capital remain of the changes (Sau aa Lam: sau å lam, dæ stays).
        protected: character spans whose words stay as printed.
        resolver: opt-in dependency recovery (rettskriv.dependency)."""
        self._attribution = attribution
        spans = protected or []
        for start, end in spans:
            if not (0 <= start < end <= len(text)):
                raise ValueError(f"invalid protected span: {(start, end)}")
        tokens = self.tokenise(text, verse=verse)
        for token in tokens:
            if token.word and any(token.start < end and token.start + len(token.text) > start
                                  for start, end in spans):
                token.out, token.reason = token.text, "protected"
        if run_in:
            previous = ""
            for t in tokens:
                if t.word:
                    if t.capitalised and previous.rstrip(OPENERS).rstrip().endswith((",", ";", ":")):
                        t.initial = True
                    previous = ""
                else:
                    previous += t.text
        words = [i for i, t in enumerate(tokens) if t.word]
        pending = [i for i in words if tokens[i].out is None and not self.decide(tokens, i, words, second_pass=False)]
        for i in pending:
            self.decide(tokens, i, words, second_pass=True)
        self.hyphen_parts(tokens)
        if resolver is not None:
            resolver.apply(self, tokens, verse=verse)
        for t in tokens:
            answer = decided.get(t.start) if decided and t.word and t.reason != "protected" else None
            if answer and answer[0] == t.text and answer[1] == t.out:
                # a chosen form takes the case the engine gives any modern form (Sag → sak), but one from a
                # reader keeps its own inside a sentence: Eders is deres to several people
                own = answer[3] == "capital" or answer[3] == "read" and not (t.initial or t.upper)
                chosen = answer[2] if own else self.case(t, answer[2].lower())
                t.out, t.reason = chosen, f"decision:{answer[3]}"
        if dialect:
            for t in tokens:
                if t.word and t.out != t.text and not spelling_only(t.text, t.out):
                    t.out, t.reason = t.text, "dialect"
        result = Result(join(tokens), tokens)
        result._map = offset_map(tokens)
        for t in tokens:
            if not t.word:
                continue
            result.flags[t.reason.split(":")[0]] += 1
            if t.out != t.text:
                result.changes.append({"at": t.start, "from": t.text, "to": t.out, "why": t.reason})
        return result
