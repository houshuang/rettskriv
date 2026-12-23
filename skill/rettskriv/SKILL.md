---
name: rettskriv
description: Modernise the spelling of historical Norwegian text (Dano-Norwegian or riksmål to bokmål, landsmål to nynorsk, about 1800–1930) with the rettskriv tool, and report back what it got wrong when the result has been read closely against the print. Use when making a modern-spelling edition, e-book or reading text from an old Norwegian book, or when checking a hand-modernised text for missed old spellings. Triggers on "rettskriv", "modernise the spelling", "moderniser", "modern Norwegian spelling", "gammel rettskrivning", "Dano-Norwegian".
---

# Rettskriv

Repo: `~/src/rettskriv` (public: https://github.com/houshuang/rettskriv). It respells one word at a time, never
rewrites a sentence, and leaves a word as printed when it is unsure. `README.md` has the API and known weaknesses.

## Before you start

```sh
cd ~/src/rettskriv && git fetch && git status -sb    # behind origin/main? use a current checkout
```

- Another session may own this checkout. If it has changes, make a worktree of `origin/main` instead.
- Write the commit you used into the book's notes.
- Give the engine the whole book, not single paragraphs: it learns names and noun capitals from the book.

```python
from rettskriv import book_engine
reader = book_engine(paragraphs, lang="nob", year=1839, nouncaps=True)   # nouncaps: common nouns have capitals
result = reader.modernise(paragraph)          # result.text, result.changes [{"at", "from", "to", "why"}]
```

## How to use it

- **Many books, or no close reading afterwards:** use the output as it is. State that it is automatic.
- **One book that will be read closely:** use it as first draft or as checker.
  - First draft: correct its output against the print. Look hardest at *kunne/ville/skulle* (often "can, will,
    shall" in old print), *have*, *vist*, words in *-ede*, and plural verbs after *der* and *som*.
  - Checker: modernise the text yourself, keeping every word, then run the report below and settle each difference
    against the print. The report's first table shows spellings you may have missed.
- Do not modernise a whole book freely with no check. A dropped sentence or a smoothed phrase is hard to notice.

## Report back

Do this when, and only when, the whole text has been read against the print. An unread text teaches nothing.

1. Write `texts.jsonl`, one paragraph or note per line, in book order: `{"id", "printed", "final"}`.
2. Run, from a current checkout:

   ```sh
   python3 -m tools.report_back texts.jsonl --title "Bugge 1835-1839" --year 1839 --nouncaps --first-draft rettskriv
   ```

   It writes `out/reports/<date>-<title>/`, outside Git: `REPORT.md`, `differences.jsonl`, `forms.csv` and the
   texts. In a worktree, pass `--out ~/src/rettskriv/out/reports/<date>-<title>` so the report outlives it.
3. Read the tables. Correct the slips they show in the book, then run it again with a new `--out`.
4. Fill in the TODO parts of `REPORT.md`, and nothing more:
   - who read the text against the print, and who made the first draft
   - suspected bugs: a pattern with three places, not single words
   - editorial choices, so that nobody audits them
   - slips found in the book
5. Tell the user the report's path, the share of needed changes it made, and the suspected bugs.

**A report only proposes.** Do not edit `lexicon/` or the rules from it. The finished text is no independent answer
key: when rettskriv made the first draft, errors that both share do not show.

## Working through reports

Only when the user asks for it. New forms go through the usual audit (`docs/how-it-works.md`, `docs/briefs/audit.md`).
A rule change needs a failing test first, then a replay over all the school books: one author says little about the
others. `tools/replay_book.py` replays one book with either version. Judge a sample of the places that differ, and run
`python3 -m tools.gold` with and without `--labels --decisions`.

A stored answer in `decisions/` applies only while the engine gives the output it was asked about. A rule change
therefore switches off answers without a warning: count them, and carry them over or ask again.
