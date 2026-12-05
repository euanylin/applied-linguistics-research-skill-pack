"""Reproducible checks on synthetic manuscripts and synthetic Word review files."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import submission_preflight as preflight

DRAFTS = ROOT / "tests/fixtures/stage2-manuscripts"
WORD = ROOT / "tests/results/stage2-full-replay-2026-11-20/word"


class SubmissionPreflightTests(unittest.TestCase):
    def test_synthetic_pasted_line_separator_preserves_review_range(self):
        text = "Preliminary\u2028notes.\r\nFunding: Seed grant.\rResults follow."
        result = preflight.markdown_observations(text.encode(), ["2"])
        self.assertEqual(result["source_lines"], 3)
        self.assertEqual(result["local_counts"]["latin_numeric_tokens"], 3)
        self.assertEqual(result["visible_identity_labels"], [{"line": 2, "label": "Funding"}])

    def test_chinese_mixed_text_and_english_abstract_reproduce_separate_counts(self):
        manuscript = DRAFTS / "submission-zh.md"
        whole = preflight.inspect_file(manuscript)
        abstract = preflight.inspect_file(manuscript, ["15"])
        self.assertEqual(whole["local_counts"], dict(nonspace_characters=678, han_ideographs=199, latin_numeric_tokens=79))
        self.assertEqual(abstract["local_counts"], dict(nonspace_characters=174, han_ideographs=0, latin_numeric_tokens=33))
        self.assertEqual(whole["visible_identity_labels"], [dict(line=3, label="作者")])
        self.assertEqual(abstract["visible_identity_labels"], [])
        self.assertEqual(whole["journal_compliance"], "not_assessed")

    def test_english_body_and_abstract_measured_independently(self):
        manuscript = DRAFTS / "submission-en.md"
        body = preflight.inspect_file(manuscript, ["7-25", "1"])
        self.assertEqual(body["included_lines"], [(1, 1), (7, 25)])
        self.assertEqual(body["local_counts"]["latin_numeric_tokens"], 81)
        self.assertEqual(preflight.inspect_file(manuscript, ["5"])["local_counts"]["latin_numeric_tokens"], 22)

    def test_invalid_ranges_never_expand_to_the_whole_manuscript(self):
        for ranges in (["2-5", "5"], ["4-3"], ["-1"], ["1-28"], ["0"], ["1.5"]):
            with self.subTest(ranges=ranges), self.assertRaises(ValueError):
                preflight.inspect_file(DRAFTS / "submission-zh.md", ranges)
        self.assertEqual(preflight.markdown_observations(b"", [])["included_lines"], [])

    def test_unicode_markers_and_code_labels(self):
        data = "\ufeff## Résumé ##\r\nÉlève's re-test 1.5 𠀀〇\r\n~~~\r\nFunding: example\r\n~~~".encode()
        report = preflight.markdown_observations(data, [])
        self.assertEqual(report["local_counts"]["han_ideographs"], 2)
        self.assertEqual(report["local_counts"]["latin_numeric_tokens"], 6)
        self.assertEqual(report["visible_identity_labels"], [])

    def test_strong_identity_labels_report_only_label_and_physical_line(self):
        lines = [
            "# Synthetic manuscript", "Author: Synthetic Name", "**Author:** Synthetic Name",
            "**作者：** 合成姓名", "__Affiliations__: Synthetic University", "## **致谢** ##",
            "**Authors: Synthetic Name**", "__基金项目__：合成项目",
        ]
        report = preflight.markdown_observations("\r\n".join(lines).encode(), ["2-8"])
        expected = ["Author", "Author", "作者", "Affiliations", "致谢", "Authors", "基金项目"]
        self.assertEqual(report["visible_identity_labels"],
                         [dict(line=i, label=label) for i, label in enumerate(expected, 2)])
        self.assertEqual(report["local_counts"]["nonspace_characters"],
                         sum(not c.isspace() for line in lines[1:] for c in line.replace("#", "")))

    def test_corresponding_author_and_listed_identity_labels(self):
        lines = ["# Synthetic title page", "", "- **Corresponding author:** Synthetic Name",
                 "+ 通讯作者：合成姓名", "1. **Author:** Synthetic Name", "2) 通信作者：合成姓名",
                 "", "## Corresponding authors", "The corresponding author led the study.",
                 "", "```md", "- Corresponding author: Synthetic Name", "```",
                 "", "- `Author:` sample syntax", "Corresponding authorship was discussed."]
        result = preflight.markdown_observations("\n".join(lines).encode(), [])
        self.assertEqual(result["visible_identity_labels"],
                         [dict(line=n, label=label) for n, label in [(3, "Corresponding author"),
                          (4, "通讯作者"), (5, "Author"), (6, "通信作者"), (8, "Corresponding authors")]])
        for name in ("Synthetic Name", "合成姓名"):
            self.assertNotIn(name, json.dumps(result, ensure_ascii=False))

    def test_emphasized_fields_and_first_column_of_title_page_tables(self):
        lines = [
            "# **Acknowledgments** {#credits}", "", "*Affiliation:* Synthetic University", "",
            "| Field | Value |", "|:--|--:|", "| **Corresponding author:** | Synthetic Name |",
            "| 作者单位 | 合成单位 |", "| `Author` | Example label |", "",
            "Field | Value", ":-- | --:", "_Author_ | Synthetic Name", "",
            "Author | An ordinary pipe in prose", "*Author*ship has changed.", "",
            "~~~", "| Field | Value |", "|:--|--:|", "| Funding | Example |", "~~~",
            "", "**致谢** {#thanks}", "----------", "", "**Author** {#literal}", "",
        ]
        report = preflight.markdown_observations("\n".join(lines).encode(), [])
        self.assertEqual(report["visible_identity_labels"],
                         [dict(line=n, label=label) for n, label in [(1, "Acknowledgments"),
                          (3, "Affiliation"), (7, "Corresponding author"), (8, "作者单位"),
                          (13, "Author"), (24, "致谢")]])
        self.assertNotIn("Synthetic Name", json.dumps(report))

    def test_loose_nested_list_fields_keep_source_lines_and_skip_examples(self):
        lines = [
            "10. Synthetic title-page fields", "", "    - Details", "",
            "        - **Corresponding author:** Synthetic Name", "        - 通信作者：合成姓名",
            "", "    - Template", "", "          Author: Indented code within this item",
            "", "      ~~~md", "      - Author: Fenced code within this item", "      ~~~",
            "", "    - Affiliation: Synthetic institution", "", "End of list.", "",
            "    - Author: Standalone indented code", "-     Author: Code after the marker",
        ]
        text = "\r\n".join(lines).encode()
        expected = [{"line": n, "label": label} for n, label in
                    [(5, "Corresponding author"), (6, "通信作者"), (16, "Affiliation")]]
        self.assertEqual(preflight.markdown_observations(text, [])["visible_identity_labels"], expected)
        self.assertEqual(preflight.markdown_observations(text, ["6-16"])["visible_identity_labels"], expected[1:])

        for fence in ("```", "~~~"):
            examples = [f"- {fence}md", f"  - {fence}", "  Author: Synthetic example", f"  {fence}",
                        "", "- 通讯作者：合成姓名", "", "<!--", "- Hidden item", "    -->", "",
                        "    Author: Synthetic code after the comment"]
            self.assertEqual(preflight.markdown_observations("\n".join(examples).encode(), [])["visible_identity_labels"],
                             [{"line": 6, "label": "通讯作者"}])

    def test_strong_label_examples_do_not_trigger_identity_findings(self):
        lines = [
            "# Synthetic examples", "    **Author:** Indented code", "", "```md",
            "**作者：** 围栏示例", "```", "~~~", "__Affiliation__: Fenced example", "~~~",
            "`**Author:**` inline code", "The **Author:** example occurs in prose.",
            "**Author** wrote a book.", "**Author:__ unmatched", r"\**Author:** escaped",
        ]
        self.assertEqual(preflight.markdown_observations("\n".join(lines).encode(), [])["visible_identity_labels"], [])

    def test_hidden_labels_and_visible_text_after_a_comment(self):
        lines = ["# Synthetic", "<!-- Old submission", "Authors: Old roster", "-->",
                 "<!-- layout --> **Funding:** Visible source", "Author<!-- note -->: Current roster"]
        report = preflight.markdown_observations("\n".join(lines).encode(), ["2-6"])
        self.assertEqual(report["visible_identity_labels"], [dict(line=5, label="Funding"), dict(line=6, label="Author")])
        self.assertEqual(report["local_counts"]["nonspace_characters"], sum(not c.isspace() for c in "".join(lines[1:])))

    def test_multiline_inline_examples_and_real_front_matter(self):
        text = ("---\nauthor: Synthetic Author\n---\nExample `from a template:\n"
                "Funding: Hidden example\nends here`.\nAuth`comment`or: Also an example\nFunding: Visible.\n")
        self.assertEqual(preflight.markdown_observations(text.encode(), [])["visible_identity_labels"],
                         [dict(line=2, label="author"), dict(line=8, label="Funding")])

    def test_word_review_metadata_without_identifying_values(self):
        seen = preflight.inspect_file(WORD / "review-copy.docx")
        findings = {(r["part"], r["field"]): r["occurrences"] for r in seen["findings"]}
        self.assertEqual(findings["docProps/core.xml", "creator"], 1)
        self.assertEqual(findings["docProps/core.xml", "last_modified_by"], 1)
        self.assertEqual(findings["word/comments.xml", "author_attribute"], 1)
        self.assertEqual(findings["word/document.xml", "tracked_revision"], 1)
        by_field = {f["field"]: f["locations"] for f in seen["findings"] if f["part"] == "word/document.xml"}
        self.assertEqual({p["paragraph"] for p in by_field["comment_anchor"]}, {3})
        self.assertEqual(by_field["tracked_revision"][0]["paragraph"], 5)
        self.assertNotIn("Synthetic Reviewer", json.dumps(seen))
        control = preflight.inspect_file(WORD / "control.docx")
        self.assertEqual(control["findings"], [])
        self.assertIn("docProps/app.xml", control["inspected_parts"])
        self.assertEqual(control["journal_compliance"], "not_assessed")
        with self.assertRaises(ValueError):
            preflight.inspect_file(WORD / "control.docx", ["1"])

    def test_table_grid_and_cell_revisions_are_reported_without_author_values(self):
        ns = next(iter(preflight.WML))
        doc = (f'<w:document xmlns:w="{ns}"><w:body><w:tbl><w:tblGrid><w:tblGridChange w:id="1"/>'
               '</w:tblGrid><w:tr><w:tc><w:tcPr><w:cellDel w:id="2" w:author="Synthetic editor"/>'
               '</w:tcPr><w:p/></w:tc></w:tr></w:tbl></w:body></w:document>')
        output = io.BytesIO()
        with ZipFile(output, "w") as pkg:
            pkg.writestr("word/document.xml", doc)
        findings = preflight.word_observations(output.getvalue())["findings"]
        self.assertEqual({f["field"]: f["occurrences"] for f in findings},
                         {"tracked_revision": 2, "author_attribute": 1})
        self.assertNotIn("Synthetic editor", json.dumps(findings))

    def test_word_company_and_manager_only_report_nonempty_recognized_properties(self):
        def screen(properties):
            output = io.BytesIO()
            with ZipFile(output, "w") as package:
                package.writestr("word/document.xml",
                                 '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                                 '<w:body/></w:document>')
                if properties is not None:
                    package.writestr("docProps/app.xml", properties)
            return preflight.word_observations(output.getvalue())

        absent = screen(None)
        self.assertEqual(absent["findings"], [])
        self.assertNotIn("docProps/app.xml", absent["inspected_parts"])
        for ns in ("http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
                   "http://purl.oclc.org/ooxml/officeDocument/extendedProperties"):
            template = f'<Properties xmlns="{ns}"><Company>{{}}</Company><Manager>{{}}</Manager></Properties>'
            for company, manager, expected in [("Synthetic University", "", ["company"]),
                                               (" ", "Synthetic Researcher", ["manager"]),
                                               ("", "  ", [])]:
                report = screen(template.format(company, manager))
                self.assertIn("docProps/app.xml", report["inspected_parts"])
                self.assertEqual(report["findings"], [
                    {"part": "docProps/app.xml", "field": kind, "occurrences": 1} for kind in expected])
                self.assertNotIn("Synthetic", json.dumps(report))
        with self.assertRaisesRegex(ValueError, "extended properties"):
            screen("<Properties><Company>Synthetic University</Company></Properties>")

    def test_unrecognized_word_package_rejected_and_header_covered(self):
        def package(parts):
            output = io.BytesIO()
            with ZipFile(output, "w") as z:
                for name, data in parts.items():
                    z.writestr(name, data)
            return output.getvalue()
        for parts in ({}, {"word/document.xml": "<document/>"}):
            with self.assertRaises(ValueError):
                preflight.word_observations(package(parts))
        ns = "http://purl.oclc.org/ooxml/wordprocessingml/main"
        data = package({"word/document.xml": f'<w:document xmlns:w="{ns}"><w:body/></w:document>',
                        "word/header1.xml": f'<w:hdr xmlns:w="{ns}"><w:ins w:author="Synthetic"/></w:hdr>'})
        seen = preflight.word_observations(data)
        self.assertEqual(seen["additional_stories_for_visible_text_review"], ["word/header1.xml"])
        self.assertTrue(any(f["part"] == "word/header1.xml" and f["field"] == "author_attribute" for f in seen["findings"]))

    def test_cli_refuses_to_replace_existing_observations(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "measure.json"
            args = [sys.executable, str(ROOT / "scripts/submission_preflight.py"), "--input",
                    str(DRAFTS / "submission-zh.md"), "--lines", "15", "--output", str(out)]
            subprocess.run(args, check=True, capture_output=True)
            original = out.read_bytes()
            self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)
            self.assertEqual(out.read_bytes(), original)
