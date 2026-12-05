"""Synthetic BibTeX and BibLaTeX entry-envelope controls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from citation_check import bibtex_keys, citation_check


class BibliographyEntryTests(unittest.TestCase):
    def test_synthetic_citation_after_unicode_separator_keeps_source_coordinates(self):
        prose = "A pasted passage\u2028continues with @example."
        text = "# Results\r" + prose + "\r\nSecond @other."
        mentions = citation_check(text, "")["mentions"]
        self.assertEqual([(m["key"], m["line"], m["column"]) for m in mentions],
                         [("example", 2, prose.index("@") + 1), ("other", 3, 8)])

    shared = '@XData{press, publisher={Synthetic Press}}'
    paper = '@incollection{chapter, title={Synthetic chapter}, xdata={press}}'

    def test_shared_data_cannot_satisfy_a_manuscript_citation(self):
        report = citation_check("See [@press; @chapter].", self.shared + self.paper)
        self.assertEqual(report["bibtex_keys"], ["chapter"])
        self.assertEqual(report["xdata_keys"], ["press"])
        self.assertEqual((report["status"], report["missing_keys"]), ("fail", ["press"]))
        self.assertEqual(report["uncited_keys"], [])
        self.assertEqual((report["source_identity"], report["claim_support"]), ("unverified", "unverified"))

    def test_data_only_library_is_readable_and_duplicate_works_remain_visible(self):
        self.assertEqual(bibtex_keys(self.shared), [])
        self.assertEqual(citation_check("See @chapter.", self.shared)["missing_keys"], ["chapter"])
        report = citation_check("See @chapter.", self.shared + self.paper * 2)
        self.assertEqual(report["duplicate_keys"], ["chapter"])
        self.assertEqual(report["status"], "fail")
        with self.assertRaisesRegex(ValueError, "Invalid BibTeX entry key"):
            bibtex_keys("@xdata{, publisher={Synthetic Press}}")

    def test_comment_prose_can_contain_one_quote_and_nested_entry_text(self):
        for comment in ('@comment{Memo: the " character.\nHidden @book{ghost,title={Example}}}',
                        '@Comment(Memo: the " character and a (nested note))'):
            with self.subTest(comment=comment):
                self.assertEqual(bibtex_keys(comment + self.paper), ["chapter"])
        with self.assertRaisesRegex(ValueError, "Unbalanced"):
            bibtex_keys('@comment{Unfinished " note')
        with self.assertRaisesRegex(ValueError, "Unbalanced"):
            bibtex_keys('@article{invalid, title="Unfinished quoted field}')

    def test_percent_comments_between_fields_do_not_supply_entries_or_delimiters(self):
        record = ('@article{% Synthetic export note, with a stray }\n'
                  'real % Original key, with " in the comment\n,\n'
                  '% Retired } @article{ghost,title={Hidden}}\n'
                  'title={A synthetic 40% rate}, note="At 25% of the total"}')
        result = citation_check("Compare [@real; @ghost].", record + self.paper)
        self.assertEqual(result["bibtex_keys"], ["chapter", "real"])
        self.assertEqual((result["status"], result["missing_keys"]), ("fail", ["ghost"]))
        with self.assertRaisesRegex(ValueError, "Unbalanced"):
            bibtex_keys('@article{real, title={Synthetic} % commented closing brace }')

    def test_braced_bibliography_key_can_include_parentheses(self):
        key = "10.5555/synthetic(02)003"
        result = citation_check("See @{" + key + "}.", "@article{" + key + ",title={Synthetic}}")
        self.assertEqual((result["cited_keys"], result["bibtex_keys"], result["status"]),
                         ([key], [key], "pass"))

    def test_annotated_citations_and_footnote_ids_keep_actual_source_locations(self):
        text = ("[@chapter]: Compare @missing.\n\nAn example.[^@pilot]\n\n"
                "[^@pilot]: See @chapter.\n\n[The editor]: archive/@internal\n"
                "[me@example.org]: archive/@another\n")
        result = citation_check(text, self.paper)
        self.assertEqual(result["missing_keys"], ["missing"])
        self.assertEqual([(m["key"], m["line"], m["column"]) for m in result["mentions"]],
                         [("chapter", 1, 2), ("missing", 1, 21), ("chapter", 5, 16)])
        labels = ("[see @chapter; also @missing]: Compare @study.\n\n"
                  "[see @unused; notes]: folder/@ignored.pdf\n\nAn inline note^[^@chapter].")
        self.assertEqual([m["key"] for m in citation_check(labels, "")["mentions"]],
                         ["chapter", "missing", "study", "chapter"])

    def test_html_example_does_not_supply_a_citation(self):
        draft = ("See @chapter.\n\n<pre>\nAn example with @sample.\n</pre>\n\n"
                 "<pre>@another</pre> Compare @missing.")
        result = citation_check(draft, self.paper)
        self.assertEqual(result["missing_keys"], ["missing"])
        self.assertEqual([(m["line"], m["column"]) for m in result["mentions"]], [(1, 5), (7, 29)])

    def test_visible_mentions_skip_math_and_attached_pandoc_attributes(self):
        text = ("---\ntitle: |\n  ~~~\n  @metadata\n---\n"
                "# Review {#topic note='@editor'}\n\n"
                "See @first, $f(@x)$ and $$g(@y)$$; [text]{.label who=\"@user\"}.\n"
                "A [link](doc){by=@owner} and `code`{key='@property'} precede @second.\n"
                "In ordinary text a {label=\"@third\"} remains visible.\n"
                "Prices $5 and $10 are discussed by @fourth; the formula $ x @fifth $ is literal.\n")
        rows = citation_check(text, "")["mentions"]
        self.assertEqual([m["key"] for m in rows], ["first", "second", "third", "fourth", "fifth"])
        for mention in rows:
            self.assertTrue(text.splitlines()[mention["line"] - 1][mention["column"] - 1:].startswith(
                "@" + mention["key"]))
        thematic = "---\nSee @one here.\n\n---\n\nSee @two there."
        self.assertEqual([m["key"] for m in citation_check(thematic, "")["mentions"]], ["one", "two"])
