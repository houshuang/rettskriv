import json
import tempfile
import unittest
from pathlib import Path

from rettskriv import decisions
from rettskriv.engine import Engine
from tools import escalate


def question(n, printed, to=None, choices=()):
    return {"n": n, "at": 0, "from": printed, "to": to or printed, "kind": "reading", "choices": list(choices)}


class Escalate(unittest.TestCase):
    def test_only_what_no_answer_settles_is_passed_on(self):
        doubt = {"from": "udmærkede", "to": "udmærkede", "why": "ambiguous"}
        row = {"to": "udmærkede", "kind": "weak-past", "p": 0.6, "choice": "utmerket"}
        self.assertFalse(escalate.settled([row], doubt))
        self.assertTrue(escalate.settled([{**row, "p": 0.8}], doubt))
        self.assertFalse(escalate.settled([{**row, "p": 0.8, "review": "pending"}], doubt))
        self.assertFalse(escalate.settled([{**row, "p": 0.8, "to": "utmerket"}], doubt))
        self.assertTrue(escalate.settled([{**row, "kind": "read", "p": 1.0}], doubt))

    def test_an_unsure_answer_settles_a_word_it_agrees_on(self):
        tags = Engine("nob").bank.tags
        def ask(printed, now, choice, why="grammar"):
            return escalate.settled([{"to": now, "kind": "inflection", "p": 0.5, "choice": choice}],
                                    {"from": printed, "to": now, "why": why}, tags)
        self.assertTrue(ask("kastede", "kastet", "kastet"))
        self.assertTrue(ask("ønskede", "ønsket", "ønskte"))
        self.assertFalse(ask("frygtede", "fryktet", "fryktede"))
        self.assertFalse(ask("ordnede", "ordnede", "ordnede"))
        self.assertTrue(ask("ved", "ved", "ved", "lexicon-keep:core.csv:291"))

    def test_a_word_the_dictionary_lacks_may_take_modern_letters(self):
        engine = Engine("nob")
        self.assertTrue(escalate.usable("gårde", question(1, "gaarde", choices=["gaarde"]), engine))
        self.assertTrue(escalate.usable("skjendte", question(1, "skjændte", choices=["skjændte"]), engine))
        self.assertFalse(escalate.usable("skoge", question(1, "skove", choices=["skove"]), engine))

    def test_the_reader_sees_the_text_with_its_open_words_marked(self):
        text = {"book": "b", "year": 1850, "before": "", "after": "", "text": "en udmærkede Mand",
                "questions": [{**question(7, "udmærkede", choices=["utmerket", "udmærkede"]), "at": 3}]}
        shown = escalate.shown(text)
        self.assertEqual(shown["text"], "en [[7|udmærkede]] Mand")
        self.assertEqual(shown["questions"], [{"n": 7, "printed": "udmærkede", "options": ["utmerket"]}])

    def test_a_long_text_is_cut_between_words(self):
        filler = "ord " * 400
        text = {"book": "b", "year": 1850, "before": "", "after": "", "text": filler + "udmærkede " + filler,
                "questions": [{**question(7, "udmærkede"), "at": len(filler)}]}
        shown = escalate.shown(text)["text"]
        self.assertTrue(shown.startswith("[…] ord ord") and shown.endswith("ord […]"))
        self.assertIn("ord [[7|udmærkede]] ord", shown)
        self.assertLess(len(shown), 1400)

    def test_answers_are_stored_only_when_they_are_modern_words(self):
        texts = [{"book": "b", "piece": "1", "path": "title", "hash": "h",
                  "questions": [question(1, "udmærkede"), question(2, "udmærkede"), question(3, "udmærkede"), question(4, "x")]}]
        answers = {1: {"n": 1, "form": "utmerkede", "sure": True}, 2: {"n": 2, "form": "utmerkede", "sure": False},
                   3: {"n": 3, "form": "utmærkedde", "sure": True}}
        books, problems = escalate.stored_rows(texts, answers, Engine("nob"))
        self.assertEqual([r["choice"] for r in books["b"]], ["utmerkede", "udmærkede"])
        self.assertEqual(len(problems), 2)

    def test_a_read_answer_outranks_the_model_in_any_order(self):
        base = {"piece": "1", "path": "title", "hash": "h", "at": 0, "from": "lidt", "to": "lidt"}
        rows = [{**base, "kind": "read", "choice": "litt", "p": 1.0}, {**base, "kind": "kept-word", "choice": "lidd", "p": 0.9}]
        for order in (rows, rows[::-1]):
            with tempfile.TemporaryDirectory() as folder:
                path = decisions.path_for("nob", "book", Path(folder))
                path.parent.mkdir()
                path.write_text("".join(json.dumps(r) + "\n" for r in order), encoding="utf-8")
                found = decisions.load("nob", "book", Path(folder))
            self.assertEqual(found["1", "title", "h"][0][2], "litt")


if __name__ == "__main__":
    unittest.main()
