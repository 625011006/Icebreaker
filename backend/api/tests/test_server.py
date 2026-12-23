import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from backend.api.server import LiveSite, Site, highlight, make_server
from backend.draft.formats import FORMATS


def paper(title, abstract="", doi="https://doi.org/1"):
    return {"title": title, "abstract": abstract, "year": 2024, "doi": doi, "topics": []}


def prof(name, *papers, school="Physical Sciences", department="Chemistry", **extra):
    return {"name": name, "email": "x@uci.edu", "school": school, "department": department,
            "confidence": "high" if papers else "none", "papers": list(papers), **extra}


ADA = prof("Ada One", paper("Melting <i>Glaciers</i>", "Glaciers in Greenland."),
           paper("Coral reefs"))
BEN = prof("Ben Two", school="Biological Sciences", department="Ecology")


class SiteTest(unittest.TestCase):
    def test_search_lists_only_those_who_match(self):
        found = Site([BEN, ADA]).search("glacier")
        self.assertEqual([p["name"] for p in found["people"]], ["Ada One"])
        self.assertEqual((found["matching"], found["listed"]), (1, 1))
        self.assertEqual((found["total"], found["with_papers"]), (2, 1))

    def test_lists_everyone_when_nobody_matches(self):
        found = Site([BEN, ADA]).search("volcanoes")
        self.assertEqual([p["name"] for p in found["people"]], ["Ada One", "Ben Two"])
        self.assertEqual((found["matching"], found["listed"]), (0, 2))

    def test_a_long_list_comes_in_parts(self):
        site = Site([prof(f"P{n} X", paper("Coral")) for n in range(9)])
        found = site.search("coral", limit=4)
        self.assertEqual((len(found["people"]), found["listed"]), (4, 9))

    def test_shows_only_papers_with_the_students_words(self):
        match = Site([ADA]).search("glacier greenland")["people"][0]
        self.assertEqual(len(match["papers"]), 1)
        self.assertEqual(match["papers"][0]["title"], [
            {"text": "Melting ", "hit": False}, {"text": "Glaciers", "hit": True}])
        self.assertEqual(match["papers"][0]["words"], ["glacier", "greenland"])

    def test_shows_and_marks_the_related_word_the_paper_uses(self):
        site = Site([ADA], {"melt": "melting:82"})
        paper = site.search("melt")["people"][0]["papers"][0]
        self.assertEqual(paper["words"], ["melting"])
        self.assertEqual(paper["title"][0], {"text": "Melting", "hit": True})
        draft = site.professor("ada-one", "melt")["draft"]
        self.assertIn("Melting Glaciers", draft["formats"][0]["body"])
        self.assertEqual(draft["warning"], "")

    def test_marks_what_an_abbreviation_stands_for(self):
        site = Site([prof("Ada One", paper("Learning to use machine learning"))])
        match = site.search("ML")["people"][0]
        self.assertEqual(match["matched_terms"], ["machine learning"])
        self.assertIn({"text": "machine learning", "hit": True}, match["papers"][0]["title"])
        memory = Site([prof("Ben Two", paper("Learning in mice", "Machine learning."))])
        title = memory.search("ML")["people"][0]["papers"][0]["title"]
        self.assertEqual(title, [{"text": "Learning in mice", "hit": False}])

    def test_marks_a_phrase_as_one_piece(self):
        self.assertEqual(highlight("Cold dark matter", {"dark", "matter"}), [
            {"text": "Cold ", "hit": False}, {"text": "dark matter", "hit": True}])

    def test_department_match_lists_no_papers(self):
        match = Site([ADA]).search("chemistry")["people"][0]
        self.assertEqual((match["matched_terms"], match["papers"]), (["chemistry"], []))

    def test_filters_and_school_list(self):
        found = Site([ADA, BEN]).search(school="Biological Sciences")
        self.assertEqual([p["name"] for p in found["people"]], ["Ben Two"])
        self.assertEqual(found["schools"], [
            {"name": "Biological Sciences", "departments": ["Ecology"]},
            {"name": "Physical Sciences", "departments": ["Chemistry"]}])

    def test_professors_choose_how_they_are_listed(self):
        cat = prof("Cat Three", paper("Glaciers"), email="Cat@uci.edu")
        dan = prof("Dan Four", paper("Glaciers"), email="dan@uci.edu")
        site = Site([ADA, BEN, cat, dan])
        profiles = {"cat@uci.edu": {"taking": "yes", "opening": "Two students"},
                    "dan@uci.edu": {"hidden": True, "taking": "yes"}}

        def names(**asked):
            return {p["name"] for p in site.search(profiles=profiles, **asked)["people"]}

        self.assertEqual(names(interest="glaciers"), {"Ada One", "Cat Three"})
        self.assertEqual(names(), {"Ada One", "Ben Two", "Cat Three"})
        self.assertEqual(names(interest="glaciers", only="taking"), {"Cat Three"})
        self.assertEqual(names(only="opening"), {"Cat Three"})
        found = site.search("glaciers", profiles=profiles)
        self.assertEqual(found["counts"], {"taking": 1, "opening": 1})
        # A search with matches never falls back to those who don't match.
        self.assertEqual(names(interest="coral", only="taking"), set())

    def test_suggests_matches_first_and_then_the_major(self):
        cat = prof("Cat Three", paper("Volcanoes"), department="Physics")
        dan = prof("Dan Four", department="Physics")
        eve = prof("Eve Five", department="History")
        site = Site([dan, eve, cat, ADA, BEN])

        def names(*asked, **more):
            return [p["name"] for p in site.suggest(*asked, **more)["people"]]

        # Those with papers come before those without, and nobody comes from elsewhere.
        self.assertEqual(names("", ["Physics"]), ["Cat Three", "Dan Four"])
        self.assertEqual(names("glaciers", ["Physics"]), ["Ada One", "Cat Three", "Dan Four"])
        self.assertEqual(names("", ["Physics"], busy=["cat-three"]), ["Dan Four", "Cat Three"])
        self.assertEqual(len(names()), 5)
        first = site.suggest("glaciers", ["Physics"])["people"][0]
        self.assertEqual((first["matched_terms"], first["paper"]),
                         (["glaciers"], "Melting Glaciers"))

    def test_suggestions_respect_what_professors_chose(self):
        people = [prof(f"{n} X", paper("Coral"), email=f"{n.lower()}@uci.edu")
                  for n in ("Ann", "Bob", "Cid", "Dee")]
        profiles = {"ann@uci.edu": {"hidden": True}, "bob@uci.edu": {"taking": "no"},
                    "dee@uci.edu": {"taking": "yes"}}
        for interest in ("", "coral"):
            found = Site(people).suggest(interest, ["Chemistry"], profiles=profiles)["people"]
            self.assertEqual({p["name"] for p in found}, {"Cid X", "Dee X"})
        self.assertEqual(Site(people).suggest("", ["Chemistry"], profiles=profiles)
                         ["people"][0]["name"], "Dee X")

    def test_students_of_one_major_get_different_suggestions(self):
        site = Site([prof(f"P{n} X", paper("Coral")) for n in range(40)])

        def ids(seed):
            return [p["id"] for p in site.suggest("", ["Chemistry"], seed)["people"]]

        self.assertEqual(ids("ana"), ids("ana"))
        self.assertGreater(len({p for n in range(20) for p in ids(str(n))}), 25)

    def test_the_major_settles_only_close_calls(self):
        near = prof("Near One", paper("Coral reefs", "Coral."), department="Physics")
        far = prof("Far Two", paper("Coral reefs", "Coral."))
        site = Site([far, near])
        for major in ("Physics", "Chemistry"):
            self.assertEqual(site.suggest("coral", [major])["people"][0]["department"], major)

    def test_finds_a_professors_own_listing(self):
        site = Site([prof("Cat Three", email="Cat@uci.edu")])
        self.assertEqual(site.listing(["x@uci.edu", "cat@uci.edu"])["person"]["id"], "cat-three")
        self.assertIsNone(site.listing(["x@uci.edu"])["person"])

    def test_same_name_gets_its_own_address(self):
        site = Site([prof("Ada One"), prof("Ada One", department="Physics")])
        self.assertEqual(site.professor("ada-one-2")["department"], "Physics")
        self.assertIsNone(site.professor("nobody"))

    def test_professor_has_a_draft_about_the_paper(self):
        found = Site([ADA]).professor("ada-one", "glaciers")
        formats = found["draft"]["formats"]
        self.assertEqual({f["name"] for f in formats}, {f.name for f in FORMATS})
        for f in formats:
            self.assertIn("Melting Glaciers", f["body"])
        self.assertEqual(found["draft"]["paper"]["abstract"], "Glaciers in Greenland.")

    def test_the_first_format_varies(self):
        site = Site([ADA])
        firsts = {site.professor("ada-one", "glaciers")["draft"]["formats"][0]["name"]
                  for _ in range(60)}
        self.assertGreater(len(firsts), 10)

    def test_thin_summary_and_unsafe_link_are_left_out(self):
        site = Site([prof("Ada One", paper("Glaciers", doi="javascript:alert(1)"),
                          summary={"groundable": False, "research_summary": "Thin."})])
        found = site.professor("ada-one", "glaciers")
        self.assertEqual((found["summary"], found["papers"][0]["url"]), ("", ""))


class ServerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.file = self.data / "professors_summarized.json"
        self.file.write_text(json.dumps([ADA]))

    def test_new_data_shows_without_a_restart(self):
        live = LiveSite(self.data)
        self.assertEqual(live.get().search()["total"], 1)
        self.file.write_text(json.dumps([ADA, BEN])[:-9])  # still being written
        self.assertEqual(live.get().search()["total"], 1)
        self.file.write_text(json.dumps([ADA, BEN]))
        self.assertEqual([s["name"] for s in live.get().search()["schools"]],
                         ["Biological Sciences", "Physical Sciences"])

    def test_search_file_works_without_the_data_it_was_made_from(self):
        LiveSite(self.data)
        self.file.unlink()
        self.assertEqual(LiveSite(self.data).get().search()["with_papers"], 1)
        # A server has the roster from GitHub, which says less than the file.
        (self.data / "professors.csv").write_text("name\nBen Two\n")
        self.assertEqual(LiveSite(self.data).get().search()["with_papers"], 1)

    def test_a_damaged_search_file_is_made_again(self):
        (self.data / "search.db").write_text("oops")
        self.assertEqual(LiveSite(self.data).get().search()["total"], 1)

    def test_keeps_the_same_site_while_nothing_changes(self):
        live = LiveSite(self.data)
        self.assertIs(live.get(), live.get())

    def test_answers_over_http(self):
        server = make_server(0, self.data)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def ask(path, body):
            url = f"http://127.0.0.1:{server.server_port}{path}"
            with urllib.request.urlopen(url, body and body.encode()) as reply:
                return json.load(reply)

        found = ask("/api/professor", '{"id": "ada-one", "interest": "glaciers"}')
        self.assertEqual(found["name"], "Ada One")
        found = ask("/api/search", '{"interest": 5, "limit": "all"}')
        self.assertEqual(found["listed"], 1)
        found = ask("/api/suggest", '{"departments": "x", "busy": [5], "profiles": 1}')
        self.assertEqual(len(found["people"]), 1)
        formats = ask("/api/formats", "{}")["formats"]
        self.assertEqual([f["name"] for f in formats], [f.name for f in FORMATS])
        self.assertTrue(all(f["body"] and f["good_for"] for f in formats))
        for path, body in (("/api/professor", '{"id": "nobody"}'), ("/api/search", None),
                           ("/api/search", "[]"), ("/api/search", "{oops"), ("/", "{}")):
            with self.assertRaises(urllib.error.HTTPError, msg=(path, body)) as error:
                ask(path, body)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()


if __name__ == "__main__":
    unittest.main()
