import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from backend.api.server import LiveSite, Site, highlight, make_server


def paper(title, abstract="", doi="https://doi.org/1"):
    return {"title": title, "abstract": abstract, "year": 2024, "doi": doi, "topics": []}


def prof(name, *papers, school="Physical Sciences", department="Chemistry", **extra):
    return {"name": name, "email": "x@uci.edu", "school": school, "department": department,
            "confidence": "high" if papers else "none", "papers": list(papers), **extra}


ADA = prof("Ada One", paper("Melting <i>Glaciers</i>", "Glaciers in Greenland."),
           paper("Coral reefs"))
BEN = prof("Ben Two", school="Biological Sciences", department="Ecology")


class SiteTest(unittest.TestCase):
    def test_search_splits_matches_from_everyone_else(self):
        found = Site([BEN, ADA]).search("glacier")
        self.assertEqual([p["name"] for p in found["matches"]], ["Ada One"])
        self.assertEqual([p["name"] for p in found["others"]], ["Ben Two"])
        self.assertEqual((found["total"], found["with_papers"]), (2, 1))

    def test_shows_only_papers_with_the_students_words(self):
        match = Site([ADA]).search("glacier greenland")["matches"][0]
        self.assertEqual(len(match["papers"]), 1)
        self.assertEqual(match["papers"][0]["title"], [
            {"text": "Melting ", "hit": False}, {"text": "Glaciers", "hit": True}])
        self.assertEqual(match["papers"][0]["words"], ["glacier", "greenland"])

    def test_shows_and_marks_the_related_word_the_paper_uses(self):
        site = Site([ADA], {"melt": "melting:82"})
        paper = site.search("melt")["matches"][0]["papers"][0]
        self.assertEqual(paper["words"], ["melting"])
        self.assertEqual(paper["title"][0], {"text": "Melting", "hit": True})
        draft = site.professor("ada-one", "melt")["draft"]
        self.assertIn("Melting Glaciers", draft["body"])
        self.assertEqual(draft["warning"], "")

    def test_marks_what_an_abbreviation_stands_for(self):
        site = Site([prof("Ada One", paper("Learning to use machine learning"))])
        match = site.search("ML")["matches"][0]
        self.assertEqual(match["matched_terms"], ["machine learning"])
        self.assertIn({"text": "machine learning", "hit": True}, match["papers"][0]["title"])
        memory = Site([prof("Ben Two", paper("Learning in mice", "Machine learning."))])
        title = memory.search("ML")["matches"][0]["papers"][0]["title"]
        self.assertEqual(title, [{"text": "Learning in mice", "hit": False}])

    def test_marks_a_phrase_as_one_piece(self):
        self.assertEqual(highlight("Cold dark matter", {"dark", "matter"}), [
            {"text": "Cold ", "hit": False}, {"text": "dark matter", "hit": True}])

    def test_department_match_lists_no_papers(self):
        match = Site([ADA]).search("chemistry")["matches"][0]
        self.assertEqual((match["matched_terms"], match["papers"]), (["chemistry"], []))

    def test_filters_and_school_list(self):
        found = Site([ADA, BEN]).search(school="Biological Sciences")
        self.assertEqual([p["name"] for p in found["others"]], ["Ben Two"])
        self.assertEqual(found["schools"], [
            {"name": "Biological Sciences", "departments": ["Ecology"]},
            {"name": "Physical Sciences", "departments": ["Chemistry"]}])

    def test_same_name_gets_its_own_address(self):
        site = Site([prof("Ada One"), prof("Ada One", department="Physics")])
        self.assertEqual(site.professor("ada-one-2")["department"], "Physics")
        self.assertIsNone(site.professor("nobody"))

    def test_professor_has_a_draft_about_the_paper(self):
        found = Site([ADA]).professor("ada-one", "glaciers")
        self.assertIn("Melting Glaciers", found["draft"]["body"])
        self.assertEqual(found["draft"]["paper"]["abstract"], "Glaciers in Greenland.")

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

    def test_keeps_the_same_site_while_nothing_changes(self):
        live = LiveSite(self.data)
        self.assertIs(live.get(), live.get())

    def test_answers_over_http(self):
        server = make_server(0, self.data)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}/api/professors"
        with urllib.request.urlopen(f"{base}/ada-one?interest=glaciers") as reply:
            self.assertEqual(json.load(reply)["name"], "Ada One")
        with self.assertRaises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(f"{base}/nobody")
        self.assertEqual(error.exception.code, 404)
        error.exception.close()


if __name__ == "__main__":
    unittest.main()
