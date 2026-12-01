"""Regression tests for the DBI skeletons (src/dbi/generator.py) and the
akuankka.fi story-code mapping (src/scrapers/fi.py).

    python -m unittest discover -s tests/regression -v
"""
import os
import tempfile
import unittest

from fake_inducks import FakeInducks
from src.dbi.generator import generate_dbi_skeleton
from src.dbi.utils import parse_issue_code_from_block, split_dbi_blocks
from src.scrapers import fi


class DbiSkeleton(unittest.TestCase):
    def setUp(self):
        self.db = FakeInducks().__enter__()
        self.cwd = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)  # the generator writes issues/<cc>.dbi here

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()
        self.db.__exit__(None, None, None)

    def test_no_entry_for_a_publication_without_issue_number(self):
        # Was "BIG          h3 Topolino Sosia di Re Sorcio" in production.
        info = {"title": "Topolino Sosia di Re Sorcio", "issue_path": "it/BIG"}
        self.assertIsNone(generate_dbi_skeleton(info, "it"))
        self.assertFalse(os.path.exists(os.path.join("issues", "it.dbi")))

    def test_no_entry_for_an_unknown_issue(self):
        # Was "UNK_340418   h3 Terravento": a shop product id, not an issue.
        info = {"title": "Terravento", "issue_path": "it/UNK_340418"}
        self.assertIsNone(generate_dbi_skeleton(info, "it"))

    def test_story_entries_by_page(self):
        info = {"title": "Topolino 3701", "issue_path": "it/TL 3701", "pages": 164,
                "stories": [{"title": "Uno", "story_code": "I TL 3701-1", "pages": 30, "start_page": 5},
                            {"title": "Due", "story_code": "I TL 3701-2", "pages": 20}]}
        lines = generate_dbi_skeleton(info, "it").splitlines()
        self.assertTrue(lines[2].startswith("TL 3701p005 I TL 3701-1"))
        self.assertTrue(lines[3].startswith("TL 3701p035 I TL 3701-2"))

    def test_story_entries_by_letter_when_positions_unknown(self):
        info = {"title": "Aku Ankka 42/26", "issue_path": "fi/AA2026-42", "cover_code": "HC DD2025-38",
                "page_positions_unknown": True,
                "stories": [{"title": "H.A.M.S.T.E.R.I.", "story_code": "H 2013-227", "pages": 1},
                            {"title": "Viikon visa", "story_code": "", "pages": 1}]}
        lines = generate_dbi_skeleton(info, "fi").splitlines()
        self.assertTrue(lines[1].startswith("AA2026-42a  HC DD2025-38"))
        self.assertTrue(lines[2].startswith("AA2026-42b  H 2013-227"))
        self.assertTrue(lines[3].startswith("AA2026-42c "))

    # Codes hold spaces ("PM  557"): the file used to be read as one block,
    # so a re-detected issue was appended again instead of replacing itself.
    def test_one_code_one_entry(self):
        for title in ("Topolino 3700 con i Dadi da Gioco", "Topolino 3700"):
            generate_dbi_skeleton({"title": title, "issue_path": "it/TL 3700"}, "it")
        generate_dbi_skeleton({"title": "Paperino 557", "issue_path": "it/PM  557"}, "it")
        with open(os.path.join("issues", "it.dbi"), encoding="utf-8") as f:
            blocks = split_dbi_blocks(f.read())
        self.assertEqual([parse_issue_code_from_block(b) for b in blocks], ["PM  557", "TL 3700"])
        self.assertIn("h3 Topolino 3700 [inx:-]", blocks[1])
        # Columns stay aligned whatever the spacing: "h" at position 14.
        self.assertEqual(blocks[0].split("\n")[0].index("h3"), 13)


class AkuankkaStoryCodes(unittest.TestCase):
    def test_issue_path(self):
        self.assertEqual(fi._issue_path("fi-aa2026-42"), "fi/AA2026-42")
        self.assertEqual(fi._issue_path("fi-aatk561"), "fi/AATK561")

    def test_lost_padding_is_recovered_from_the_database(self):
        with FakeInducks():
            codes = fi._resolve_storycodes(["i-pka-42-1", "h-2013-227", "hc-dd2025-38", "ip-3681-a", "kansi-561"])
        self.assertEqual(codes["i-pka-42-1"], "I PKA  42-1")
        self.assertEqual(codes["h-2013-227"], "H 2013-227")
        self.assertEqual(codes["hc-dd2025-38"], "HC DD2025-38")
        # Site-made serial codes are left blank, never guessed.
        self.assertEqual(codes["ip-3681-a"], "")
        self.assertEqual(codes["kansi-561"], "")




class GreekEnricherTests(unittest.TestCase):
    def test_parse_kathimerini_stories_komix(self):
        from src.gr_enricher import parse_kathimerini_stories
        sample_html = """
        <p>Η περιπέτεια και το γέλιο συνεχίζονται στις νέες ιστορίες Κόμιξ που κυκλοφορούν στα περίπτερα.</p>
        <p>ΕΝΑ ΜΩΡΟ ΓΙΑ ΔΥΟ Two Men and a Baby: Μια ιστορία του David Gerstein, από το πενάκι του Vicar</p>
        <p>ΟΙ ΜΑΓΙΣΣΕΣ ΤΟΥ ΚΑΣΤΡΟΥ ΜΑΛΚΟΤ The Witches of Malcot Castle: Ένα σενάριο του Lars Jensen εικονογραφημένο από τον Marco Rota</p>
        <p>Η ΤΕΛΕΙΑ ΛΗΣΤΕΙΑ, ΑΚΟΜΑ ΠΙΟ ΤΕΛΕΙΑ! Well Enough: Μια ιστορία που έγραψαν οι Joel Katz και Jack Sutter</p>
        """
        stories = parse_kathimerini_stories(sample_html)
        self.assertEqual(len(stories), 3)
        self.assertEqual(stories[0]["title"], "ΕΝΑ ΜΩΡΟ ΓΙΑ ΔΥΟ")
        self.assertEqual(stories[0]["orig_title"], "Two Men and a Baby")
        self.assertEqual(stories[1]["title"], "ΟΙ ΜΑΓΙΣΣΕΣ ΤΟΥ ΚΑΣΤΡΟΥ ΜΑΛΚΟΤ")
        self.assertEqual(stories[1]["orig_title"], "The Witches of Malcot Castle")
        self.assertEqual(stories[2]["title"], "Η ΤΕΛΕΙΑ ΛΗΣΤΕΙΑ, ΑΚΟΜΑ ΠΙΟ ΤΕΛΕΙΑ!")
        self.assertEqual(stories[2]["orig_title"], "Well Enough")

    def test_parse_kathimerini_stories_numbered(self):
        from src.gr_enricher import parse_kathimerini_stories
        sample_html = """
        <p>07 ΤΖΩΝ ΡΟΜΠΑΞ Η ΜΠΑΛΑΝΤΑ ΤΟΥ ΤΖΩΝ ΡΟΜΠΑΞ</p>
        <p>47 ΜΙΚΡΟΙ ΕΞΕΡΕΥΝΗΤΕΣ ΤΟ ΑΡΧΙΠΕΛΑΓΟΣ ΤΩΝ ΧΕΛΩΝΩΝ Α ‘ μέρος</p>
        <p>73 ΜΙΚΡΟΙ ΕΞΕΡΕΥΝΗΤΕΣ ΤΟ ΑΡΧΙΠΕΛΑΓΟΣ ΤΩΝ ΧΕΛΩΝΩΝ Β’ μέρος</p>
        """
        stories = parse_kathimerini_stories(sample_html)
        self.assertEqual(len(stories), 3)
        self.assertEqual(stories[0]["start_page"], 7)
        self.assertEqual(stories[0]["title"], "Η ΜΠΑΛΑΝΤΑ ΤΟΥ ΤΖΩΝ ΡΟΜΠΑΞ")
        self.assertEqual(stories[1]["start_page"], 47)
        self.assertEqual(stories[1]["title"], "ΤΟ ΑΡΧΙΠΕΛΑΓΟΣ ΤΩΝ ΧΕΛΩΝΩΝ Α")
        self.assertEqual(stories[2]["start_page"], 73)

    def test_fetch_pressreader_manifest_fast_mocked(self):
        from unittest.mock import MagicMock
        from src.gr_enricher import fetch_pressreader_issue_manifest

        mock_session = MagicMock()
        mock_auth_resp = MagicMock()
        mock_auth_resp.status_code = 200
        mock_auth_resp.json.return_value = {"bearerToken": "mock_token"}

        mock_info_resp = MagicMock()
        mock_info_resp.status_code = 200
        mock_info_resp.json.return_value = {
            "Pages": 100,
            "Issue": {"Issue": "464b2026103000000000001001", "IssueDate": "2026-10-30T00:00:00"}
        }

        mock_pk_resp = MagicMock()
        mock_pk_resp.status_code = 200
        mock_pk_resp.json.return_value = {
            "PageKeys": [
                {"PageNumber": 1, "Key": "key1"},
                {"PageNumber": 2, "Key": "key2"},
                {"PageNumber": 3, "Key": "key3"},
                {"PageNumber": 4, "Key": "key4"},
            ]
        }

        mock_session.post.return_value = mock_auth_resp
        mock_session.get.side_effect = [mock_info_resp, mock_pk_resp]

        manifest = fetch_pressreader_issue_manifest("464B", "miky-maous", session=mock_session)
        self.assertIsNotNone(manifest)
        self.assertEqual(manifest["total_pages"], 100)
        self.assertTrue(manifest["pages"][1]["is_hd"])
        self.assertTrue(manifest["pages"][3]["is_hd"])
        self.assertFalse(manifest["pages"][5]["is_hd"])
        self.assertIn("key3", manifest["summary_page_url"])
        self.assertEqual(len(manifest["pages"]), 100)

    def test_cover_xapp_only_for_inedit_covers_via_vision(self):
        from unittest.mock import patch, MagicMock
        from src.dbi.generator import generate_dbi_skeleton
        from fake_inducks import FakeInducks

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"fake-jpeg"
        mock_session = MagicMock()
        mock_session.get.return_value = mock_resp

        import os, tempfile
        from src.utils import fetch_image_bytes
        fetch_image_bytes.cache_clear()
        with FakeInducks(), tempfile.TemporaryDirectory() as tmpdir:
            old_cwd = os.getcwd()
            os.chdir(tmpdir)
            try:
                info_inedit = {
                    "title": "Topolino 3701",
                    "date": "2026-11-18",
                    "price": "3,50 €",
                    "cover_url": "https://example.com/cov.jpg",
                }
                fake_vision = MagicMock()
                fake_vision.detect_cover_characters.return_value = ["MM", "GO"]
                with patch("src.utils.get_session", return_value=mock_session), \
                     patch.dict("sys.modules", {"inducks_dbi.vision": fake_vision}):
                    block = generate_dbi_skeleton(info_inedit, publication_type="it")
                    fake_vision.detect_cover_characters.assert_called_once_with(b"fake-jpeg")
                    self.assertIn("IC TL 3701", block)
                    self.assertIn("[xapp:MM,GO]", block)

                info_reprint = {
                    "title": "Topolino 3701",
                    "date": "2026-11-18",
                    "price": "3,50 €",
                    "cover_code": "IC TL 3700",
                    "characters": [{"code": "MM"}],
                }
                block2 = generate_dbi_skeleton(info_reprint, publication_type="it")
                self.assertNotIn("[xapp:", block2)
            finally:
                os.chdir(old_cwd)

    def test_match_komix_story_resolves_english_title_and_pages(self):
        from src.gr_enricher import match_komix_story
        from tests.regression.fake_inducks import FakeInducks
        with FakeInducks():
            match = match_komix_story({"title": "Duck of Thunder"})
        self.assertEqual(match["story_code"], "D 2010-069")
        self.assertEqual(match["pages"], 21)

    def test_strip_hero_prefix_uses_inducks_charactername(self):
        from src.dbi.story_rules import strip_hero_prefix
        from tests.regression.fake_inducks import FakeInducks
        with FakeInducks():
            title_el, code_el = strip_hero_prefix("ΦΑΝΤΟΜ ΝΤΑΚ Ο ΗΡΩΑΣ ΚΑΙ Ο ΝΤΕΤΕΚΤΙΒ", language_code="el")
            title_it, code_it = strip_hero_prefix("TOPOLINO E IL MISTERO", language_code="it")
        self.assertEqual(title_el, "Ο ΗΡΩΑΣ ΚΑΙ Ο ΝΤΕΤΕΚΤΙΒ")
        self.assertEqual(code_el, "PK")
        self.assertEqual(title_it, "E IL MISTERO")
        self.assertEqual(code_it, "MM")

    def test_ltb_enricher_extracts_og_image_cover_url(self):
        from bs4 import BeautifulSoup
        from src.ltb_enricher import _parse_cover_url
        soup = BeautifulSoup(
            '<meta property="og:image" content="https://www.lustiges-taschenbuch.de/sites/default/files/cover/LTB-618.jpg">',
            "html.parser",
        )
        self.assertEqual(
            _parse_cover_url(soup),
            "https://www.lustiges-taschenbuch.de/sites/default/files/cover/LTB-618.jpg",
        )

    def test_build_ltb_url_handles_unspaced_issue_codes(self):
        from src.ltb_enricher import _build_ltb_url
        self.assertEqual(
            _build_ltb_url("de/LTBE100"),
            "https://www.lustiges-taschenbuch.de/ausgaben/nebenreihen/enten-edition/band-100",
        )
        self.assertEqual(
            _build_ltb_url("de/LTB 618"),
            "https://www.lustiges-taschenbuch.de/ausgaben/alle-ausgaben/ltb-618",
        )

    def test_inedit_cover_code_handles_unspaced_issue_path(self):
        from src.dbi.generator import _inedit_cover_code
        with FakeInducks():
            self.assertEqual(_inedit_cover_code("de/LTBE100", "LTBE100"), "DC LTBE100")
            self.assertEqual(_inedit_cover_code("fi/AA2026-42", "AA2026-42"), "FC AA2026-42")

    def test_infer_publication_cover_character_for_dedicated_series(self):
        import sqlite3
        from unittest.mock import patch
        from src.dbi.story_rules import infer_publication_cover_character
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
            CREATE TABLE inducks_issue (issuecode TEXT, publicationcode TEXT);
            CREATE TABLE inducks_entry (entrycode TEXT, issuecode TEXT, storyversioncode TEXT, position TEXT);
            CREATE TABLE inducks_appearance (storyversioncode TEXT, charactercode TEXT);
        """)
        for n in range(110, 116):
            conn.execute("INSERT INTO inducks_issue VALUES (?, 'it/PPK')", (f"it/PPK {n}",))
            conn.execute("INSERT INTO inducks_entry VALUES (?, ?, ?, 'a')", (f"it/PPK {n}a", f"it/PPK {n}", f"IC PPK {n}"))
            conn.execute("INSERT INTO inducks_appearance VALUES (?, 'PK')", (f"IC PPK {n}",))
        q = lambda sql, params=(): conn.execute(sql, params).fetchall()
        with patch("src.dbi.story_rules._query", q):
            self.assertEqual(infer_publication_cover_character("it/PPK 120"), "PK")

    def test_cover_reprint_of_emits_question_mark_and_re_tag(self):
        from src.dbi.generator import generate_dbi_skeleton
        with FakeInducks(), tempfile.TemporaryDirectory() as tmpdir:
            old_cwd = os.getcwd()
            os.chdir(tmpdir)
            try:
                block = generate_dbi_skeleton(
                    {
                        "title": "Lustiges Taschenbuch 613",
                        "date": "2026-11-29",
                        "price": "8.99 EUR",
                        "cover_reprint_of": "dk/AA2026-48a",
                        "_skip_vision": True,
                    },
                    publication_type="de",
                )
                self.assertIn("LTB 613a    ?", block)
                self.assertIn("[re:dk/AA2026-48a]", block)
            finally:
                os.chdir(old_cwd)

    def test_resolve_stories_by_title_normalizes_curly_apostrophe(self):
        from src.dbi.story_rules import resolve_stories_by_title
        with FakeInducks():
            # Add a story with straight apostrophe to FakeInducks
            # and resolve a curly-apostrophe title against it.
            from tests.regression import fake_inducks as _fi
            _ = _fi
        import sqlite3
        from unittest.mock import patch
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE inducks_story (storycode TEXT, title TEXT)")
        conn.execute("CREATE TABLE inducks_storyversion (storyversioncode TEXT, storycode TEXT, entirepages TEXT)")
        conn.execute("INSERT INTO inducks_story VALUES ('D 97144', \"Here's Looking at You, Kid\")")
        conn.execute("INSERT INTO inducks_storyversion VALUES ('D 97144', 'D 97144', '8')")
        q = lambda sql, params=(): conn.execute(sql, params).fetchall()
        stories = [{"title": "ΚΟΙΤΑ ΜΕ ΣΤΑ ΜΑΤΙΑ, ΜΙΚΡΕ!", "orig_title": "Here\u2019s Looking at You, Kid"}]
        with patch("src.dbi.story_rules._query", q):
            resolve_stories_by_title(stories)
        self.assertEqual(stories[0]["story_code"], "D 97144")
        self.assertEqual(stories[0]["pages"], 8)


if __name__ == "__main__":
    unittest.main()
