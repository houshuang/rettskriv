import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rettskriv.archaism import Archaism  # noqa: E402
from rettskriv.bank import Bank  # noqa: E402
from tools import gold, ingest  # noqa: E402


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

    def test_no_row_rejects_a_target_the_bank_has(self):
        for lang in ingest.FOLDER:
            self.assertEqual(ingest.stale_rejections(lang), [], lang)


if __name__ == "__main__":
    unittest.main()
