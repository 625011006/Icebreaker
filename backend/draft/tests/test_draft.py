"""Offline tests for the email drafts.

    python3 -m unittest backend.draft.tests.test_draft
"""

import unittest

from backend.match.engine import Matcher

from ..email_draft import NEXT_QUESTION, PROBLEM_QUESTION, draft_email, sentences

FOUND = "Here, we find that warm oceans speed up the melting of glaciers in Greenland."


def paper(abstract, title="Glaciers", **extra):
    return {"title": title, "year": 2024, "abstract": abstract, "topics": [],
            "author_count": 3, "led_by_professor": True, **extra}


def draft(*papers, interest="glaciers", **extra):
    prof = {"name": "Ada B. One", "last_name": "One", "email": "ada@example.edu",
            "department": "Earth System Science", "confidence": "high",
            "papers": list(papers), **extra}
    return draft_email(Matcher([prof]).match(interest)[0], interest)


class DraftTest(unittest.TestCase):
    def test_uses_the_paper_that_matched_not_the_first_one(self):
        coral = paper("We study reefs.", title="Coral reefs")
        glaciers = paper(FOUND)
        d = draft(coral, glaciers, notable=coral)
        self.assertIs(d.paper, glaciers)
        self.assertEqual(d.to, "ada@example.edu")
        self.assertIn("Dear Professor One,", d.body)
        self.assertIn('I found your paper "Glaciers" (2024).', d.body)
        self.assertIn("In it, you and your coauthors find that warm oceans speed up "
                      "the melting of glaciers in Greenland.", d.body)
        self.assertNotIn("Coral", d.body)

    def test_prefers_the_paper_with_more_of_the_students_words(self):
        # The matcher ranks the short paper first: "greenland" is rare and the
        # text is short. It misses "melting" and "glaciers", so the draft uses
        # the long paper that has both.
        filler = " ".join(f"word{i}" for i in range(60))
        short = paper("Greenland Greenland.", title="Greenland")
        long = paper(f"Melting glaciers. {filler}", title="Ice")
        reefs = paper("Coral reefs.", title="Coral")  # keeps "greenland" rare
        interest = "melting glaciers in greenland"
        match = Matcher([{"name": "Ada One", "confidence": "high",
                          "papers": [short, long, reefs, reefs, reefs]}]).match(interest)[0]
        self.assertIs(match.matched_papers[0], short)
        self.assertIs(draft_email(match, interest).paper, long)

    def test_professor_whose_papers_do_not_match(self):
        prof = {"name": "Ada One", "confidence": "high", "papers": [paper("Reefs.")]}
        with_papers = draft_email(Matcher([prof]).rank("volcanoes")[0], "volcanoes")
        self.assertIn("None of this professor's papers", with_papers.warning)
        self.assertIn("Say what you want to research",
                      draft_email(Matcher([prof]).rank("")[0], "").warning)
        without = draft_email(Matcher([{**prof, "confidence": "low"}]).rank("")[0], "")
        self.assertIn("no confirmed papers", without.warning)
        self.assertIn("I'm interested in [your research interest]", without.body)

    def test_department_match_never_drafts_about_an_unrelated_paper(self):
        reefs = paper("Reefs.", title="Coral reefs")
        found = draft(reefs, interest="earth", department="Earth System Science")
        self.assertIsNone(found.paper)
        self.assertIn("None of this professor's papers", found.warning)

    def test_department_match_finds_the_paper_outside_the_best_five(self):
        # The short papers rank higher on the department's name alone.
        short = [paper("Reefs.", title=f"Coral {n}") for n in "abcdef"]
        filler = " ".join(f"word{i}" for i in range(100))
        long = paper(f"Earth. {filler}", title=filler)
        found = draft(*short, long, interest="earth")
        self.assertIs(found.paper, long)

    def test_blanks_leave_out_brackets_from_the_paper(self):
        d = draft(paper(FOUND, title="A [2+2] route to glaciers"))
        self.assertIn("[skills]", d.blanks)
        self.assertNotIn("[2+2]", d.blanks)
        self.assertEqual(d.blanks.count("[your name]"), 1)

    def test_authorship_wording(self):
        self.assertIn("In it, you find that", draft(paper(FOUND, author_count=1)).body)
        self.assertIn('your co-authored paper "Glaciers"',
                      draft(paper(FOUND, led_by_professor=False)).body)

    def test_other_sentences_are_quoted_exactly(self):
        line = "We measure how quickly glaciers lose ice using our own satellite radar data."
        self.assertIn(f'"{line}"', draft(paper(line)).body)
        line = "Why glaciers in Greenland speed up every summer remains poorly understood."
        body = draft(paper(line)).body
        self.assertIn(f'an open problem: "{line}" {PROBLEM_QUESTION}', body)

    def test_says_nothing_about_the_paper_when_unsure(self):
        for abstract in (None, "Too short.", "Glaciers are large bodies of ice found on "
                         "land near both of the poles."):
            self.assertIn("[Add one sentence", draft(paper(abstract)).body)

    def test_skips_cut_off_formula_and_dangling_sentences(self):
        self.assertEqual(sentences(
            "We show that $x$ is the smallest number with the property we want. "
            "We show that this makes every one of the glaciers melt much faster. "
            f"{FOUND} We also find that the speed of the ice is"), [FOUND])

    def test_ai_question_only_for_the_same_paper(self):
        summary = {"groundable": True, "suggested_question": "Why Greenland?",
                   "_source_paper": "Glaciers"}
        self.assertIn("Why Greenland?", draft(paper(FOUND), summary=summary).body)
        for other in ({**summary, "_source_paper": "Coral reefs"},
                      {**summary, "groundable": False}, None):
            body = draft(paper(FOUND), summary=other).body
            self.assertNotIn("Why Greenland?", body)
            self.assertIn(NEXT_QUESTION, body)

    def test_warnings(self):
        self.assertEqual(draft(paper(FOUND)).warning, "")
        loose = draft(paper(FOUND), interest="glaciers for medicine and poetry")
        self.assertIn("only mentions glaciers", loose.warning)
        self.assertIn("formula", draft(paper(FOUND, title="Glaciers in $Z^n$")).warning)

    def test_a_list_of_topics_gives_a_draft_about_the_one_that_fits(self):
        d = draft(paper(FOUND), interest="poetry, glaciers and medicine")
        self.assertIn("I'm interested in glaciers", d.body)
        self.assertNotIn("poetry", d.body)
        self.assertEqual(d.warning, "")

    def test_professor_without_papers(self):
        d = draft(interest="earth", confidence="none")
        self.assertIsNone(d.paper)
        self.assertIn("no confirmed papers", d.warning)
        self.assertNotIn("paper", d.body)

    def test_interest_typed_as_a_sentence(self):
        self.assertIn("I'm interested in glaciers, and",
                      draft(paper(FOUND), interest="I want to work on glaciers.").body)


if __name__ == "__main__":
    unittest.main()
