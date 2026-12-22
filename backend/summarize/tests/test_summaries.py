"""python3 -m unittest backend.summarize.tests.test_summaries"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from backend.summarize import generate_summaries as gen
except ImportError:  # the summary step is the only one that needs `anthropic`
    gen = None


def prof(title="Ice", **extra):
    return {"name": "Ada One", "email": "ada@uci.edu", "confidence": "high",
            "notable": {"title": title, "abstract": "We measure ice."}, "papers": [],
            **extra}


SUMMARY = {"research_summary": "Ice.", "_source_paper": "Ice"}


@unittest.skipIf(gen is None, "anthropic is not installed")
class RefreshTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enriched = Path(folder.name) / "enriched.json"
        self.out = Path(folder.name) / "summarized.json"
        self.client = mock.Mock()
        for patch in (mock.patch.multiple(gen, IN=self.enriched, OUT=self.out),
                      mock.patch.object(gen.anthropic, "Anthropic", return_value=self.client),
                      mock.patch.object(gen.sys, "argv", ["generate_summaries.py"])):
            patch.start()
            self.addCleanup(patch.stop)

    def run_main(self):
        with contextlib.redirect_stderr(io.StringIO()):
            gen.main()

    def saved(self):
        return json.loads(self.out.read_text())[0]

    def test_new_papers_are_saved_when_everyone_has_a_summary(self):
        self.out.write_text(json.dumps([prof(summary=SUMMARY)]))
        self.enriched.write_text(json.dumps([prof(papers=[{"title": "New"}])]))
        self.run_main()
        self.client.messages.batches.create.assert_not_called()
        self.assertEqual(self.saved()["papers"], [{"title": "New"}])
        self.assertEqual(self.saved()["summary"], SUMMARY)

    def test_new_papers_are_saved_when_the_batch_fails(self):
        self.out.write_text(json.dumps([prof(summary=SUMMARY)]))
        self.enriched.write_text(json.dumps([prof(title="Snow")]))
        self.client.messages.batches.create.side_effect = RuntimeError("offline")
        with self.assertRaises(RuntimeError):
            self.run_main()
        self.assertEqual(self.saved()["notable"]["title"], "Snow")
        self.assertIsNone(self.saved()["summary"])  # the old one was about another paper

    def test_a_longer_abstract_is_summarized_again(self):
        self.out.write_text(json.dumps([prof(summary=SUMMARY)]))
        fuller = {"title": "Ice", "abstract": "We measure ice. It is melting."}
        self.enriched.write_text(json.dumps([prof(notable=fuller)]))
        self.client.messages.batches.create.side_effect = RuntimeError("offline")
        with self.assertRaises(RuntimeError):  # it got as far as sending a batch
            self.run_main()


if __name__ == "__main__":
    unittest.main()
