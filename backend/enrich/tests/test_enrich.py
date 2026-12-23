"""Offline tests for professor-to-paper matching. No network required.

    python -m unittest backend.enrich.tests.test_enrich
"""

from __future__ import annotations

import csv
import unittest
from collections import Counter
from unittest import mock

from .. import openalex_enrich as oe
from ..names import FULL_MATCH, INITIAL_MATCH, NO_MATCH, match_byline, parse_person


class Names(unittest.TestCase):
    def check(self, roster, email_name, byline, want):
        person = parse_person(roster, f"{email_name}@uci.edu")
        self.assertEqual(match_byline(byline, person), want, f"{roster} vs {byline}")

    def test_formatting_differences_are_accepted(self):
        for roster, email_name, byline in [
            ("Mark Ross England", "mark.england", "Mark England"),
            ("Luis A Jauregui Paredes", "lajaure1", "Luis A. Jauregui"),
            ("German A. Enciso Ruiz", "enciso", "Germán Enciso"),
            ("Juan Pedro Ochoa Ricoux", "jpochoa", "Juan Pedro Ochoa-Ricoux"),
            ("David L Van Vranken", "david.vv", "David L. Van Vranken"),
            ("Javier D. Sanchez-Yamagishi", "javier.sanchezyamagishi",
             "Javier Sanchez-Yamagishi"),
            ("Li Sheng Tseng", "lstseng", "Li-Sheng Tseng"),
            ("Li Sheng Tseng", "lstseng", "Lisheng Tseng"),
            ("Mu-chun Chen", "muchunc", "Mu-Chun Chen"),
            ("Paata Ivanisvilli", "pivanisv", "Paata Ivanisvili"),
            ("Judit Romhanyi", "jromhany", "Romhányi, Judit"),
            ("Jenny Y. Yang", "j.yang", "Jennifer Y. Yang"),
            ("A. Richard Chamberlin", "richard.chamberlin", "Richard Chamberlin"),
        ]:
            self.check(roster, email_name, byline, FULL_MATCH)

    def test_initials_are_a_weaker_match(self):
        self.check("James Smith", "jimsmith", "J. N. Smith", INITIAL_MATCH)

    def test_other_people_are_rejected(self):
        for roster, email_name, byline in [
            ("James Smith", "jimsmith", "Benjamin Smith"),  # "j" is merely in the name
            ("James Smith", "jimsmith", "James Smithson"),
            ("Jin Yu", "jin.yu", "Jing Yu"),
            ("Michael D. Fried", "mfried", "Michael B. Fried"),
            ("Mark Ross England", "mark.england", "Mark Ross"),
            ("Anna Ma", "anna.ma", "Anna Mason"),
        ]:
            self.check(roster, email_name, byline, NO_MATCH)


def candidate(**kw):
    return {"id": "A1", "name": "James Smith", "orcid": None, "works": 10,
            "fields": Counter({"Chemistry": 10}), "full_name": True,
            "middles": Counter(), "evidence": "UCI byline", **kw}


class Choose(unittest.TestCase):
    def pick(self, *cands, dept="Chemistry"):
        return oe.choose({str(i): c for i, c in enumerate(cands)}, oe.DEPT_FIELDS[dept])

    def test_accepts_confirmed_author(self):
        c = candidate()
        self.assertIs(self.pick(c)[0], c)

    def test_rejects_unconfirmed(self):
        for c in (candidate(evidence=""), candidate(full_name=False),
                  candidate(fields=Counter({"Medicine": 9, "Chemistry": 1}))):
            self.assertIsNone(self.pick(c)[0])

    def test_field_filter_beats_paper_count(self):
        medic = candidate(works=99, fields=Counter({"Medicine": 99}))
        chemist = candidate(works=5)
        self.assertIs(self.pick(medic, chemist)[0], chemist)

    def test_neighbouring_field_needs_a_sole_candidate_with_a_record(self):
        engineer = candidate(fields=Counter({"Engineering": 10}))
        self.assertIs(self.pick(engineer, dept="Physics & Astronomy")[0], engineer)
        self.assertIsNone(self.pick(engineer, candidate(fields=Counter({"Medicine": 10})),
                                    dept="Physics & Astronomy")[0])
        self.assertIsNone(self.pick(candidate(fields=Counter({"Engineering": 1}), works=1),
                                    dept="Physics & Astronomy")[0])

    def test_two_real_rivals_are_ambiguous(self):
        best, reason = self.pick(candidate(orcid="x"), candidate(orcid="y", works=8))
        self.assertIsNone(best)
        self.assertEqual(reason, oe.AMBIGUOUS)

    def test_split_profile_is_not_a_rival(self):
        self.assertEqual(self.pick(candidate(orcid="x"), candidate(works=8))[0]["works"], 10)


def work(title="Paper", field="Chemistry", byline="James Smith", n=2, cites=5,
         position="last", insts=(oe.UCI,), words=60, team="B", orcid=None):
    others = [{"author": {"id": f"{team}{i}"}, "raw_author_name": f"Other {i}",
               "author_position": "first" if i == 0 else "middle", "institutions": []}
              for i in range(n - 1)]
    me = {"author": {"id": "A1", "display_name": byline}, "raw_author_name": byline,
          "author_position": position, "raw_orcid": orcid,
          "institutions": [{"id": f"https://openalex.org/{i}"} for i in insts]}
    return {"title": title, "publication_year": 2024, "cited_by_count": cites,
            "type": "article", "primary_topic": {"field": {"display_name": field}},
            "topics": [], "authorships": others + [me],
            "abstract_inverted_index": {f"w{i}": [i] for i in range(words)}}


# Every top-level field in OpenAlex. A misspelled one would silently never match.
OPENALEX_FIELDS = {
    "Agricultural and Biological Sciences", "Arts and Humanities",
    "Biochemistry, Genetics and Molecular Biology",
    "Business, Management and Accounting", "Chemical Engineering", "Chemistry",
    "Computer Science", "Decision Sciences", "Dentistry",
    "Earth and Planetary Sciences", "Economics, Econometrics and Finance",
    "Energy", "Engineering", "Environmental Science", "Health Professions",
    "Immunology and Microbiology", "Materials Science", "Mathematics", "Medicine",
    "Neuroscience", "Nursing", "Pharmacology, Toxicology and Pharmaceutics",
    "Physics and Astronomy", "Psychology", "Social Sciences", "Veterinary"}


class Departments(unittest.TestCase):
    def test_every_department_in_the_roster_has_fields(self):
        """Without an entry the field check is skipped, and namesakes get in."""
        with (oe.DATA / "professors.csv").open(newline="", encoding="utf-8") as fh:
            departments = {row["department"] for row in csv.DictReader(fh)} - {""}
        self.assertTrue(departments)
        self.assertEqual(departments - set(oe.DEPT_FIELDS), set())

    def test_field_names_are_real_and_not_repeated(self):
        for dept, (core, related) in oe.DEPT_FIELDS.items():
            self.assertEqual((core | related) - OPENALEX_FIELDS - {oe.EDUCATION}, set(), dept)
            self.assertEqual(core & related, set(), dept)

    def test_teaching_faculty_do_not_have_education_counted_twice(self):
        core, related = oe.expected_fields(
            {"department": "Informatics", "title": "Professor of Teaching"})
        self.assertIn(oe.EDUCATION, core)
        self.assertEqual(core & related, set())

    def test_new_departments_reject_a_namesake_in_another_field(self):
        for dept, theirs, namesakes in (
                ("Computer Science", "Computer Science", "Medicine"),
                ("Mechanical and Aerospace Engineering", "Engineering", "Medicine"),
                ("Economics", oe._ECON, "Physics and Astronomy"),
                ("History", "Arts and Humanities", "Engineering"),
                ("Pediatrics", "Medicine", "Materials Science")):
            right = candidate(orcid="x", works=9, fields=Counter({theirs: 9}))
            wrong = candidate(orcid="y", works=99, fields=Counter({namesakes: 99}))
            best, _ = oe.choose({"r": right, "w": wrong}, oe.DEPT_FIELDS[dept])
            self.assertIs(best, right, dept)

    def test_biologist_is_chosen_over_a_namesake_in_the_medical_school(self):
        medic = candidate(works=99, orcid="x", fields=Counter({"Medicine": 99}))
        biologist = candidate(orcid="y", fields=Counter({
            "Biochemistry, Genetics and Molecular Biology": 6, "Medicine": 4}))
        for dept in ("Developmental and Cell Biology", "Ecology and Evolutionary Biology",
                     "Molecular Biology and Biochemistry", "Neurobiology and Behavior",
                     "Systems Biology"):
            best, _ = oe.choose({"m": medic, "b": biologist}, oe.DEPT_FIELDS[dept])
            self.assertIs(best, biologist, dept)


class Resolve(unittest.TestCase):
    PROF = {"name": "James Smith", "email": "jimsmith@uci.edu", "department": "Chemistry"}

    def test_uci_affiliation_must_be_on_the_same_byline(self):
        coauthored = work(insts=())
        coauthored["authorships"][0]["institutions"] = [{"id": oe.UCI}]
        with mock.patch.object(oe, "openalex", side_effect=[[coauthored], []]):
            r = oe.resolve(self.PROF)
        self.assertEqual((r["confidence"], r["notable"]), ("none", None))

    def test_paper_choice(self):
        papers = [work("Namesake's", byline="John Smith", cites=99),
                  work("Off field", field="Medicine", cites=98),
                  work("Thin abstract", words=5, cites=97),
                  work("Middle author", n=9, position="middle", cites=96),
                  work("Led", n=9, cites=10)]
        with mock.patch.object(oe, "openalex", side_effect=[[work()], papers]):
            r = oe.resolve(self.PROF)
        self.assertEqual((r["confidence"], r["notable"]["title"]), ("high", "Led"))

    def test_keeps_every_paper_and_topic(self):
        papers = [work(f"Paper {i}", cites=i) for i in range(7)] + [work("PAPER 6", cites=1)]
        for i, p in enumerate(papers):
            p["topics"] = [{"display_name": "Common"}, {"display_name": f"Topic {i}"}]
        with mock.patch.object(oe, "openalex", side_effect=[[work()], papers]):
            r = oe.resolve(self.PROF)
        self.assertEqual([p["title"] for p in r["papers"]],
                         [f"Paper {i}" for i in range(6, -1, -1)])
        self.assertEqual(r["notable"], r["papers"][0])
        self.assertEqual(r["research_topics"][0], "Common")
        self.assertEqual(len(r["research_topics"]), 8)

    def test_namesakes_paper_in_a_mixed_profile_is_not_used(self):
        """The Peter Li case: right profile, but it also holds a banker's papers."""
        elsewhere = dict(insts=("I999",))
        papers = [work("Namesake's", cites=99, team="Z", **elsewhere),
                  work("Before UCI, same coauthor", cites=10, **elsewhere),
                  work("At UCI", cites=1)]
        with mock.patch.object(oe, "openalex", side_effect=[[work()], papers]):
            r = oe.resolve(self.PROF)
        self.assertEqual(r["notable"]["title"], "Before UCI, same coauthor")
        with mock.patch.object(oe, "openalex", side_effect=[[work()]] + [papers[:1]] * 3):
            r = oe.resolve(self.PROF)
        self.assertEqual((r["confidence"], r["notable"]), ("medium", None))

    def test_author_checked_by_hand_to_be_someone_else_is_not_used(self):
        found = work()
        found["authorships"][0]["author"]["display_name"] = "James Q. Smith"
        wrong = mock.patch.object(
            oe, "WRONG_PERSON", {(self.PROF["email"], "James Q. Smith")})
        with wrong, mock.patch.object(oe, "openalex", side_effect=[[found], []]):
            r = oe.resolve(self.PROF)
        self.assertEqual((r["confidence"], r["papers"], r["openalex_id"]), ("low", [], None))
        self.assertIn("checked by hand", r["match_reason"])

    def test_education_papers_count_only_for_teaching_faculty(self):
        teaching = {**self.PROF, "title": "Associate Professor of Teaching"}
        fields = Counter({oe.EDUCATION: 5})
        self.assertTrue(oe.field_fits(fields, oe.expected_fields(teaching)))
        self.assertFalse(oe.field_fits(fields, oe.expected_fields(self.PROF)))

    def test_shared_author_goes_to_the_exact_name(self):
        rows = [{"name": n, "openalex_id": "A1", "openalex_name": "Jin-Yi Yu",
                 "confidence": "high"} for n in ("Jin Yu", "Jin Yi Yu")]
        oe.reject_shared_authors(rows)
        self.assertEqual([r["confidence"] for r in rows], ["low", "high"])


class Lookup(unittest.TestCase):
    def test_daily_limit_is_an_error_not_an_empty_result(self):
        body = '{"error": "Rate limit exceeded", "reason": "daily_budget"}'
        with mock.patch.object(oe.subprocess, "run", return_value=mock.Mock(stdout=body)), \
                mock.patch.object(oe, "saved_answers", return_value={}):  # not the real file
            with self.assertRaises(oe.DailyLimitReached):
                oe.curl_json("https://api.openalex.org/works?test")


if __name__ == "__main__":
    unittest.main()
