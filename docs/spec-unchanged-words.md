# Spec: the words Rettskriv leaves as printed

Status: stages 1 and 2 approved 15 December 2026; stages 3–6 are not. Figures below were measured on
main at `75d47d8`, before any change.

## The problem

The last round made Rettskriv's changes safe: 14 meaning errors in 17,232 judged changes
(round 10, `ce74a11`). It did not check the words Rettskriv leaves alone. Reviewers judge
every changed word, but report an unchanged one only when it "hurts reading badly".

The published editions therefore still contain lines like this:

> og **pas** nøye på

It should be «pass på». Of the 68 uses of *pas* in the bokmål texts, almost all are wrong;
the exceptions are a few French lines and syllable drills. *Slip* is wrong in all 52 of its uses
(«slipp inn», «gi slipp på») and *luk* in 60 of 62 (the other two are the Gospel of Luke).

This round finds and corrects such words without giving up the safety of the changes.

## What was measured

The engine was replayed over all 73 books (2.82 million bokmål words, 304,000 nynorsk).
One reader, the model that wrote this spec, judged random samples of unchanged bokmål
words. The samples came from a 71-book copy. Treat the shares as estimates that show where
to work; stage 1 replaces them with an independent review.

| Unchanged words | Occurrences | Wrong in sample | Estimated wrong |
|---|---:|---:|---:|
| Kept by the word list, not a modern word, genitives excluded | 84,800 | about 50 of 120 | 28,000–43,000 |
| A doubled final consonant gives another word (*flok*, *glas*, *tør*), common function words excluded | 9,300 | about 27 of 90 | 2,000–3,700 |
| Ends in *-ede* (*lovede*, *fangede*), *bede* excluded | 2,400 | about 20 of 52 | 600–1,200 |

Taken together, between one and two bokmål words in a hundred are old spellings that should have
changed. Most are readable (*Bjerg*, *hidsig*, *Bænke*), but they make the edition look unfinished.

## Why it happens

**Keep rows without a reason.** This is the main cause. An audit row with the target `=`
fixes a word as printed in every context. 25,061 such bokmål forms, covering 262,000
occurrences, have no recorded reason. Many are right (*der*, *sin*, *Guds*). Others are not:
*flok*, *ban*, *slut*, *glas*, *luk*, *almueskolerne*.

**Rejections that are out of date.** Other rows say the modern form was rejected as "not a
modern bank form". For 176 of 337 bokmål forms (1,251 occurrences) and 53 of 54 nynorsk forms,
the current bank does contain it: *christelige* → *kristelige*, *storthinget* →
*stortinget*, *soleids* → *soleis*. They still need a reading check: *hænde* → *hende* is
in this group and is wrong where the word means «hands».

**Gaps in the word bank.** It lacks regular forms such as *nøyaktigere* and
*merkverdigste*, and many compounds, such as *innførelse* and *almueskolene*.

**The dictionary check comes before the spelling rules.** *Pas* and *tæl* are also listed as
nouns, so the engine accepts them and never considers «pass» or «tell».

**No question is asked.** `doubt.py` raises no doubt for a lower-case word kept because the
bank lists it, nor for an unconditional keep row on a listed word. The decision model never
sees them.

## Rules for the round

- A change must still be the same word in modern form. *Thi*, *stedse*, *blot* and *tvende* stay.
- Uncertain words still stay as printed, but every keep must now record why: `archaic word`,
  `name`, `foreign`, `two readings` or `no modern form`.
- A frequency or spelling match only proposes a candidate. Automatic matches include
  *gud* → *gutt*, *krig* → *krik* and *renlighed* → *renlikhet*.
- Existing curated reasons stand unless an auditor and an independent verifier both reject them.
- Stian does not review word lists. Models audit, and a model from another family verifies.

## The work

### 1. Measure unchanged words

- Set `RETTSKRIV_CORPUS` to `~/src/skard-state/library-editions/work`. It has all 73 books.
  The folder in `bookifier` lacks two, which makes `tools/gold.py` crash.
- Make `gold.py` name missing books and stop, instead of raising a file error.
- Add `tools/kept.py`, which lists unchanged words by reason, row and count.
- Extend `docs/briefs/acceptance.md`: the reviewer also judges a numbered random sample of
  unchanged words as `ok`, `old spelling`, `wrong word` or `unsure`.
- Before any fix, draw 3,000 unchanged words, stratified by reason, and set aside one third.
  Nobody writing rows may see that third.
- Set the number of words per group, do not draw in proportion to the text: only one or two words
  in a hundred are wrong, so a proportional third would hold 10–20 errors, too few to show a
  halving. Give each group a floor and the rest by its size and expected error share, and weight
  the result back to the library. The set-aside third should hold at least 100 wrong words.

### 2. Correct the known cases

- *Pas* → «pass» and *saa pas* → «såpass», except in French and drills.
- *Slip* → «slipp»; *luk* → «lukk», except *Luk* as a Bible reference; *tæl* → «tell».
- Recheck the 229 out-of-date rejections in context. Make the ingest step retest every
  rejection whenever the bank changes.

Write a failing test first for each rule, including the exceptions.

### 3. Re-audit keep rows without a reason

Run the existing auditor and verifier process on the 25,061 bokmål forms and the 6,515
equivalent nynorsk forms, most frequent first. Show up to eight contexts from different books
and the candidates from the rules and `tools/compounds.py`. The verdict is a fix, a context
rule, or a keep with a reason. Stop when two consecutive packets correct fewer than 2% of
their occurrences; report what remains.

### 4. Ask about words that depend on the sentence

Add a doubt kind, `kept`, for an unchanged word with at least one plausible modern form.
Offer the printed form and the candidates to the decision model. *Tør* («dare» or «dry»),
*led* («suffered» or «link»), *ban*, *leg* and *dug* belong here.

Judge meaning and form separately, with the same limits as the round: choose the lowest threshold
at which at most 1 in 1,000 applied answers changes the meaning and at most 1 in 100 has a wrong
form. A single limit of 99.5% correct would allow five times the round's meaning errors. The
sample from stage 1 is too small to show 1 in 1,000, so review 3,000 applied answers for this.
Store the answers in `decisions/`, so that rebuilding needs no model calls.

### 5. Separate *-ede* verbs from adjectives

«Han lovede» needs a modern past tense, while «de lukkede øyne» is right as it stands. Extend the
grammar step with subject and object evidence, and send the remainder to stage 4. *Lovede*
needs its own question, because it can mean «lovte» (promised) or «lovet» (praised).

### 6. Fill the word-bank gaps

Generate comparatives and superlatives from adjectives in the bank. Accept a compound only
when both parts and the joining letter are valid and stage 3 has approved it. Keep generated
forms in a separate file, so they can be told apart from Norsk ordbank.

## Finished when

- In the set-aside sample, the estimated number of wrongly unchanged words is at least halved.
- In a blind review of 3,000 new changes, at most 3 change the meaning and at most 1% have a
  wrong form.
- `gold.py` shows no guarded count worse than on 15 December, with and without stored decisions.
  Without them, every count matched the stored baseline. With them, the tool already reports
  "worse than the baseline", because that baseline was made without decisions: approved words
  altered are 243 against 198, and bad words altered 13 against 12, while approved words lost
  fall from 1,006 to 886 and open misses from 567 to 498. Stage 1 must therefore store a second
  baseline, made with decisions.
- `tools/sample_external.py` shows fewer misses on unseen books and no more meaning errors.
- The README and `evaluation.md` report both error types, with the commit they apply to.

If the meaning-error limit is exceeded, withdraw the stage that caused it. Do not raise the limit.

## Cost, order and release

Stages 1 and 2 come first and can ship alone. Stage 3 gives the largest gain. Stages 4–6 can
run in parallel after stage 3 has settled which forms need context.

The decision model is cheap: the existing tool prices its 179,390 current questions at $4.65.
Cap stage 4 at $10. The audit in stage 3 is the main cost; price it from the first three
packets before running the rest.

Compare the whole library before and after, and read every change that occurs 20 times or
more. Rebuilding the e-books and updating Læreplanatlas is a separate step that needs
Stian's approval.

## Not in this round

Replacing old words with modern synonyms, changing syntax, OCR correction, and new work on
noun capitals. Report capitals found along the way, but do not fix them here.

## Evidence

Scripts, samples and the full replay are in `out/eval/unchanged-20261215/` in the primary
checkout (not in git). `sample-71-books.txt` holds the judged samples; the individual
judgements were not saved, which is another reason to repeat the review in stage 1.
