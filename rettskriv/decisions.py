"""Stored answers to doubts (see doubt.py), one file per book: decisions/<lang>/<book>.jsonl.

A row answers one word of one text field: the piece and path, a hash of the field's text,
the word's offset, the printed form, the engine output it answered, the kind of doubt,
the chosen form and its probability. A row applies only while the field's text is
unchanged, the engine still gives the answered output, and the probability reaches the
threshold for its kind; otherwise the engine's own decision stands. A row marked
`review` (rejected by a blind review, or pending one) never applies.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECISIONS = ROOT / "decisions"
# from the gold pilot: at 0.8 two-reading and verb-form answers fix about half the reviewed
# errors and overturn under 1% of approved words; capitals gain little and need more
# nynorsk (3 Dec 2026, two reviews of 497 answers): at 0.8 about 87% of changed answers are right
# and 7% overturn a right word, nearly all inside dialect passages the engine modernises anyway
# kept-word, kept-verb: words the engine leaves as printed, asked with the audit's readings
# (tools/kept_decide.py); set on half the books and checked on the other half, 22 Dec 2026
# weak-past: -ede words the engine leaves because they are a past tense or a participle
# (begrundede); there is no engine answer to overrule, so a less certain one is enough
# read: an agent read the paragraph (tools/escalate.py); it answers what the model left open
THRESHOLDS = {"nob": {"read": 1.0, "weak-past": 0.7, "reading": 0.9, "inflection": 0.8, "capital": 0.95, "kept-word": 0.7, "kept-verb": 0.9},
              "nno": {"reading": 0.8, "inflection": 0.8, "capital": 0.95}}
# forms whose readings turn on sense or syntax the model judged badly in review (2 Dec 2026):
# at (å only before an infinitive), vide (vet, vite), andet/anden (annet, andre, annen),
# lidt (litt or suffered), knap (knapp, knapt), høi (høy or a mound), and Fader for God;
# smuk is always smukk (core.csv), and the model prefers the printed form
UNDECIDED = {"nob": {"at", "vide", "andet", "anden", "lidt", "knap", "høi", "fader", "faderen", "faders", "faderens", "see",
                     "smuk"},
             "nno": {"stydja"}}  # støtte is another word; stydje or stø
# the kept questions explain each reading, and only den ene … den anden (andre) still fails
UNDECIDED_KEPT = {"anden"}


def text_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def path_for(lang: str, book: str, root: Path = DECISIONS) -> Path:
    return root / {"nob": "bokmal", "nno": "nynorsk"}[lang] / f"{book}.jsonl"


def row_key(row: dict) -> tuple:
    """What a stored row answers: a word may have one row each from resolve.py, kept_decide.py and escalate.py."""
    return row["piece"], row["path"], row["hash"], row["at"], row["kind"].startswith("kept-") + 2 * (row["kind"] == "read")


def load(lang: str, book: str, root: Path = DECISIONS, thresholds: dict | None = None) -> dict:
    """(piece, path, text hash) -> {offset: (printed, engine output, choice, kind)} for the
    answers that reach their threshold and differ from the engine output."""
    file = path_for(lang, book, root)
    if not file.exists():
        return {}
    thresholds = thresholds or THRESHOLDS[lang]
    found: dict = {}
    with open(file, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if (row["choice"] == row["to"] or row.get("review") or row["p"] < thresholds.get(row["kind"], 1.01)
                    or row["kind"] != "read" and row["from"].lower() in (UNDECIDED_KEPT if row["kind"].startswith("kept-") else UNDECIDED[lang])):
                continue
            key = (row["piece"], row["path"], row["hash"])
            field = found.setdefault(key, {})
            if field.get(row["at"], ("",) * 4)[3] != "read":
                field[row["at"]] = (row["from"], row["to"], row["choice"], row["kind"])
    return found


def for_unit(found: dict, piece: str, path: str, text: str) -> dict | None:
    return found.get((piece, path, text_hash(text)))
