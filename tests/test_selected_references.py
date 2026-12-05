"""Synthetic local exemplars for the manuscript workflow."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import selected_references as refs


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def write(self, name, content):
        path = self.root / name
        path.write_bytes(content)
        return path

    def test_list_relative_paths_and_errors(self):
        path = self.write("list.json", b'{"name":"Examples","references":["a.md"]}')
        meta, paths = refs.read_selection(path)
        self.assertEqual(paths, [self.root / "a.md"])
        self.assertEqual(meta["name"], "Examples")
        for raw in (b'[]', b'{"name":"","references":["x"]}', b'{"name":"a","references":[]}'):
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                refs.read_selection(path)

    def test_unusable_duplicates_and_original_excluded(self):
        a = self.write("sample.md", "范文 A\n\n第二段".encode())
        b = self.write("copy.txt", "范文  A\n第二段".encode())
        c = self.write("manuscript.txt", b"my\ntext")
        rows = refs.collect([a, b, a, c, self.root / "missing", self.write("file.bin", b"x")], b"my text")
        self.assertEqual(rows["journal_sample_contribution"], 0)
        self.assertEqual([r["status"] for r in rows["references"]], ["available","duplicate","duplicate","unavailable","unavailable","unavailable"])
        self.assertEqual(rows["references"][0]["passages"][-1], {"location":"line 3","text":"第二段"})

    def test_exemplar_locations_follow_physical_endings(self):
        ref = self.write("synthetic.txt", "Condition A\u2028continued\r\nCondition B\rCondition C\n".encode())
        bundle = refs.collect([ref], b"draft")
        rows = bundle["references"][0]["passages"]
        self.assertEqual([p["text"] for p in rows], ["Condition A\u2028continued", "Condition B", "Condition C"])
        trace = dict(source_id="user-ref:1", purpose="exemplar", read_scope="excerpt", support_level="unverified",
                     source_location="line 2", source_quote="Condition B")
        refs.verify_usage(bundle, [trace])
        with self.assertRaises(ValueError):
            refs.verify_usage(bundle, [trace | {"source_location":"line 3"}])

    def test_word_style_visibility_protects_excerpt_with_direct_visible_override(self):
        w = refs.WORD[1:-1]
        styles = (f'<w:styles xmlns:w="{w}"><w:style w:type="paragraph" w:styleId="HiddenPara">'
                  '<w:rPr><w:vanish/></w:rPr></w:style><w:style w:type="character" w:styleId="Hidden">'
                  '<w:rPr><w:vanish/></w:rPr></w:style><w:style w:type="character" w:styleId="Inherited">'
                  '<w:basedOn w:val="Hidden"/></w:style></w:styles>')
        xml = (f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>First claim</w:t></w:r>'
               '<w:r><w:rPr><w:rStyle w:val="Inherited"/></w:rPr><w:t>99 learners</w:t></w:r>'
               '<w:r><w:t>Next claim</w:t></w:r></w:p><w:p><w:pPr><w:pStyle w:val="HiddenPara"/>'
               '</w:pPr><w:r><w:t>Old version</w:t></w:r><w:r><w:rPr><w:vanish w:val="off"/>'
               '</w:rPr><w:t>Visible correction</w:t></w:r></w:p></w:body></w:document>')
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as package:
            package.writestr("word/document.xml", xml)
            package.writestr("word/styles.xml", styles)
        row = refs.collect([self.write("styled.docx", archive.getvalue())], b"synthetic draft")["references"][0]
        self.assertEqual(row["passages"], [
            {"location":"Word body paragraph 1 (fragment 1)", "text":"First claim"},
            {"location":"Word body paragraph 1 (fragment 2)", "text":"Next claim"},
            {"location":"Word body paragraph 2", "text":"Visible correction"},
        ])

    def test_jats_anchor_doi_dedup_and_invalid_xml(self):
        xml = b"""<article><front><article-meta><article-id pub-id-type="doi">10.0/fixture</article-id></article-meta></front><body><sec><sec><p>In <italic>this</italic> study.<fig>caption</fig></p></sec></sec></body><back><p>References</p></back></article>"""
        paths = [self.write("a.xml", xml), self.write("b.xml", xml.replace(b"study.", b"example.")), self.write("bad.xml", b"<")]
        a, b, c = refs.collect(paths, b"input")["references"]
        self.assertEqual(a["passages"], [{"location":"/article/body/sec[1]/sec[1]/p[1]","text":"In this study."}])
        self.assertEqual(b["duplicate_of"], a["id"])
        self.assertEqual(c["status"], "unavailable")

    def test_jats_note_labels_do_not_become_sample_digits(self):
        anchor = "/article/body/sec[1]/p[1]"
        for marker in ('<xref ref-type="fn" rid="f1">1</xref>',
                       '<xref ref-type="table-fn" rid="t1">1</xref>',
                       '<xref ref-type="bibr" rid="b1"><sup>1</sup></xref>',
                       '<sup><xref ref-type="bibr" rid="b1">1</xref></sup>'):
            with self.subTest(marker=marker):
                xml = (f'<article><body><sec><p>Our sample was 48{marker} at baseline. '
                       '<xref ref-type="table" rid="T1">Table 1</xref> shows the counts.</p>'
                       '</sec></body></article>').encode()
                bundle = refs.collect([self.write("synthetic.xml", xml)], b"draft")
                passages = bundle["references"][0]["passages"]
                self.assertEqual(passages, [
                    {"location": anchor + " (fragment 1)", "text": "Our sample was 48"},
                    {"location": anchor + " (fragment 2)", "text": "at baseline. Table 1 shows the counts."},
                ])
                trace = dict(source_id="user-ref:1", purpose="exemplar", read_scope="excerpt",
                             support_level="unverified", source_location=passages[0]["location"],
                             source_quote="Our sample was 48")
                refs.verify_usage(bundle, [trace])
                for wrong in ("Our sample was 481", "48 at baseline."):
                    with self.assertRaisesRegex(ValueError, "exact quote"):
                        refs.verify_usage(bundle, [trace | {"source_quote": wrong}])

    def test_docx_body_locators(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", f'<w:document xmlns:w="{refs.WORD[1:-1]}"><w:body><w:tbl><w:p><w:t>Table</w:t></w:p></w:tbl><w:p><w:ins/></w:p><w:p><w:fldSimple/></w:p><w:p><w:r><w:t>Real</w:t><w:tab/><w:t>words</w:t></w:r></w:p></w:body></w:document>')
        row = refs.collect([self.write("a.docx", buf.getvalue())], b"input")["references"][0]
        self.assertEqual(row["passages"], [{"location":"Word body paragraph 3","text":"Real words"}])

    def test_default_jats_namespace_fragments_and_transitive_duplicate_identity(self):
        def article(doi, text):
            return (f'<article xmlns="urn:synthetic:jats"><front><article-meta><article-id pub-id-type="doi">'
                    f'{doi}</article-id></article-meta></front><body><sec><p>{text}</p></sec></body></article>').encode()
        a = self.write("a.xml", article("10.1234/A", "Left<inline-formula>x</inline-formula>right"))
        b = self.write("b.xml", article("10.1234/B", "New wording"))
        c = self.write("c.xml", article("https://doi.org/10.1234/a", "New wording"))
        rows = refs.collect([a, b, c], b"input")["references"]
        self.assertEqual([r["status"] for r in rows], ["available", "duplicate", "duplicate"])
        self.assertEqual([r["duplicate_of"] for r in rows[1:]], ["user-ref:1"] * 2)
        self.assertEqual([p["text"] for p in rows[0]["passages"]], ["Left", "right"])
        self.assertEqual(rows[0]["passages"][1]["location"], "/article/body/sec[1]/p[1] (fragment 2)")

    def test_word_field_spanning_paragraphs_omits_cached_text(self):
        def doc(markup):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("word/document.xml", f'<w:document xmlns:w="{refs.WORD[1:-1]}"><w:body>{markup}</w:body></w:document>')
            return buf.getvalue()
        start = '<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r></w:p>'
        cached = '<w:p><w:r><w:t>Synthetic field result</w:t></w:r></w:p>'
        end = '<w:p><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>'
        valid = '<w:p><w:r><w:t>Narrative</w:t></w:r></w:p>'
        rows = refs.collect([self.write("valid.docx", doc(start + cached + end + valid)),
                             self.write("broken.docx", doc(start + cached))], b"draft")["references"]
        self.assertEqual(rows[0]["passages"], [{"location": "Word body paragraph 4", "text": "Narrative"}])
        self.assertEqual(rows[1]["status"], "unavailable")

    def test_word_note_calls_hidden_runs_and_format_revisions_protect_exemplar_text(self):
        xml = (f'<w:document xmlns:w="{refs.WORD[1:-1]}"><w:body><w:p>'
               '<w:r><w:t>Sample 12</w:t><w:footnoteReference w:id="1"/><w:t>3 groups</w:t></w:r>'
               '<w:r><w:rPr><w:vanish/></w:rPr><w:t>Old count 99</w:t></w:r>'
               '<w:r><w:rPr><w:vanish w:val="false"/></w:rPr><w:t>Post</w:t>'
               '<w:noBreakHyphen/><w:t>test</w:t></w:r></w:p>'
               '<w:p><w:r><w:rPr><w:rPrChange w:id="2"/></w:rPr><w:t>Changed</w:t></w:r></w:p>'
               '<w:p><w:r><w:t>Mean 12</w:t><w:sym w:font="Symbol" w:char="F0B1"/>'
               '<w:t>3 points</w:t></w:r></w:p><w:p><w:r><w:t>Mean 1</w:t></w:r>'
               '<w:r><w:t>23 points</w:t></w:r></w:p>'
               '</w:body></w:document>')
        document = io.BytesIO()
        with zipfile.ZipFile(document, "w") as package:
            package.writestr("word/document.xml", xml)
        bundle = refs.collect([self.write("synthetic.docx", document.getvalue())], b"draft")
        self.assertEqual(bundle["references"][0]["passages"], [
            {"location": "Word body paragraph 1 (fragment 1)", "text": "Sample 12"},
            {"location": "Word body paragraph 1 (fragment 2)", "text": "3 groups"},
            {"location": "Word body paragraph 1 (fragment 3)", "text": "Post‑test"},
            {"location": "Word body paragraph 3 (fragment 1)", "text": "Mean 12"},
            {"location": "Word body paragraph 3 (fragment 2)", "text": "3 points"},
            {"location": "Word body paragraph 4", "text": "Mean 123 points"},
        ])

    def test_pdf_pages_and_unavailable_extractor(self):
        path = self.write("a.pdf", b"synthetic")
        for data, status in [(b"\fEvidence\f","available"), (b"\f","unavailable")]:
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout=data)):
                row = refs.collect([path], b"input")["references"][0]
                self.assertEqual(row["status"], status)
                if status == "available":
                    self.assertEqual(row["passages"][0]["location"], "PDF page 2")
                    self.assertIn("pages 1", row["extraction"])
        with patch.object(subprocess, "run", side_effect=FileNotFoundError("pdftotext")):
            self.assertEqual(refs.collect([path], b"input")["references"][0]["status"], "unavailable")

    def test_exemplar_requires_matching_quote_and_cannot_verify_a_claim(self):
        bundle = refs.collect([self.write("a.md", b"recruited learners")], b"draft")
        good = dict(source_id="user-ref:1", purpose="exemplar", source_location="line 1", source_quote="learners", read_scope="excerpt", support_level="unverified")
        refs.verify_usage(bundle, [good])
        for change in (dict(source_quote="teachers"),dict(source_location="line 2"),dict(purpose="evidence"),dict(support_level="supports"),dict(read_scope="metadata"),dict(source_id="user-ref:2")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                refs.verify_usage(bundle, [{**good, **change}])

    def test_exemplar_quote_cannot_clip_a_count_or_change_the_population(self):
        bundle = refs.collect([self.write("source.md", b"Synthetic sample: 142 untrained learners.")], b"draft")
        row = dict(source_id="user-ref:1", purpose="exemplar", source_location="line 1",
                   read_scope="excerpt", support_level="unverified")
        refs.verify_usage(bundle, [row | {"source_quote": "142 untrained learners"}])
        for clipped in ("42 untrained learners", "trained learners"):
            with self.subTest(clipped=clipped), self.assertRaisesRegex(ValueError, "exact quote"):
                refs.verify_usage(bundle, [row | {"source_quote": clipped}])
