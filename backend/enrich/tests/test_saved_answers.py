"""Offline tests for the store of OpenAlex answers.

    python3 -m unittest backend.enrich.tests.test_saved_answers
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from .. import openalex_enrich as oe
from ..saved_answers import SavedAnswers

ANSWERS = {
    "https://api.openalex.org/works?a=1": {"results": [{"title": "Müon “tests”", "n": [1, 2.5, None]}]},
    "https://api.openalex.org/works?a=2": {"results": []},
    "https://pub.orcid.org/v3.0/x": {"nested": {"brace }, in text": "{\"a\": 1}"}},
}


class Store(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "answers.db"
        self.old = Path(folder.name) / "answers.json"

    def open(self) -> SavedAnswers:
        with contextlib.redirect_stderr(io.StringIO()):
            store = SavedAnswers(self.db, self.old)
        self.addCleanup(store.close)
        return store

    def test_answers_survive_reopening(self):
        store = self.open()
        for url, data in ANSWERS.items():
            store[url] = data
        again = self.open()
        self.assertEqual({url: again.get(url) for url in ANSWERS}, ANSWERS)
        self.assertIsNone(again.get("https://api.openalex.org/works?a=3"))

    def test_old_file_is_copied_once_and_left_alone(self):
        for text in (json.dumps(ANSWERS), json.dumps(ANSWERS, indent=2, ensure_ascii=False)):
            self.db.unlink(missing_ok=True)
            self.old.write_text(text)
            store = self.open()
            self.assertEqual({url: store.get(url) for url in ANSWERS}, ANSWERS)
            self.assertEqual(self.old.read_text(), text)
        self.old.write_text("not read again")
        self.assertEqual(len(self.open()), len(ANSWERS))

    def test_empty_old_file(self):
        self.old.write_text("{}")
        self.assertEqual(len(self.open()), 0)

    def test_damaged_old_file_leaves_nothing_half_copied(self):
        good = json.dumps(ANSWERS)
        self.old.write_text(good[:-30])
        with self.assertRaises(ValueError):
            self.open()
        self.old.write_text(good)
        self.assertEqual(len(self.open()), len(ANSWERS))

    def test_repetitive_answers_take_much_less_space(self):
        works = [{"id": f"https://openalex.org/W{i}", "authorships": [
            {"author": {"id": f"https://openalex.org/A{i}{j}", "display_name": "Some Name"},
             "institutions": [{"id": oe.UCI, "country_code": "US"}]} for j in range(9)]}
            for i in range(300)]
        store = self.open()
        store["u"] = {"results": works}
        self.assertLess(self.db.stat().st_size, len(json.dumps(works)) / 5)

    def test_a_lookup_is_paid_for_once(self):
        store = self.open()
        answer = mock.Mock(stdout='{"results": [1]}')
        with mock.patch.object(oe, "saved_answers", return_value=store), \
                mock.patch.object(oe, "load_api_key", return_value=""), \
                mock.patch.object(oe.subprocess, "run", return_value=answer) as run:
            for _ in range(2):
                self.assertEqual(oe.curl_json("https://api.openalex.org/works?q"), {"results": [1]})
        self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
