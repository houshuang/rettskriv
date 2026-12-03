"""Block labels: the language and kind of each text in a book, made once by a decision
model (tools/label.py) and stored beside the decisions in labels/<book>.jsonl, keyed by
piece, path and a hash of the text so a changed text loses its label.

The build uses them to leave text alone that is not Norwegian (Sami, Finnish, Latin…),
spelling drills and cited language examples, and to read verse run into a paragraph.
A label applies only above its threshold; otherwise the book's own language and running
prose are assumed, as before labels existed.
"""
from __future__ import annotations

import json
from pathlib import Path

from .decisions import text_hash

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "labels"

LANGUAGES = {
    "norwegian": "Dano-Norwegian, riksmål or bokmål (Norwegian in the Danish-based written language, any period)",
    "nynorsk": "landsmål or nynorsk (eg, ikkje, kva, ein)",
    "sami": "a Sami language",
    "finnish": "Finnish or Kven",
    "swedish": "Swedish",
    "german": "German",
    "english": "English",
    "latin": "Latin",
    "other": "another language, or no language (numbers, symbols, unreadable OCR)",
}
KINDS = {
    "prose": "running text: narrative, explanation, dialogue, a letter, a prayer in prose",
    "verse": "a poem, song or hymn, possibly with its lines run together into one paragraph",
    "drill": "a reading or spelling drill: letters, syllables split by hyphens or spaces, practice words or sentences in a list",
    "examples": "language examples: words or forms quoted to discuss the language itself (grammar, spelling rules, inflection tables)",
    "table": "numbers and measures in a list or sum, a timetable, an index or table of contents",
    "heading": "only a title or heading",
}
DIALECTS = {
    "norm": "landsmål or nynorsk in a written norm (Aasen's, Hægstad's or an official one), even with some local forms",
    "dialect": "a local dialect spelt as it is spoken (Surnadal, Jæren, Setesdal, Valdres…), not a written norm",
}
LESSONS = {
    "reading": "texts to read: stories, poems, facts, prayers, dialogues, however simple",
    "lesson": "teaches letters, sounds, spelling or grammar: letter lists, syllables, words or sentences "
              "chosen to show a letter, a sound or a form, rules with their examples",
}
NORWEGIAN = {"norwegian": "nob", "nynorsk": "nno"}
LANG_P, KIND_P, DIALECT_P, LESSON_P = 0.8, 0.8, 0.8, 0.8


def path_for(book: str, root: Path | None = None) -> Path:
    return (root or LABELS) / f"{book}.jsonl"


def load(book: str, root: Path | None = None) -> dict[tuple[str, str, str], dict]:
    file = path_for(book, root)
    if not file.exists():
        return {}
    return {(r["piece"], r["path"], r["hash"]): r for r in map(json.loads, open(file, encoding="utf-8"))}


def for_unit(found: dict, piece: str, path: str, text: str) -> dict | None:
    return found.get((piece, path, text_hash(text)))


def kind(label: dict | None) -> str:
    if not label or label["kind_p"] < KIND_P:
        return "prose"
    return label["kind"]


KNOWN_BOOKS = {"dansk-norsk", "landsmaal"}
AS_PRINTED = {"drill", "examples"}


def plan(book_language: str | None, piece_lang: str, label: dict | None) -> tuple[str | None, bool, bool]:
    """How to treat one text: (engine language or None to leave it as printed, run_in, dialect).

    A confident label decides. Without one, a book catalogued as Dano-Norwegian or
    landsmål uses the piece's detected language, as before labels; a Sami, Finnish or
    bilingual book leaves the text as printed. Drills and language examples stay as
    printed. Nynorsk written as a local dialect keeps its words and takes only today's
    letters and capitals (dialect). Verse labelled in a paragraph is read as run-in lines."""
    if label and label["kind_p"] >= KIND_P and label["kind"] in AS_PRINTED:
        return None, False, False
    if label and label["lang_p"] >= LANG_P:
        lang = NORWEGIAN.get(label["lang"])
    else:
        lang = piece_lang if (book_language or "dansk-norsk") in KNOWN_BOOKS else None
    dialect = lang == "nno" and bool(label) and label.get("dialect") == "dialect" and label["dialect_p"] >= DIALECT_P
    return lang, kind(label) == "verse", dialect


def lesson(label: dict | None) -> bool:
    """A piece that teaches letters, sounds or spelling: its unlabelled short texts (a
    word pair, a letter row) are the lesson's examples and stay as printed."""
    return bool(label) and label.get("lesson") == "lesson" and label["lesson_p"] >= LESSON_P


def book_plan(data: dict, found: dict, default: str) -> dict[tuple[str, str], tuple[str | None, bool, bool]]:
    """plan() for every text of a book's pieces, keyed by (piece id, path)."""
    from . import corpus
    book_language = data["book"].get("language")
    plans = {}
    for item in data["items"]:
        if item.get("kind") != "piece":
            continue
        piece_lang = corpus.detect(" ".join(text for _, text, _ in corpus.units(item)), default)
        units = [("/".join(str(p) for p in path), text) for path, text, _ in corpus.units(item)]
        rows = {key: for_unit(found, item["id"], key, text) for key, text in units}
        taught = any(lesson(r) for r in rows.values())
        for key, _ in units:
            # a text too short to label (Fader, Fædre;) goes with its lesson; a labelled one
            # follows its own label, since a grammar's explanations are prose to modernise
            plans[(item["id"], key)] = (None, False, False) if taught and rows[key] is None else plan(book_language, piece_lang, rows[key])
    return plans


def norwegian_texts(data: dict, plans: dict) -> list[str]:
    """The texts a book's engines learn from: those that will be modernised, so Sami or
    Finnish text does not decide whether the book capitalises nouns."""
    from . import corpus
    return [text for item in data["items"] if item.get("kind") == "piece"
            for path, text, _ in corpus.units(item)
            if plans.get((item["id"], "/".join(str(p) for p in path)), (None,))[0] is not None]
