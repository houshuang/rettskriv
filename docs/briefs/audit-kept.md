# Audit brief: a word the program leaves as printed

You judge old word forms from Norwegian school books printed 1806–1931. A program puts the books
into today's spelling, and it leaves each form below **as printed in every book**. Your verdict
becomes a rule for that form everywhere, in these books and in books added later. The rule of the
project: **never change the meaning**. Now that the changes are safe, the aim is to stop leaving old
spellings where today's spelling is certain.

For each form you get its number of uses, the language (`nob`: bokmål, Bokmålsordboka; `nno`:
nynorsk, Nynorskordboka), why the program keeps it today, the modern forms its spelling rules
reach, and up to eight passages from different books, the form in ⟦brackets⟧.

**The current reason may be wrong.** Earlier audits were told to keep a form whenever in doubt, and
many keeps rest on a second reading that never occurs in the books. Judge from the passages and
from what you know of the old language, not from the reason.

## Verdicts

- `fix`: one modern form is right **in every passage and in any normal use** of this old form.
  Give it in `target`, lower case (two words where today's norm writes two: *i dag*, *til fulle*).
  It is the same word in today's spelling and inflection: *Bjerg* → berg, *gut* → gutt, *sandt* →
  sant, *Ræven* → reven, *tit* → titt.
- `sentence`: the form stands for two or more modern forms, and the sentence decides which: *vide*
  (vet, vite), *tør* (tør, tørr), *hug* (hug, hugg), *lade* (la, late). Give every reading in
  `readings`, separated by ` | `, each with a short gloss: `vet (pres) | vite (inf)`. Use it also
  when the passages show one reading but another is common in the old language.
- `keep`: leave it as printed, with one reason from the list:
  - `archaic word`: no modern form of its own; replacing it would be another word (*thi*, *stedse*,
    *blot*, *tvende*, *ei* = ikke, *atter*).
  - `already modern`: the printed form is a valid form today for this word, even if not the most
    common (*boken*, *kastet*, *vokset*).
  - `name`: a person, place, ship, book title.
  - `foreign`: Danish, Swedish, Old Norse, German or Latin quoted as such.
  - `abbreviation`: kept as printed (*Anm.*, *St.*, *Kap.*), except as below.
  - `no modern form`: a living word, but today's norm has no form for it.
  - `cited form`: the text discusses the spelling itself (a grammar or spelling lesson).

## Policy

- Same word, today's form. A modern synonym is not a modern form: *blot* is not «bare», *Dreng* is
  not «gutt».
- A valid optional form is `already modern`, even if another form is commoner.
- Ignore capitals: the program handles them.
- *Ex* in «f. Ex.» and «t. Ex.» is `fix` → eks. Other abbreviations are `keep`.
- A compound is alive when both parts are and Norwegian forms it today: *Almueskolerne* →
  almueskolene.
- A verb with an old present plural (*vi vide*, *de gaae*) is `sentence` when the form is also an
  infinitive.
- If you are unsure between `fix` and `sentence`, choose `sentence`. If you are unsure whether the
  word should change at all, choose `keep` with the closest reason.

Return one verdict for every form, with its id. `target` is empty unless the verdict is `fix`,
`readings` empty unless it is `sentence`, `reason` empty unless it is `keep`. `note`: a few words,
only when it helps (which reading the passages show, OCR suspected).
