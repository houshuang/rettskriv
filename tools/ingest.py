"""Turn audit verdicts into lexicon rows: lexicon/<norm>/audit.csv.

ok      -> the engine's form, pinned (source, target)
fix     -> the auditor's target, if every word of it is in the bank and an independent
           verifier agreed (until then "="). A rare word is fine here: the fall in use that
           exposes an old spelling in rule output (sagde) says nothing against a target two
           readers chose (kristelige, sedvanligvis, soleis)
keep    -> "=" (leave as printed)
context -> "=" with the readings in the note, until a context rule is written
sentence-> the same: the right form depends on the sentence; the readings wait for a
           stored answer from the decision model (tools/resolve.py)
Rows for a form that a curated file (core, context, homograph, names) already covers do
not reach audit.csv, because the curated file wins; they are listed in
out/audit/held/curated-<lang>-r<round>.tsv for a reviewer to fold into that file by hand.
Verification verdicts: results/verify-*.tsv (id, agree, target, note).

--round N merges one audit round into the committed audit.csv: rows of that round
replace the row for the same form in place, new forms are appended, and every other
row stays as it is. Without --round the file is rebuilt from all results in out/audit,
which drops rows whose packets are no longer there; prefer --round.
Forms from in-bank packets that the auditor kept are left out: the engine already keeps a bank word, and
a keep row would block the rules that respell its other readings (Kryster, Helbred).

--retest lists the rows whose target was rejected although the bank has it. They need a
reading check (docs/briefs/recheck.md), then a target or a keep row with its reason;
tests/test_tools.py fails while any remain, so a new bank brings them up by itself.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv.archaism import Archaism  # noqa: E402
from rettskriv.bank import Bank  # noqa: E402
from rettskriv.engine import Engine  # noqa: E402

AUDIT = ROOT / "out" / "audit"
RESULTS = AUDIT / "results"
FOLDER = {"nob": "bokmal", "nno": "nynorsk"}


REJECTED = re.compile(r"rejected target '([^']+)'")


def modern(bank: Bank, archaism: Archaism, word: str, rare: bool = False) -> bool:
    """A bank form, its genitive -s, or a compound of two (the bank lists no genitives and
    few compounds). Forms whose use collapsed after 1910 count only with `rare`."""
    if bank.common(word):
        return rare or not archaism.archaic(word)
    if word.endswith("s") and bank.common(word[:-1]) and (rare or not archaism.archaic(word[:-1])):
        return True
    return compound(bank, archaism, word, 3)


# verb and adjective prefixes the bank lists only inside words (avvise, utslukke, uvennlig)
PREFIXES = ("av", "ut", "inn", "opp", "om", "an", "be", "for", "til", "ned", "mis", "sam", "u", "over", "under",
            "etter", "fram", "frem", "bort", "hen", "gjen", "mot", "med", "på", "sammen", "fra")


def compound(bank: Bank, archaism: Archaism, word: str, parts: int) -> bool:
    """A word of at most `parts` pieces: bank words joined by s or e, after an optional
    prefix (the bank lists few compounds: riksstyrelsen, avvisker)."""
    def word_ok(w: str) -> bool:
        return bank.common(w) and not archaism.archaic(w)
    if word_ok(word):
        return True
    if parts < 2:
        return False
    for prefix in PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 3 and compound(bank, archaism, word[len(prefix):], parts - 1):
            return True
    for i in range(3, len(word) - 2):
        head, tail = word[:i], word[i:]
        heads = [head] + ([head[:-1]] if head[-1] in "se" and len(head) > 3 else [])
        if any(word_ok(h) for h in heads) and compound(bank, archaism, tail, parts - 1):
            return True
    return False


def rule_decides(engine: Engine, source: str) -> bool:
    """Whether a rule reads this form by itself (huggede: hugget; Kroppens: kroppens), so that
    a keep row would only block the rule."""
    return engine.weak_past(source) is not None or engine.genitive_base(source) is not None


def keep_note(kind: str, target: str, note: str) -> str:
    return f"{kind}: {target} {note}".strip() if target else f"{kind}: {note}".strip()


def split_curated(rows: list[tuple], curated: set[str]) -> tuple[list[tuple], list[tuple]]:
    """Rows audit.csv may hold, and rows for forms a curated file covers (held for review)."""
    return [r for r in rows if r[0] not in curated], [r for r in rows if r[0] in curated]


def stale_rejections(lang: str) -> list[tuple[str, str]]:
    """(form, target) of every audit row kept because its target was rejected, where the
    bank has every word of that target."""
    bank = Bank(lang)
    with open(ROOT / "lexicon" / FOLDER[lang] / "audit.csv", newline="", encoding="utf-8") as handle:
        rows = [(r["source"], REJECTED.match(r["note"])) for r in csv.DictReader(handle) if r["target"] == "="]
    return [(source, m.group(1)) for source, m in rows if m and all(bank.common(w) for w in m.group(1).split())]


def held_path(lang: str, round_: int | None) -> Path:
    """Where rows for curated forms wait: outside AUDIT, whose every .tsv is a packet."""
    return AUDIT / "held" / f"curated-{lang}-r{round_ if round_ is not None else 'all'}.tsv"


def packets() -> dict[str, dict]:
    items = {}
    for path in AUDIT.glob("*.tsv"):
        with open(path) as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                row["source"] = row.get("from") or row.get("form")
                row["packet"] = path.stem
                items[row["id"]] = row
    return items


def verdicts() -> dict[str, dict]:
    out = {}
    for path in sorted(RESULTS.glob("*.tsv")):
        if path.name.startswith("verify-"):
            continue
        with open(path) as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                if row.get("id"):
                    row["shard"] = path.stem
                    out[row["id"].strip()] = row
    return out


def verifications() -> dict[str, dict]:
    out = {}
    for path in sorted(RESULTS.glob("verify-*.tsv")):
        with open(path) as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                if row.get("id"):
                    out[row["id"].strip()] = row
    return out


def done_sources(lang: str) -> set[str]:
    items, results = packets(), verdicts()
    return {items[i]["source"] for i in results if i in items and i.startswith(lang)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, help="merge only this round's rows into the committed file")
    parser.add_argument("--retest", action="store_true", help="list rejected targets the bank has, and stop")
    args = parser.parse_args()
    if args.retest:
        for lang in FOLDER:
            for source, target in stale_rejections(lang):
                print(f"{lang}\t{source}\t{target}")
        return
    marker = f"-r{args.round}-" if args.round is not None else None
    items, results, checks = packets(), verdicts(), verifications()
    for lang in ("nob", "nno"):
        bank, archaism = Bank(lang), Archaism(lang)
        grammar = Engine(lang)
        rows, seen, rejected = [], set(), 0
        for vid, verdict in sorted(results.items()):
            if not vid.startswith(lang) or vid not in items:
                continue
            if marker and marker not in verdict["shard"]:
                continue
            item = items[vid]
            source = item["source"].lower()
            if source in seen:
                continue
            kind = verdict["verdict"].strip().lower()
            target = (verdict.get("target") or "").strip().lower()
            note = (verdict.get("note") or "").strip().replace("\n", " ")
            if kind == "ok":
                target = (item.get("to") or "").lower()
            elif kind in ("keep", "context", "sentence") and (
                grammar.weak_past(source) or kind != "keep" and grammar.grammar_candidate(source)
            ):
                continue  # the grammar rules decide these by context (-ede past or adjective)
            elif kind in ("keep", "context", "sentence"):
                note, target = keep_note(kind, target, note), "="
            elif kind != "fix":
                continue
            if target != "=":
                words = target.split()
                if not words or not all(modern(bank, archaism, w, rare=kind == "fix") for w in words):
                    note = f"rejected target {target!r}: not in the word bank, or an old spelling in it. {note}".strip()
                    target, rejected = "=", rejected + 1
            check = checks.get(vid)
            if kind == "fix" and target != "=":
                # a target only the auditor found changes text once a verifier agrees
                if not check:
                    note = f"awaiting verification of {target}. {note}".strip()
                    target = "="
                elif check.get("agree", "").strip().lower() != "yes":
                    note = f"verifier disagreed ({check.get('target', '')}: {check.get('note', '')}); was {target}"
                    target = "="
            if target == source or target == "=" and rule_decides(grammar, source):
                continue
            if marker and target == "=" and "inbank" in verdict["shard"]:
                continue
            seen.add(source)
            rows.append((source, target, "", note, f"audit:{verdict['shard']}"))
        path = ROOT / "lexicon" / FOLDER[lang] / "audit.csv"
        curated = set()
        for other in path.parent.glob("*.csv"):
            if other.name == "audit.csv":
                continue
            with open(other) as handle:
                curated |= {r["source"].lower() for r in csv.DictReader(handle) if r["source"]}
        rows, held = split_curated(rows, curated)
        if held:
            target = held_path(lang, args.round)
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                handle.write("source\ttarget\twhen\tnote\torigin\n")
                handle.writelines("\t".join(row) + "\n" for row in held)
            print(lang, len(held), "rows for curated forms ->", target)
        if marker:
            with open(path, newline="", encoding="utf-8") as handle:
                old = [tuple(r[k] for k in ("source", "target", "when", "note", "origin")) for r in csv.DictReader(handle)]
            fresh = {row[0]: row for row in rows}
            merged = [fresh.pop(row[0].lower(), row) for row in old]
            rows = merged + [row for row in rows if row[0] in fresh]
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["source", "target", "when", "note", "origin"])
            writer.writerows(rows)
        print(lang, len(rows), "rows,", rejected, "targets rejected")


if __name__ == "__main__":
    main()
