"""
Offline tests for the knowledge library, including the retrieval test: typical
questions must find the right entry. Free to run, with no API calls.
"""

import tempfile
import unittest
from pathlib import Path

from box3_advisor import documents, library

COURSE_ARTICLE = next(library.course_dir().glob("*Closing the Gap*.pdf"), None) if library.course_dir().is_dir() else None

# (question, title of an entry that must appear in the top 3)
RETRIEVAL_QUESTIONS = [
    ("strategies for abandoning outdated products", "Retiring a product or practice (Box 2)"),
    ("how should a Box 3 team be managed differently from the core business", "The Three-Box Solution"),
    ("forget borrow learn", "The Three-Box Solution"),
    ("is the timing right for this trend", "Weak signals and trend timing"),
    ("CIPHER contradictions inflections", "Weak signals and trend timing"),
    ("center of excellence for AI", "AI adoption sequence and the three kinds of AI"),
    ("cognitive insight versus process automation", "AI adoption sequence and the three kinds of AI"),
    ("is this product mature or declining", "Product life cycle, the S-curve and disruption"),
    ("cheaper good enough competitor disruption", "Product life cycle, the S-curve and disruption"),
    ("kill criteria for an unproven idea", "Testing unproven ideas"),
    ("should we build or buy from a vendor", "Build, buy or partner, and designing a pilot"),
    ("why pilots never scale", "Build, buy or partner, and designing a pilot"),
    ("people won't adopt the new tool at scale", "Change management when scaling up"),
]


def titles(passages):
    return [p.title for p in passages]


class Retrieval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.empty_course = tempfile.TemporaryDirectory()
        cls.lib = library.Library(course=Path(cls.empty_course.name))

    @classmethod
    def tearDownClass(cls):
        cls.empty_course.cleanup()

    def test_typical_questions_find_the_right_summary(self):
        for question, expected in RETRIEVAL_QUESTIONS:
            with self.subTest(question):
                self.assertIn(expected, titles(self.lib.search(question, 3)))

    def test_every_summary_is_labelled_as_not_course_material(self):
        entries = self.lib.entries()
        self.assertGreaterEqual(len(entries), 8)
        for entry in entries:
            self.assertEqual(entry["kind"], "summary")
            self.assertIn("not course material", entry["source"])

    def test_nonsense_and_empty_queries_return_nothing(self):
        self.assertEqual(self.lib.search("the and of"), [])
        self.assertEqual(self.lib.search("!!! ???"), [])
        # Search syntax in a query is treated as plain words, not as commands.
        for query in ('"; DROP TABLE passages; --', "NEAR(a b) OR *", 'title:"x'):
            self.assertIsInstance(self.lib.search(query), list)
        self.assertEqual(len(self.lib.passages), self.lib._db.execute("SELECT count(*) FROM passages").fetchone()[0])


@unittest.skipUnless(COURSE_ARTICLE, "the course article isn't in course_material/")
class CourseArticle(unittest.TestCase):
    """The article given in class, when it's on this computer."""

    @classmethod
    def setUpClass(cls):
        cls.lib = library.load_library()

    def test_value_questions_find_the_article_first(self):
        for question in (
            "value equation technology adoption strategic alignment",
            "which income statement line could AI move",
            "AI investment not producing financial return",
            "define metrics before building and who signs off",
        ):
            with self.subTest(question):
                top = self.lib.search(question, 3)
                self.assertEqual(top[0].kind, "course")
                self.assertIsNotNone(top[0].page)

    def test_page_footers_are_removed(self):
        for passage in self.lib.passages:
            if passage.kind == "course":
                self.assertNotIn("hbr.org/2026", passage.text)


class CourseUploads(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.course = Path(folder.name)

    def test_upload_is_searchable_and_ranks_above_summaries(self):
        notes = b"## Week 3 notes\nThe professor said Box 2 means selectively forget the past, and retire legacy products."
        self.assertEqual(library.add_course_file("week3.md", notes, self.course), 1)
        lib = library.Library(course=self.course)
        top = lib.search("retire legacy products", 3)
        self.assertEqual(top[0].kind, "course")
        self.assertEqual(top[0].section, "Week 3 notes")
        self.assertIn("course material", top[0].label)

    def test_file_names_cant_escape_the_folder(self):
        library.add_course_file("../../evil.md", b"## x\ntext", self.course)
        self.assertTrue((self.course / "evil.md").exists())
        self.assertFalse((self.course.parent.parent / "evil.md").exists())

    def test_unreadable_or_unsupported_files_are_rejected_and_not_saved(self):
        with self.assertRaises(documents.DocumentError):
            library.add_course_file("slides.pptx", b"data", self.course)
        with self.assertRaises(documents.DocumentError):
            library.add_course_file("broken.pdf", b"not a pdf", self.course)
        self.assertEqual(list(self.course.iterdir()), [])

    def test_removing_a_file_removes_it_from_search(self):
        library.add_course_file("notes.md", b"## Pricing\nDynamic pricing experiments", self.course)
        library.remove_course_file("notes.md", self.course)
        found = library.Library(course=self.course).search("dynamic pricing experiments")
        self.assertEqual([p for p in found if p.kind == "course"], [])

    def test_cache_rebuilds_when_files_change(self):
        first = library.load_library(course=self.course)
        self.assertIs(first, library.load_library(course=self.course))
        library.add_course_file("new.md", b"## Topic\nQuantum sensing notes", self.course)
        second = library.load_library(course=self.course)
        self.assertIsNot(first, second)
        self.assertTrue(second.search("quantum sensing"))

    def test_long_sections_are_split(self):
        long = ("## Long\n" + "\n\n".join("Paragraph about pilots and metrics. " * 20 for _ in range(6))).encode()
        self.assertGreater(library.add_course_file("long.md", long, self.course), 1)


if __name__ == "__main__":
    unittest.main()
