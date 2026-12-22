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
from ..profile import build_documents


def paper(title, abstract="", topics=()):
    return {"title": title, "abstract": abstract, "topics": list(topics)}


def prof(name, *papers, confidence="high"):
    return {"name": name, "email": "", "department": "Mathematics",
            "confidence": confidence, "papers": list(papers)}


GRAPHS = paper("Sparse graphs", "We study trees.", ["Graph Theory", "Deep Learning"])
KNOTS = paper("Knots", "Braids, but bigger.")
ADA = prof("Ada One", GRAPHS, KNOTS)
BEN = prof("Ben Two", paper("Coral reefs", "Reefs warm.", ["Marine Ecology"]))


def texts(p):
    return [text for text, _ in build_documents(p)]


class ProfileTest(unittest.TestCase):
    def test_one_document_per_paper_without_glued_words(self):
        self.assertEqual(texts(ADA), [
            "Ada One Mathematics Graph Theory Deep Learning "
            "Sparse graphs Sparse graphs We study trees.",
            "Ada One Mathematics Knots Knots Braids, but bigger."])

    def test_unconfirmed_identity_hides_paper_text(self):
        for confidence in ("low", "none", "error", None):
            p = prof("Cy Three", paper("Heart surgery"), confidence=confidence)
            self.assertEqual(build_documents(p), [("Cy Three Mathematics", None)])

    def test_older_file_with_only_the_notable_paper(self):
        p = {"name": "Eve Five", "confidence": "high", "notable": KNOTS}
        self.assertEqual(texts(p), ["Eve Five Knots Knots Braids, but bigger."])

    def test_missing_fields(self):
        self.assertEqual(texts(prof("Di Four", paper(None, None, [None]))),
                         ["Di Four Mathematics"])
        self.assertEqual(build_documents({"name": "Flo Six", "confidence": "medium",
                                          "notable": None}), [("Flo Six", None)])


class MatcherTest(unittest.TestCase):
    def test_ranks_and_explains(self):
        m = Matcher([BEN, ADA]).match("I want deep learning on graphs, deep")
        self.assertEqual([x.name for x in m], ["Ada One"])
        self.assertEqual(m[0].matched_terms, ["deep", "learning", "graphs"])
        self.assertEqual(m[0].matched_papers, [GRAPHS])
        self.assertIs(m[0].professor, ADA)

    def test_every_paper_counts(self):
        m = Matcher([BEN, ADA]).match("braids")
        self.assertEqual([(x.name, x.matched_papers) for x in m], [("Ada One", [KNOTS])])

    def test_more_fitting_papers_rank_higher_up_to_the_limit(self):
        def with_knots(name, n):
            return prof(name, *[paper("Knots")] * n, *[paper("Coral")] * (9 - n))
        one, five, nine = (with_knots(f"P{n} X", n) for n in (1, 5, 9))
        m = Matcher([one, five, nine]).match("knots")
        self.assertEqual(m[-1].name, "P1 X")
        self.assertAlmostEqual(m[0].score, m[1].score)
        self.assertEqual(len(m[0].matched_papers), Matcher.BEST_PAPERS)

    def test_name_search_without_papers(self):
        m = Matcher([ADA, prof("Cy Three", confidence="none")]).match("three")
        self.assertEqual([(x.name, x.matched_papers) for x in m], [("Cy Three", [])])

    def test_filler_words_do_not_match(self):
        self.assertEqual(Matcher([ADA]).match("but we"), [])

    def test_rank_lists_everyone_matches_first_then_by_last_name(self):
        zed = prof("Al Zed", paper("Coral"))
        ranked = Matcher([zed, BEN, ADA]).rank("braids")
        self.assertEqual([(x.name, x.score > 0) for x in ranked],
                         [("Ada One", True), ("Ben Two", False), ("Al Zed", False)])
        self.assertEqual(ranked[1].matched_terms, [])

    def test_rank_without_interests_is_the_whole_list_by_last_name(self):
        for interest in ("", "   ", "but we", "volcanoes"):
            self.assertEqual([x.name for x in Matcher([BEN, ADA]).rank(interest)],
                             ["Ada One", "Ben Two"])

    def test_rank_filters_by_department_and_school(self):
        chem = {**BEN, "department": "Chemistry", "school": "Physical Sciences"}
        bio = {**ADA, "department": "Ecology", "school": "Biological Sciences"}
        m = Matcher([chem, bio, prof("Di Four")])
        self.assertEqual([x.name for x in m.rank(departments=["chemistry"])], ["Ben Two"])
        self.assertEqual([x.name for x in m.rank(schools=["Biological Sciences"])],
                         ["Ada One"])
        self.assertEqual([x.name for x in m.rank("reefs", departments=[
            "Chemistry", "Mathematics"])], ["Ben Two", "Di Four"])
        self.assertEqual(len(m.rank(departments=[])), 3)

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
