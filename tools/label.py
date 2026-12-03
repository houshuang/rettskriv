"""Label every text of every book with its language and kind (see rettskriv/labels.py).

Dry run by default: prints the number of questions and the estimated cost. --execute
asks a decision model (limbic.cerebellum.decide: cached, ledgered) and writes
labels/<book>.jsonl, merged with what is there. Texts under three words are not asked:
the build reads them with their piece.

--dialect asks one more question of the labelled texts the build reads as nynorsk:
a written norm, or a local dialect spelt as spoken (which then stays as printed).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv import corpus, labels  # noqa: E402
from rettskriv.decisions import text_hash  # noqa: E402

LIMIT = 1200
LANG_Q = ("Which language is the text in? The books are Norwegian school readers printed 1780–1930, "
          "some with Sami, Finnish or other passages. Old Norwegian spelling (aa, hv, Danish forms "
          "like af, efter, mig, capital nouns) is Dano-Norwegian, not another language.")
KIND_Q = ("What kind of text is this, in a school reader? A paragraph may run several verse lines "
          "together; capitals after commas often mark them.")
LESSON_Q = ("Is this piece from a Norwegian school reader (1780–1930) a text to read, or a lesson in "
            "letters, sounds, spelling or grammar whose words are chosen to show a letter, sound or form?")
DIALECT_Q = ("This piece from a Norwegian school reader (1780–1930) is in landsmål or nynorsk. Is it written "
             "in a norm, or does it spell out one local dialect as people there speak it? Old norms differ "
             "from today's nynorsk (-a infinitives, hv-, aa, Aasen's forms like eg, ikkje, kva, og, det, "
             "er, med): that alone is still a norm. Dialect writing shows spoken forms such as æ or e for "
             "er, dæ or da for det, o or aa for og, inkje or ikj, mæ for med, æg or e for eg, dropped "
             "letters marked with apostrophes (’o, sko’), dative forms like Dalom or Meddalingom.")


def calls(books: list[str]) -> list[tuple]:
    out = []
    for book in books:
        data = corpus.load(book)
        default = data["book"].get("language") or "dansk-norsk"
        for item in data["items"]:
            if item.get("kind") != "piece":
                continue
            title = item.get("title") or ""
            for path, text, verse in corpus.units(item):
                if len(text.split()) < 3:
                    continue
                key = "/".join(str(p) for p in path)
                state = (f"Book language as catalogued: {default}. Piece: {title[:120]}\n"
                         f"Text{' (verse lines)' if verse else ''}:\n{text[:LIMIT]}")
                row = {"book": book, "piece": item["id"], "path": key, "hash": text_hash(text)}
                out.append((f"{book}:{item['id']}:{key}:{row['hash']}", state, row))
    return out


def dialect_calls(books: list[str], root: Path | None) -> list[tuple]:
    """One question per piece the build reads as nynorsk: a dialect is a property of the
    piece, and one short paragraph alone carries too few of its forms."""
    out = []
    for book in books:
        data = corpus.load(book)
        found = labels.load(book, root)
        default = corpus.LANGUAGE.get(data["book"].get("language"), "nob")
        plans = labels.book_plan(data, found, default)
        for item in data["items"]:
            if item.get("kind") != "piece":
                continue
            rows, texts = [], []
            for path, text, _ in corpus.units(item):
                key = "/".join(str(p) for p in path)
                row = labels.for_unit(found, item["id"], key, text)
                if row and plans.get((item["id"], key), (None,))[0] == "nno":
                    rows.append(row)
                    texts.append(text)
            if not rows or all("dialect" in r for r in rows):
                continue
            body = "\n".join(texts)
            state = f"Piece: {(item.get('title') or '')[:120]}\nText:\n{body[:LIMIT]}"
            out.append((f"dialect:{book}:{item['id']}:{text_hash(body)}", state, {"book": book, "rows": rows}))
    return out


def lesson_calls(books: list[str], root: Path | None) -> list[tuple]:
    """One question per piece with labelled texts the build would modernise."""
    out = []
    for book in books:
        data = corpus.load(book)
        found = labels.load(book, root)
        for item in data["items"]:
            if item.get("kind") != "piece":
                continue
            rows, texts = [], []
            for path, text, _ in corpus.units(item):
                row = labels.for_unit(found, item["id"], "/".join(str(p) for p in path), text)
                if row:
                    rows.append(row)
                texts.append(text)
            if not rows or all("lesson" in r for r in rows):
                continue
            body = "\n".join(texts)
            state = f"Piece: {(item.get('title') or '')[:120]}\nText:\n{body[:LIMIT]}"
            out.append((f"lesson:{book}:{item['id']}:{text_hash(body)}", state, {"book": book, "rows": rows}))
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--books", nargs="*")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--max-usd", type=float, default=5.0)
    parser.add_argument("--labels", type=Path, help="write here instead of labels/")
    parser.add_argument("--dialect", action="store_true", help="ask nynorsk pieces whether they are dialect")
    parser.add_argument("--lesson", action="store_true", help="ask every piece whether it is a spelling or grammar lesson")
    args = parser.parse_args()
    books = args.books or corpus.books()
    todo = (dialect_calls(books, args.labels) if args.dialect else
            lesson_calls(books, args.labels) if args.lesson else calls(books))
    est = sum(len(s) / 3.0 + 350 for _, s, _ in todo) * 0.10 / 1e6
    print(f"{len(todo)} questions in {len(books)} books, about ${est:.2f}")
    if not args.execute:
        return
    if est > args.max_usd:
        sys.exit(f"estimate ${est:.2f} is over --max-usd {args.max_usd}")
    from limbic.cerebellum.decide import DecisionError, Question, decide
    questions = ([Question("dialect", DIALECT_Q, labels.DIALECTS)] if args.dialect else
                 [Question("lesson", LESSON_Q, labels.LESSONS)] if args.lesson else
                 [Question("lang", LANG_Q, labels.LANGUAGES), Question("kind", KIND_Q, labels.KINDS)])

    def one(call):
        key, state, row = call
        try:
            return row, decide(state, questions, project="rettskriv", purpose="label", item_key=key), None
        except DecisionError as e:
            return row, None, str(e)

    by_book, spent, failed = defaultdict(list), 0.0, 0
    with ThreadPoolExecutor(8) as pool:
        for row, dec, err in pool.map(one, todo):
            if err:
                failed += 1
                continue
            spent += dec.cost_usd
            book = row.pop("book")
            if args.dialect or args.lesson:
                name = "dialect" if args.dialect else "lesson"
                d = dec.answers[name]
                by_book[book] += [{**r, name: d.choice, f"{name}_p": round(d.probabilities[d.choice], 3)}
                                  for r in row["rows"]]
                continue
            lang, kind = dec.answers["lang"], dec.answers["kind"]
            by_book[book].append({**row, "lang": lang.choice, "lang_p": round(lang.probabilities[lang.choice], 3),
                                  "kind": kind.choice, "kind_p": round(kind.probabilities[kind.choice], 3)})
    for book, rows in by_book.items():
        file = labels.path_for(book, args.labels)
        file.parent.mkdir(parents=True, exist_ok=True)
        old = labels.load(book, args.labels)
        for r in rows:
            k = (r["piece"], r["path"], r["hash"])
            old[k] = {**old.get(k, {}), **r}
        with open(file, "w", encoding="utf-8") as handle:
            for k in sorted(old):
                handle.write(json.dumps(old[k], ensure_ascii=False) + "\n")
    print(f"answered {sum(map(len, by_book.values()))}, failed {failed}, spent ${spent:.3f}")


if __name__ == "__main__":
    main()
