"""Offline tests for the matching engine.

    python3 -m unittest backend.match.tests.test_match
"""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from ..engine import DATA, Matcher, load_professors, tokenize
from ..eval import GOLDEN, evaluate
from ..profile import build_profile


def prof(name, confidence="high", topics=(), papers=()):
    return {"name": name, "email": "", "department": "Mathematics",
            "confidence": confidence, "research_topics": list(topics),
            "papers": [{"title": t, "abstract": a} for t, a in papers]}


ADA = prof("Ada One", topics=["Graph Theory", "Deep Learning"],
           papers=[("Sparse graphs", "We study trees."), ("Knots", "Braids, but bigger.")])
BEN = prof("Ben Two", topics=["Marine Ecology"], papers=[("Coral reefs", "Reefs warm.")])


class ProfileTest(unittest.TestCase):
    def test_repeated_fields_do_not_glue_words(self):
        self.assertEqual(build_profile(ADA).split(), (
            "Ada One Mathematics Graph Theory Deep Learning "
            "Sparse graphs Sparse graphs We study trees. "
            "Knots Knots Braids, but bigger.").split())

    def test_unconfirmed_identity_hides_paper_text(self):
        for confidence in ("low", "none", "error", None):
            p = prof("Cy Three", confidence, ["Medicine"], [("Heart surgery", "Valves.")])
            self.assertEqual(build_profile(p), "Cy Three Mathematics")

    def test_older_file_with_only_the_notable_paper(self):
        p = {"name": "Eve Five", "confidence": "high", "notable": {"title": "Knots"}}
        self.assertEqual(build_profile(p), "Eve Five Knots Knots")

    def test_missing_fields(self):
        p = prof("Di Four", topics=[None], papers=[(None, "")])
        self.assertEqual(build_profile(p), "Di Four Mathematics")


class MatcherTest(unittest.TestCase):
    def test_ranks_and_explains(self):
        m = Matcher([BEN, ADA]).match("I want deep learning on graphs, deep")
        self.assertEqual([x.name for x in m], ["Ada One"])
        self.assertEqual(m[0].matched_terms, ["deep", "learning", "graphs"])
        self.assertIs(m[0].professor, ADA)

    def test_every_paper_counts(self):
        self.assertEqual([x.name for x in Matcher([BEN, ADA]).match("braids")], ["Ada One"])

    def test_filler_words_do_not_match(self):
        self.assertEqual(Matcher([ADA]).match("but we"), [])

    def test_plurals(self):
        self.assertEqual(tokenize("neutrinos galaxies physics glass analysis"),
                         ["neutrino", "galaxy", "physics", "glass", "analysis"])

    def test_no_match_and_empty_inputs(self):
        self.assertEqual(Matcher([ADA]).match("volcanoes"), [])
        self.assertEqual(Matcher([ADA]).match("the"), [])
        self.assertEqual(Matcher([]).match("graphs"), [])

    def test_k_limits_results(self):
        self.assertEqual(len(Matcher([ADA, BEN]).match("mathematics", k=1)), 1)

    def test_accents(self):
        self.assertEqual(tokenize("El Niño"), ["el", "nino"])


class LoadTest(unittest.TestCase):
    def test_prefers_richest_file(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "professors.csv").write_text("name,department\nAda One,Mathematics\n")
            self.assertEqual(load_professors(d)[0]["confidence"], "none")
            (d / "professors_enriched.json").write_text(json.dumps([ADA]))
            self.assertEqual(load_professors(d), [ADA])
            (d / "professors_summarized.json").write_text(json.dumps([BEN]))
            self.assertEqual(load_professors(d), [BEN])


class EvalTest(unittest.TestCase):
    def test_metrics(self):
        golden = [{"query": "graphs", "expected": ["Ada One"]},
                  {"query": "volcanoes", "expected": ["Ben Two"]}]
        r = evaluate(Matcher([ADA, BEN]), golden)
        self.assertEqual((r["recall_at_k"], r["mrr"], r["n"]), (0.5, 0.5, 2))

    def test_golden_names_are_in_the_roster(self):
        with (DATA / "professors.csv").open(newline="", encoding="utf-8") as fh:
            roster = {r["name"] for r in csv.DictReader(fh)}
        for g in json.loads(GOLDEN.read_text(encoding="utf-8")):
            self.assertLessEqual(set(g["expected"]), roster, g["query"])


if __name__ == "__main__":
    unittest.main()
