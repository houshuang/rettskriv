"""The words the engine leaves as printed: what they are, why, and how many are wrong.

Every word whose spelling the build does not change is put in one group by the cause that
kept it (the row, the bank, a doubt nobody settled). A change of capital alone counts as
unchanged.

    python3 tools/kept.py list                        # out/kept/<lang>.tsv: form, count, group, row
    python3 tools/kept.py sample --name k1            # numbered words for reviewers, a third set aside
    python3 tools/kept.py report --name k1            # share wrong per group, weighted to the library

`sample` draws a fixed number of words per group (ALLOCATION), because one or two words in a
hundred are wrong and a proportional sample would hold almost none of them. Two thirds go to
<name>.open.jsonl and one third to <name>.held.jsonl. Whoever writes lexicon rows reads the
open file only; `report --part held` prints totals per group and no words.

Reviews are <name>.<part>.<reviewer>.tsv with the columns n, verdict, better (brief:
docs/briefs/kept.md). With two reviewers a word counts as wrong when both say so.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv import corpus, decisions, labels  # noqa: E402
from rettskriv.engine import Engine  # noqa: E402
from rettskriv.rules import candidates  # noqa: E402

OUT = ROOT / "out" / "kept"
CONTEXT = 160
WRONG = {"old spelling", "wrong word"}
VERDICTS = WRONG | {"ok", "unsure"}
# a form above this share of the library's words has a group of its own: og, i, den would
# otherwise fill the draw from the large groups, where the errors sit in the rarer forms
FREQUENT = 1 / 3000
# words drawn per group, bokmål and nynorsk: a floor, and more where errors are expected
ALLOCATION = {
    "nob": {"frequent form": 280, "keep row, no modern word": 700, "keep row, modern word": 230,
            "keep row, modern word, other spelling": 300, "keep row, rejected target": 110,
            "keep row with a reason": 170, "context row": 50, "modern word": 200,
            "modern word, other spelling": 270, "undecided": 200, "stored answer": 20, "name or literal": 70},
    "nno": {"frequent form": 50, "keep row, no modern word": 110, "keep row, modern word": 40,
            "keep row, modern word, other spelling": 25, "keep row, rejected target": 25,
            "keep row with a reason": 40, "context row": 10, "modern word": 40,
            "modern word, other spelling": 20, "undecided": 25, "stored answer": 5, "name or literal": 10},
}


class Grouper:
    """The group of a kept word, from the engine's reason and the row behind it."""

    def __init__(self, engine: Engine):
        self.engine = engine
        self.rows = {e.line: e for entries in engine.lexicon.values() for e in entries}
        self._respelled: dict[str, bool] = {}

    def respelled(self, low: str) -> bool:
        """Whether the spelling rules reach another modern word from this form."""
        if low not in self._respelled:
            e = self.engine
            self._respelled[low] = any(
                c != low and e.bank.common(c) and not e.archaism.archaic(c)
                for level in candidates(low, e.lang) for c in level)
        return self._respelled[low]

    def __call__(self, low: str, reason: str) -> str:
        kind, _, line = reason.partition(":")
        if kind in {"name", "literal", "short", "protected", "left", "dialect"}:
            return "name or literal"
        if kind == "decision":
            return "stored answer"
        other = ", other spelling" if self.respelled(low) else ""
        if kind == "lexicon-keep":
            row = self.rows[line]
            note = row.note.strip()
            if row.kind == "name":
                return "name or literal"
            if note.startswith("rejected target"):
                return "keep row, rejected target"
            if note not in {"", "keep:"}:
                return "keep row with a reason"
            return f"keep row, modern word{other}" if self.engine.bank.common(low) else "keep row, no modern word"
        if kind == "lexicon-nomatch":
            return "context row"
        if kind == "modern":
            return f"modern word{other}"
        return "undecided"


def replay(books: list[str] | None = None):
    """Every word of the library as tools/build.py modernises it: (lang, engine, book,
    piece, path, text, token)."""
    engines = {"nob": Engine("nob"), "nno": Engine("nno")}
    for book in books or corpus.books():
        data = corpus.load(book)
        default = corpus.LANGUAGE.get(data["book"].get("language"), "nob")
        plans = labels.book_plan(data, labels.load(book), default)
        texts = labels.norwegian_texts(data, plans)
        for engine in engines.values():
            engine.learn_book(texts)
            engine.year = data.get("printed_year")
        answers = {lang: decisions.load(lang, book) for lang in engines}
        for item in data["items"]:
            if item.get("kind") != "piece":
                continue
            for path, text, verse in corpus.units(item):
                key = "/".join(map(str, path))
                lang, run_in, dialect = plans[(item["id"], key)]
                if lang not in engines:
                    continue
                result = engines[lang].modernise(
                    text, verse=verse, attribution=corpus.attribution(item, path), run_in=run_in and not verse,
                    dialect=dialect, decided=decisions.for_unit(answers[lang], item["id"], key, text))
                for token in result.tokens:
                    if token.word:
                        yield lang, engines[lang], book, item["id"], key, text, token


def unchanged(token) -> bool:
    return (token.out or token.text).lower() == token.text.lower()


def window(text: str, start: int, length: int) -> str:
    left, right = text[max(0, start - CONTEXT):start], text[start + length:start + length + CONTEXT]
    return f"{left}⟦{text[start:start + length]}⟧{right}".replace("\n", " / ")


def collect():
    groupers, found, words = {}, defaultdict(list), Counter()
    for lang, engine, book, piece, path, text, token in replay():
        words[lang] += 1
        if not unchanged(token):
            continue
        if lang not in groupers:
            groupers[lang] = Grouper(engine)
        group = groupers[lang](token.lower, token.reason)
        found[lang, group].append((token.lower, token.reason, book, piece, path, token.start, text))
    forms = Counter((lang, place[0]) for (lang, _), places in found.items() for place in places)
    split = defaultdict(list)
    for (lang, group), places in found.items():
        for place in places:
            frequent = forms[lang, place[0]] > FREQUENT * words[lang]
            split[lang, "frequent form" if frequent else group].append(place)
    return split, words


def list_forms() -> None:
    found, words = collect()
    OUT.mkdir(parents=True, exist_ok=True)
    forms = defaultdict(Counter)
    for (lang, group), places in sorted(found.items()):
        print(f"{lang}  {group:40} {len(places):9} words {len({p[0] for p in places}):7} forms")
        for low, reason, *_ in places:
            forms[lang][low, group, reason] += 1
    for lang, counts in forms.items():
        with open(OUT / f"{lang}.tsv", "w", encoding="utf-8") as out:
            out.write("form\tcount\tgroup\treason\n")
            for (low, group, reason), n in counts.most_common():
                out.write(f"{low}\t{n}\t{group}\t{reason}\n")
        print(f"{lang}: {words[lang]} words, {sum(counts.values())} unchanged -> {OUT / lang}.tsv")


def sample(name: str, seed: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if list(OUT.glob(f"{name}.*")):
        raise SystemExit("sample name already exists; use a new name")
    found, words = collect()
    rng = random.Random(seed)
    drawn, sizes = [], []
    for (lang, group), places in sorted(found.items()):
        take = rng.sample(places, min(ALLOCATION[lang][group], len(places)))
        sizes.append({"lang": lang, "group": group, "words": len(places), "drawn": len(take)})
        held = set(rng.sample(range(len(take)), round(len(take) / 3)))
        drawn += [(lang, group, i in held, place) for i, place in enumerate(take)]
    rng.shuffle(drawn)  # reviewers must not see the groups as blocks
    parts = {"open": [], "held": []}
    for n, (lang, group, held, (low, reason, book, piece, path, start, text)) in enumerate(drawn, 1):
        printed = text[start:start + len(low)]
        parts["held" if held else "open"].append(
            {"n": n, "lang": lang, "group": group, "form": printed, "reason": reason, "book": book,
             "piece": piece, "path": path, "at": start, "context": window(text, start, len(low))})
    for part, rows in parts.items():
        with open(OUT / f"{name}.{part}.jsonl", "w", encoding="utf-8") as out:
            out.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (OUT / f"{name}.sizes.json").write_text(
        json.dumps({"seed": seed, "words": words, "groups": sizes}, ensure_ascii=False, indent=1) + "\n")
    print({part: len(rows) for part, rows in parts.items()})


def reviews(name: str, part: str) -> list[dict[int, tuple[str, str]]]:
    found = []
    for path in sorted(OUT.glob(f"{name}.{part}.*.tsv")):
        with open(path, encoding="utf-8") as handle:
            rows = {int(r["n"]): (r["verdict"], r.get("better") or "") for r in csv.DictReader(handle, delimiter="\t")}
        bad = {v for v, _ in rows.values()} - VERDICTS
        if bad:
            raise SystemExit(f"{path}: unknown verdicts {sorted(bad)}")
        found.append(rows)
    if not found:
        raise SystemExit(f"no reviews of {name}.{part}")
    return found


def shares(books: list[str], workers: int) -> list[list[str]]:
    """The books in groups of about the same size, one per process."""
    size = {b: (corpus.LESEBOK / b / "book.json").stat().st_size for b in books}
    found: list[list[str]] = [[] for _ in range(workers)]
    for book in sorted(size, key=size.get, reverse=True):
        min(found, key=lambda s: sum(size[b] for b in s)).append(book)
    return [s for s in found if s]


def still_kept(job: tuple[list[str], dict]) -> dict[int, bool]:
    books, wanted = job
    found = {}
    for _, _, book, piece, path, _, token in replay(books):
        n = wanted.get((book, piece, path, token.start))
        if n is not None:
            found[n] = unchanged(token)
    return found


def now_unchanged(rows: list[dict], workers: int = 5) -> dict[int, bool]:
    """Whether the current engine still leaves each sampled word as printed."""
    wanted = {(r["book"], r["piece"], r["path"], r["at"]): r["n"] for r in rows}
    jobs = [(share, wanted) for share in shares(sorted({r["book"] for r in rows}), workers)]
    with ProcessPoolExecutor(workers) as pool:
        return {n: kept for part in pool.map(still_kept, jobs) for n, kept in part.items()}


def report(name: str, part: str, now: bool) -> None:
    """Wrong words per group; with `now`, only those the current engine still leaves."""
    with open(OUT / f"{name}.{part}.jsonl", encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    read = reviews(name, part)
    missing = [r["n"] for r in rows if any(r["n"] not in review for review in read)]
    if missing:
        raise SystemExit(f"{len(missing)} words lack a verdict, first {missing[:5]}")
    still = now_unchanged(rows) if now else {}
    sizes = {(g["lang"], g["group"]): g["words"] for g in json.loads((OUT / f"{name}.sizes.json").read_text())["groups"]}
    groups = defaultdict(list)
    for row in rows:
        wrong = all(review[row["n"]][0] in WRONG for review in read) and still.get(row["n"], True)
        groups[row["lang"], row["group"]].append(wrong)
    total, variance, count = Counter(), Counter(), Counter()
    print(f"{len(read)} reviewer(s), {part} part" + (", current engine" if now else ", as drawn"))
    for key, marks in sorted(groups.items()):
        lang, group = key
        share = sum(marks) / len(marks)
        total[lang] += share * sizes[key]
        # Laplace-smoothed, so a group with no errors still adds uncertainty
        p = (sum(marks) + 1) / (len(marks) + 2)
        variance[lang] += sizes[key] ** 2 * p * (1 - p) / len(marks)
        count[lang] += sum(marks)
        print(f"{lang}  {group:40} {sum(marks):4} of {len(marks):4} ({share:4.0%})  ~{share * sizes[key]:7.0f} of {sizes[key]}")
    words = json.loads((OUT / f"{name}.sizes.json").read_text())["words"]
    for lang in total:
        margin = 1.96 * math.sqrt(variance[lang])
        print(f"{lang}: {count[lang]} wrong in the sample; about {total[lang]:.0f} ± {margin:.0f} in the library, "
              f"{total[lang] / words[lang]:.2%} of its words")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("list", "sample", "report"))
    parser.add_argument("--name")
    parser.add_argument("--seed", default="rettskriv-kept")
    parser.add_argument("--part", choices=("open", "held"), default="open")
    parser.add_argument("--now", action="store_true", help="count only words the current engine still leaves")
    args = parser.parse_args()
    if args.command == "list":
        list_forms()
    elif not args.name:
        parser.error("--name is required")
    elif args.command == "sample":
        sample(args.name, args.seed)
    else:
        report(args.name, args.part, args.now)


if __name__ == "__main__":
    main()
