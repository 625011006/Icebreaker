"""Fills in every email format and checks the result.

    python3 -m unittest backend.draft.tests.test_formats
"""

import re
import unittest
from itertools import combinations

from backend.match.engine import Matcher

from ..email_draft import BLANK, all_drafts, draft_email
from ..examples import example_drafts
from ..formats import FORMATS, SLOT

FOUND = "Here, we find that warm oceans speed up the melting of glaciers in Greenland."
PROBLEM = "Why glaciers in Greenland speed up every summer remains poorly understood."
# Things a draft must not say for a student, because we don't know if they are true.
CLAIMS = re.compile(
    r"\bI(?:'ve| have)? (?:just |recently |also |really )*(?:been reading|read|enjoyed|"
    r"loved|admired?|followed)\b|"
    r"\b(?:fascinated|passionate|lifelong|always been|resume attached|attached is|"
    r"fast learner|quick learner|hard-?working|GPA)\b", re.IGNORECASE)


def professor(*papers, **extra):
    return {"name": "Ada One", "last_name": "One", "email": "ada@example.edu",
            "department": "Earth System Science", "confidence": "high",
            "papers": list(papers), **extra}


def paper(abstract):
    return {"title": "Glaciers", "year": 2024, "abstract": abstract, "topics": [],
            "author_count": 3, "led_by_professor": True}


# Every situation a draft has to work in: (professor, interest).
CASES = {
    "matched paper": (professor(paper(FOUND)), "glaciers"),
    "open problem": (professor(paper(PROBLEM)), "glaciers"),
    "AI question": (professor(paper(FOUND), summary={
        "groundable": True, "suggested_question": "Why Greenland?",
        "_source_paper": "Glaciers"}), "glaciers"),
    "no usable abstract": (professor(paper(None)), "glaciers"),
    "department only": (professor(paper(FOUND)), "earth"),
    "no papers": (professor(confidence="none"), "earth"),
    "nothing typed": (professor(paper(FOUND)), ""),
}


def word_groups(text):
    """Every run of three words. Two emails that share many of these read alike."""
    text = [w for w in re.findall(r"[a-z']+", text.lower())]
    return set(zip(text, text[1:], text[2:]))


class FormatsTest(unittest.TestCase):
    def filled(self):
        for case, (prof, interest) in CASES.items():
            match = Matcher([prof]).rank(interest)[0]
            for number, style in enumerate(FORMATS):
                yield case, style, draft_email(match, interest, number)

    def test_there_are_at_least_100(self):
        self.assertGreaterEqual(len(FORMATS), 100)
        self.assertEqual(len({f.name for f in FORMATS}), len(FORMATS))

    def test_every_format_says_what_it_is_good_for(self):
        self.assertEqual(len({f.good_for for f in FORMATS}), len(FORMATS))
        for f in FORMATS:
            with self.subTest(f.name):
                # It follows "Good for" and gets its full stop from the website.
                self.assertRegex(f.good_for, r"^[a-z].{10,63}[^.]$")
                self.assertTrue(f.subject and not f.subject.startswith("subject"))

    def test_every_format_fills_in_completely(self):
        for case, style, d in self.filled():
            with self.subTest(style.name, case=case):
                self.assertNotRegex(d.subject + d.body, r"[{}]|paper>|website>|None|  ")
                # The website finds blanks by their first word, and only in the email.
                self.assertNotRegex(BLANK.sub("", d.body), r"[\[\]]")
                self.assertNotRegex(d.subject, r"[\[\]]")
                self.assertRegex(d.body, r"^[^\n]*Professor One|\ATo: Professor One")
                for blank in ("[your name]", "[year]", "[major]"):
                    self.assertIn(blank, d.body)

    def test_says_only_what_we_know(self):
        for case, style, d in self.filled():
            with self.subTest(style.name, case=case):
                self.assertNotRegex(d.body, CLAIMS)
                if d.paper:
                    self.assertIn('your paper "Glaciers" (2024)', d.body)
                else:  # a paper that doesn't exist or doesn't fit must not come up
                    self.assertNotRegex(d.subject + d.body, r"(?i)\bpapers?\b|abstract")
                    # The student has to say what is specific to this professor.
                    self.assertRegex(d.body, r"\[Add |\[your (?!name)")

    def test_details_come_after_the_paper_they_are_about(self):
        for style in FORMATS:
            with self.subTest(style.name):
                slots = SLOT.findall(style.template(about_paper=True)[1])
                self.assertEqual(slots.count("paper"), 1)
                for later in ("detail", "question"):
                    self.assertLessEqual(slots.count(later), 1)
                # A question may name its paper right after it, as in "(This is about ...)".
                if "detail" in slots:
                    self.assertLess(slots.index("paper"), slots.index("detail"))
                    if "question" in slots:
                        self.assertLess(slots.index("detail"), slots.index("question"))
                for about_paper in (True, False):
                    text = style.template(about_paper)[1]
                    self.assertNotRegex(text, r"(?:^|[.!?] )\{topic\}")

    def test_no_two_formats_read_alike(self):
        for about_paper in (True, False):
            groups = {}
            openings = {}
            for f in FORMATS:
                body = f.template(about_paper)[1]
                groups[f.name] = word_groups(body)
                first = re.split(r"(?<=[.?!:])\s", body.split("\n\n", 1)[1])[0]
                self.assertNotIn(first, openings, f.name)
                openings[first] = f.name
            for (a, x), (b, y) in combinations(groups.items(), 2):
                self.assertLess(len(x & y) / len(x | y), 0.2, f"{a} / {b}")

    def test_all_drafts_name_their_formats(self):
        prof, interest = CASES["matched paper"]
        match = Matcher([prof]).rank(interest)[0]
        drafts = all_drafts(match, interest)
        self.assertEqual([d.format for d in drafts], [f.name for f in FORMATS])
        self.assertEqual(len({d.body for d in drafts}), len(FORMATS))

    def test_examples_are_about_the_made_up_paper(self):
        for d in example_drafts():
            with self.subTest(d.format):
                self.assertIn("Professor Example", d.body)
                self.assertIn("How Coral Reefs Recover", d.body)
                self.assertEqual(d.warning, "")


if __name__ == "__main__":
    unittest.main()
