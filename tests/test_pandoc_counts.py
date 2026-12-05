"""CLI controls for a synthetic manuscript and its Pandoc body text."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/submission_preflight.py"


class PandocCountTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.draft = Path(tmp.name) / "synthetic.md"

    def cli(self, *args, env=None):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), "--input", str(self.draft), *args],
                              capture_output=True, text=True, env=env)

    @unittest.skipUnless(shutil.which("pandoc"), "rendered counts require Pandoc")
    def test_rendered_body_and_default_source_counts(self):
        manuscript = (
            "---\ntitle: Private working title\n---\n\n# Results\n\n"
            "Ret**est**ed groups [agree](https://example.invalid/ignore)[^kept]. "
            "Again[^kept]. 群 <!-- outdated notes --> <span hidden>Private detail</span>\n\n"
            "| Word  | Value |\n|-------|-------|\n| Alpha | Five  |\n\n"
            "![Two readers](synthetic.png)\n\n"
            "[^kept]: Two raters.\n\n[^unused]: Hidden sentence.\n"
        ).encode()
        self.draft.write_bytes(manuscript)
        source = self.cli()
        rendered = self.cli("--pandoc-body")
        self.assertEqual(source.returncode, 0, source.stderr)
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        old, new = json.loads(source.stdout), json.loads(rendered.stdout)
        self.assertNotIn("pandoc_body_counts", old)
        self.assertEqual(new["local_counts"], old["local_counts"])
        self.assertEqual(new["pandoc_body_counts"], {
            "latin_numeric_tokens": 15, "han_ideographs": 1,
            "nonspace_characters": len("ResultsRetestedgroupsagree.Again.群WordValueAlphaFiveTworeadersTworaters.Tworaters."),
        })
        self.assertEqual(self.draft.read_bytes(), manuscript)

    @unittest.skipUnless(shutil.which("pandoc"), "section selection requires Pandoc")
    def test_excluded_headings_remove_their_text_and_bound_notes(self):
        self.draft.write_text(
            "# Results\n\nYes[^keep].\n\n# References {#refs}\n\nArticle[^drop].\n\n"
            "## Detailed sources {#extra}\n\nMore material.\n\n# Conclusion\n\nKeep.\n\n"
            "[^keep]: Count me.\n\n[^drop]: Omit me.\n"
        )
        for excluded in (["--exclude-section-id", "refs"],
                         ["--exclude-section-id", "refs", "--exclude-section-id", "extra"]):
            with self.subTest(excluded=excluded):
                out = self.cli("--pandoc-body", *excluded)
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertEqual(json.loads(out.stdout)["pandoc_body_counts"]["latin_numeric_tokens"], 6)

    @unittest.skipUnless(shutil.which("pandoc"), "section selection requires Pandoc")
    def test_unknown_or_duplicate_heading_id_fails_instead_of_guessing(self):
        self.draft.write_text("# One {#shared}\n\nAlpha.\n\n# Two {#shared}\n\nBeta.\n")
        for key in ("absent", "shared"):
            with self.subTest(key=key):
                out = self.cli("--pandoc-body", "--exclude-section-id", key)
                self.assertNotEqual(out.returncode, 0)
                self.assertEqual(out.stdout, "")

    @unittest.skipUnless(shutil.which("pandoc"), "section selection requires Pandoc")
    def test_raw_html_section_is_not_an_excludable_heading(self):
        body = '# Results\n\n<section id="supplement" class="level1"><p>Participant 68.</p></section>\n'
        with self.subTest("HTML section only"):
            self.draft.write_text(body)
            out = self.cli("--pandoc-body", "--exclude-section-id", "supplement")
            self.assertNotEqual(out.returncode, 0)
            self.assertEqual(out.stdout, "")
        with self.subTest("HTML section followed by a Markdown heading with the same ID"):
            self.draft.write_text(body + "\n# Appendix {#supplement}\n\nExcluded material.\n")
            out = self.cli("--pandoc-body", "--exclude-section-id", "supplement")
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(json.loads(out.stdout)["pandoc_body_counts"], {
                "latin_numeric_tokens": 3, "han_ideographs": 0,
                "nonspace_characters": len("ResultsParticipant68."),
            })

    @unittest.skipUnless(shutil.which("pandoc"), "section selection requires Pandoc")
    def test_excluding_a_heading_inside_a_div_keeps_the_outer_prose(self):
        self.draft.write_text("# Findings\n\nFirst paragraph.\n\n::: {.example}\n\n"
                              "## Quoted material {#inside}\n\nOmit this text.\n\n:::\n\nKeep outer text.\n")
        out = self.cli("--pandoc-body", "--exclude-section-id", "inside")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["pandoc_body_counts"]["latin_numeric_tokens"], 6)

    def test_rendered_request_cannot_fall_back_to_source_counts(self):
        self.draft.write_text("A synthetic sentence.\n")
        no_pandoc = {**os.environ, "PATH": str(self.draft.parent)}
        out = self.cli("--pandoc-body", env=no_pandoc)
        self.assertNotEqual(out.returncode, 0)
        self.assertEqual(out.stdout, "")
        for args in (("--pandoc-body", "--lines", "1"), ("--exclude-section-id", "references")):
            with self.subTest(args=args):
                out = self.cli(*args)
                self.assertNotEqual(out.returncode, 0)
                self.assertEqual(out.stdout, "")

    @unittest.skipUnless(shutil.which("pandoc"), "equation counts require Pandoc")
    def test_math_counts_use_displayed_tokens_and_flag_unrenderable_equations(self):
        self.draft.write_text(r"Ratio $\frac{n}{2}$ and $p < .05$." + "\n")
        rendered = self.cli("--pandoc-body")
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        self.assertEqual(json.loads(rendered.stdout)["pandoc_body_counts"], {
            "latin_numeric_tokens": 6, "han_ideographs": 0,
            "nonspace_characters": len("Ration2andp<.05."),
        })
        self.draft.write_text("# Main {#m}\n\nRatio.\n\n# Appendix {#a}\n\n"
                              + r"Formula $\UnknownSyntheticMacro{x}$." + "\n")
        failed = self.cli("--pandoc-body")
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(failed.stdout, "")
        self.assertIn("formula", failed.stderr)
        self.assertNotIn("UnknownSyntheticMacro", failed.stderr)
        kept = self.cli("--pandoc-body", "--exclude-section-id", "a")
        self.assertEqual(kept.returncode, 0, kept.stderr)
        self.assertEqual(json.loads(kept.stdout)["pandoc_body_counts"]["latin_numeric_tokens"], 2)
        self.draft.write_text("# First {#shared}\n\n# Second {#shared}\n")
        unrelated_warning = self.cli("--pandoc-body")
        self.assertEqual(unrelated_warning.returncode, 0, unrelated_warning.stderr)
