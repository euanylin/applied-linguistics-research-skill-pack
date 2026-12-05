"""Synthetic publisher metadata tests and checks on the documented journal rule boundaries."""
import hashlib
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
language = runpy.run_path(str(ROOT / "tests/results/corpus-language/check.py"))["publisher_language"]


class FollowupChecks(unittest.TestCase):
    xml = (b'<article xml:lang="EN"><front><article-meta><article-id pub-id-type="doi">'
           b'10.1234/example</article-id></article-meta></front><body><p>Example.</p></body></article>')

    def check_source(self, source, expected_bytes=None):
        paper = {"paper_id": "synthetic", "doi": "10.1234/example",
                 "source_sha256": hashlib.sha256(source if expected_bytes is None else expected_bytes).hexdigest()}
        return language(paper, source)

    def test_article_language_matches_publisher_identity(self):
        observed = self.check_source(self.xml)
        self.assertEqual((observed["language"], observed["declared"]), ("en", "EN"))

    def test_identity_language_body_and_checksum_fail_closed(self):
        for source in (self.xml.replace(b'xml:lang="EN"', b''), self.xml.replace(b'"EN"', b'"FR"'),
                       self.xml.replace(b"10.1234/example", b"10.1234/different"),
                       self.xml.replace(b"<p>Example.</p>", b"")):
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.check_source(source)
        with self.assertRaisesRegex(ValueError, "Source changed"):
            self.check_source(self.xml + b" ", self.xml)

    def test_system_rules_keep_the_ordinary_limit_and_optional_sharing_distinct(self):
        profile = json.loads((ROOT / "journals/system.json").read_bytes())
        rules = {r["rule_id"]: r for r in profile["normative"]["rules"]}
        self.assertEqual(set(rules), {"max-words", "abstract-max-words", "reference-style",
                                      "anonymity", "data-sharing", "ai-disclosure"})
        for rule in rules.values():
            with self.subTest(rule=rule["rule_id"]):
                self.assertEqual(rule["source_url"], profile["source_url"])
                self.assertEqual(rule["verification_status"], "verified")
                self.assertTrue(rule["source_location"] and rule["checked_at"])
        self.assertEqual(rules["max-words"]["value"], 8000)
        self.assertIn("cover letter", rules["max-words"]["applicability"])
        self.assertEqual(rules["abstract-max-words"]["value"], 250)
        self.assertEqual(rules["data-sharing"]["requirement"], "recommended")
        self.assertEqual(rules["ai-disclosure"]["authority_level"], "journal")
        self.assertIsNone(profile["official_article_type"])

    def test_sharing_recommendation_and_citation_requirement_remain_distinct(self):
        profile = json.loads((ROOT / "journals/applied-linguistics.json").read_bytes())
        rules = {r["rule_id"]: r for r in profile["normative"]["rules"]}
        self.assertEqual(rules["data-and-code-sharing"]["requirement"], "recommended")
        self.assertEqual(rules["public-dataset-citation"]["requirement"], "required")
        self.assertIn("Publicly available datasets", rules["public-dataset-citation"]["applicability"])

    def test_chinese_empirical_article_has_a_published_length_range(self):
        profile = json.loads((ROOT / "journals/foreign-language-education-in-china.json").read_bytes())
        rules = {r["rule_id"]: r for r in profile["normative"]["rules"]}
        for name, expected in (("min-length", 8000), ("max-length", 9000)):
            with self.subTest(name=name):
                rule = rules[name]
                self.assertEqual((rule["article_type"], rule["verification_status"], rule["value"]),
                                 ("empirical-article", "verified", expected))

    def test_current_empirical_attachments_distinguish_raw_files_from_analysis_outputs(self):
        profile = json.loads((ROOT / "journals/foreign-language-education-in-china.json").read_bytes())
        rules = {r["rule_id"]: r for r in profile["normative"]["rules"]}
        self.assertEqual(rules["research-attachments"]["requirement"], "required")
        raw = rules["raw-data-attachment"]
        self.assertEqual((raw["verification_status"], raw["requirement"], raw["value"]),
                         ("unverified", None, None))


if __name__ == "__main__":
    unittest.main()
