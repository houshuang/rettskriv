# Analysis and plan: old spellings that Rettskriv leaves unchanged

16 December 2026. Written for an agent that has not seen the earlier work and is asked to evaluate the plan.
It refines stages 3–6 of [`spec-unchanged-words.md`](spec-unchanged-words.md). Where the two differ, this
document is the newer proposal. **Nothing here is approved.**

Labels: **[measured]** was counted or judged on the data, **[estimate]** is calculated from measurements,
**[assumption]** has not been tested.

## 1. Decision requested

Approve a first audit wave of 987 frequent bokmål forms, with the go/no-go rules in section 6. Later waves
and the sentence-level work depend on what it shows. It needs no paid API and publishes nothing.

## Revisions after the review (21 December 2026)

An independent review (16 December) approved the plan with changes. Its figures were checked and hold.
These revisions replace the matching parts of sections 6 and 7:

- **Curated forms.** 128–158 wave-1 forms sit in `core.csv`, `homograph.csv` or `context.csv`, which win
  over `audit.csv`. `tools/ingest.py` used to drop their rows silently. It now lists them in
  `out/audit/curated-<lang>.tsv`, so those files can be edited by hand, with tests.
- **Verdicts.** The new brief ([`briefs/audit-kept.md`](briefs/audit-kept.md)) has `fix`, `sentence`
  (with readings) and `keep` with a reason from a fixed list. Ingest records `sentence` as a keep row
  carrying its readings, ready for the decision model.
- **Abbreviations.** *Ex* in «f. Ex.» and «t. Ex.» becomes «eks»; other abbreviations stay as printed.
- **Step 0.** Test the whole chain (Codex audits, Opus verifies in
  [`briefs/verify-kept.md`](briefs/verify-kept.md)) with `tools/kept_audit.py calibrate`: 27 forms
  known wrong, 99 known right and 15 with two readings of the size the wave handles.
  - "Found" means a verified fix with the expected target, or `sentence` with that target among its
    readings.
  - Any verified fix of a known-right or two-reading form is examined before going on.
  - The test is in-sample: both models also judged the open sample.
- **Meaning check.** In blind checks of changed words, a meaning flag from either reviewer is
  examined. The acceptance check is a fresh 3,000 changes drawn after the corrections. With a limit of 3,
  a wave with a true rate of 0.10% fails about 35% of the time, and one at 0.17% passes about 25%.
- **Wave 2 and sentence-dependent forms.** Draw a new unchanged-word sample after wave 1, because the
  rule writers have seen the open one, and decide wave 2 on its gain per group. Pilot the
  sentence-dependent forms right after wave 1. Take forms used 10–19 times before those used 5–9.
- **Context rules** must be general, not fitted to one occurrence. The *anseet* rule is one to widen.
- **Wave 1 size.** Counted by total uses across groups, wave 1 has 1,203 forms, not 987.

## 2. Background

Rettskriv turns the spelling of old Norwegian school books into modern bokmål or nynorsk. It is
deterministic: a lexicon, spelling rules, a bank of modern words, and stored answers from a decision model.
Læreplanatlas shows the result as a reading switch on 73 books: 2.82 million bokmål words and 0.30 million
nynorsk. About 1.02 million of them are changed. [measured]

The owner's governing rule is **never change the meaning**. Leaving a word as printed is always allowed.
Earlier rounds optimised for that, and the last full review found 14 meaning errors in 17,232 changes
(0.081%). [measured] They did not check the unchanged words systematically, so lines such as «gut», «ræven»
and «sandt» remain.

## 3. What is known

### Size of the problem

Codex and Opus independently judged 3,000 unchanged words, drawn by group and weighted back to the library.
A word counts as wrong when both say so. Two thirds form the open sample. One third is set aside, and nobody
who writes lexicon rows may read it.

- Before the fixes of stage 2, about 62,000 bokmål words (2.2%) were wrong in the open sample and 59,900
  in the set-aside sample. After them: 60,800 and 58,000. [estimate]
- A bootstrap of the open sample gives 55,000–70,000. `tools/kept.py` prints a wider ±16,000, because it
  adds uncertainty for large groups in which no error was seen.
- The figure depends on the reviewers: Opus alone gives 67,000 and Codex alone 86,000.
- Nynorsk is about 1.8%, but from only 52 wrong words. This plan does not rely on that figure.

### Where the wrong words are

| Why the word was kept (bokmål, before stage 2) | Wrong in open sample | Estimated wrong words | Share |
|---|---:|---:|---:|
| Keep row, form not in the word bank | 122 of 467 | 21,900 | 35% |
| Keep row with a recorded reason | 48 of 113 | 15,800 | 25% |
| Keep row, modern word that the rules can respell | 74 of 200 | 6,700 | 11% |
| No decision was reached | 34 of 133 | 6,600 | 11% |
| Keep row, modern word | 8 of 153 | 4,500 | 7% |
| Modern word the rules can respell, no row | 12 of 180 | 2,500 | 4% |
| Other groups | 66 of 486 | 4,100 | 7% |

A keep row is a lexicon row that fixes a form as printed in every sentence.

### Why they were kept

The original audit brief says "When in doubt, keep", shows at most three passages, and turns every
"depends on context" verdict into a keep. The result is 30,554 keep rows out of 57,757 audited bokmål
forms. **Running the same brief again would probably reproduce the same keeps.** [assumption, but the main
design constraint]

### How far an audit of keep rows can reach

Forms in the first three groups, by number of uses in the library:

| Forms used at least | Forms | Passages, up to 8 per form | Share of all wrong bokmål words |
|---:|---:|---:|---:|
| 50 times | 390 | 3,120 | 30% |
| 20 times | 987 | 7,896 | 41% |
| 10 times | 2,071 | 16,568 | 50% |
| 5 times | 4,332 | 30,988 | 59% (95% interval 52–65%) |
| 1 time | 25,460 | 64,952 | 71% |

These shares are ceilings, not expected gains. If half of all wrong words are to go, an audit of forms used
5+ times must fix 85% of what it covers. No wave can reach that goal if many forms depend on the sentence.

### Can the fixes be expressed?

- The present ingest step accepts the reviewers' proposed form for 93% of the wrong words among the forms
  used 5+ times. Gaps in the word bank are therefore a small problem. [measured]
- The spelling rules generate the right form for only 46% of all wrong words. The auditor must be able to
  write a form of its own; choosing from generated candidates would miss half. [measured]
- Forms such as *vide* (vet/vite), *bede* (be/ber), *lede* (lete/lede) and *tør* (tør/tørr) depend on the
  sentence. Of 17 covered forms sampled three or more times, 9 were right in some places and wrong in
  others. Those are the commonest forms, so this does not give the share for the rest. **The share of
  sentence-dependent forms is the main unknown.**

### What stage 2 taught

Stage 2 changed 1,726 words. Both reviewers had approved most of the forms beforehand in up to 24 passages.
A blind check of every changed word still found three meaning errors (0.17%), all from a second reading of
a common form: *hænde* as "hand" and *anseet* as "considering". Approving a form does not replace checking
its output.

## 4. Options

| Option | Can reach at most | Main advantage | Main drawback |
|---|---|---|---|
| A. Stop here | 2% fixed | No new risk | About 60,000 old spellings remain |
| B. Audit forms used 20+ times | 41% | 987 forms; quick answer to the main unknown | Cannot halve the errors alone |
| C. Audit forms used 5+ times | 59% | Most of the reachable gain | Four times the forms for 18 points more |
| D. Audit every keep row in the three groups | 71% | Most complete for new books | 21,000 rare forms for 12 points more |
| E. Ask the decision model about every kept word | Not measured | Uses the sentence, so it handles two readings | Needs candidates, which the rules lack for half; answers apply only to these texts |
| F. Let a model rewrite whole passages | Not measured | Could also fix grammar | Breaks the deterministic, word-by-word design; changes are hard to check |

**Recommendation: B, then C if B passes its checks, with E only for the forms the audit marks as
sentence-dependent.** D can wait until new books show a need. F should be rejected.

## 5. Trade-offs

**Lexicon rows or stored answers.** A row helps every future book but must be right in every sentence. A
stored answer fits one sentence but is lost when the text or the engine changes: the latest build already
reports that only 9,678 of 11,516 stored answers (84%) still apply. Use rows for single readings and simple
context rules, and stored answers for the rest.

**More corrections or fewer meaning errors.** At 0.1% meaning errors, 30,000 new changes add about 30 wrong
words; at the stage 2 rate of 0.17%, about 50. The existing million changes contain roughly 800 at the last
measured rate. [estimate] The relative cost is low, but a changed meaning is worse than an old spelling, so
the limit applies to the new changes alone.

**Checking samples or everything.** For wave 1, judging every changed word is feasible: the Opus pass over
stage 2's 1,726 words took three minutes and cost the equivalent of $6.57. The same check on 25,000 words
would be about $95. [estimate] For large waves, check all places of forms with a known second reading and a
random sample of the rest.

**Which model does what.** Codex used 6% of its current limit on 16 December and Claude 63%, so Codex should
audit and Opus verify. Both have also judged the measuring sample, so errors they share will not show. A
third model family on 200 of the open words would test this cheaply.

**Waiting or shipping now.** Merging stages 1 and 2 now makes the tools available but brings almost no
visible gain. Waiting gives one combined review and one rebuild of the e-books. Recommendation: wait for
wave 1, not for the whole plan.

## 6. Plan

### Step 0. Prepare

- Write a new audit brief. Replace "when in doubt, keep" with four verdicts: one target everywhere; a
  context rule; depends on the sentence, with its readings; keep, with a reason from a fixed list.
- Show eight passages from different books and, where there is one, the current reason. State that the
  reason may be wrong.
- Test it on 60 forms: 30 known wrong from the open sample and 30 known right. Continue only if it finds at
  least 24 of the first and proposes to change at most 1 of the second.

### Step 1. Wave 1: 987 forms used 20+ times

1. Codex audits. Opus verifies every proposed change without seeing Codex's reason. Disagreement means keep.
2. Every context rule gets a failing test first, with an example of each reading.
3. Replay the library. Both reviewers judge every changed word blind if there are at most 5,000. Otherwise
   they judge all places of forms with a known second reading and a random 3,000 of the others.
4. Correct what they find, then judge a fresh sample of 1,000 changes. Stage 2 skipped this repeat.

Report the share of forms with one target, a context rule, dependence on the sentence, or a true keep.

### Step 2. Decide about wave 2: 3,345 forms used 5–19 times

| Result of wave 1 | Action |
|---|---|
| At least 60% of covered wrong words fixed, meaning errors within the limit | Run wave 2 the same way |
| Fewer fixed, mainly because of sentence dependence | Do step 3 before wave 2 |
| Fewer fixed, mainly because the models disagree | Revise the brief once and repeat 100 forms; stop if unchanged |
| Meaning errors above the limit after correction | Withdraw the wave's rows and stop |

### Step 3. Sentence-dependent forms

- Offer the decision model the printed form and the readings recorded by the audit.
- Choose the confidence threshold on one set of answers and test it on another.
- First refresh or discard the 16% of stored answers that no longer apply, so old and new losses are not mixed.
- Keep the spec's cap of $10. The first pilot must confirm the price.

### Step 4. Later and separate

*-ede* verbs, missing comparatives in the word bank, forms used fewer than five times, and nynorsk. Draw a
larger nynorsk sample before planning work on it.

## 7. Acceptance

- **Gain.** At least half of the words judged wrong in the set-aside sample before stage 2 are corrected. Count how many of the
  same sampled words are now right, instead of comparing two library totals. That gives a margin of about
  ±10 points [estimate], so report the interval, not only pass or fail.
- **Meaning.** At most 3 meaning errors in 3,000 new changes. Three in 3,000 is an observed 0.10%, but the
  true rate could still be 0.29% (95% interval). Proving a true rate below 0.10% would need about 3,000
  changes with no error, or far more with a few. State this in the report.
- **Form.** At most 1% wrong inflection or invalid spelling.
- **Regression.** `tools/gold.py` is no worse than either stored baseline, and all tests pass.
- **Set-aside sample.** Read its totals once after wave 1 and once at the end. It has been read twice, as
  totals only.

Rebuilding the e-books, updating Læreplanatlas, merging and pushing each need the owner's approval.

## 8. Cost and time

| Work | Passages | API-equivalent cost of one Opus pass | Basis |
|---|---:|---:|---|
| Wave 1 | 7,896 | $21–30 | $2.70–3.80 per 1,000 judgements in stages 1 and 2 |
| Wave 2 | 23,092 | $62–88 | Same |
| Blind check of 5,000 changes | 5,000 | $19 | $3.80 per 1,000 |

The work would run on subscriptions, so this is a measure of use, not an invoice. These are upper figures
for the audit: one verdict per form needs less output than one per passage. Codex has no price in the
ledger. At the measured speed (1,726 judgements in three minutes with five workers), an Opus pass takes about
15 minutes for wave 1 and 40 for wave 2. Codex has not been timed cleanly, because the laptop slept during
its run. Writing and testing context rules takes longer than the model calls and has not been estimated.

## 9. Risks

| Risk | Sign | Response |
|---|---|---|
| The new brief makes auditors too eager | Known-right forms change in step 0 | Stop before wave 1 |
| Both models share a mistake | A third model disagrees systematically on the 200 words | Settle that word class against the word bank and dictionary |
| A row suits these books but not new ones | More errors on books outside the library | Run `tools/sample_external.py` before merging |
| Danish, Old Norse or quoted spelling is modernised | Changes inside labelled foreign or cited text | Respect the stored labels; add a test for each case |
| Laptop sleep interrupts a run | The run log shows restarts | Use `sleepsafe.py`; completed packets are cached |

## 10. Questions for the evaluator

1. Is requiring agreement between two models the right definition of "wrong", given that Codex alone gives
   86,000 and the two together 62,000?
2. Is the test in step 0 strict enough to show that the new brief avoids the old bias towards keeping?
3. Is 60% a sensible threshold for wave 2, when the overall goal needs about 85% of what 5+ covers or a
   contribution from step 3?
4. Should sentence-dependent forms come before wave 2 in any case, since the commonest forms seem to be the
   ambiguous ones?
5. Is "at most 3 in 3,000" acceptable when it cannot show a true rate below 0.10%?
6. Is there a simpler route to most of the gain, for example only the 390 forms used 50+ times?

Give a verdict (approve, approve with changes, or reject), the changes that must be made first, and any
figure you could not reproduce.

## Wave 1 results (21 December 2026)

- **Step 0 passed:** 23 of 27 known-wrong forms found (10 as sentence-dependent), 0 of 99 known-right
  forms changed, 0 of 15 two-reading forms given one target.
- **Audit:** 1,203 forms (158 curated). 156 fixes verified by Opus, 42 refused, 265 sentence-dependent, the
  rest kept with a reason. Curated keeps overturned: *løn, skudt, saaes, lee*.
- **Blind check of every change** (12,477 words, both reviewers): the faults were «f. Ex.» capitalised,
  syllable-split words, forms cited beside their modern ones, other readings (bird calls, the spitz dog,
  «paa bleg») and shifted meanings (*vistnok, adskillige, adspredte*, now kept). After the fixes, 8 of 11,177
  judged changes are meaning errors to both reviewers (0.07%; Wilson 95% upper bound about 0.14%), all forms
  cited in grammar lessons. Keeping mid-confidence example blocks as printed would fix six of them but loses
  200 correct gold changes, so they stay.
- *gives → gis* (Codex alone) and *gavner → gagner* (Opus alone) stay: «det gis» keeps the meaning, and
  *gavne* is not in Norsk ordbank.

## Measured gain after wave 1 (21 December 2026)

Rescoring the first sample against the current engine (`kept.py report --name k1 --part held|open --now`;
the same words, so the before/after difference is paired):

| Part | Wrong bokmål words before | Now | Change |
|---|---:|---:|---:|
| Held (never read by rule writers) | 59,900 (192 in the sample) | 47,800 (133) | −20% |
| Open | 60,800 | 52,600 | −13% |

Stages 1–2 and wave 1 together removed about 16% of the wrong words, about a third of the way to halving
them. Where the 270 wrong words still left in the open part sit:

| Where | Share | What would reach them |
|---|---:|---|
| Forms used 20+ times, depending on the sentence (*tør, bede, brand, sagen*) | 14% | Step 3, the decision model |
| Forms used 20+ times in curated files, rows held in `out/audit/curated-nob.tsv` (*vide, lade, giver, høist, skreg*) | 10% | Review of the held rows; most also depend on the sentence |
| Forms used 20+ times that wave 1 kept with a reason (*een, gandske, heraf*) | 9% | Partly reviewer disagreement; no action yet |
| Other forms used 20+ times: homographs of modern words (*brud, mat, kald, vagt*), *-ede* verbs, context rows (*Dage, Lande*) | 13% | Step 3 and step 4 |
| Forms used 10–19 times | 11% | Wave 2a |
| Forms used 5–9 times | 11% | Wave 2b |
| Forms used 1–4 times | 32% | Not planned before |

The rare forms are mostly compounds and derivations with a regular modern spelling (*verdensrum,
følgeskab, opløstes, sagkyndiges, guldtavel*). Nearly all carry a bare `keep:` row from audit rounds 1–5,
written under the old instructions that leaned towards keeping. Bare keep rows from those rounds: about
20,700 forms used 1–4 times (about 32,000 words), 2,450 used 5–9 times and 1,350 used 10–19 times.
Re-auditing them with the new instructions reaches the tail that waves by frequency do not.

## Re-audit of old keep rows (21–22 December 2026)

The 24,774 forms that rounds 1–5 kept with no reason were read again under the new brief (rounds 7 and 8:
`kept_audit.py forms --bare`). The pilot of 1,339 forms found 58 of 72 known-wrong forms and changed no
known-right form for the worse. The word-bank check on targets now accepts compounds of up to three
parts after an optional prefix (*avvisker, skolekommisjonens*); it still refuses invented forms (*måskje*).

| Round | Forms read | Forms changed | Words changed | Meaning errors to both reviewers after fixes |
|---|---:|---:|---:|---:|
| 7 (pilot and forms used 5+ times) | 5,732 | 709 | 5,649 | 3 |
| 8 (forms used 1–4 times) | 19,042 | 4,097 | 6,394 | 7 before fixes, all fixed |

About 1,250 forms depend on the sentence across waves 1, 7 and 8; they wait for step 3.

**Gain so far** (`kept.py report --name k1 --now`): wrong bokmål words fell from 59,900 to 36,900 on the held
part (−38%) and from 60,800 to 45,200 on the open part (−26%), about −30% overall. Halving needs about
12,000 more. The largest group left is "keep row with a reason" (37% of its sampled words wrong), mostly
forms that depend on the sentence, so step 3 is next.

## Step 3: words that depend on the sentence (22 December 2026)

`tools/kept_decide.py` asks the decision model about every word left as printed whose audit row lists
readings: 35,782 words of 1,051 forms. All calls together cost $1.85. The answers are in `decisions/`, so a
build needs no model.

- **Pilot** (1,600 random words, both reviewers blind, the books split in two halves). The first question got
  3.0% wrong at 0.8 on the test half. Nearly all errors were the infinitive against the old plural present
  (*å elske, vi elske*). A question that asks for the verb's subject first, with a limit of 0.9 for forms of one
  verb and 0.7 for other words, was fixed on one half. On the other, 270 of 276 changes were right to both
  reviewers and 3 wrong to both.
- **Review of every change.** On 3,000 further changes both reviewers rejected 41 (1.4%), above the limits in
  section 7. So every change was judged, and 433 answers were rejected: one reviewer called it a change of
  meaning, both found it wrong, or the gold set wants the printed form. 12,477 changes apply.
- **Repeat check** of 1,000 applied changes, reshuffled: no meaning error to both reviewers, one wrong
  form. The reviewers are the same two models, so errors they share do not show. Opus alone flagged *engang → en
  gang* ten times; Bokmålsordboka has *engang* only in «ikke engang» and «nå engang», so the change stands.
- **Left as printed:** *anden* («den ene … den anden» needs *andre*).
- **Gold.** 22 expected values follow this change (*løbet: løpt, Ager: åker, Bod: bot, lovede: lovet*); both reviewers approved
  each blind. The plain run, which has no stored answers, still gives *bod* in four of them, so its `ok altered` baseline rises by 4. The built
  run's `bad left:case` rises by 1 for *høist → høyst*, which both reviewers approved.

| Part (`kept.py report --name k1 --now`) | At the start | After the re-audit | After step 3 | Change |
|---|---:|---:|---:|---:|
| Held | 59,900 | 36,900 | 32,000 | −47% |
| Open | 60,800 | 45,200 | 35,700 | −41% |

Weighted together that is about −43%: halving needs about 4,000 more words. The interval is wide. The held part has now been read
once more than planned, as totals only.

## The last part: rare forms never audited (22 December 2026)

Audit round 9 read the 11,715 forms with no decision or with a target the word bank had refused, nearly all used
once or twice. Codex proposed 6,107 changes and Opus checked each. The 8,264 older questions whose stored answer
no longer matched the engine were asked again ($0.20; two got no answer).

- **Effect.** 5,497 more words are modernised than on main; 4 go back to their printed form.
- **Review.** Both reviewers judged 5,423 changed words blind (the other changes were *en gang*, judged in step 3): 5,178 were right
  to both, 35 (0.6%) wrong to both, 6 of those on the meaning. The rows and answers behind these and the other
  objections that held were corrected or set to keep. The 169 words that changed again were judged blind too: none wrong to both.
- ***ulne*** stands although both reviewers wanted *ullne*: only *ulne* is in the word bank.
- ***omkuld: om kull*** follows Bokmålsordboka, which does not list *omkull*.
- ***en gang*** now falls only when both reviewers object, which brought back 133 words (see step 3).
- **Rules.** `ingest.py` writes no keep row for a form the grammar decides (*huggede, kroppens*); such rows turned
  about 450 correct words back. *smuk* is no longer asked about. *Vorherre* keeps its capital. A name row is no
  evidence that hyphenated words are syllables (*Let-paa-Taa*).

| Part (`kept.py report --name k1 --now`) | At the start | After step 3 | Now | Change |
|---|---:|---:|---:|---:|
| Held | 59,900 | 32,000 | 27,700 | −54% |
| Open | 60,800 | 35,700 | 29,900 | −51% |

Both parts are now below half. The intervals are wide (±15,800 on the open part, ±29,500 on the held part), and the held part has now been read
twice more than planned, as totals only.

## 11. Reproducing the figures

Work in `/Users/stian/src/rettskriv-unchanged-words`, branch `sh/rettskriv-unchanged-words`. `out/` is not
in Git, so the review files exist only on this machine. **Do not open `out/kept/k1.held.*`.**

```bash
export RETTSKRIV_CORPUS=~/src/skard-state/library-editions/work
python3 tools/kept.py report --name k1 --part open          # before stage 2; add --now for the current engine
python3 out/kept/analyse.py                                 # groups, rules, bootstrap; prints sampled words
python3 out/kept/analyse2.py                                # ambiguity, ingest acceptance, reviewer totals
python3 out/kept/analyse3.py                                # coverage by number of uses
python3 tools/gold.py; python3 tools/gold.py --labels --decisions
python3 -m unittest discover -s tests
```

The blind check of stage 2 is in `out/kept/changed.jsonl`, `changed.codex.json` and `changed.opus.json`. The
briefs are in `docs/briefs/`: `audit.md` (the old audit), `kept.md`, `recheck.md` and `targeted.md`.
