"""The gold set: every change Opus reviewers have judged, as a regression check.

`--build` freezes acceptance samples and their reviews (out/eval/accept-*.json with
.review.tsv) into tests/gold/acceptance.jsonl: one line per paragraph, its printed text,
and each judged word by offset with the verdict (ok, meaning, form, case) and the
reviewer's better form; misses carry the form a reader needed.

`--check` runs the current engine over those paragraphs, with each book learned from the
corpus as tools/build.py does, and counts what became of every judged word:

  ok kept / ok lost (now as printed) / ok altered (now another form)
  bad left / bad fixed (now the better form) / bad printed (now as printed) / bad altered
  miss fixed (the better form now appears) / new (changed words nobody judged)

It compares the counts with a baseline and exits 1 when a known-good change is lost or
altered, or a known-bad one survives, more often than there. The engine alone has
tests/gold/baseline.json; with `--labels --decisions`, as the editions are built, it has
tests/gold/baseline-built.json. One of the two flags alone is compared with nothing.
`--update-baseline` records the current counts; `--list KIND` prints the words of a kind.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv import corpus  # noqa: E402
from rettskriv import decisions  # noqa: E402
from rettskriv import labels  # noqa: E402
from rettskriv.doubt import doubts  # noqa: E402
from rettskriv.engine import Engine  # noqa: E402
from rettskriv.text import tokenise  # noqa: E402

GOLD = ROOT / "tests" / "gold" / "acceptance.jsonl"
BASELINE = ROOT / "tests" / "gold" / "baseline.json"
BASELINE_BUILT = ROOT / "tests" / "gold" / "baseline-built.json"
EVAL = ROOT / "out" / "eval"
GUARDED = ("ok lost", "ok altered", "bad left", "bad altered")


def align(unit: dict) -> list[tuple[int, dict]] | None:
    """Pair each recorded change with a word token, in order. Older samples carry no
    offsets, so a change takes the next word whose text matches; the result must rebuild
    the sample's modern text, or the paragraph is skipped."""
    tokens = tokenise(unit["original"])
    changes = unit["changes"]
    if all("at" in c for c in changes):
        starts = {t.start: t for t in tokens if t.word}
        if all(c["at"] in starts and starts[c["at"]].text == c["from"] for c in changes):
            return [(c["at"], c) for c in changes]
    pairs, k = [], 0
    for t in tokens:
        if t.word and k < len(changes) and t.text == changes[k]["from"]:
            pairs.append((t.start, changes[k]))
            k += 1
    if k != len(changes):
        return None
    outs = {start: c["to"] for start, c in pairs}
    rebuilt = "".join(outs.get(t.start, t.text) if t.word else t.text for t in tokens)
    return pairs if rebuilt == unit["modern"] else None


def build(sources: Path) -> None:
    lines, skipped, judged = [], 0, Counter()
    for sample in sorted(sources.glob("accept-*.json")):
        review = sample.with_suffix(".review.tsv")
        if not review.exists():
            continue
        verdicts, miss_rows, last = {}, [], 0
        for row in csv.DictReader(open(review, encoding="utf-8"), delimiter="\t"):
            kind = (row.get("kind") or "").strip()
            better = (row.get("better") or "").strip()
            if kind == "miss":
                miss_rows.append(((row.get("from") or "").strip(), better, last))
            elif kind and (row.get("n") or "").strip().isdigit():
                last = int(row["n"])
                verdicts[last] = (kind, better, (row.get("note") or "").strip())
        units = json.loads(sample.read_text(encoding="utf-8"))
        misses = place_misses(units, miss_rows)
        for index, unit in enumerate(units):
            pairs = align(unit)
            if pairs is None:
                skipped += 1
                continue
            words = []
            for at, c in pairs:
                kind, better, note = verdicts.get(c["n"], ("ok", "", ""))
                judged[kind] += 1
                word = {"at": at, "from": c["from"], "to": c["to"], "verdict": kind}
                if kind != "ok":
                    word.update(better=better, note=note)
                words.append(word)
            unit_misses = []
            for form, better in misses.get(index, []):
                at = [t.start for t in tokenise(unit["original"]) if t.word and t.text == form]
                unit_misses.append({"from": form, "better": better, "at": at})
            lines.append({"sample": sample.stem, "book": unit["book"], "piece": unit["piece"],
                          "path": unit["path"], "lang": unit["lang"], "original": unit["original"],
                          "words": words, "misses": unit_misses})
    GOLD.parent.mkdir(parents=True, exist_ok=True)
    with open(GOLD, "w", encoding="utf-8") as out:
        for line in lines:
            out.write(json.dumps(line, ensure_ascii=False) + "\n")
    print(f"{len(lines)} paragraphs, {sum(judged.values())} judged words {dict(judged)}, {skipped} paragraphs skipped (no alignment)")


def place_misses(units: list[dict], rows: list[tuple[str, str, int]]) -> dict[int, list]:
    """Miss rows carry no paragraph, only a form; reviewers write them among the rows of
    their paragraph. Each goes to the paragraph that has the form and whose change numbers
    lie nearest the numbered row before it; a form no paragraph has is dropped."""
    spans = []
    for index, unit in enumerate(units):
        numbers = [c["n"] for c in unit["changes"]] or [0]
        words = {t.text for t in tokenise(unit["original"]) if t.word}
        spans.append((index, min(numbers), max(numbers), words))
    placed = defaultdict(list)
    for form, better, last in rows:
        fits = [(0 if lo <= last <= hi else min(abs(last - lo), abs(last - hi)), index)
                for index, lo, hi, words in spans if form in words]
        if fits:
            placed[min(fits)[1]].append((form, better))
    return placed


def load() -> list[dict]:
    with open(GOLD, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def baseline_file(decided: bool, labelled: bool) -> Path | None:
    """The baseline a run is comparable with: both stored layers, or neither."""
    if decided != labelled:
        return None
    return BASELINE_BUILT if decided else BASELINE


def missing_books(units: list[dict]) -> list[str]:
    return sorted({u["book"] for u in units} - set(corpus.books()))


def run(units: list[dict], decided: bool = False, labelled: bool = False) -> tuple[Counter, dict[str, list]]:
    """Modernise every gold paragraph with its book learned, as tools/build.py does."""
    engines = {"nob": Engine("nob"), "nno": Engine("nno")}
    by_book = defaultdict(list)
    for unit in units:
        by_book[unit["book"]].append(unit)
    counts, listing = Counter(), defaultdict(list)
    for book, book_units in sorted(by_book.items()):
        data = corpus.load(book)
        found = labels.load(book) if labelled else {}
        default = corpus.LANGUAGE.get(data["book"].get("language"), "nob")
        texts = labels.norwegian_texts(data, labels.book_plan(data, found, default)) if labelled else corpus.texts(data)
        for engine in engines.values():
            engine.learn_book(texts)
            engine.year = data.get("printed_year")
        items = {item.get("id"): item for item in data["items"]}
        answers = {lang: decisions.load(lang, book) if decided else {} for lang in engines}
        for unit in book_units:
            item = items.get(unit["piece"])
            path = tuple(int(p) if p.isdigit() else p for p in unit["path"].split("/"))
            verse = path[-1] == "lines"
            # the corpus may have changed since the review: trust its block type only where the text still matches
            same = bool(item) and any(p == path and text == unit["original"] for p, text, _ in corpus.units(item))
            attribution = same and corpus.attribution(item, path)
            stored = decisions.for_unit(answers[unit["lang"]], unit["piece"], unit["path"], unit["original"])
            lang, run_in, dialect = unit["lang"], False, False
            if labelled:
                lang, run_in, dialect = labels.plan(data["book"].get("language"), unit["lang"],
                                           labels.for_unit(found, unit["piece"], unit["path"], unit["original"]))
            if lang not in engines:
                counts["units left"] += 1
                lang = unit["lang"]
                result = engines[lang].modernise(unit["original"], verse=verse)
                for t in result.tokens:
                    t.out, t.reason = t.text, "left"
            else:
                result = engines[lang].modernise(unit["original"], verse=verse, attribution=attribution,
                                                 decided=stored, run_in=run_in and not verse, dialect=dialect)
            now = {t.start: t for t in result.tokens if t.word}
            flagged = {d["at"]: d for d in doubts(engines[lang], result.tokens)}
            for d in flagged.values():
                counts[f"doubt:{d['kind']}"] += 1
            counts["words"] += len(now)
            judged = set()
            where = f"{book} {unit['piece']} {unit['path']}"
            for w in unit["words"]:
                t = now.get(w["at"])
                out = t.out if t else w["from"]
                judged.add(w["at"])
                if w["verdict"] == "ok":
                    kind = "ok kept" if out == w["to"] else "ok lost" if out == w["from"] else "ok altered"
                else:
                    kind = ("bad left" if out == w["to"] else "bad fixed" if out == w["better"]
                            else "bad printed" if out == w["from"] else "bad altered")
                    counts[f"{kind}:{w['verdict']}"] += 1
                counts[kind] += 1
                listing[kind].append((where, w["from"], w["to"], out, w.get("better", ""), t.reason if t else ""))
                if kind in ("bad left", "bad altered", "ok kept"):
                    counts[f"{flag(flagged.get(w['at']), w.get('better', ''), kind)}:{kind}"] += 1
            for m in unit["misses"]:
                # a miss row names a form, not a place: fixed when any of its places now has the better form
                outs = [now[a] for a in m["at"] if a in now]
                hit = next((t for t in outs if m["better"] and t.out.lower() == m["better"].lower()), None)
                t = hit or (outs[0] if outs else None)
                kind = "miss fixed" if hit else "miss open"
                counts[kind] += 1
                if not hit:
                    d = next((flagged[a] for a in m["at"] if a in flagged), None)
                    counts[f"{flag(d, m['better'], kind)}:{kind}"] += 1
                listing[kind].append((where, m["from"], "", t.out if t else "", m["better"], t.reason if t else ""))
            for start, t in now.items():
                if start not in judged and t.out != t.text:
                    counts["new"] += 1
                    listing["new"].append((where, t.text, "", t.out, "", t.reason))
    return counts, listing


def flag(d: dict | None, better: str, kind: str) -> str:
    """How a doubt covers a judged word: not flagged, flagged without the better form
    among the choices, or flagged with it (an open doubt counts as covering a miss)."""
    if d is None:
        return "unflagged"
    if kind == "ok kept":
        return f"flagged {d['kind']}"
    wanted = better.lower().split("/")[0].strip()
    if d["kind"] == "capital":
        return "answerable capital" if better.split("/")[0].strip() in d["choices"] else "flagged capital"
    if d["kind"] == "open" or wanted in (c.lower() for c in d["choices"]):
        return f"answerable {d['kind']}"
    return f"flagged {d['kind']}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=Path, nargs="?", const=EVAL, help="freeze reviewed samples from this folder")
    parser.add_argument("--update-baseline", action="store_true")
    parser.add_argument("--decisions", action="store_true", help="apply the stored answers in decisions/")
    parser.add_argument("--labels", action="store_true", help="apply the block labels in labels/")
    parser.add_argument("--list", metavar="KIND", help="print the words of one kind (e.g. 'ok lost', new)")
    args = parser.parse_args()
    if args.build:
        build(args.build)
        return
    units = load()
    if missing := missing_books(units):
        raise SystemExit(f"{corpus.LESEBOK} lacks {len(missing)} of the gold books: {', '.join(missing)}. "
                         "Set RETTSKRIV_CORPUS to a folder that has them.")
    file = baseline_file(args.decisions, args.labels)
    if args.update_baseline and file is None:
        parser.error("a baseline needs both --labels and --decisions, or neither")
    counts, listing = run(units, decided=args.decisions, labelled=args.labels)
    if args.decisions:
        print("stored decisions applied")
    order = ["ok kept", "ok lost", "ok altered", "bad left", "bad fixed", "bad printed", "bad altered",
             "miss fixed", "miss open", "new"]
    baseline = json.loads(file.read_text()) if file and file.exists() else {}
    worse = False
    for kind in order + ["words"] + sorted(k for k in counts if ":" in k):
        was = baseline.get(kind)
        delta = "" if was is None else f" ({counts[kind] - was:+d})"
        print(f"{kind:22} {counts[kind]:7}{delta}")
        if kind in GUARDED and was is not None and counts[kind] > was:
            worse = True
    if args.list:
        for row in listing[args.list]:
            print("\t".join(row))
    if args.update_baseline:
        file.write_text(json.dumps({k: counts[k] for k in sorted(counts)}, indent=1) + "\n")
        print("baseline updated")
    elif worse:
        print("worse than the baseline on a guarded count", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
