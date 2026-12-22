"""Ask the decision model about words left as printed whose spelling turns on the sentence.

    python3 tools/kept_decide.py places                 # every such word -> out/kept/sentence.places.jsonl
    python3 tools/kept_decide.py sample --name s1       # words for the pilot, half of the books in each part
    python3 tools/kept_decide.py ask --name s1 [--execute]     # the decision model (limbic's Python)
    python3 tools/kept_decide.py judge --name s1 --who codex   # a blind reviewer (codex or opus)
    python3 tools/kept_decide.py store                  # the answers of `ask --name all` -> decisions/
    python3 tools/kept_decide.py report --name s1       # gain and errors per threshold, on each part

The readings come from the audit rows marked `sentence:` (docs/briefs/audit-kept.md) and from the
rows for curated forms held in out/audit/held. Reviewers see the readings but not the answer.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv import decisions  # noqa: E402
from rettskriv.lexicon import LEXICON  # noqa: E402
from tools import kept  # noqa: E402
from tools.resolve import window  # noqa: E402

OUT = kept.OUT
PLACES = OUT / "sentence.places.jsonl"
SKIP = {"name", "literal", "short", "protected", "dialect", "left"}
NONE = "none of these"
FORM = re.compile(r"[a-zæøåéèêòóôäöü]+(?:[ -][a-zæøåéèêòóôäöü]+)*")


def parse_readings(note: str) -> dict[str, str]:
    """`sentence: tør (våger) | tørr (uten vann) Begge er belagt.` -> {form: gloss}. A form given
    twice keeps both glosses; prose after the last gloss is dropped."""
    found: dict[str, str] = {}
    for part in note.removeprefix("sentence:").split("|"):
        head, _, rest = part.strip().partition("(")
        form = head.strip().lower()
        if not FORM.fullmatch(form) or " eller " in form:
            continue
        depth, end = 1, len(rest)
        for i, ch in enumerate(rest):
            depth += (ch == "(") - (ch == ")")
            if not depth:
                end = i
                break
        gloss = rest[:end].strip()
        found[form] = "; ".join(g for g in (found.get(form, ""), gloss) if g)
    return found


def readings(lang: str = "nob") -> dict[str, dict[str, str]]:
    notes = {}
    with open(LEXICON / {"nob": "bokmal", "nno": "nynorsk"}[lang] / "audit.csv", newline="", encoding="utf-8") as handle:
        notes = {r["source"].lower(): r["note"] for r in csv.DictReader(handle) if r["note"].startswith("sentence:")}
    for path in sorted((ROOT / "out" / "audit" / "held").glob(f"curated-{lang}-*.tsv")):
        with open(path, newline="", encoding="utf-8") as handle:
            notes.update({r["source"].lower(): r["note"] for r in csv.DictReader(handle, delimiter="\t")
                          if r["note"].startswith("sentence:")})
    parsed = {form: parse_readings(note) for form, note in notes.items()}
    from rettskriv.archaism import Archaism
    from rettskriv.bank import Bank
    from tools.ingest import modern
    bank, archaism = Bank(lang), Archaism(lang)
    parsed = {form: {o: gloss for o, gloss in options.items()
                     if o == form or all(modern(bank, archaism, w, rare=True) for w in o.split())}
              for form, options in parsed.items()}
    return {form: options for form, options in parsed.items() if set(options) - {form}}


def places_in(books: list[str]) -> list[dict]:
    """The words of these books the build leaves as printed and the audit gave readings."""
    from rettskriv import corpus, labels
    from rettskriv.engine import Engine
    offered, engine, found = readings(), Engine("nob"), []
    others = {k: p for k, p in decisions.THRESHOLDS["nob"].items() if not k.startswith("kept-")}
    for book in books:
        data = corpus.load(book)
        plans = labels.book_plan(data, labels.load(book), corpus.LANGUAGE.get(data["book"].get("language"), "nob"))
        engine.learn_book(labels.norwegian_texts(data, plans))
        engine.year = data.get("printed_year")
        answers = decisions.load("nob", book, thresholds=others)  # not this tool's own answers
        for item in data["items"]:
            if item.get("kind") != "piece":
                continue
            for path, text, verse in corpus.units(item):
                key = "/".join(map(str, path))
                lang, run_in, dialect = plans[(item["id"], key)]
                if lang != "nob" or dialect:
                    continue
                tokens = engine.modernise(text, verse=verse, attribution=corpus.attribution(item, path),
                                          run_in=run_in and not verse,
                                          decided=decisions.for_unit(answers, item["id"], key, text)).tokens
                found += [{"book": book, "piece": item["id"], "path": key, "hash": decisions.text_hash(text), "at": t.start,
                           "form": t.text, "out": t.out or t.text, "reason": t.reason, "year": engine.year,
                           "printed": window(tokens, t.start, False), "modern": window(tokens, t.start, True)}
                          for t in tokens if t.word and t.lower in offered and kept.unchanged(t)
                          and t.reason.split(":")[0] not in SKIP]
    return found


def places(workers: int) -> None:
    from rettskriv import corpus
    with ProcessPoolExecutor(workers) as pool:
        rows = sorted((r for part in pool.map(places_in, kept.shares(corpus.books(), workers)) for r in part),
                      key=lambda r: (r["book"], r["piece"], r["path"], r["at"]))
    with open(PLACES, "w", encoding="utf-8") as handle:
        handle.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    print(len(rows), "words,", len({r["form"].lower() for r in rows}), "forms,", len({r["book"] for r in rows}), "books")


def sample(name: str, size: int, seed: str) -> None:
    """Words drawn evenly over the library; every other book (by number of words) is the test part."""
    path = OUT / f"{name}.sentence.jsonl"
    if path.exists():
        raise SystemExit("sample name already exists; use a new name")
    with open(PLACES, encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    books = [b for b, _ in Counter(r["book"] for r in rows).most_common()]
    part = {b: ("choose", "test")[(i + 1) // 2 % 2] for i, b in enumerate(books)}
    offered = readings()
    drawn = random.Random(seed).sample(rows, min(size, len(rows)))
    with open(path, "w", encoding="utf-8") as handle:
        for n, r in enumerate(drawn, 1):
            handle.write(json.dumps({"n": n, "part": part[r["book"]], **r, "readings": offered[r["form"].lower()]},
                                    ensure_ascii=False) + "\n")
    print(Counter(part[r["book"]] for r in drawn), "of", Counter(part[r["book"]] for r in rows))


def load(name: str) -> list[dict]:
    if name == "all":
        offered = readings()
        with open(PLACES, encoding="utf-8") as handle:
            return [{"n": n, **r, "readings": offered[r["form"].lower()]} for n, r in enumerate(map(json.loads, handle), 1)
                    if r["form"].lower() in offered]
    with open(OUT / f"{name}.sentence.jsonl", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


# chosen on the `choose` part of sample s1 (docs/plan-kept-words.md); verb forms need more, because
# the infinitive and the old plural present (å elske, vi elske) are the pair the model confuses
LIMITS = {k.removeprefix("kept-"): p for k, p in decisions.THRESHOLDS["nob"].items() if k.startswith("kept-")}


def kind(low: str, options: dict[str, str]) -> str:
    """`verb` when two readings are forms of one verb (elske, elsker), otherwise `word`."""
    from rettskriv.doubt import paradigms
    lemmas = [paradigms("nob")[0].get(form, frozenset()) for form in options]
    if low.endswith("e") and any(form + "r" in options for form in options):
        return "verb"
    return "verb" if any(a & b for i, a in enumerate(lemmas) for b in lemmas[i + 1:]) else "word"


def question(row: dict):
    from limbic.cerebellum.decide import Question
    low, options = row["form"].lower(), {}
    for form, gloss in row["readings"].items():
        if form.endswith("r") and (form[:-1] in row["readings"] or form[:-1] == low):
            gloss = f"{gloss}; present tense with a subject (vi/de/I …), today -er"
        elif form + "r" in row["readings"]:
            gloss = f"{gloss}; infinitive: after å/at, after a modal or see/hear/let + someone, or a wish (Gud …)"
        options[form] = (f"leave as printed: «{form}»" if form == low else f"write «{form}»") + (f" ({gloss})" if gloss else "")
    options[low if low not in options else NONE] = "none of the other forms is right here; leave the word as printed"
    text = (f"A Norwegian text printed {row['year'] or 'in the 1800s'} in Dano-Norwegian is being modernised to today's bokmål. "
            "Which modern form is the marked printed word [[...]] in this sentence, in the right inflection? "
            "Find the word's subject first. A finite verb with a plural subject had the ending -e then (de bære, vi elske) "
            "and is present tense today (bærer, elsker). It is an infinitive after å or at, after skal, vil, kan, maa, bør, "
            "lade, se, høre, also when several infinitives are joined by og or a comma. A command to I (beder, giver) is an "
            "imperative. If the text cites the word as a word, leave it as printed.")
    return f"Printed ({row['year'] or 'about 1850'}): {row['printed']}\n\nModern draft: {row['modern']}", [Question("form", text, options)]


def ask(name: str, execute: bool, max_usd: float, workers: int) -> None:
    from limbic.cerebellum.decide import DecisionError, decide
    rows = load(name)
    calls = [(r, *question(r)) for r in rows]
    estimate = sum(len(state) + len(str(q[0].wire())) for _, state, q in calls) / 3.0 * 0.10 / 1e6
    print(f"{len(calls)} questions, at most about ${estimate:.2f}")
    if not execute:
        return
    if estimate > max_usd:
        raise SystemExit(f"over --max-usd {max_usd}")

    def one(call):
        row, state, questions = call
        key = f"{row['book']}|{row['piece']}|{row['path']}|{row['at']}"
        try:
            return row, decide(state, questions, project="rettskriv", purpose="sentence", item_key=key), None
        except DecisionError as failure:
            return row, None, str(failure)

    spent, failures = 0.0, []
    with ThreadPoolExecutor(workers) as pool, open(OUT / f"{name}.decide.jsonl", "w", encoding="utf-8") as handle:
        for row, decision, failure in pool.map(one, calls):
            if failure:
                failures.append((row["n"], failure))
                continue
            spent += decision.cost_usd
            handle.write(json.dumps({"n": row["n"], "p": decision.answers["form"].probabilities}, ensure_ascii=False) + "\n")
    print(f"answered {len(calls) - len(failures)}, spent ${spent:.3f}, failed {len(failures)} {failures[:3]}")


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["verdicts"], "properties": {"verdicts": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["n", "forms", "other"],
                               "properties": {"n": {"type": "integer"}, "forms": {"type": "array", "items": {"type": "string"}},
                                              "other": {"type": "string"}}}}}}


def judge(name: str, who: str) -> None:
    from limbic.cerebellum.packet import make_packet, run_packets
    from tools.kept_audit import ENGINES
    prefix = (ROOT / "docs" / "briefs" / "sentence.md").read_text() + "\nThe items:\n"

    def text(row: dict) -> str:
        low = row["form"].lower()
        listed = dict(row["readings"])
        listed.setdefault(low, "as printed")
        return f"{row['n']}. {row['printed']}\n   forms: " + " | ".join(f"{f} ({g})" if g else f for f, g in sorted(listed.items()))

    rows, got = load(name), {}
    for _ in range(3):
        todo = [r for r in rows if r["n"] not in got]
        if not todo:
            break
        packets = [make_packet(prefix, "\n\n".join(map(text, todo[i:i + 25])), SCHEMA, prompt_version="sentence-v1",
                               max_output_tokens=8000 if who == "codex" else None) for i in range(0, len(todo), 25)]
        result = run_packets(packets, project="rettskriv", purpose=f"sentence-{name}-{who}", max_calls=len(packets) + 3,
                             max_tokens=8_000_000, workers=8, execute=True, **ENGINES[who])
        asked = {r["n"] for r in todo}
        for answer in result["results"]:
            for v in (answer.get("result", answer) or {}).get("verdicts", []):
                if v["n"] in asked:
                    got[v["n"]] = v
        print(who, len(got), "of", len(rows), "cost", result.get("cost_usd"), str(result.get("failures"))[:300], flush=True)
    (OUT / f"{name}.sentence.{who}.json").write_text(json.dumps(sorted(got.values(), key=lambda v: v["n"]), ensure_ascii=False))
    if len(got) < len(rows):
        raise SystemExit(f"{len(rows) - len(got)} words lack a verdict")


# one reviewer called these a change of meaning against Bokmålsordboka, so it takes both:
# engang is only «ikke engang» and «nå engang», and any other time is en gang
SETTLED = {"en gang"}


def rejected(verdicts: list[str], choice: str = "") -> bool:
    """An answer falls when one reviewer says it changes the meaning, or both find it wrong."""
    return "meaning" in verdicts and choice not in SETTLED or all(v in ("meaning", "form") for v in verdicts)


def reviewed() -> dict[tuple, bool]:
    """(book, piece, path, offset, choice) -> rejected, from the blind reviews out/kept/s*changed.jsonl."""
    found = {}
    for path in sorted(OUT.glob("s[0-9]*changed.jsonl")):
        read = [json.loads(path.with_name(f"{path.stem}.{who}.json").read_text()) for who in ("codex", "opus")]
        for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
            found[r["book"], r["piece"], r["path"], r["at"], r["after"].lower()] = rejected(
                [v[str(r["n"])]["verdict"] for v in read], r["after"].lower())
    return found


def left_in_gold() -> set[tuple]:
    """Words the reviewed gold set wants as printed."""
    with open(ROOT / "tests" / "gold" / "acceptance.jsonl", encoding="utf-8") as handle:
        return {(u["book"], u["piece"], u["path"], w["at"]) for u in map(json.loads, handle)
                for w in u["words"] if w["verdict"] != "ok" and w.get("better") == w["from"]}


def store() -> None:
    """Write the answers of `ask --name all` to decisions/, where the build reads them. An answer that
    would change a word needs a review."""
    rows = load("all")
    with open(OUT / "all.decide.jsonl", encoding="utf-8") as handle:
        answers = {a["n"]: a["p"] for a in map(json.loads, handle)}
    if len(answers) < len(rows):
        raise SystemExit(f"{len(rows) - len(answers)} words lack an answer; run ask again")
    books: dict[str, list[dict]] = {}
    verdicts, gold, count = reviewed(), left_in_gold(), Counter()
    for r in rows:
        low, p = r["form"].lower(), answers[r["n"]]
        choice = max(p, key=p.get)
        name = kind(low, r["readings"])
        used = choice not in (low, NONE) and p[choice] >= LIMITS[name] and low not in decisions.UNDECIDED_KEPT
        review = {}
        if used:
            verdict = verdicts.get((r["book"], r["piece"], r["path"], r["at"], choice))
            verdict = True if (r["book"], r["piece"], r["path"], r["at"]) in gold else verdict
            count["not reviewed" if verdict is None else "rejected" if verdict else "applied"] += 1
            if verdict is not False:
                review = {"review": "rejected" if verdict else "pending"}
        books.setdefault(r["book"], []).append({
            **{k: r[k] for k in ("piece", "path", "hash", "at")}, "from": r["form"], "to": r["out"],
            "kind": f"kept-{name}", "choice": r["out"] if choice in (low, NONE) else choice, "p": round(p[choice], 3), **review})
    for book, new in books.items():
        file = decisions.path_for("nob", book)
        old = map(json.loads, file.read_text(encoding="utf-8").splitlines()) if file.exists() else []
        merged = {decisions.row_key(r): r for r in [r for r in old if not r["kind"].startswith("kept-")] + new}
        with open(file, "w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(merged[k], ensure_ascii=False) + "\n" for k in sorted(merged))
    print(sum(map(len, books.values())), "answers in", len(books), "books;", dict(count))


def accepted(verdict: dict) -> set[str]:
    return {f.strip().lower() for f in [*verdict["forms"], verdict["other"]] if f.strip()}


def outcomes(name: str) -> list[dict]:
    """Per word: the model's choice (the printed form when it leaves the word), its probability,
    and what each reviewer accepts."""
    rows = load(name)
    with open(OUT / f"{name}.decide.jsonl", encoding="utf-8") as handle:
        answers = {a["n"]: a["p"] for a in map(json.loads, handle)}
    read = [{v["n"]: accepted(v) for v in json.loads((OUT / f"{name}.sentence.{who}.json").read_text())} for who in ("codex", "opus")]
    found = []
    for r in rows:
        if r["n"] not in answers:
            continue
        low = r["form"].lower()
        choice = max(answers[r["n"]], key=answers[r["n"]].get)
        found.append({**r, "low": low, "p": answers[r["n"]][choice], "choice": low if choice == NONE else choice,
                      "kind": kind(low, r["readings"]), "read": [reader[r["n"]] for reader in read]})
    return found


def report(name: str, show: float | None) -> None:
    with open(PLACES, encoding="utf-8") as handle:
        total = sum(1 for _ in handle)
    rows = outcomes(name)
    for part in ("choose", "test"):
        mine = [r for r in rows if r["part"] == part]
        wrong = [r for r in mine if all(a and r["low"] not in a for a in r["read"])]
        agree = sum(1 for r in mine if r["read"][0] & r["read"][1])
        print(f"\n{part}: {len(mine)} words; reviewers share an answer on {agree}; both call the printed form wrong on "
              f"{len(wrong)} ({len(wrong) / len(mine):.0%}, about {total * len(wrong) / len(mine):.0f} in the library)")
        for limit in (0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.98):
            used = [r for r in mine if r["choice"] != r["low"] and r["p"] >= limit]
            fixed = sum(1 for r in used if all(r["choice"] in a for a in r["read"]))
            bad = sum(1 for r in used if all(a and r["choice"] not in a for a in r["read"]))
            print(f"  p>={limit}: changes {len(used)}, right to both {fixed} (about {total * fixed / len(mine):.0f} in the library), "
                  f"wrong to both {bad} ({bad / max(1, len(used)):.1%}), reviewers split {len(used) - fixed - bad}")
        used = [r for r in mine if r["choice"] != r["low"] and r["p"] >= LIMITS[r["kind"]]]
        fixed = [r for r in used if all(r["choice"] in a for a in r["read"])]
        bad = [r for r in used if all(a and r["choice"] not in a for a in r["read"])]
        print(f"  LIMITS {LIMITS}: changes {len(used)} {dict(Counter(r['kind'] for r in used))}, right to both {len(fixed)} "
              f"(about {total * len(fixed) / len(mine):.0f} in the library), wrong to both {len(bad)}, split {len(used) - len(fixed) - len(bad)}")
        for r in used:
            if r not in fixed:
                print(f"    {r['form']} -> {r['choice']} p={r['p']:.2f} codex={sorted(r['read'][0])} opus={sorted(r['read'][1])}: {r['printed'][max(0, r['printed'].find('[[') - 120):][:240]}")
    if show is not None:
        for r in rows:
            if r["part"] == "choose" and r["choice"] != r["low"] and r["p"] >= show and not all(r["choice"] in a for a in r["read"]):
                print(f"\n{r['n']} {r['form']} -> {r['choice']} p={r['p']:.2f} codex={sorted(r['read'][0])} opus={sorted(r['read'][1])}\n   {r['printed'][-420:]}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("places", "sample", "ask", "judge", "report", "store"))
    parser.add_argument("--name", help="a sample; `ask --name all` asks about every word")
    parser.add_argument("--size", type=int, default=1600)
    parser.add_argument("--seed", default="sentence-pilot")
    parser.add_argument("--who", choices=("codex", "opus"))
    parser.add_argument("--execute", action="store_true", help="ask: without it, price only")
    parser.add_argument("--max-usd", type=float, default=1.0)
    parser.add_argument("--show", type=float, help="report: list the doubtful changes of the choose part from this probability")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    if args.command == "places":
        places(args.workers)
    elif args.command == "store":
        store()
    elif not args.name:
        parser.error("--name is required")
    elif args.command == "sample":
        sample(args.name, args.size, args.seed)
    elif args.command == "ask":
        ask(args.name, args.execute, args.max_usd, args.workers)
    elif args.command == "judge":
        judge(args.name, args.who)
    else:
        report(args.name, args.show)


if __name__ == "__main__":
    main()
