"""Compare rettskriv's output with a text someone has corrected against the print, and write a report.

    python3 -m tools.report_back texts.jsonl --title "Bugge, 1835-1839" --year 1839 --nouncaps

texts.jsonl has one paragraph per line: {"id", "printed", "final"}, in book order. The report folder
(default out/reports/<date>-<title>, outside Git) gets REPORT.md, differences.jsonl, forms.csv and a
copy of the texts. Everything in it is a proposal: nothing here changes a lexicon or a rule.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import difflib
import json
import re
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from rettskriv import book_engine

ROOT = Path(__file__).resolve().parent.parent
WORD = re.compile(r"\w+")
LEFT, CHANGED, SPOILED = "left as printed", "changed to another form", "changed, print was kept"


def align(printed: str, result, final: str):
    """(printed, rettskriv, final) match groups; one word each unless words were split or joined."""
    source, ours, theirs = (list(WORD.finditer(t)) for t in (printed, result.text, final))
    starts = [result.map_offset(m.start()) for m in source]
    owner, i = [], 0
    for m in ours:
        while i + 1 < len(source) and starts[i + 1] <= m.start():
            i += 1
        owner.append(i)
    blocks = difflib.SequenceMatcher(None, [m[0].lower() for m in ours], [m[0].lower() for m in theirs],
                                     autojunk=False).get_opcodes()
    for _, a, b, c, d in blocks:
        if b - a == d - c:
            for k in range(b - a):
                yield [source[owner[a + k]]], [ours[a + k]], [theirs[c + k]]
        elif b > a:
            yield [source[o] for o in sorted(set(owner[a:b]))], ours[a:b], theirs[c:d]


def compare(records: list[dict], engine) -> tuple[list[dict], Counter]:
    """Every differing place, and counts of words by outcome. Capitals are ignored."""
    rows, counts = [], Counter()
    for record in records:
        result = engine.modernise(record["printed"])
        why = {c["at"]: c["why"] for c in result.changes}
        for source, ours, theirs in align(record["printed"], result, record["final"]):
            old, out, final = (" ".join(m[0] for m in ms) for ms in (source, ours, theirs))
            counts["words"] += len(ours)
            needed = old.lower() != final.lower()
            counts["needed a change"] += needed * len(ours)
            if out.lower() == final.lower():
                counts["same"] += len(ours)
                counts["changed as needed"] += needed * len(ours)
                continue
            kind = LEFT if out.lower() == old.lower() else CHANGED if needed else SPOILED
            counts[kind] += len(ours)
            at = source[0].start()
            rows.append({"id": record["id"], "at": at, "printed": old, "rettskriv": out, "final": final, "kind": kind,
                         "why": why.get(at, "kept"),
                         "context": record["printed"][max(0, at - 60): source[-1].end() + 45].replace("\n", " ")})
    return rows, counts


def grouped(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[row["printed"].lower(), row["rettskriv"].lower(), row["final"].lower(), row["kind"], row["why"]].append(row)
    return [{"count": len(v), "printed": k[0], "rettskriv": k[1], "final": k[2], "kind": k[3], "why": k[4],
             "example": v[0]["context"]} for k, v in sorted(groups.items(), key=lambda x: (-len(x[1]), x[0]))]


def table(forms: list[dict], limit: int) -> str:
    cell = lambda text: text.replace("|", "\\|")
    lines = ["| Places | Printed | Rettskriv | Finished | Reason |", "|---:|---|---|---|---|"]
    lines += [f"| {f['count']} | {cell(f['printed'])} | {cell(f['rettskriv'])} | {cell(f['final'])} | {cell(f['why'])} |"
              for f in forms[:limit]]
    return "\n".join(lines) + (f"\n\n{len(forms) - limit} more in `forms.csv`." if len(forms) > limit else "")


def render(title: str, settings: str, revision: str, rows: list[dict], counts: Counter, first: str | None) -> str:
    forms = grouped(rows)
    of = lambda kind: [f for f in forms if f["kind"] == kind]
    share = lambda n, whole: f"{n:,} ({n / whole:.1%})" if whole else str(n)
    rules = Counter(r["why"].split(":")[0] + ":" + r["why"].split(":")[1] if ":" in r["why"] else r["why"]
                    for r in rows if r["kind"] != LEFT)
    return f"""# {title}: rettskriv against the finished text

{datetime.date.today().isoformat()}. Rettskriv {revision}. Settings: {settings}.

| | Words |
|---|---:|
| All | {counts['words']:,} |
| Same as the finished text | {share(counts['same'], counts['words'])} |
| Needed a change | {share(counts['needed a change'], counts['words'])} |
| … and rettskriv made it | {share(counts['changed as needed'], counts['needed a change'])} |
| Left as printed, finished text differs | {counts[LEFT]:,} |
| Changed to another form than the finished text | {counts[CHANGED]:,} |
| Changed where the finished text keeps the print | {counts[SPOILED]:,} |

## How far to trust this

- First draft of the finished text: {first or "TODO: rettskriv, a model, or a person"}. Where it was rettskriv,
  errors that both share do not show, and the share above is too high.
- Checked against the print by: TODO

## Changed where the finished text keeps the print

Either rettskriv is wrong or the finished text missed an old spelling. Check each against the print.

{table(of(SPOILED), 40)}

## Changed to another form

{table(of(CHANGED), 40)}

Places by rule or word list: {", ".join(f"{k} {n}" for k, n in rules.most_common(12)) or "none"}.

## Left as printed

{table(of(LEFT), 60)}

## Suspected bugs

TODO: only patterns, each with three places from `differences.jsonl` and what the engine should have done.

## Editorial choices

TODO: differences that are not rettskriv errors, so that nobody audits them.

## Slips found in the finished text

TODO: what this comparison corrected in the book.
"""


def revision() -> str:
    git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True).stdout.strip()
    behind = git("rev-list", "--count", "HEAD..origin/main")
    return f"`{git('rev-parse', '--short', 'HEAD') or 'unknown'}`" + (
        f", {behind} commits behind origin/main" if behind not in ("", "0") else "")


def read(path: Path) -> list[dict]:
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for n, record in enumerate(records, 1):
        if not all(isinstance(record.get(k), str) for k in ("printed", "final")) or "id" not in record:
            raise SystemExit(f"{path}:{n}: each line needs id, printed and final")
    if not records:
        raise SystemExit(f"{path} has no paragraphs")
    return records


def main(argv: list[str] | None = None) -> Path:
    parser = argparse.ArgumentParser(prog="python3 -m tools.report_back", description=__doc__.split("\n\n")[0])
    parser.add_argument("texts", type=Path)
    parser.add_argument("--title", required=True)
    parser.add_argument("--lang", choices=("nob", "nno"), default="nob")
    parser.add_argument("--year", type=int)
    parser.add_argument("--nouncaps", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--first-draft", help="who made the first draft of the finished text")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    records = read(args.texts)
    engine = book_engine([r["printed"] for r in records], args.lang, year=args.year, nouncaps=args.nouncaps)
    rows, counts = compare(records, engine)
    slug = re.sub(r"[^\w]+", "-", args.title.lower()).strip("-")
    out = args.out or ROOT / "out" / "reports" / f"{datetime.date.today():%Y%m%d}-{slug}"
    out.mkdir(parents=True, exist_ok=True)
    if (out / "REPORT.md").exists():
        raise SystemExit(f"{out} already has a report; give another --out")
    if args.texts.resolve() != (out / "texts.jsonl").resolve():
        shutil.copyfile(args.texts, out / "texts.jsonl")
    with (out / "differences.jsonl").open("w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    with (out / "forms.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, ["count", "printed", "rettskriv", "final", "kind", "why", "example"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(grouped(rows))
    settings = f"lang={args.lang}, year={args.year}, nouncaps={engine.nouncaps}"
    (out / "REPORT.md").write_text(render(args.title, settings, revision(), rows, counts, args.first_draft), encoding="utf-8")
    print(out / "REPORT.md")
    print(", ".join(f"{k}: {v}" for k, v in counts.items()))
    return out


if __name__ == "__main__":
    main()
