"""Synthetic UTF-8 analysis exports used as manuscript evidence."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from local_evidence import snapshot, verify_quotes


class TabularEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.csv = self.root / "synthetic.csv"
        self.csv.write_bytes(('\ufeffmodel,estimate,interval,note,site,events\r\n'
                              'primary,1.70,"0.10, 3.30",other,0007,3\r\n\r\n'
                              'paired,0.90,"-0.30, 2.10","line one\r\nline two",0010,0\r\n'
                              'delayed,,,,0007,\r\n').encode())
        self.bundle = snapshot([self.csv])

    def check(self, location, quote=None, *, gap=False, bundle=None):
        row = {"source_id": "local-source:1", "purpose": "evidence", "source_location": location,
               "support_level": "unverified" if gap else "supports", "read_scope": "metadata" if gap else "excerpt"}
        if quote is not None:
            row["source_quote"] = quote
        verify_quotes(bundle or self.bundle, [row])

    def test_named_cell_binds_to_logical_record_and_preserves_exported_values(self):
        self.assertEqual(self.bundle["sources"][0]["status"], "available")
        for column, value in {"estimate": "0.90", "interval": "-0.30, 2.10", "note": "line one\r\nline two",
                              "site": "0010", "events": "0"}.items():
            with self.subTest(column=column):
                self.check(f"record 2, column {column}", value)
        for location, quote in (("record 1, column estimate", "0.90"), ("record 2, column n", "0.90"),
                                ("record 2, column estimate", "0.9"), ("record 2, column site", "10"),
                                ("record 4, column estimate", "0.90"), ("line 4", "0.90")):
            with self.subTest(location=location, quote=quote), self.assertRaises(ValueError):
                self.check(location, quote)

    def test_empty_and_missing_results_have_no_claim_support(self):
        self.check("record 3, column estimate", gap=True)
        self.check(None, gap=True)
        with self.assertRaises(ValueError):
            self.check("record 3, column estimate", "")
        with self.assertRaises(ValueError):
            self.check("record 2, column estimate", "0.90", gap=True)
        with self.assertRaises(ValueError):
            self.check("record 80, column estimate", gap=True)
        missing = snapshot([self.root / "missing.tsv"])
        self.check(None, gap=True, bundle=missing)
        with self.assertRaises(ValueError):
            self.check("record 1, column estimate", gap=True, bundle=missing)

    def test_tsv_quoted_tabs_and_malformed_csv(self):
        tsv = self.root / "synthetic.tsv"
        tsv.write_text('model\testimate\tnote\nsensitivity\t-0.30\t"literal\ttab"\n')
        self.check("record 1, column note", "literal\ttab", bundle=snapshot([tsv]))
        for raw in ("estimate,estimate\n1,2", "model,\npaired,3", 'model,n\n"unclosed,3',
                    "model,n\npaired", "model,n\npaired,3,extra", "\n"):
            self.csv.write_text(raw)
            bundle = snapshot([self.csv])
            with self.subTest(raw=raw):
                self.assertEqual(bundle["sources"][0]["status"], "unavailable")
                self.check(None, gap=True, bundle=bundle)
                with self.assertRaises(ValueError):
                    self.check("record 1, column estimate", "3", bundle=bundle)
