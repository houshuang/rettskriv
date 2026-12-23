"""Pass on the words neither the rules nor the decision model could settle to an agent that reads the paragraph.

    python3 tools/escalate.py packets --name ede --form 'ede$'     # open questions -> out/escalate/ede/packet-*.json
    python3 tools/escalate.py store --name ede                     # answers-*.json -> decisions/

Three steps, each only for what the one before leaves open: the engine decides by rule and flags its doubts
(rettskriv/doubt.py), the decision model answers them from a window of words (tools/resolve.py), and an agent
reads what is still open here, following docs/briefs/escalate.md. It writes answers-NN.json beside packet-NN.json.
Stored answers have the kind `read`; no later run of the other tools replaces them.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv import corpus, decisions, labels  # noqa: E402
from rettskriv.doubt import doubts  # noqa: E402
from rettskriv.engine import Engine  # noqa: E402

OUT = ROOT / "out" / "escalate"
CONTEXT = 600  # characters shown on each side of an open word
NEIGHBOUR = 250  # and of the paragraphs before and after
WORDS = re.compile(r"[^\W\d_]+(?:[ -][^\W\d_]+)*")


def settled(rows: list[dict], doubt: dict, tags=lambda form: frozenset()) -> bool:
    """Whether this doubt needs no reader. A stored answer that is sure enough settles it. So does an unsure
    one that agrees with a form the engine chose, or differs only in a variant of the same inflection
    (ønsket, ønskte): the two were reached separately. A word still as printed has only one witness,
    unless a lexicon row says to keep it."""
    limits = decisions.THRESHOLDS["nob"]
    rows = [r for r in rows if r["to"] == doubt["to"]]
    if any(r["kind"] == "read" or r["p"] >= limits.get(r["kind"], 1.01) and not r.get("review") for r in rows):
        return True
    if not rows or doubt["to"].lower() == doubt["from"].lower() and not doubt["why"].startswith("lexicon"):
        return False
    choice, now = max(rows, key=lambda r: r["p"])["choice"].lower(), doubt["to"].lower()
    shared = tags(choice) & tags(now)
    # fryktet and fryktede are both participles, but one takes no ending and the other does
    return choice == now or "verb:pret" in shared or "adj:part" in shared and choice.endswith("e") == now.endswith("e")


def open_questions(job: tuple) -> list[dict]:
    """The texts of one book that hold open questions, each with its questions."""
    book, form, kinds, ruled = job
    data = corpus.load(book)
    default = corpus.LANGUAGE.get(data["book"].get("language"), "nob")
    plans = labels.book_plan(data, labels.load(book), default)  # as tools/build.py reads the book
    engine = Engine("nob")
    engine.learn_book(labels.norwegian_texts(data, plans))
    engine.year = data.get("printed_year")
    rows = defaultdict(list)
    file = decisions.path_for("nob", book)
    for line in file.read_text(encoding="utf-8").splitlines() if file.exists() else []:
        row = json.loads(line)
        rows[row["piece"], row["path"], row["hash"], row["at"]].append(row)
    found = []
    for item in data["items"]:
        if item.get("kind") != "piece":
            continue
        units = list(corpus.units(item))
        for k, (path, text, verse) in enumerate(units):
            key = "/".join(map(str, path))
            planned, run_in, dialect = plans[(item["id"], key)]
            if planned != "nob" or dialect:
                continue
            here = decisions.text_hash(text)
            result = engine.modernise(text, verse=verse, attribution=corpus.attribution(item, path),
                                      run_in=run_in and not verse)
            questions = [d for d in doubts(engine, result.tokens)
                         if d["kind"] in kinds and form.search(d["from"].lower())
                         and (ruled or d["from"].lower() not in decisions.UNDECIDED["nob"])
                         and not settled(rows[item["id"], key, here, d["at"]], d, engine.bank.tags)]
            if questions:
                found.append({"book": book, "year": engine.year, "piece": item["id"], "path": key, "hash": here,
                              "before": units[k - 1][1][-NEIGHBOUR:] if k else "", "text": text,
                              "after": units[k + 1][1][:NEIGHBOUR] if k + 1 < len(units) else "",
                              "questions": questions})
    return found


def packets(name: str, form: str, kinds: set[str], books: list[str], size: int, ruled: bool) -> None:
    folder = OUT / name
    if folder.exists():
        raise SystemExit(f"{folder} exists; choose another name")
    jobs = [(book, re.compile(form), kinds, ruled) for book in books or corpus.books()]
    with ProcessPoolExecutor(4) as pool:
        texts = [text for found in pool.map(open_questions, jobs) for text in found]
    folder.mkdir(parents=True)
    n, batches, current = 0, [], []
    for text in texts:
        for question in text["questions"]:
            n += 1
            question["n"] = n
        current.append(text)
        if sum(len(t["questions"]) for t in current) >= size:
            batches.append(current)
            current = []
    batches += [current] if current else []
    for k, batch in enumerate(batches, 1):
        (folder / f"packet-{k:02d}.json").write_text(json.dumps([shown(t) for t in batch], ensure_ascii=False, indent=1),
                                                     encoding="utf-8")
    (folder / "questions.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
    print(f"{n} questions in {len(texts)} texts, {len(batches)} packets in {folder}")


def shown(text: dict) -> dict:
    """What the reader gets: the passage around the open words, marked, and the candidates."""
    marked, last = [], 0
    for q in text["questions"]:
        gap = text["text"][last:q["at"]]
        if last and len(gap) > 2 * CONTEXT:
            gap = clipped(gap[:CONTEXT], end=True) + " […] " + clipped(gap[-CONTEXT:])
        elif not last and len(gap) > CONTEXT:
            gap = "[…] " + clipped(gap[-CONTEXT:])
        marked += [gap, f"[[{q['n']}|{q['from']}]]"]
        last = q["at"] + len(q["from"])
    rest = text["text"][last:]
    marked.append(clipped(rest[:CONTEXT], end=True) + " […]" if len(rest) > CONTEXT else rest)
    return {"book": text["book"], "year": text["year"], "before": text["before"], "text": "".join(marked),
            "after": text["after"],
            "questions": [{"n": q["n"], "printed": q["from"], "options": [c for c in q["choices"] if c != q["from"]]}
                          for q in text["questions"]]}


def clipped(text: str, end: bool = False) -> str:
    """Without the word the cut went through."""
    return text.rsplit(None, 1)[0] if end else text.split(None, 1)[-1]


def usable(form: object, question: dict, engine) -> bool:
    """A listed option, the printed word, a word modern bokmål has, or the printed word in modern letters (av gårde)."""
    if not isinstance(form, str) or not WORDS.fullmatch(form):
        return False
    printed = question["from"].lower()
    known = {printed, printed.replace("aa", "å").replace("æ", "e"), *(c.lower() for c in question["choices"])}
    return form.lower() in known or all(engine.bank.common(w) for w in re.split(r"[ -]", form.lower()))


def stored_rows(texts: list[dict], answers: dict[int, dict], engine) -> tuple[dict[str, list[dict]], list[str]]:
    books, problems = defaultdict(list), []
    for text in texts:
        for q in text["questions"]:
            answer = answers.get(q["n"])
            if answer is None or not isinstance(answer.get("sure"), bool):
                problems.append(f"{q['n']} {q['from']}: no answer")
            elif not usable(answer.get("form"), q, engine):
                problems.append(f"{q['n']} {q['from']}: «{answer.get('form')}» is not a modern form")
            else:
                choice = answer["form"] if answer["sure"] else q["to"]
                books[text["book"]].append({"piece": text["piece"], "path": text["path"], "hash": text["hash"], "at": q["at"],
                                            "from": q["from"], "to": q["to"], "kind": "read", "choice": choice, "p": 1.0})
    return books, problems


def store(name: str) -> None:
    folder = OUT / name
    texts = json.loads((folder / "questions.json").read_text(encoding="utf-8"))
    answers = {a["n"]: a for f in sorted(folder.glob("answers-*.json")) for a in json.loads(f.read_text(encoding="utf-8"))}
    books, problems = stored_rows(texts, answers, Engine("nob"))
    for book, new in books.items():
        file = decisions.path_for("nob", book)
        old = map(json.loads, file.read_text(encoding="utf-8").splitlines()) if file.exists() else []
        merged = {decisions.row_key(r): r for r in [*old, *new]}
        with open(file, "w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(merged[k], ensure_ascii=False) + "\n" for k in sorted(merged))
    rows = [r for new in books.values() for r in new]
    print(f"{len(rows)} answers in {len(books)} books, {sum(r['choice'] != r['to'] for r in rows)} change a word")
    print(Counter(p.split(": ", 1)[1].split("»")[-1].strip() for p in problems) or "no problems")
    (folder / "problems.txt").write_text("\n".join(problems), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("packets")
    make.add_argument("books", nargs="*")
    make.add_argument("--name", required=True)
    make.add_argument("--form", default="", help="only printed words matching this pattern")
    make.add_argument("--kinds", default="inflection,reading")
    make.add_argument("--ruled", action="store_true",
                      help="also the words left to the rules because the model reads them badly (decisions.UNDECIDED)")
    make.add_argument("--size", type=int, default=120, help="questions per packet")
    commands.add_parser("store").add_argument("--name", required=True)
    args = parser.parse_args()
    if args.command == "store":
        store(args.name)
    else:
        packets(args.name, args.form, set(args.kinds.split(",")), args.books, args.size, args.ruled)


if __name__ == "__main__":
    main()
