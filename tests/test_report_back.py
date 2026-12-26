import json
import tempfile
import unittest
from pathlib import Path

from tools import report_back


class ReportBack(unittest.TestCase):
    TEXTS = [{"id": "1", "printed": "Han gik ud af Huset.", "final": "Han gikk ut av huset."},
             {"id": "2", "printed": "Hun gik ud, men Manden saae det.", "final": "Hun gik ut, men mannen så det."},
             {"id": "3", "printed": "Den qvasiagtige Skole.", "final": "Den kvasiaktige skole."}]

    def report(self, texts, *options):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / "in.jsonl").write_text("\n".join(json.dumps(t) for t in texts), encoding="utf-8")
        out = report_back.main([str(folder / "in.jsonl"), "--title", "Prøve", "--nouncaps",
                                "--out", str(folder / "report"), *options])
        return out, [json.loads(line) for line in (out / "differences.jsonl").read_text().splitlines()]

    def test_each_difference_says_what_happened(self):
        out, rows = self.report(self.TEXTS)
        kinds = {r["printed"]: r["kind"] for r in rows}
        self.assertEqual(kinds, {"gik": report_back.SPOILED, "qvasiagtige": report_back.LEFT})
        text = (out / "REPORT.md").read_text()
        self.assertIn("| 1 | 2 | 0 | gik | gikk | gik |", text)
        self.assertIn("TODO: rettskriv, a model, or a person", text)
        self.assertTrue((out / "forms.csv").read_text().startswith("count,of,checked,printed"))

    def test_an_unread_text_says_so_and_points_to_the_print(self):
        texts = [dict(self.TEXTS[0], page="https://example.org/1", checked=["gik"]), dict(self.TEXTS[2], checked=True)]
        texts[0]["final"] = "Han gik ut av huset."
        out, rows = self.report(texts, "--evidence", "machine", "--source", "Scan: https://example.org")
        self.assertEqual([(r["printed"], r["checked"], r["page"]) for r in rows],
                         [("gik", True, "https://example.org/1"), ("qvasiagtige", True, None)])
        text = (out / "REPORT.md").read_text()
        self.assertIn("Nobody has read the finished text", text)
        self.assertIn("- Scan: https://example.org", text)
        self.assertIn("compared with the print: 2 of 2", text)

    def test_a_split_word_is_one_difference(self):
        _, rows = self.report([{"id": "1", "printed": "Det er forat see.", "final": "Det er for å se."}])
        self.assertLessEqual(len(rows), 1)

    def test_a_report_is_never_overwritten(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / "in.jsonl").write_text(json.dumps(self.TEXTS[0]), encoding="utf-8")
        arguments = [str(folder / "in.jsonl"), "--title", "x", "--out", str(folder / "r")]
        report_back.main(arguments)
        with self.assertRaises(SystemExit):
            report_back.main(arguments)

    def test_a_line_without_the_finished_text_is_refused(self):
        with self.assertRaises(SystemExit):
            self.report([{"id": "1", "printed": "Han gik."}])


if __name__ == "__main__":
    unittest.main()
