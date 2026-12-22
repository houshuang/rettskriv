"""Audit the forms the build leaves as printed (docs/briefs/audit-kept.md, verify-kept.md).

    python3 tools/kept_audit.py forms --name wave1 --min 20        # the three keep-row groups -> out/kept/wave1.forms.json
    python3 tools/kept_audit.py forms --name re1 --bare --min 1 --sample 1000   # re-audit old keeps with no reason
    python3 tools/kept_audit.py calibrate --name cal1              # forms with known answers, from the open sample
    python3 tools/kept_audit.py run --name cal1 [--execute]         # Codex audits, Opus verifies every proposed fix
    python3 tools/kept_audit.py score --name cal1                  # calibration: found, wrongly changed
    python3 tools/kept_audit.py write --name wave1 --round 6       # packets and results in out/audit for ingest.py --round 6

A form becomes a fix only when the auditor proposes it and the verifier agrees. Calls are cached
by limbic, so a rerun resumes. The calibration reads the open sample only, never the held part.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv.engine import Engine  # noqa: E402
from rettskriv.lexicon import LEXICON  # noqa: E402
from rettskriv.rules import candidates  # noqa: E402
from tools import kept  # noqa: E402
from tools.compounds import proposal  # noqa: E402

OUT = kept.OUT
AUDIT = ROOT / "out" / "audit"
GROUPS = ("keep row, no modern word", "keep row with a reason", "keep row, modern word, other spelling")
PASSAGES, WINDOW, PER_PACKET = 8, 110, 20
KEEP_REASONS = ["archaic word", "already modern", "name", "foreign", "abbreviation", "no modern form", "cited form"]
FOLDER = {"nob": "bokmal", "nno": "nynorsk"}


def curated_sources(lang: str) -> set[str]:
    found = set()
    for path in (LEXICON / FOLDER[lang]).glob("*.csv"):
        if path.name != "audit.csv":
            with open(path, newline="", encoding="utf-8") as handle:
                found |= {r["source"].strip().lower() for r in csv.DictReader(handle) if r["source"].strip()
                          and not r["source"].startswith("#")}
    return found


def bare_keeps(lang: str) -> set[tuple[str, str]]:
    """Forms an audit round before 6 kept with no reason: written under the old brief, which
    leaned towards keeping, so the new one reads them again."""
    found = set()
    with open(LEXICON / FOLDER[lang] / "audit.csv", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            note, origin = (row.get("note") or "").strip(), row.get("origin") or ""
            if row["target"].strip() == "=" and note in ("", "keep:") and "-r6-" not in origin and not row.get("when"):
                found.add((lang, row["source"].strip().lower()))
    return found


def describe(engine: Engine, reason: str) -> str:
    kind, _, line = reason.partition(":")
    if kind == "lexicon-keep":
        row = kept.Grouper(engine).rows.get(line)
        note = (row.note.strip() if row else "") or "no reason given"
        return f"keep row in {line.split(':')[0]}: {note}"
    return {"modern": "the form is in the modern word bank"}.get(kind, f"no decision ({kind})")


def build(wanted, min_uses: int = 0, groups=GROUPS) -> list[dict]:
    """The forms with their passages. `wanted`: a set of (lang, form) or None for every form
    of `groups` used at least `min_uses` times."""
    found, _ = kept.collect()
    places, group_of = defaultdict(list), {}
    for (lang, group), items in found.items():
        for place in items:
            places[lang, place[0]].append(place)
            if group in groups:
                group_of.setdefault((lang, place[0]), group)
    if wanted is None:
        wanted = {k for k in group_of if len(places[k]) >= min_uses}
    engines = {lang: Engine(lang) for lang in ("nob", "nno")}
    curated = {lang: curated_sources(lang) for lang in engines}
    rng = random.Random("kept-audit")
    out = []
    for lang, form in sorted(wanted, key=lambda k: (-len(places[k]), k)):
        items = places[lang, form]
        if not items:
            continue
        engine = engines[lang]
        books = defaultdict(list)
        for place in items:
            books[place[2]].append(place)
        order = list(books)
        rng.shuffle(order)
        chosen = []
        while len(chosen) < PASSAGES and any(books.values()):
            for book in order:
                if books[book] and len(chosen) < PASSAGES:
                    chosen.append(books[book].pop(rng.randrange(len(books[book]))))
        reached = sorted({c for level in candidates(form, lang) for c in level
                          if c != form and engine.bank.common(c)})[:6]
        compound = proposal(engine, form)
        if compound and compound != form and compound not in reached:
            reached.append(f"{compound} (compound)")
        reasons = Counter(p[1] for p in items)
        out.append({
            "id": f"{lang}-{len(out):05d}", "lang": lang, "form": form, "uses": len(items),
            "group": group_of.get((lang, form), ""), "curated": form in curated[lang],
            "reason": describe(engine, reasons.most_common(1)[0][0]), "candidates": reached,
            "passages": [(p[2], window(p[6], p[5], len(p[0]))) for p in chosen]})
    return out


def window(text: str, start: int, length: int) -> str:
    left, right = text[max(0, start - WINDOW):start], text[start + length:start + length + WINDOW]
    return f"…{left}⟦{text[start:start + length]}⟧{right}…".replace("\n", " / ")


def item_text(form: dict, extra: str = "") -> str:
    lines = [f"{form['id']} [{form['lang']}] {form['form']} — {form['uses']} uses — now: {form['reason']}"
             + f" — spelling rules reach: {', '.join(form['candidates']) or 'nothing in the word bank'}{extra}"]
    lines += [f"  {i}. {book}: {text}" for i, (book, text) in enumerate(form["passages"], 1)]
    return "\n".join(lines)


AUDIT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["verdicts"], "properties": {"verdicts": {
    "type": "array", "items": {"type": "object", "additionalProperties": False,
                               "required": ["id", "verdict", "target", "readings", "reason", "note"],
                               "properties": {"id": {"type": "string"},
                                              "verdict": {"type": "string", "enum": ["fix", "sentence", "keep"]},
                                              "target": {"type": "string"}, "readings": {"type": "string"},
                                              "reason": {"type": "string", "enum": [""] + KEEP_REASONS},
                                              "note": {"type": "string"}}}}}}
VERIFY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["verdicts"], "properties": {"verdicts": {
    "type": "array", "items": {"type": "object", "additionalProperties": False,
                               "required": ["id", "agree", "target", "note"],
                               "properties": {"id": {"type": "string"}, "agree": {"type": "string", "enum": ["yes", "no"]},
                                              "target": {"type": "string"}, "note": {"type": "string"}}}}}}
ENGINES = {"codex": dict(transport="codex", model="gpt-6.2-sol"),
           "opus": dict(transport="claude_cli", model="claude-opus-5-5")}


def ask(forms: list[dict], brief: str, schema: dict, who: str, purpose: str, execute: bool, extra=lambda f: "",
        workers: int = 5) -> dict:
    from limbic.cerebellum.packet import make_packet, run_packets
    prefix = (ROOT / "docs" / "briefs" / brief).read_text() + "\nThe forms:\n"
    got: dict[str, dict] = {}
    for _ in range(3):
        todo = [f for f in forms if f["id"] not in got]
        if not todo:
            break
        packets = [make_packet(prefix, "\n\n".join(item_text(f, extra(f)) for f in todo[i:i + PER_PACKET]), schema,
                               prompt_version=brief, max_output_tokens=8000 if who == "codex" else None)
                   for i in range(0, len(todo), PER_PACKET)]
        result = run_packets(packets, project="rettskriv", purpose=purpose, max_calls=len(packets) + 3,
                             max_tokens=40_000_000, workers=workers, execute=execute, **ENGINES[who])
        print(who, {k: v for k, v in result.items() if not isinstance(v, (list, dict))}, flush=True)
        if not execute:
            return {}
        ids = {f["id"] for f in todo}
        for answer in result["results"]:
            answer = answer.get("result", answer)
            for v in (answer or {}).get("verdicts", []):
                if v["id"] in ids:
                    got[v["id"]] = v
        if result.get("failures"):
            print("failures", str(result["failures"])[:400])
    print(who, len(got), "of", len(forms), "answered")
    return got


def load(name: str) -> list[dict]:
    return json.loads((OUT / f"{name}.forms.json").read_text())


def run(name: str, execute: bool, workers: int = 5) -> None:
    forms = load(name)
    audit = ask(forms, "audit-kept.md", AUDIT_SCHEMA, "codex", f"kept-audit-{name}", execute, workers=workers)
    if not execute:
        fixes = forms
    else:
        (OUT / f"{name}.audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=0))
        fixes = [f for f in forms if audit.get(f["id"], {}).get("verdict") == "fix"]
    proposal_of = lambda f: f" — PROPOSED: {audit.get(f['id'], {}).get('target', '?')}"  # noqa: E731
    verify = ask(fixes, "verify-kept.md", VERIFY_SCHEMA, "opus", f"kept-verify-{name}", execute, proposal_of, workers)
    if execute:
        (OUT / f"{name}.verify.json").write_text(json.dumps(verify, ensure_ascii=False, indent=0))
        missing = [f["id"] for f in forms if f["id"] not in audit] + [f["id"] for f in fixes if f["id"] not in verify]
        if missing:
            raise SystemExit(f"{len(missing)} answers missing, first {missing[:5]}")


def final(form: dict, audit: dict, verify: dict) -> tuple[str, str]:
    """(verdict, target or readings) after verification: a fix stands only if the verifier agrees."""
    a = audit[form["id"]]
    if a["verdict"] == "fix":
        v = verify.get(form["id"], {})
        if v.get("agree") == "yes":
            return "fix", a["target"].strip().lower()
        return "keep", f"verifier: {v.get('target', '')} {v.get('note', '')}".strip()
    if a["verdict"] == "sentence":
        return "sentence", a["readings"].strip().lower()
    return "keep", a["reason"]


def calibrate(name: str, seed: str) -> None:
    """Forms whose answer the open sample settles: wrong everywhere with one target, right
    everywhere in a keep row, and forms with two readings (mixed in the sample, or a curated
    file with both a keep and a change)."""
    rows = [json.loads(line) for line in open(OUT / "k1.open.jsonl", encoding="utf-8")]
    read = kept.reviews("k1", "open")
    by = defaultdict(list)
    for r in rows:
        by[r["lang"], r["form"].lower()].append(r)
    wrong, right, two = {}, set(), set()
    for key, rs in by.items():
        marks = [all(rv[r["n"]][0] in kept.WRONG for rv in read) for r in rs]
        oks = [all(rv[r["n"]][0] == "ok" for rv in read) for r in rs]
        targets = {rv[r["n"]][1].lower() for r in rs for rv in read if rv[r["n"]][1]}
        if all(marks) and len(targets) == 1 and rs[0]["group"].startswith("keep row"):
            wrong[key] = targets.pop()
        elif all(oks) and rs[0]["group"].startswith("keep row"):
            right.add(key)
        elif any(marks) and any(oks):
            two.add(key)
    for lang in ("nob",):
        targets = defaultdict(set)
        for path in (LEXICON / FOLDER[lang]).glob("*.csv"):
            if path.name not in ("audit.csv", "names.csv"):
                with open(path, newline="", encoding="utf-8") as handle:
                    for r in csv.DictReader(handle):
                        if r["source"] and not r["source"].startswith("#"):
                            targets[r["source"].lower()].add(r["target"].strip() == "=")
        curated_two = sorted(f for f, t in targets.items() if t == {True, False})
    rng = random.Random(seed)
    pick = lambda pool, n: set(rng.sample(sorted(pool), min(n, len(pool))))  # noqa: E731
    chosen_wrong, chosen_right = pick(wrong, 30), pick(right, 100)
    candidates_two = sorted(two) + [("nob", f) for f in curated_two]
    forms = build(chosen_wrong | chosen_right | set(rng.sample(candidates_two, len(candidates_two))), groups=())
    found_two = [f for f in forms if ((f["lang"], f["form"]) in two or f["lang"] == "nob" and f["form"] in curated_two)
                 and (f["lang"], f["form"]) not in chosen_wrong | chosen_right]
    # not the function words of the frequent group (i, for, at): the waves do not touch them
    found_two = [f for f in found_two if 20 <= f["uses"] <= kept.FREQUENT * 2_800_000]
    keep_two = {(f["lang"], f["form"]) for f in sorted(found_two, key=lambda f: -f["uses"])[:15]}
    out = []
    for f in forms:
        key = (f["lang"], f["form"])
        f["expect"] = ("wrong:" + wrong[key]) if key in chosen_wrong else "right" if key in chosen_right else "two" if key in keep_two else None
        if f["expect"]:
            out.append(f)
    (OUT / f"{name}.forms.json").write_text(json.dumps(out, ensure_ascii=False, indent=0))
    print(Counter(f["expect"].split(":")[0] for f in out))


def score(name: str) -> None:
    forms = load(name)
    audit, verify = (json.loads((OUT / f"{name}.{k}.json").read_text()) for k in ("audit", "verify"))
    tally, notes = Counter(), defaultdict(list)
    for f in forms:
        kind = f["expect"].split(":")[0]
        verdict, value = final(f, audit, verify)
        raw = audit[f["id"]]["verdict"]
        if kind == "wrong":
            want = f["expect"].split(":", 1)[1]
            got = verdict == "fix" and value == want or verdict == "sentence" and want in [
                r.split("(")[0].strip() for r in value.split("|")]
            tally["wrong found" if got else "wrong missed"] += 1
            if not got:
                notes["wrong missed"].append((f["form"], want, raw, audit[f["id"]].get("target") or audit[f["id"]].get("readings")
                                              or audit[f["id"]]["reason"], value))
        else:
            tally[f"{kind}: {verdict}"] += 1
            if verdict == "fix":
                notes[f"{kind} changed"].append((f["form"], value, f["passages"][0][1][60:200]))
        tally[f"audit {raw}, final {verdict}"] += 1
    for k, v in sorted(tally.items()):
        print(f"{k:32} {v}")
    for k, v in notes.items():
        print(f"\n## {k}")
        for x in v:
            print("  ", *x)


def write(name: str, round_: int) -> None:
    forms = load(name)
    audit, verify = (json.loads((OUT / f"{name}.{k}.json").read_text()) for k in ("audit", "verify"))
    (AUDIT / "results").mkdir(parents=True, exist_ok=True)
    for lang in ("nob", "nno"):
        mine = [f for f in forms if f["lang"] == lang]
        for n in range(0, len(mine), 500):
            stem = f"{lang}-kept-r{round_}-{n // 500:02d}"
            part = mine[n:n + 500]
            ids = {f["id"]: f"{stem}-{i:05d}" for i, f in enumerate(part)}
            with open(AUDIT / f"{stem}.tsv", "w", encoding="utf-8") as h:
                h.write("id\tcount\tform\treason\tcandidates\texamples\n")
                h.writelines(f"{ids[f['id']]}\t{f['uses']}\t{f['form']}\t{f['reason']}\t{', '.join(f['candidates'])}\t"
                             + " || ".join(f"{b}: {t}" for b, t in f["passages"]).replace("\t", " ") + "\n" for f in part)
            with open(AUDIT / "results" / f"{stem}.tsv", "w", encoding="utf-8") as h:
                h.write("id\tverdict\ttarget\tnote\n")
                for f in part:
                    a = audit[f["id"]]
                    target = {"fix": a["target"], "sentence": a["readings"]}.get(a["verdict"], "")
                    note = a["reason"] if a["verdict"] == "keep" else a["note"]
                    h.write(f"{ids[f['id']]}\t{a['verdict']}\t{target}\t{note}\n".replace("\r", ""))
            with open(AUDIT / "results" / f"verify-{stem}.tsv", "w", encoding="utf-8") as h:
                h.write("id\tagree\ttarget\tnote\n")
                for f in part:
                    if f["id"] in verify:
                        v = verify[f["id"]]
                        h.write(f"{ids[f['id']]}\t{v['agree']}\t{v['target']}\t{v['note']}\n")
            print(stem, len(part))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("forms", "calibrate", "run", "score", "write"))
    parser.add_argument("--name", required=True)
    parser.add_argument("--min", type=int, default=20)
    parser.add_argument("--round", type=int)
    parser.add_argument("--seed", default="kept-cal")
    parser.add_argument("--lang", default="nob")
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--groups", nargs="+", default=GROUPS, help="forms: the groups of tools/kept.py to read")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--bare", action="store_true", help="forms: keep rows with no reason from rounds before 6")
    parser.add_argument("--sample", type=int, help="forms --bare: this many at random, plus those in the open sample")
    args = parser.parse_args()
    if args.command == "forms" and args.bare:
        wanted = bare_keeps(args.lang)
        if args.sample:
            known = {(r["lang"], r["form"].lower()) for r in map(json.loads, open(OUT / "k1.open.jsonl", encoding="utf-8"))}
            rest = sorted(wanted - known)
            random.Random(args.seed).shuffle(rest)
            wanted = (wanted & known) | set(rest[:args.sample])
        forms = [f for f in build(wanted) if f["uses"] >= args.min]
        (OUT / f"{args.name}.forms.json").write_text(json.dumps(forms, ensure_ascii=False, indent=0))
        print(len(forms), "forms;", Counter(min(f["uses"], 20) for f in forms).most_common())
    elif args.command == "forms":
        forms = [f for f in build(None, args.min, tuple(args.groups)) if f["lang"] == args.lang]
        (OUT / f"{args.name}.forms.json").write_text(json.dumps(forms, ensure_ascii=False, indent=0))
        print(len(forms), "forms;", sum(f["curated"] for f in forms), "in curated files;",
              Counter(f["group"] for f in forms))
    elif args.command == "calibrate":
        calibrate(args.name, args.seed)
    elif args.command == "run":
        run(args.name, args.execute, args.workers)
    elif args.command == "score":
        score(args.name)
    else:
        if args.round is None:
            parser.error("--round is required")
        write(args.name, args.round)


if __name__ == "__main__":
    main()
