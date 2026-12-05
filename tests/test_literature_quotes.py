"""Synthetic exact-quotation controls for literature synthesis and other evidence tasks."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from local_evidence import contains_quote, snapshot, verify_quotes


class LiteratureQuotationTests(unittest.TestCase):
    def test_new_snapshot_uses_physical_lines_and_archived_locations_stay_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.md'
            path.write_bytes('Study A\u2028related context\r\nCorrect estimate.\rLater result.\n'.encode())
            bundle = snapshot([path])
        self.assertEqual(bundle['sources'][0]['lines'], ['Study A\u2028related context', 'Correct estimate.', 'Later result.'])
        row = dict(source_id='local-source:1', purpose='evidence', read_scope='excerpt',
                   support_level='supports', source_location='line 2', source_quote='Correct estimate.')
        verify_quotes(bundle, [row])
        with self.assertRaises(ValueError):
            verify_quotes(bundle, [row | {'source_location':'line 3'}])
        old = {'sources': [bundle['sources'][0] | {'lines': ['Study A', 'related context', 'Correct estimate.', 'Later result.']}]}
        verify_quotes(old, [row | {'source_location':'line 3'}])

    def test_unverified_finding_cannot_claim_a_nonexistent_source_line(self):
        row = dict(purpose="evidence", source_id="local-source:1", read_scope="excerpt",
                   support_level="unverified", source_location=None)
        source = dict(id=row["source_id"], status="available", lines=["Synthetic abstract only."])
        bundle = {"sources": [source]}
        verify_quotes(bundle, [row, row | {"source_location": "line 1"}])
        with self.assertRaisesRegex(ValueError, "outside"):
            verify_quotes(bundle, [row | {"source_location": "line 45"}])
        source.update(status="unavailable")
        row.update(read_scope="metadata")
        verify_quotes(bundle, [row])
        with self.assertRaisesRegex(ValueError, "location"):
            verify_quotes(bundle, [row | {"source_location": "line 1"}])

    def test_boundaries_preserve_the_study_finding_and_population(self):
        text = "Synthetic: nonsignificant differences among untrained learners."
        for quote in ("significant differences", "trained learners", "untrained learner"):
            with self.subTest(quote=quote):
                self.assertFalse(contains_quote(text, quote))
        self.assertTrue(contains_quote(text, "nonsignificant differences"))
        self.assertTrue(contains_quote(text, "untrained learners"))
        self.assertTrue(contains_quote(text + " In trained learners, scores varied.", "trained learners"))

    def test_word_forms_hyphens_accents_and_script_boundaries(self):
        for word in ("non-significant", "non‐significant", "non‑significant"):
            self.assertFalse(contains_quote(word, "significant"))
            self.assertFalse(contains_quote(word, "non"))
            self.assertTrue(contains_quote(word, word))
        self.assertFalse(contains_quote("learners’ attitudes didn't change", "didn"))
        self.assertFalse(contains_quote("cafe\u0301 responses", "cafe"))
        self.assertTrue(contains_quote("The term ‘trained’ occurred twice.", "trained"))
        self.assertTrue(contains_quote("在课堂中观察到变化。", "课堂中"))
        self.assertTrue(contains_quote("结果为untrained组。", "untrained"))

    def test_printed_numbers_and_alphanumeric_labels(self):
        examples = [
            ("L2 learners", "2 learners", "L2"),
            ("在L2组", "L", "L2组"),
            ("共1\u202f200个反应", "200个反应", "1\u202f200个反应"),
            ("均值为０．２５。", "２５", "０．２５"),
            ("The estimate was −0,35.", "35", "−0,35"),
            ("The change was 5 %.", "5", "5 %"),
            ("Change: ＋５\u00a0％", "５", "＋５\u00a0％"),
            ("The change was 5 %, then 5 points.", "5 %, then 5 point", "5 points"),
        ]
        for passage, clipped, whole in examples:
            with self.subTest(passage=passage):
                self.assertFalse(contains_quote(passage, clipped))
                self.assertTrue(contains_quote(passage, whole))
        self.assertTrue(contains_quote("From 2–3 weeks", "3 weeks"))

    def test_soft_hyphen_and_line_wraps_in_pdf_and_text(self):
        row = dict(purpose="evidence", source_id="local-source:1", read_scope="excerpt", support_level="supports")
        for separator in ["\u00ad", "–", "-\n", "\u00ad\n", "‐\n  "]:
            term = "non" + separator + "significant"
            passage = "The effect was " + term + "."
            lines = passage.splitlines()
            for material, locator in [({"pages": [passage]}, "PDF page 1"),
                                      ({"lines": lines}, "line 1" if len(lines) == 1 else "lines 1-2")]:
                bundle = {"sources": [dict(id="local-source:1", status="available", **material)]}
                with self.subTest(separator=separator, locator=locator):
                    for quote in ["significant", "non"]:
                        with self.assertRaisesRegex(ValueError, "cuts through"):
                            verify_quotes(bundle, [row | dict(source_location=locator, source_quote=quote)])
                    quote = " ".join(term.split()) if "pages" in material else term
                    verify_quotes(bundle, [row | dict(source_location=locator, source_quote=quote)])
                if "lines" in material and len(lines) > 1:
                    for location, quote in [("line 1", "non" + separator.splitlines()[0]),
                                            ("line 2", "significant")]:
                        with self.assertRaisesRegex(ValueError, "cuts through"):
                            verify_quotes(bundle, [row | dict(source_location=location, source_quote=quote)])
        self.assertTrue(contains_quote("The first item.\nSignificant results followed.", "Significant results"))

    def test_scientific_notation_and_locale_specific_amounts(self):
        for value, clipped in [('−,05', '05'), ('1.200,50', '50'), ('4 × 10⁻³', '4'),
                               (r'4 \times 10^{-3}', '10'), ('2 x 10^−3', '−3'),
                               ('2.0041', '2.004'), ('5‰', '5')]:
            for key, locator in [('lines', 'line 1'), ('pages', 'PDF page 1')]:
                passage = f'The synthetic estimate was {value}.'
                bundle = {'sources': [dict(id='local-source:1', status='available', **{key: [passage]})]}
                row = dict(source_id='local-source:1', purpose='evidence', read_scope='excerpt',
                           support_level='supports', source_location=locator)
                with self.subTest(value=value, material=key):
                    verify_quotes(bundle, [row | {'source_quote': value}])
                    with self.assertRaisesRegex(ValueError, 'cuts through'):
                        verify_quotes(bundle, [row | {'source_quote': clipped}])

    def test_space_and_apostrophe_grouped_counts_preserve_the_leading_digits(self):
        row = dict(source_id='local-source:1', purpose='evidence', read_scope='excerpt', support_level='supports')
        for count in ('1 200', "1'200", '1’200', '12 004 200'):
            passage = f'The synthetic corpus contains {count} responses.'
            for key, location in [('lines', 'line 1'), ('pages', 'PDF page 1')]:
                bundle = {'sources': [dict(id=row['source_id'], status='available', **{key: [passage]})]}
                entry = row | {'source_location': location}
                with self.subTest(count=count, key=key):
                    verify_quotes(bundle, [entry | {'source_quote': count + ' responses'}])
                    for clipped in ('200 responses', 'contains ' + count[:-4]):
                        with self.assertRaisesRegex(ValueError, 'cuts through'):
                            verify_quotes(bundle, [entry | {'source_quote': clipped}])
        for space in (' ', '\u00a0', '\u2009', '\u202f'):
            with self.subTest(space=space):
                self.assertTrue(contains_quote('Set L2' + space + '200 responses', '200 responses'))
                self.assertFalse(contains_quote('共1' + space + '200个反应', '200个反应'))
                self.assertTrue(contains_quote('共1' + space + '200个反应', '1' + space + '200个反应'))
        for nearby in ('Group 7, 200 responses', '1 200 samples and 200 responses'):
            self.assertTrue(contains_quote(nearby, '200 responses'))
