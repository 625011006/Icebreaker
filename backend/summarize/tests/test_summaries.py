"""python3 -m unittest backend.summarize.tests.test_summaries"""

import contextlib
import io
import json
import re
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
        self.spending = Path(folder.name) / "spending.json"
        self.client = mock.Mock()
        self.client.with_options.return_value = self.client
        for patch in (mock.patch.multiple(gen, IN=self.enriched, OUT=self.out,
                                          SPENDING=self.spending),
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

    def use_batches(self, output_tokens):
        """Batches that finish at once. Every request uses this many output tokens."""
        sent = []

        def create(requests):
            sent.append([r["custom_id"] for r in requests])
            return mock.Mock(id=f"batch{len(sent)}")

        def results(batch_id):
            text = mock.Mock(type="text", text=json.dumps({"groundable": True}))
            message = mock.Mock(stop_reason="end_turn", content=[text],
                                usage=mock.Mock(input_tokens=0, output_tokens=output_tokens))
            return [mock.Mock(custom_id=i, result=mock.Mock(type="succeeded", message=message))
                    for i in sent[int(batch_id[5:]) - 1]]

        batches = self.client.messages.batches
        batches.create.side_effect = create
        batches.results.side_effect = results
        batches.retrieve.return_value = mock.Mock(processing_status="ended")
        return sent

    def write_professors(self, count):
        self.enriched.write_text(json.dumps(
            [prof(email=f"p{n}@uci.edu") for n in range(count)]))

    def test_never_spends_more_than_the_limit(self):
        self.write_professors(500)
        sent = self.use_batches(output_tokens=gen.MAX_TOKENS)  # the worst case, $0.02 each
        self.run_main()
        spent = sum(b["dollars"] for b in json.loads(self.spending.read_text()).values())
        self.assertLessEqual(spent, gen.MAX_DOLLARS)
        self.assertGreater(spent, gen.MAX_DOLLARS * 0.9)
        before = len(sent)
        self.run_main()  # the limit is for the month, not for each run
        self.assertEqual(len(sent), before)

    def test_cheap_batches_leave_room_for_everyone(self):
        self.write_professors(500)
        sent = self.use_batches(output_tokens=300)
        self.run_main()
        self.assertGreater(len(sent), 1)
        self.assertEqual(sum(map(len, sent)), 500)

    def test_last_months_costs_do_not_count(self):
        self.write_professors(1)
        self.spending.write_text(json.dumps({"old": {"month": "2020-01", "dollars": 99}}))
        sent = self.use_batches(output_tokens=300)
        self.run_main()
        self.assertEqual(len(sent), 1)

    def test_a_batch_that_may_have_started_counts_in_full(self):
        self.write_professors(1)
        create = self.client.messages.batches.create
        create.side_effect = RuntimeError("refused")
        with self.assertRaises(RuntimeError):
            self.run_main()
        self.assertEqual(json.loads(self.spending.read_text()), {})
        create.side_effect = gen.anthropic.APIConnectionError(request=mock.Mock())
        with self.assertRaises(gen.anthropic.APIConnectionError):
            self.run_main()
        [entry] = json.loads(self.spending.read_text()).values()
        self.assertGreater(entry["dollars"], 0.02)


class FreeWebsiteTest(unittest.TestCase):
    """The website must stay free to run, however many students use it."""

    ROOT = Path(__file__).resolve().parents[3]
    PAID = r"anthropic|openai|generative-?ai|@ai-sdk|mistral|cohere|openrouter"

    def test_only_the_summary_script_mentions_a_paid_ai(self):
        files = [*self.ROOT.glob("*.py"), *(self.ROOT / "backend").rglob("*.py"),
                 *(self.ROOT / "frontend" / "src").rglob("*.ts*"),
                 self.ROOT / "frontend" / "package.json"]
        found = {f.relative_to(self.ROOT).as_posix() for f in files
                 if re.search(self.PAID, f.read_text(encoding="utf-8"), re.IGNORECASE)}
        found -= {"backend/summarize/tests/test_summaries.py"}
        self.assertEqual(found, {"backend/summarize/generate_summaries.py"},
                         "A new file mentions a paid AI. Give it a spending limit first.")

    def test_only_the_summary_folder_uses_the_summary_script(self):
        for f in [*self.ROOT.glob("*.py"), *(self.ROOT / "backend").rglob("*.py")]:
            if f.parent.name != "tests":
                self.assertNotRegex(f.read_text(encoding="utf-8"),
                                    r"import generate_summaries|from backend\.summarize")


if __name__ == "__main__":
    unittest.main()
