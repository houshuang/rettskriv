import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv.archaism import Archaism  # noqa: E402
from rettskriv import decisions  # noqa: E402
from rettskriv.bank import Bank  # noqa: E402
from tools import gold, ingest, kept_decide  # noqa: E402


class Gold(unittest.TestCase):
    def test_missing_books_are_named(self):
        with tempfile.TemporaryDirectory() as empty:
            result = subprocess.run([sys.executable, "tools/gold.py"], cwd=ROOT, capture_output=True, text=True,
                                    env={**os.environ, "RETTSKRIV_CORPUS": empty})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("holst-rogstad-abc-1893", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_each_way_of_building_has_its_own_baseline(self):
        self.assertEqual(gold.baseline_file(False, False), gold.BASELINE)
        self.assertEqual(gold.baseline_file(True, True), gold.BASELINE_BUILT)
        self.assertIsNone(gold.baseline_file(True, False))


class Ingest(unittest.TestCase):
    def test_a_verified_target_may_be_rare(self):
        bank, archaism = Bank("nob"), Archaism("nob")
        for word in ("kristelige", "sedvanligvis", "odelstinget"):
            self.assertFalse(ingest.modern(bank, archaism, word), word)
            self.assertTrue(ingest.modern(bank, archaism, word, rare=True), word)
        self.assertFalse(ingest.modern(bank, archaism, "christelige", rare=True))

    def test_a_sentence_verdict_keeps_the_form_and_records_its_readings(self):
        self.assertEqual(ingest.keep_note("sentence", "vet | vite", "verb"), "sentence: vet | vite verb")
        self.assertEqual(ingest.keep_note("keep", "", "name"), "keep: name")

    def test_rows_for_curated_forms_are_held_for_review_not_dropped(self):
        rows = [("vide", "vet", "", "", "a"), ("gut", "gutt", "", "", "a")]
        kept, held = ingest.split_curated(rows, {"vide"})
        self.assertEqual([r[0] for r in kept], ["gut"])
        self.assertEqual([r[0] for r in held], ["vide"])

    def test_a_target_may_be_a_prefixed_word_or_a_compound_of_several(self):
        bank, archaism = ingest.Bank("nob"), ingest.Archaism("nob")
        for word in ("avvisker", "utslukkes", "utsprenges", "stiftsoverrettsassessor", "skolekommisjonens"):
            self.assertTrue(ingest.modern(bank, archaism, word, rare=True), word)
        for word in ("måskje", "avgudisk"):
            self.assertFalse(ingest.modern(bank, archaism, word, rare=True), word)

    def test_held_rows_are_kept_per_round_outside_the_packet_folder(self):
        path = ingest.held_path("nob", 7)
        self.assertNotEqual(path.parent, ingest.AUDIT)  # packets() reads every .tsv in AUDIT
        self.assertNotEqual(path, ingest.held_path("nob", 6))

    def test_no_row_rejects_a_target_the_bank_has(self):
        for lang in ingest.FOLDER:
            self.assertEqual(ingest.stale_rejections(lang), [], lang)


class SentenceReadings(unittest.TestCase):
    def test_readings_are_split_with_their_glosses(self):
        self.assertEqual(kept_decide.parse_readings(
            "sentence: talte (preteritum av tale) | telte (preteritum av telle) «Blant Sine talte» betyr telte."),
            {"talte": "preteritum av tale", "telte": "preteritum av telle"})
        self.assertEqual(kept_decide.parse_readings("sentence: sund (farvann (smalt)) | sund (stedsnavn) | sunn"),
                         {"sund": "farvann (smalt); stedsnavn", "sunn": ""})
        self.assertEqual(kept_decide.parse_readings("sentence: gylne eller gyllene (flertall) | gyllen (entall)"),
                         {"gyllen": "entall"})  # two forms in one reading are no answer

    def test_a_reviewer_rejects_an_answer_by_meaning_or_together(self):
        self.assertTrue(kept_decide.rejected(["meaning", "ok"]))
        self.assertTrue(kept_decide.rejected(["form", "form"]))
        self.assertFalse(kept_decide.rejected(["form", "ok"]))
        self.assertFalse(kept_decide.rejected(["case", "unsure"]))
        # Bokmålsordboka has engang only in «ikke engang» and «nå engang»
        self.assertFalse(kept_decide.rejected(["ok", "meaning"], "en gang"))
        self.assertTrue(kept_decide.rejected(["meaning", "meaning"], "en gang"))

    def test_a_keep_never_blocks_a_grammar_rule(self):
        from rettskriv import decisions
        from rettskriv.engine import Engine
        from tools import ingest
        engine = Engine("nob")
        for form in ("forenede", "huggede", "kroppens", "gjenstandens"):
            self.assertTrue(ingest.rule_decides(engine, form), form)
        for form in ("kasus", "mars", "vakker"):
            self.assertFalse(ingest.rule_decides(engine, form), form)
        self.assertIn("smuk", decisions.UNDECIDED["nob"])  # core.csv settles it

    def test_two_forms_of_one_verb_need_the_higher_limit(self):
        self.assertEqual(kept_decide.kind("elske", {"elske": "", "elsker": ""}), "verb")
        self.assertEqual(kept_decide.kind("bede", {"be": "", "ber": ""}), "verb")
        self.assertEqual(kept_decide.kind("skjød", {"skjøt": "", "skjød": ""}), "word")

    def test_stored_answers_apply_from_the_limit_of_their_kind(self):
        def row(at, form, choice, kind, p):
            return {"piece": "1", "path": "title", "hash": "h", "at": at, "from": form, "to": form, "kind": kind, "choice": choice, "p": p}
        rows = [row(0, "skjød", "skjøt", "kept-word", 0.75), row(9, "elske", "elsker", "kept-verb", 0.85),
                row(20, "lidt", "litt", "kept-word", 0.8), row(30, "lidt", "litt", "reading", 0.99),
                row(40, "Anden", "annen", "kept-word", 0.99), row(50, "tør", "tør", "kept-word", 0.99),
                {**row(60, "lydt", "lytt", "kept-word", 0.99), "review": "rejected"}]
        with tempfile.TemporaryDirectory() as folder:
            path = decisions.path_for("nob", "book", Path(folder))
            path.parent.mkdir()
            path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            found = decisions.load("nob", "book", Path(folder))
        self.assertEqual({at: a[2] for at, a in found["1", "title", "h"].items()}, {0: "skjøt", 20: "litt"})


if __name__ == "__main__":
    unittest.main()
