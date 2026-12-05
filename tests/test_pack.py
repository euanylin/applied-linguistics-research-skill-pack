import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PackTests(unittest.TestCase):
    def test_shared_markdown_links_resolve(self):
        files = list(ROOT.glob("README*.md"))
        files += list((ROOT / "skills").rglob("SKILL.md"))
        files += list((ROOT / "references").rglob("*.md"))
        files += list((ROOT / "docs").glob("ROADMAP*.md"))
        files += list((ROOT / "docs").glob("INSTALL*.md"))
        files += list((ROOT / "journals").glob("README*.md"))
        files += list((ROOT / "tests").glob("ST*.md"))
        files += list((ROOT / "tests/results").glob("README*.md"))
        for folder in ("issue-review", "mixed-methods", "study-tags"):
            files += list((ROOT / "tests/results" / folder).glob("README*.md"))
        files += list((ROOT / "tests/results/study-tags/reports").glob("*.md"))
        for path in files:
            for target in re.findall(r"\[[^\]]*\]\(([^)]+)\)", path.read_text()):
                if not re.match(r"[a-z]+://|#", target):
                    with self.subTest(file=path, target=target):
                        self.assertTrue((path.parent / target.split("#")[0]).is_file())

    def test_supported_tasks_have_entrypoints(self):
        taxonomy = json.loads((ROOT / "taxonomy.yaml").read_text())
        for name in [taxonomy["entrypoint"], *taxonomy["tasks"]]:
            with self.subTest(name=name):
                skill = ROOT / "skills" / name
                self.assertTrue((skill / "SKILL.md").is_file())
                interface = json.loads((skill / "agents/openai.yaml").read_text())["interface"]
                self.assertIn(f"${name} ", interface["default_prompt"])

    def test_journal_profile_records_rule_provenance(self):
        for journal, source_prefixes in (
            ("language-testing", ("https://journals.sagepub.com/",)),
            ("foreign-language-education-in-china", (
                "https://www.celea.org.cn/",
                "https://www.hssonline.cn/",
            )),
        ):
            profile = json.loads((ROOT / "journals" / f"{journal}.json").read_text())
            rules = profile["normative"]["rules"]
            self.assertEqual(len(rules), len({rule["rule_id"] for rule in rules}))
            for rule in rules:
                with self.subTest(journal=journal, rule=rule["rule_id"]):
                    self.assertTrue(rule["source_url"].startswith(source_prefixes))
                    self.assertTrue(rule["source_location"])
                    self.assertTrue(rule["checked_at"])
                    self.assertEqual(rule["official_article_type"], profile["official_article_type"])
                    self.assertEqual(rule["value"] is not None, rule["verification_status"] == "verified")
            self.assertIsNone(profile["quantitative_profile"])


if __name__ == "__main__":
    unittest.main()
