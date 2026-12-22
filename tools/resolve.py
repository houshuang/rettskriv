"""Resolve doubts with a decision model: one closed-set question per doubtful word.

The model sees the printed passage and the modern draft around the word and chooses
among the doubt's readings; it returns a probability for each. A stored answer is
applied only when it differs from the engine's output and its probability reaches the
threshold, so an unsure model leaves the engine's decision standing.

`--pilot` measures this on the gold set (tests/gold/acceptance.jsonl): every reviewed
error a doubt can answer, and a sample of approved words that carry a doubt. It reports,
per kind and threshold, how many errors the answers fix and how many approved words they
would overturn. Calls go through limbic.cerebellum.decide (cache, ledger, budgets); run
it with limbic's Python.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv import corpus, decisions, labels  # noqa: E402
from rettskriv.doubt import doubts  # noqa: E402
from rettskriv.engine import Engine  # noqa: E402

GOLD = ROOT / "tests" / "gold" / "acceptance.jsonl"
WINDOW = 30  # words of context on each side

NYNORSK = {
    "inflection": ("A Norwegian text printed {year} in landsmål (old nynorsk) is being modernised to today's nynorsk. "
                   "The marked word [[...]] is a verb form or participle. Which modern form says the same as the "
                   "printed word in this sentence (tense, participle or adjective, singular or plural agreement)?"),
    "reading": ("A Norwegian text printed {year} in landsmål (old nynorsk) is being modernised to today's nynorsk. "
                "The marked printed word [[...]] can be read in more than one way. Which modern form says what the "
                "printed word means in this sentence? Choose the printed form itself if the word should stay as printed."),
}
INSTRUCTIONS = {
    "inflection": ("A Norwegian text printed {year} in Dano-Norwegian is being modernised to today's bokmål. "
                   "The marked word [[...]] is a verb form or participle. Which modern form says the same as the "
                   "printed word in this sentence (tense, participle or adjective, singular or plural agreement)?"),
    "reading": ("A Norwegian text printed {year} in Dano-Norwegian is being modernised to today's bokmål. "
                "The marked printed word [[...]] can be read in more than one way. Which modern form says what the "
                "printed word means in this sentence? Choose the printed form itself if the word should stay as printed."),
    "capital": ("A Norwegian text printed {year} capitalised all nouns, as Danish did. It is being modernised to "
                "today's bokmål, where only names, titles and sacred names keep a capital. Should the marked word "
                "[[...]] be written with a capital in modern bokmål in this sentence?"),
}


def window(tokens, at: int, out: bool) -> str:
    words = [i for i, t in enumerate(tokens) if t.word]
    pos = next(k for k, i in enumerate(words) if tokens[i].start == at)
    lo, hi = words[max(0, pos - WINDOW)], words[min(len(words) - 1, pos + WINDOW)]
    parts = []
    for i in range(lo, hi + 1):
        t = tokens[i]
        text = (t.out if t.out is not None else t.text) if (out and t.word) else t.text
        parts.append(f"[[{text}]]" if t.word and t.start == at else text)
    return "".join(parts).replace("\n", " / ")


def question(d: dict, tokens, year, lang: str = "nob") -> tuple[str, list]:
    from limbic.cerebellum.decide import Question
    printed, modern = window(tokens, d["at"], False), window(tokens, d["at"], True)
    state = f"Printed ({year or 'about 1850'}): {printed}\n\nModern draft: {modern}"
    options = {c: (f"write «{c}»{grammar(c, d, lang)}" if c.lower() != d["from"].lower() else f"leave as printed: «{c}»")
               for c in d["choices"]}
    text = (NYNORSK if lang == "nno" else INSTRUCTIONS)[d["kind"]]
    return state, [Question("form", text.format(year=year or "in the 1800s"), options)]


LABELS = {"verb:inf": "infinitive (å …, after a modal)", "verb:pres": "present tense",
          "verb:pret": "past tense", "verb:imp": "imperative (a command)",
          "verb:perf-part": "past participle (har …)", "verb:pass": "passive",
          "adj:part": "participle used as adjective"}


def grammar(form: str, d: dict, lang: str = "nob") -> str:
    """What a verb form is, for inflection choices: «merket» past tense or past participle."""
    if d["kind"] != "inflection" and not (lang == "nno" and d["kind"] == "reading" and d["from"].lower().endswith("a")):
        return ""  # nynorsk -a readings: infinitive or the old present plural
    from rettskriv.doubt import paradigms
    lemma_of, forms_of = paradigms(lang)
    tags = set()
    for lemma in lemma_of.get(form.lower(), ()):
        tags |= forms_of[lemma].get(form.lower(), set())
    names = [LABELS[t] for t in LABELS if t in tags]
    if "adj:part" in tags and form.lower().endswith("e"):
        names[names.index(LABELS["adj:part"])] = "adjective form after den/det/de/min or in the plural"
    return f": {', '.join(names)}" if names else ""


def pilot_items(sample: int, seed: str) -> list[dict]:
    units = [json.loads(line) for line in open(GOLD, encoding="utf-8")]
    engines = {"nob": Engine("nob")}
    by_book = defaultdict(list)
    for u in units:
        if u["lang"] == "nob":
            by_book[u["book"]].append(u)
    errors, approved = [], defaultdict(list)
    for book, book_units in sorted(by_book.items()):
        data = corpus.load(book)
        engine = engines["nob"]
        engine.learn_book(corpus.texts(data))
        engine.year = data.get("printed_year")
        for u in book_units:
            result = engine.modernise(u["original"], verse=u["path"].endswith("lines"))
            now = {t.start: t for t in result.tokens if t.word}
            flagged = {d["at"]: d for d in doubts(engine, result.tokens) if d["kind"] != "open"}
            base = {"book": book, "piece": u["piece"], "path": u["path"], "year": data.get("printed_year")}
            for w in u["words"]:
                d, t = flagged.get(w["at"]), now.get(w["at"])
                if not d or not t or t.out != w["to"]:
                    continue
                if w["verdict"] == "ok":
                    approved[d["kind"]].append({**base, "doubt": d, "want": t.out, "label": "ok", "tokens": result.tokens})
                elif match(d, w["better"]):
                    errors.append({**base, "doubt": d, "want": match(d, w["better"]), "label": w["verdict"], "tokens": result.tokens})
            for m in u["misses"]:
                for at in m["at"]:
                    d = flagged.get(at)
                    if d and match(d, m["better"]) and now[at].out.lower() != m["better"].lower():
                        errors.append({**base, "doubt": d, "want": match(d, m["better"]), "label": "miss", "tokens": result.tokens})
                        break
    rng = random.Random(seed)
    picked = errors[:]
    for kind, rows in sorted(approved.items()):
        picked += rng.sample(rows, min(sample, len(rows)))
    return picked


def match(d: dict, better: str) -> str | None:
    want = better.split("/")[0].strip()
    if d["kind"] == "capital":
        return want if want in d["choices"] else None
    return next((c for c in d["choices"] if c.lower() == want.lower()), None)


def corpus_calls(books: list[str], kinds: set[str], only: set | None, lang: str = "nob", missing: bool = False) -> list[tuple]:
    """(key, state, questions, row) for every doubt of the given kinds in the books;
    only: restrict to these (book, piece, path) fields; missing: only doubts no stored row answers."""
    from rettskriv.decisions import UNDECIDED, path_for, text_hash
    engine = Engine(lang)
    calls = []
    for book in books:
        data = corpus.load(book)
        default = corpus.LANGUAGE.get(data["book"].get("language"), "nob")
        plans = labels.book_plan(data, labels.load(book), default)  # as tools/build.py reads the book
        engine.learn_book(labels.norwegian_texts(data, plans))
        engine.year = data.get("printed_year")
        stored = path_for(lang, book)
        answered = {(*decisions.row_key(r), r["to"]) for r in map(json.loads, stored.read_text(encoding="utf-8").splitlines())
                    } if missing and stored.exists() else set()
        for item in data["items"]:
            if item.get("kind") != "piece":
                continue
            for path, text, verse in corpus.units(item):
                key_path = "/".join(map(str, path))
                if only is not None and (book, item["id"], key_path) not in only:
                    continue
                planned, run_in, dialect = plans[(item["id"], key_path)]
                if planned != lang or dialect:
                    continue
                result = engine.modernise(text, verse=verse, attribution=corpus.attribution(item, path),
                                          run_in=run_in and not verse)
                for d in doubts(engine, result.tokens):
                    if d["kind"] not in kinds or d["from"].lower() in UNDECIDED[lang]:
                        continue
                    if (item["id"], key_path, text_hash(text), d["at"], False, d["to"]) in answered:
                        continue
                    state, qs = question(d, result.tokens, data.get("printed_year"), lang)
                    row = {"book": book, "piece": item["id"], "path": key_path, "hash": text_hash(text),
                           "at": d["at"], "from": d["from"], "to": d["to"], "kind": d["kind"]}
                    key = f"{book}|{item['id']}|{key_path}|{d['at']}" + ("" if lang == "nob" else f"|{lang}")
                    calls.append((key, state, qs, row))
    return calls


def resolve_corpus(args) -> None:
    from limbic.cerebellum.decide import DecisionError, decide
    from rettskriv.decisions import DECISIONS, path_for
    only = None
    if args.gold_only:
        only = {(u["book"], u["piece"], u["path"]) for u in map(json.loads, open(GOLD, encoding="utf-8"))}
    books = args.books or sorted({b for b, _, _ in only} if only else corpus.books())
    calls = corpus_calls(books, set(args.kinds.split(",")), only, args.lang, args.missing)
    est = sum(len(s) + 200 for _, s, _, _ in calls) / 3.0 * 0.10 / 1e6
    print(f"{len(calls)} questions in {len(books)} books, about ${est:.2f}")
    if not args.execute:
        return
    if est > args.max_usd:
        sys.exit(f"estimate ${est:.2f} is over --max-usd {args.max_usd}")

    def one(call):
        key, state, qs, row = call
        try:
            return row, decide(state, qs, project="rettskriv", purpose="resolve", item_key=key), None
        except DecisionError as e:
            return row, None, str(e)

    by_book, spent, failed = defaultdict(list), 0.0, 0
    with ThreadPoolExecutor(8) as pool:
        for row, dec, err in pool.map(one, calls):
            if err:
                failed += 1
                continue
            spent += dec.cost_usd
            a = dec.answers["form"]
            by_book[row["book"]].append({**{k: v for k, v in row.items() if k != "book"},
                                         "choice": a.choice, "p": round(a.probabilities[a.choice], 3)})
    root = args.decisions or DECISIONS
    for book, rows in by_book.items():
        file = path_for(args.lang, book, root)
        file.parent.mkdir(parents=True, exist_ok=True)
        old = {}
        if file.exists():
            old = {decisions.row_key(r): r for r in map(json.loads, open(file, encoding="utf-8"))}
        for r in rows:
            old[decisions.row_key(r)] = r
        with open(file, "w", encoding="utf-8") as handle:
            for k in sorted(old):
                handle.write(json.dumps(old[k], ensure_ascii=False) + "\n")
    print(f"answered {sum(map(len, by_book.values()))}, failed {failed}, spent ${spent:.3f}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--sample", type=int, default=1000, help="approved words per kind")
    parser.add_argument("--seed", default="resolve-pilot-1")
    parser.add_argument("--max-usd", type=float, default=1.0)
    parser.add_argument("--execute", action="store_true", help="without it, price only")
    parser.add_argument("--kinds", default="inflection,reading")
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "eval" / "resolve-pilot.jsonl")
    parser.add_argument("--books", nargs="*", help="resolve these books (default: all in the corpus)")
    parser.add_argument("--missing", action="store_true", help="only doubts whose stored answer no longer applies, or that have none")
    parser.add_argument("--gold-only", action="store_true", help="only the fields in the gold set")
    parser.add_argument("--lang", choices=("nob", "nno"), default="nob", help="answer the texts the build modernises to this language")
    parser.add_argument("--decisions", type=Path, help="decisions folder (default decisions/)")
    args = parser.parse_args()
    if not args.pilot:
        resolve_corpus(args)
        return
    from limbic.cerebellum.decide import DecisionError, decide
    items = [i for i in pilot_items(args.sample, args.seed) if i["doubt"]["kind"] in args.kinds.split(",")]
    calls = [(f"{i['book']}|{i['piece']}|{i['path']}|{i['doubt']['at']}", *question(i["doubt"], i["tokens"], i["year"]), i)
             for i in items]
    est = sum(len(s) + 200 for _, s, _, _ in calls) / 3.0 * 0.10 / 1e6
    print(f"{len(calls)} questions ({Counter(i['label'] for i in items)}), about ${est:.2f}")
    if not args.execute:
        return
    if est > args.max_usd:
        sys.exit(f"estimate ${est:.2f} is over --max-usd {args.max_usd}")

    def one(call):
        key, state, qs, item = call
        try:
            return item, decide(state, qs, project="rettskriv", purpose="resolve-pilot", item_key=key), None
        except DecisionError as e:
            return item, None, str(e)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows, spent, failed = [], 0.0, 0
    with ThreadPoolExecutor(8) as pool:
        for item, dec, err in pool.map(one, calls):
            if err:
                failed += 1
                continue
            spent += dec.cost_usd
            a = dec.answers["form"]
            d = item["doubt"]
            rows.append({"book": item["book"], "piece": item["piece"], "path": item["path"], "at": d["at"],
                         "kind": d["kind"], "from": d["from"], "to": d["to"], "choices": d["choices"],
                         "label": item["label"], "want": item["want"], "choice": a.choice,
                         "p": a.probabilities})
    with open(args.out, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"answered {len(rows)}, failed {failed}, spent ${spent:.3f}")
    report(rows)


def report(rows: list[dict]) -> None:
    for kind in ("inflection", "reading", "capital"):
        rs = [r for r in rows if r["kind"] == kind]
        errs = [r for r in rs if r["label"] != "ok"]
        oks = [r for r in rs if r["label"] == "ok"]
        print(f"\n{kind}: {len(errs)} errors, {len(oks)} approved")
        for tau in (0.5, 0.7, 0.8, 0.9, 0.95):
            fixed = sum(1 for r in errs if r["choice"] == r["want"] and r["p"][r["choice"]] >= tau)
            broke = sum(1 for r in errs if r["choice"] not in (r["want"], r["to"]) and r["p"][r["choice"]] >= tau)
            over = sum(1 for r in oks if r["choice"] != r["to"] and r["p"][r["choice"]] >= tau)
            print(f"  p>={tau}: fixes {fixed}/{len(errs)}, errors changed to another wrong form {broke}, "
                  f"approved overturned {over}/{len(oks)} ({over / max(1, len(oks)):.1%})")


if __name__ == "__main__":
    main()
