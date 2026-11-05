"""Offline tests. Run from the project root: python -m unittest discover -s tests -t ."""

import unittest
from unittest import mock

import requests

from box3_advisor import research
from box3_advisor.dossier import build_classification_prompt, build_dossier

HIT = {
    "_id": "0000028412-17-000121:exhibit991.htm",
    "_source": {
        "ciks": ["0000028412"],
        "adsh": "0000028412-17-000121",
        "display_names": ["COMERICA INC"],
        "form": "8-K",
        "root_forms": ["8-K"],
        "file_date": "2017-10-19",
        "file_description": "EX-99.1",
    },
}


class PhraseCandidates(unittest.TestCase):
    def test_whole_query_first_then_narrower(self):
        phrases = research.phrase_candidates("large quantitative models enterprise forecasting")
        self.assertEqual(phrases[0], "large quantitative models enterprise forecasting")
        self.assertIn("large quantitative models", phrases)

    def test_never_narrower_than_three_words(self):
        for phrase in research.phrase_candidates("one two three four five"):
            self.assertGreaterEqual(len(phrase.split()), 3)

    def test_short_query_is_kept_whole(self):
        self.assertEqual(research.phrase_candidates("quantum sensing"), ["quantum sensing"])

    def test_skips_phrases_with_stopword_edges(self):
        phrases = research.phrase_candidates("models for enterprise forecasting tools")
        self.assertNotIn("for enterprise forecasting", phrases)
        self.assertIn("enterprise forecasting tools", phrases)

    def test_strips_user_quotes_and_handles_empty(self):
        self.assertEqual(research.phrase_candidates('"speech reasoning models"'),
                         ["speech reasoning models"])
        self.assertEqual(research.phrase_candidates("   "), [])


class SecParsing(unittest.TestCase):
    def test_url_uses_cik_and_undashed_accession(self):
        self.assertEqual(
            research.sec_filing_url(HIT),
            "https://www.sec.gov/Archives/edgar/data/28412/000002841217000121/exhibit991.htm",
        )

    def test_url_is_blank_without_cik(self):
        self.assertEqual(research.sec_filing_url({"_id": "1-2-3:x.htm", "_source": {}}), "")

    def test_snippet_includes_form(self):
        self.assertEqual(research._sec_hit_to_signal(HIT).snippet,
                         "Form 8-K filed 2017-10-19 (EX-99.1)")

    def test_tolerates_missing_fields(self):
        signal = research._sec_hit_to_signal({"_id": "", "_source": {"display_names": []}})
        self.assertEqual(signal.title, "")

    def test_one_filing_listed_once_and_phrase_recorded(self):
        second_doc = {"_id": "0000028412-17-000121:other.htm", "_source": HIT["_source"]}
        empty = mock.Mock(status_code=200, json=lambda: {"hits": {"hits": []}})
        found = mock.Mock(status_code=200, json=lambda: {"hits": {"hits": [HIT, second_doc]}})
        # Phrases tried: the 4-word query, then "alpha beta gamma".
        with mock.patch.object(research.requests, "get", side_effect=[empty, found]) as get, \
                mock.patch.object(research.time, "sleep"):
            signals = research.search_sec_edgar("alpha beta gamma delta")
        self.assertEqual(len(signals), 1)
        self.assertEqual(signals[0].matched_phrase, "alpha beta gamma")
        self.assertEqual(get.call_args.kwargs["params"]["q"], '"alpha beta gamma"')


class ArxivFallback(unittest.TestCase):
    FEED = (
        '<feed xmlns="http://www.w3.org/2005/Atom">%s</feed>'
    )
    ENTRY = "<entry><title>Paper</title><id>http://arxiv.org/abs/1</id></entry>"

    def test_uses_all_words_only_after_phrases_fail(self):
        empty = mock.Mock(status_code=200, text=self.FEED % "")
        found = mock.Mock(status_code=200, text=self.FEED % self.ENTRY)
        # Phrases tried first: the full query, then "twin for logistics".
        with mock.patch.object(research.requests, "get", side_effect=[empty, empty, found]) as get, \
                mock.patch.object(research.time, "sleep"):
            signals = research.search_arxiv("digital twin for logistics")
        self.assertEqual(get.call_count, 3)
        self.assertEqual(get.call_args.kwargs["params"]["search_query"],
                         "all:digital AND all:twin AND all:logistics")
        self.assertTrue(signals[0].matched_all_words)

    def test_all_words_match_is_disclosed(self):
        signal = research.Signal("arxiv", "t", "s", matched_all_words=True)
        with mock.patch.object(research, "search_web", return_value=[]), \
                mock.patch.object(research, "search_arxiv", return_value=[signal]), \
                mock.patch.object(research.time, "sleep"):
            bundle = research.gather("alpha beta", include_sec=False)
        self.assertTrue(any("in any order" in n for n in bundle.notes))


class Retry(unittest.TestCase):
    def test_retries_once_on_server_error(self):
        bad, good = mock.Mock(status_code=500), mock.Mock(status_code=200)
        with mock.patch.object(research.requests, "get", side_effect=[bad, good]) as get, \
                mock.patch.object(research.time, "sleep"):
            self.assertIs(research._get("https://example.test"), good)
        self.assertEqual(get.call_count, 2)


class Gather(unittest.TestCase):
    def run_gather(self, sec=None, arxiv=None):
        with mock.patch.object(research, "search_web", return_value=[]), \
                mock.patch.object(research, "search_sec_edgar", **(sec or {"return_value": []})), \
                mock.patch.object(research, "search_arxiv", **(arxiv or {"return_value": []})), \
                mock.patch.object(research.time, "sleep"):
            return research.gather("alpha beta gamma delta")

    def test_empty_source_is_reported_not_silent(self):
        bundle = self.run_gather()
        self.assertEqual(bundle.errors, [])
        self.assertTrue(any(n.startswith("SEC EDGAR: no matches") for n in bundle.notes))
        self.assertIn("SEC EDGAR: no matches", build_dossier(bundle))
        self.assertIn("SEC EDGAR: no matches", build_classification_prompt(bundle))

    def test_narrower_phrase_is_disclosed(self):
        signal = research.Signal("arxiv", "t", "s", matched_phrase="alpha beta gamma")
        bundle = self.run_gather(arxiv={"return_value": [signal]})
        self.assertTrue(any('narrower phrase "alpha beta gamma"' in n for n in bundle.notes))

    def test_certificate_failure_gets_a_specific_message(self):
        bundle = self.run_gather(sec={"side_effect": requests.exceptions.SSLError("bad cert")})
        self.assertEqual(len(bundle.errors), 1)
        self.assertIn("certificate could not be verified", bundle.errors[0])


if __name__ == "__main__":
    unittest.main()
