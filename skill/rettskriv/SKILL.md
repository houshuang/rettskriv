---
name: rettskriv
description: Modernise the spelling of historical Norwegian text (Dano-Norwegian or riksmål to bokmål, landsmål to nynorsk, about 1800–1930) with the rettskriv tool, and report back where the finished text differs, with how far it was checked against the print. Use when making a modern-spelling edition, e-book or reading text from an old Norwegian book, or when checking a hand-modernised text for missed old spellings. Triggers on "rettskriv", "modernise the spelling", "moderniser", "modern Norwegian spelling", "gammel rettskrivning", "Dano-Norwegian".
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
- **A book to read that nobody will proofread:** first draft, then a larger model finishes it from the print and the draft,
  one stretch at a time, with orders to keep every word. Then check, for the whole book: align each paragraph with the
  print and undo every added, dropped or swapped word; list each printed word that came out in more than one way; list
  output words that the word bank lacks; let a model of another family report errors, and settle each against the print.
  Then report with `--evidence machine`.
- Do not modernise a whole book freely with no check. A dropped sentence or a smoothed phrase is hard to notice.

## Report back

Do this for every book you finish, also when nobody has read the text against the print. Say how far it was
checked, and pass on what you know, so that a later round on rettskriv can go to the print itself. Do not ask the
user to proofread first.

| `--evidence` | When | What a difference means |
|---|---|---|
| `read` | the whole finished text was read against the print | probably an error in rettskriv |
| `partly` | some of it was | as above where `checked`, otherwise a lead |
| `machine` | a model wrote or finished it, with samples or none | a lead only |

Skip the report only when the finished text is rettskriv's own output: then there is nothing to compare.

1. Write `texts.jsonl`, one paragraph or note per line, in book order: `{"id", "printed", "final"}`. Add when you can:
   - `"page"`: a link to the scan page, or the page number. Match the paragraph's first words with the page's text.
   - `"checked"`: `true` when you compared the whole paragraph with the print, or a list of the printed words you
     checked there. Agreement between models is not a check, and neither is a rule that you applied to every place.
2. Run, from a current checkout, with the same `data/cache/` as the first draft (otherwise run `prepare` first):

   ```sh
   python3 -m tools.report_back texts.jsonl --title "Bugge 1835-1839" --year 1839 --nouncaps \
     --evidence machine --first-draft "rettskriv, then Gemini 3.1 Pro" \
     --source "Scan: https://www.nb.no/items/..." --source "EPUB: /path/to/book.epub"
   ```

   It writes `out/reports/<date>-<title>/`, outside Git: `REPORT.md`, `differences.jsonl`, `forms.csv` and the
   texts. In a worktree, pass `--out ~/src/rettskriv/out/reports/<date>-<title>` so the report outlives it.
   Give a `--source` for the scan, the page images, the old-spelling text and the finished edition. Use paths that will last.
3. Read the tables. Correct the slips they show in the book, then run it again with a new `--out`.
4. Fill in the TODO parts of `REPORT.md`:
   - who or what checked the text, how, and against what (page image or transcription), and how good the transcription is
   - suspected bugs: a pattern with three places, not single words. Look for a word that is respelled in some places and
     not in others, and try the pattern in a short sentence to find the rule behind it.
   - editorial choices, so that nobody audits them, and words you gave one spelling by rule
   - slips found in the book
5. Tell the user the report's path, its evidence level, the share of needed changes rettskriv made, and the suspected
   bugs. For `machine`, call the share agreement, not accuracy.

**A report only proposes.** Do not edit `lexicon/` or the rules from it. The finished text is no independent answer
key: when rettskriv made the first draft, errors that both share do not show.

## Words the tool cannot settle

Three steps, each only for what the one before leaves open. Never have an agent read every sentence.

1. The engine decides by rule and flags its doubts (`rettskriv/doubt.py`).
2. A small decision model answers them from a window of words (`tools/resolve.py`, paid per question but cheap).
3. An agent reads what is still open. That is a word still as printed, one the model never saw, or one where an
   unsure model and the engine disagree in more than a variant spelling.

   ```sh
   python3 tools/escalate.py packets --name NAME --form 'ede$' --size 360    # needs RETTSKRIV_CORPUS
   # one agent per packet, with docs/briefs/escalate.md; each writes answers-NN.json beside packet-NN.json
   python3 tools/escalate.py store --name NAME
   ```

- Try one or two packets first, with some questions whose answers are known. Do not tell the readers which.
- Read the forms that were not among the options before storing.
- Then list the words the readers answered in more than one way, and read the rarer answers. Readers differ on points the
  brief leaves open, and sometimes correct a misprint; keep what is printed there.
- *At, anden, lidt, fader* and a few more are left to the rules, because the small model reads them badly
  (`UNDECIDED` in `rettskriv/decisions.py`). `--ruled` includes them.
- Run it in a checkout that has the same `data/cache/` as the one that builds the books. Without the stored word
  frequencies the engine writes other forms, and the answers do not apply.

## Working through reports

Only when the user asks for it. Read all of `out/reports/*/REPORT.md` first, and begin with the suspected bugs and with forms
that differ in several books. Then use the evidence level:

- `read`, or a row with `checked`: take the finished form as the likely answer.
- `machine`: the finished form is only a suggestion. Open the row's `page`, or the page image or EPUB under *Where to look*, and read
  the place before you propose anything. For a frequent form, read a few places spread over the book, not all.
- Never count a `machine` text as a gold text or use it to measure the engine.

Write in the report what you settled and in which commit, so that the next round does not repeat it.

New forms go through the usual audit (`docs/how-it-works.md`, `docs/briefs/audit.md`).
A rule change needs a failing test first, then a replay over all the school books: one author says little about the
others. `tools/replay_book.py` replays one book with either version. Judge a sample of the places that differ, and run
`python3 -m tools.gold` with and without `--labels --decisions`.

A stored answer in `decisions/` applies only while the engine gives the output it was asked about. A rule change
therefore switches off answers without a warning: count them, and carry them over or ask again.
