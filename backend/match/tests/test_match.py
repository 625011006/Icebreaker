"""Offline tests for the matching engine.

    python3 -m unittest backend.match.tests.test_match
"""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from ..build_index import build, open_index
from ..engine import DATA, Matcher, load_professors, split_topics, tokenize
from ..eval import GOLDEN, evaluate
from ..profile import build_documents
from ..related import load_related, related_words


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
        cy = prof("Cy Three", paper("What patients get from something new"))
        found = Matcher([cy, ADA]).match("how do we get something out of braids")
        self.assertEqual([x.name for x in found], ["Ada One"])

    def test_everyday_words_count_for_less(self):
        cy = prof("Cy Three", paper("Deciding to help"))
        m = Matcher([cy, ADA, BEN]).match("decide to help with braids")
        self.assertEqual([x.name for x in m], ["Ada One", "Cy Three"])

    def test_having_more_of_the_words_counts(self):
        cy = prof("Cy Three", *[paper("Tumor")] * 5)
        di = prof("Di Four", paper("Tumor"), paper("Tumor"), paper("Knots"))
        ed = prof("Ed Five", *[paper("Coral")] * 20)
        m = Matcher([cy, di, ed])
        interest = "tumor and also knots"
        self.assertEqual(m.match(interest)[0].name, "Di Four")
        m = Matcher([cy, di, ed])
        m.ALL_WORDS = 0
        self.assertEqual(m.match(interest)[0].name, "Cy Three")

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

    def test_apostrophes_leave_no_stray_letters(self):
        self.assertEqual(tokenize("Alzheimer's Parkinson’s"), ["alzheimer", "parkinson"])
        self.assertEqual(tokenize("I'm into what doesn't kill cells"), ["kill", "cell"])
        self.assertEqual(tokenize("O'Dowd's 5'-DNA"), ["o", "dowd", "5", "dna"])

    def test_code_names_stay_whole(self):
        self.assertEqual(tokenize("C++, C# and vitamin C"), ["c++", "c#", "vitamin", "c"])

    def test_plurals(self):
        self.assertEqual(tokenize("neutrinos galaxies physics glass analysis"),
                         ["neutrino", "galaxy", "physics", "glass", "analysis"])

    def test_no_match_and_empty_inputs(self):
        self.assertEqual(Matcher([ADA]).match("volcanoes"), [])
        self.assertEqual(Matcher([ADA]).match("the"), [])
        self.assertEqual(Matcher([]).match("graphs"), [])

    def test_other_forms_of_a_word_count_for_less(self):
        melt, melting, reefs = (prof(f"{n} X", paper(t)) for n, t in (
            ("Ann", "Ice melt"), ("Bob", "Ice melting"), ("Cat", "Coral")))
        m = Matcher([reefs, melting, melt], {"melt": "melting:82 thaw:80"}).match("melt")
        self.assertEqual([(x.name, x.matched_terms) for x in m],
                         [("Ann X", ["melt"]), ("Bob X", ["melting"])])

    def test_close_meanings_stand_in_only_for_words_no_paper_has(self):
        table = {"germs": "bacteria:76", "coral": "bacteria:76"}
        germs = prof("Ann X", paper("Gut bacteria"))
        m = Matcher([BEN, germs], table)
        self.assertEqual([(x.name, x.matched_terms) for x in m.match("germs")],
                         [("Ann X", ["bacteria"])])
        self.assertEqual([x.name for x in m.match("coral")], ["Ben Two"])

    def test_names_have_no_related_words(self):
        wood = prof("Marcelo Wood", paper("Memory"))
        m = Matcher([wood, ADA], {"trees": "wood:90", "ada": "graphs:90"})
        self.assertEqual([x.name for x in m.match("trees")], ["Ada One"])
        self.assertEqual(m.match("ada")[0].matched_terms, ["ada"])

    def test_related_word_file(self):
        near = dict(related_words(load_related(), "melt"))
        self.assertGreater(near["melting"], 0.75)
        self.assertEqual(related_words(load_related(), "qqqq"), [])

    def test_only_plain_lists_are_split(self):
        self.assertEqual(split_topics("AI, stock market and geopolitics"),
                         ["AI", "stock market", "geopolitics"])
        for one in ("how animals run, jump and swim", "ice and snow", "AI", "AI,", ", ,"):
            self.assertEqual(split_topics(one), [], one)

    def test_each_topic_of_a_list_gets_its_best_person_first(self):
        # Added up, four professors with "ice" in every paper would hide Eve.
        ice = [prof(f"P{n} X", *[paper("Ice", "ice ice")] * 5) for n in range(4)]
        eve = prof("Eve Y", paper("Coral", " ".join(f"w{n}" for n in range(200))))
        m = Matcher([*ice, eve]).match("ice, coral, volcanoes", k=9)
        self.assertEqual([x.topic for x in m if x.score >= 1], ["ice"] * 4 + ["coral"])
        self.assertEqual(m[-1].matched_terms, ["coral"])

    def test_a_topic_with_an_unknown_word_finds_nobody_in_a_list(self):
        dna = prof("Ann X", paper("DNA coding"))
        m = Matcher([dna, BEN])
        self.assertEqual([x.name for x in m.match("agentic coding, reefs")], ["Ben Two"])
        # Alone, a half-known search is better than an empty page.
        self.assertEqual([x.name for x in m.match("agentic coding")], ["Ann X"])

    def test_a_known_phrase_needs_all_its_words(self):
        soil = prof("Ann X", *[paper("Carbon stock of soil")] * 5)
        money = prof("Bob X", paper("A stock market crash"))
        m = Matcher([soil, money])
        self.assertEqual([x.name for x in m.match("stock market")], ["Bob X"])
        self.assertEqual(len(m.match("market of stock")), 2)

    def test_abbreviations_stand_for_their_phrase(self):
        units = prof("Ann X", paper("A dose of 5 mL", "Learning machine."))
        learn = prof("Bob X", paper("Machine learning"))
        self.assertEqual([(x.name, x.matched_terms) for x in Matcher([units, learn]).match("ML")],
                         [("Bob X", ["machine learning"])])

    def test_k_limits_results(self):
        self.assertEqual(len(Matcher([ADA, BEN]).match("mathematics", k=1)), 1)

    def test_accents(self):
        self.assertEqual(tokenize("El Niño"), ["el", "nino"])


class DiskIndexTest(unittest.TestCase):
    def test_answers_exactly_like_the_index_in_memory(self):
        people = [ADA, prof("Ann X", paper("Carbon stock of soil")), BEN,
                  prof("Bob X", paper("A stock market crash"), paper("Deep learning")),
                  prof("Cy Three", paper("Hidden"), confidence="low")]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "professors_enriched.json").write_text(json.dumps(people))
            build(d)
            memory, disk = Matcher(people), Matcher(open_index(d))
            self.assertEqual(disk.index.with_papers(), memory.index.with_papers())
            for interest in ("", "stock market", "market of stock", "deep graphs", "AI",
                             "reefs, stock market", "hidden", "mathematics"):
                answers = [[(m.name, m.score, m.matched_terms, list(m.matched_papers),
                             list(m.professor["papers"]) if m.confidence == "high" else [])
                            for m in matcher.rank(interest)] for matcher in (memory, disk)]
                self.assertEqual(*answers, interest)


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
