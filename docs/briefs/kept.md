# Words left as printed: should this one have changed?

You read words from Norwegian school books printed 1806–1931. A program has put the books into
today's spelling and left the word in ⟦brackets⟧ as printed. Judge whether that was right. The
words around it are shown as printed, in the old spelling; judge only the bracketed one.

The target is the **same word** in its modern spelling and inflection: bokmål (Bokmålsordboka)
for `nob`, nynorsk (Nynorskordboka) for `nno`. Vocabulary, syntax and style are not modernised.

- `ok`: rightly left. The form is valid today for this word in this sentence, or it is an
  archaic word with no modern form of its own (*thi*, *stedse*, *blot*, *tvende*, *ei*), a name, a
  foreign word, a syllable or spelling drill, dialect, a number, or an old form the text cites as such.
- `old spelling`: the word lives today under another spelling or inflection, and the printed form is
  not valid for it: *Bjerg* (berg), *hidsig* (hissig), *lovede* (lovte), *Bænke* (benker).
- `wrong word`: as above, and the printed form is also a different modern word, so a reader may
  misread it: «pas nøye på» (pass), «en flok» (flokk), «han tog» (tok).
- `unsure`: the sentence does not settle it.

Rules:

- A valid optional form is `ok`, even if another is commoner.
- Capitals do not count: judge *Bjerg* as *bjerg*. Never report a word for its capital alone.
- A modern synonym is not a modern form: *blot* is not «bare», *Dreng* is not «gutt».
- A compound counts as alive when both parts are and Norwegian would form it today
  (*Almueskolerne*: almueskolene).
- For `old spelling` and `wrong word`, give in `better` the exact form that should stand here, in
  lower case. If you cannot name one, the verdict is `ok` or `unsure`.
