---
name: rettskriv
description: Modernise the spelling of historical Norwegian text (Dano-Norwegian or riksmål to bokmål, landsmål to nynorsk, about 1800–1930) with the rettskriv tool, and hand in whatever you noticed about its output, from one wrong word to a whole finished book. Use when making a modern-spelling edition, e-book or reading text from an old Norwegian book, when checking a hand-modernised text for missed old spellings, or when someone wants to report something rettskriv got wrong. Triggers on "rettskriv", "modernise the spelling", "moderniser", "modern Norwegian spelling", "gammel rettskrivning", "Dano-Norwegian".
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
  - Checker: modernise the text yourself, keeping every word, then compare it with rettskriv's output
    (`tools/report_back.py`) and settle each difference against the print. The first table of its report shows
    spellings you may have missed.
- **A book to read that nobody will proofread:** first draft, then a larger model finishes it from the print and the draft,
  one stretch at a time, with orders to keep every word. Then check, for the whole book: align each paragraph with the
  print and undo every added, dropped or swapped word; list each printed word that came out in more than one way; list
  output words that the word bank lacks; let a model of another family report errors, and settle each against the print.
- Do not modernise a whole book freely with no check. A dropped sentence or a smoothed phrase is hard to notice.

## Report back

Hand in whatever you have, in whatever form you have it. The analysis is done later, on rettskriv's side. One wrong
word is worth reporting, and so is a finished book that nobody has proofread. Do not proofread, align texts, count
errors or look for causes just for the report, and do not ask the user to.

Useful, all optional:

- words or sentences that came out wrong, or that rettskriv left in old spelling
- the old text and the finished text, as they are: EPUB, TXT, JSON, a link
- a link to the scan, or the page
- your own notes, lists of corrections, or the user's remarks in their own words

**Stian's projects:** make `~/src/rettskriv/out/reports/<yyyymmdd>-<short-title>/` (outside Git) with a `NOTE.md`, and copy
the files into it. For large files, give paths that will last.

**Everyone else:** open an issue at https://github.com/houshuang/rettskriv/issues. Issues are public: show the user the
text first, and post it only when they agree. Leave out private text and text that is still in copyright.

In the note, write what you know of this, and "unknown" for the rest:

- the book, its year, and the rettskriv commit and settings
- who or what made the finished text, and whether rettskriv's output was the first draft
- **how far it was checked against the print, by whom.** "Not at all" is a good answer. A guess that sounds like a check
  is the one thing that does harm.

Then tell the user where the report is. Do not edit `lexicon/` or the rules from it.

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

Only when the user asks for it. Follow `docs/briefs/reports.md`.
