"""Sample decision-made changes in books outside the gold set, for a targeted review.
Usage: tools/sample_decisions.py OUT_PREFIX [per_kind_cap]"""
import json, random, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path.home() / "src/rettskriv-capitals"
sys.path.insert(0, str(ROOT))
from rettskriv import corpus, decisions  # noqa: E402
from rettskriv.engine import Engine  # noqa: E402

GOLD_BOOKS = {json.loads(l)["book"] for l in open(ROOT / "tests/gold/acceptance.jsonl")}
out, cap = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 400
engines = {"nob": Engine("nob"), "nno": Engine("nno")}
by = defaultdict(list)
kinds = Counter()
for f in sorted((ROOT / "decisions/bokmal").glob("*.jsonl")):
    book = f.stem
    if book in GOLD_BOOKS:
        continue
    data = corpus.load(book)
    texts = corpus.texts(data)
    for e in engines.values():
        e.learn_book(texts)
        e.year = data.get("printed_year")
    answers = decisions.load("nob", book)
    eng = engines["nob"]
    for item in data["items"]:
        if item.get("kind") != "piece":
            continue
        for path, text, verse in corpus.units(item):
            key = "/".join(str(p) for p in path)
            stored = decisions.for_unit(answers, item["id"], key, text)
            if not stored:
                continue
            res = eng.modernise(text, verse=verse, attribution=corpus.attribution(item, path), decided=stored)
            toks = res.tokens
            words = [i for i, t in enumerate(toks) if t.word]
            for j, i in enumerate(words):
                t = toks[i]
                if not t.reason.startswith("decision:"):
                    continue
                kinds[t.reason] += 1
                lo, hi = words[max(0, j - 25)], words[min(len(words) - 1, j + 25)]
                def span(mod):
                    parts = []
                    for k in range(lo, hi + 1):
                        tk = toks[k]
                        if k == i:
                            parts.append(f"[{tk.text} → {tk.out}]" if mod else f"[{tk.text}]")
                        else:
                            parts.append((tk.out if tk.out is not None else tk.text) if mod else tk.text)
                    return "".join(parts)
                by[(t.reason, t.text.lower(), t.out.lower())].append(
                    {"book": book, "kind": t.reason, "from": t.text, "to": t.out,
                     "printed": span(False), "modern": span(True)})
random.seed(7)
items = []
for key, L in sorted(by.items(), key=lambda kv: -len(kv[1])):
    for it in random.sample(L, 2 if len(L) >= 20 else 1):
        items.append(dict(it, count=len(L)))
# keep the most-used change types first, cap the total
items = items[:cap]
with open(out + ".txt", "w") as f:
    for n, it in enumerate(items, 1):
        f.write(f"{n}\t{it['book']}\t{it['kind']}\tused {it['count']}x\n  printed: {it['printed']}\n  modern:  {it['modern']}\n\n")
json.dump(items, open(out + ".json", "w"), ensure_ascii=False)
print(f"{sum(kinds.values())} decision changes in new books {dict(kinds)}; {len(by)} distinct; {len(items)} sampled; covers {sum(it['count'] for it in items)} occurrences")
