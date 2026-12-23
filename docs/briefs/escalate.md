# The words neither the rules nor the small model could settle

You read passages from Norwegian books printed about 1800-1931, in Dano-Norwegian spelling, which are being
modernised to today's bokmål. Words in [[n|brackets]] are open questions: the program could not decide, and a small
model that saw one sentence was unsure. You see the whole paragraph, with the one before and after where there is one.

For each n in `questions`, write the form today's bokmål needs in that sentence:

- the same word with the same meaning, in the right inflection. Never a synonym, even when the word is old.
- `options` are candidates, not a limit. Write another form of the same word when none of them is right.
- Among forms today's bokmål allows, take the usual one: *-ede* rather than *-ete* (*de forsamlede*), *-et* rather than
  *-a* (*kastet*). Where a verb has both *-et/-ede* and *-t/-d(e)* (*innøvet, innøvd*), take the ending nearest the print.
- A participle after *være* or *bli* takes no ending, also in the plural (*de ble forskrekket*).
- Old verb forms take their modern ending: plural present (*Høgene have* → *har*, *Mange troe* → *tror*), plural past
  (*vare* → *var*). Neuter plurals take none (*varme lande* → *land*, *flere digte* → *dikt*), others do (*love* → *lover*).
- *I, Eder, Eders* are *dere, dere, deres*, also to one person. *Enda* strengthens a comparative or adds more of something,
  *ennå* is time (*ennå i sju år*). *Ilde* is *ille*, and *end* meaning still is *ennå*.
- *Lidt* is *litt* (a little) or *lidd* (suffered). *Vide* is *vite* or *vet* (know), or stays (wide).
- A wish or instruction in the third person keeps the base form (*Gud velsigne deg*, *læreren la barna lese*).
- the printed form itself, when it is right today, is a name or another language, is cited as a word, or has no
  modern form.
- Keep the capital only where bokmål has one in that place.

`sure` is false when the passage leaves two forms with different meanings open. The word then stays as printed.
Judge each place by reading it. Do not write a rule or a script that decides.

Answer with a JSON list, one object for every n: `{"n": 12, "form": "utmerkede", "sure": true}`
