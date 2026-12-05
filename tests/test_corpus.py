"""Synthetic corpus checks: no fixture represents a real journal or study."""

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_corpus import sample_tier, validate_corpus
from stylometrics import METRICS, article_metrics, build_profile, compare_target, distribution


def reviewed(basis="Synthetic fixture review"):
    return {"status": "reviewed", "reviewer": "synthetic-reviewer", "checked_at": "2026-11-13", "basis": basis}


def document(index=0):
    return {
        "extraction_review": reviewed(),
        "sections": [
            {"id": "a", "kind": "abstract", "text": "We we we may.", "source_location": "Abstract"},
            {"id": "i", "kind": "body", "role": "introduction", "heading_level": 1,
             "text": f"We examined sample {index}.", "source_location": "Introduction, paragraph 1"},
            {"id": "d", "kind": "body", "role": "discussion", "heading_level": 2,
             "text": "May is a month. We may differ (A, 2024; B, 2025).", "source_location": "Discussion, paragraph 1"},
            {"id": "r", "kind": "references", "text": "We may have references.", "source_location": "References"},
        ],
    }


class CorpusTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="apling-corpus-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "manifest.json"
        self.manifest = {
            "journal_id": "synthetic-journal", "as_of": "2026-11-13", "example_only": True,
            "quality_status": "reviewed",
            "scope": {"article_type": "empirical-article", "language": "en", "orientation": "quantitative",
                      "designs": ["observational"], "study_tags": [], "stage": None},
            "papers": [], "spot_checks": [], "pool_review": reviewed(),
            "metric_reviews": {name: reviewed() for name in METRICS},
            "move_definitions": {},
        }

    def add(self, index, **changes):
        source = self.root / f"source-{index}.txt"
        source.write_text(f"Synthetic full-text source {index}", encoding="utf-8")
        doc = self.root / f"document-{index}.json"
        doc.write_text(json.dumps(document(index)), encoding="utf-8")
        paper = {
            "paper_id": f"p{index}", "title": f"Synthetic study {index}", "doi": f"10.1234/synthetic.{index}",
            "journal_id": "synthetic-journal", **self.manifest["scope"],
            "authors": [f"Author {index}"], "first_author": f"Author {index}",
            "corresponding_authors": [f"Author {index}"], "published_at": "2025-01-01", "version": "published",
            "source_url": f"https://example.org/synthetic/{index}", "source_path": source.name,
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "document_path": doc.name,
            "retraction_status": "not_retracted", "correction_status": "none_identified", "classification_review": reviewed(),
        }
        paper.update(changes)
        self.manifest["papers"].append(paper)
        self.manifest["spot_checks"].append({"paper_id": paper["paper_id"], "source_location": "Whole synthetic document", **reviewed()})
        return paper

    def save(self):
        self.path.write_text(json.dumps(self.manifest), encoding="utf-8")
        return self.path

    def alter_document(self, index, change):
        path = self.root / f"document-{index}.json"
        doc = json.loads(path.read_text())
        change(doc)
        path.write_text(json.dumps(doc))

    def test_build_requires_the_exact_audited_manifest_and_normalized_text(self):
        self.add(1)
        self.save()
        def manuscript_edited_after_audit(path):
            audit = validate_corpus(path)
            self.alter_document(1, lambda doc: doc["sections"][1].update(text="Different synthetic sample."))
            return audit
        with patch("stylometrics.validate_corpus", manuscript_edited_after_audit):
            with self.assertRaisesRegex(ValueError, "Normalized document changed"):
                build_profile(self.path)
        def manifest_edited_before_audit(path):
            self.manifest["selection_criteria"] = "An amended synthetic sampling rule"
            return validate_corpus(self.save())
        with patch("stylometrics.validate_corpus", manifest_edited_before_audit):
            with self.assertRaisesRegex(ValueError, "Manifest changed"):
                build_profile(self.path)
        profile, _ = build_profile(self.path)
        self.assertEqual(profile["selection_criteria"], self.manifest["selection_criteria"])

    def test_all_sample_boundaries_use_eligible_fulltexts(self):
        expected = {0: "insufficient", 14: "insufficient", 15: "exploratory", 29: "exploratory",
                    30: "standard", 59: "standard", 60: "extended"}
        for n, tier in expected.items():
            self.assertEqual(sample_tier(n), tier)
        for i in range(60):
            self.add(i)
        papers = self.manifest["papers"]
        for n, tier in expected.items():
            self.manifest["papers"] = papers[:n]
            audit = validate_corpus(self.save())
            self.assertEqual((audit["sample_size"], audit["sample_tier"]), (n, tier))

    def test_versions_and_normalized_doi_count_once(self):
        self.add(0, version="preprint", canonical_id="10.1234/same-work")
        self.add(1, canonical_id="https://doi.org/10.1234/SAME-WORK")
        self.add(2, doi="DOI:10.1234/SYNTHETIC.1")
        audit = validate_corpus(self.save())
        self.assertEqual([p["paper_id"] for p in audit["eligible_papers"]], ["p1"])
        self.assertEqual(len(audit["excluded_papers"]), 2)

    def test_published_status_applies_to_earlier_versions_before_metric_threshold(self):
        for i in range(14):
            self.add(i)
        self.add(14, canonical_id="synthetic-work", version="preprint")
        publication = self.add(15, canonical_id="synthetic-work")
        # An accepted copy uses the publisher DOI as its stable work identifier.
        self.add(16, canonical_id=publication["doi"], version="accepted")
        for changed, reason in (
            ({"retraction_status": "retracted"}, "published_work_retracted"),
            ({"retraction_status": "unverified"}, "published_retraction_status_unverified"),
            ({"correction_status": "unresolved"}, "current_corrected_publication_required"),
            ({"correction_status": "unverified"}, "published_correction_status_unverified"),
        ):
            with self.subTest(changed=changed):
                original = publication.copy()
                publication.update(changed)
                profile, _ = build_profile(self.save())
                corpus = profile["corpus_info"]
                self.assertEqual(corpus["sample_size"], 14)
                self.assertEqual(profile["quantitative_profile"]["discussion_word_share"]["n_eligible"], 14)
                self.assertTrue(all(reason in p["reasons"] for p in corpus["excluded_papers"]))
                publication.update(original)
        self.assertEqual(validate_corpus(self.save())["sample_size"], 15)

    def test_correction_prefers_current_published_copy_and_respects_snapshot(self):
        self.add(0, canonical_id="synthetic-work")
        current = self.add(1, canonical_id="synthetic-work", correction_status="applied")
        def eligible():
            return [p["paper_id"] for p in validate_corpus(self.save())["eligible_papers"]]
        self.assertEqual(eligible(), ["p1"])
        current["source_sha256"] = "wrong"
        self.assertEqual(eligible(), [])
        current.update(published_at="2028-01-01", retraction_status="retracted")
        self.assertEqual(eligible(), ["p0"])

    def test_identical_body_with_different_ids_is_duplicate(self):
        self.add(0)
        self.add(1)
        (self.root / "document-1.json").write_text((self.root / "document-0.json").read_text())
        self.assertEqual(validate_corpus(self.save())["sample_size"], 1)

    def test_retraction_correction_checksum_and_future_publication_excluded(self):
        self.add(0, retraction_status="retracted")
        self.add(1, correction_status="unresolved")
        self.add(2, source_sha256="wrong")
        self.add(3, published_at="2027-01-01")
        self.add(4, version="unknown")
        audit = validate_corpus(self.save())
        self.assertEqual(audit["sample_size"], 0)
        self.assertEqual(len(audit["excluded_papers"]), 5)

    def test_classification_and_design_mismatches_do_not_pad_sample(self):
        self.add(0, orientation="qualitative")
        self.add(1, designs=["experimental"])
        self.add(2, study_tags=["registered-report"], stage="stage-1")
        self.add(3, classification_review=None)
        self.assertEqual(validate_corpus(self.save())["sample_size"], 0)

    def test_missing_or_corrupted_extraction_excluded(self):
        self.add(0)
        self.add(1)
        self.alter_document(0, lambda doc: doc.update(extraction_review=None))
        self.alter_document(1, lambda doc: doc["sections"][1].update(text="broken \ufffd"))
        self.assertEqual(validate_corpus(self.save())["sample_size"], 0)

    def test_parent_and_symlink_paths_cannot_read_outside_manifest(self):
        nested = self.root / "nested"
        nested.mkdir()
        outside = self.root / "outside.txt"
        outside.write_text("Synthetic outside source")
        self.add(0)
        self.manifest["papers"][0]["source_path"] = "../outside.txt"
        self.path = nested / "manifest.json"
        audit = validate_corpus(self.save())
        self.assertEqual(audit["sample_size"], 0)
        (nested / "escape.txt").symlink_to(outside)
        self.manifest["papers"][0]["source_path"] = "escape.txt"
        self.assertEqual(validate_corpus(self.save())["sample_size"], 0)

    def test_pdf_sources_require_complete_extracted_page_coverage(self):
        paper = self.add(0)
        # Synthetic bytes test the coverage contract, not PDF parsing.
        source = self.root / "synthetic.pdf"
        source.write_text("Synthetic PDF-source stand-in")
        paper.update(source_path=source.name, source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual(validate_corpus(self.save())["sample_size"], 0)
        for pages in [[1, 3], [1, 2, 2], [0, 1, 2]]:
            self.alter_document(0, lambda doc: doc.update(page_coverage={"source_page_count": 3, "extracted_pages": pages}))
            self.assertEqual(validate_corpus(self.save())["sample_size"], 0)
        self.alter_document(0, lambda doc: doc.update(page_coverage={"source_page_count": 3, "extracted_pages": [1, 2, 3]}))
        self.assertEqual(validate_corpus(self.save())["sample_size"], 1)

    def test_pool_requires_review_and_original_source_spotchecks(self):
        for i in range(15):
            self.add(i)
        self.manifest["spot_checks"] = self.manifest["spot_checks"][:4]
        self.assertEqual(validate_corpus(self.save())["quality_status"], "needs_revision")
        self.manifest["spot_checks"].append({"paper_id": "p4", **reviewed()})
        self.assertEqual(validate_corpus(self.save())["spot_checks"]["completed"], 4)
        self.manifest["spot_checks"][-1]["source_location"] = "Original paragraph"
        self.assertEqual(validate_corpus(self.save())["quality_status"], "reviewed")

    def test_time_and_author_bias_are_reported_without_claiming_representativeness(self):
        for i in range(15):
            self.add(i, published_at="2019-01-01", authors=["Same Author"], first_author="Same Author", corresponding_authors=["Same Author"])
        audit = validate_corpus(self.save())
        self.assertEqual(audit["author_distribution"]["exceedances"]["same author"], 15)
        self.assertEqual(audit["recent_window"]["share"], 0)
        self.assertEqual(len(audit["warnings"]), 2)

    def test_conflicting_first_author_cannot_hide_concentration(self):
        for i in range(3):
            self.add(i, authors=["Common Lead", f"Author {i}"],
                     first_author="Common Lead", corresponding_authors=[f"Author {i}"])
        self.assertEqual(validate_corpus(self.save())["author_distribution"]["exceedances"], {"common lead": 3})
        for paper in self.manifest["papers"]:
            paper["first_author"] = paper["authors"][1]
        audit = validate_corpus(self.save())
        self.assertEqual(audit["sample_size"], 0)
        self.assertTrue(all("first_author_order_conflict" in row["reasons"] for row in audit["excluded_papers"]))

    def test_pool_metric_and_synthetic_gates_are_independent(self):
        for i in range(15):
            self.add(i)
        profile, _ = build_profile(self.save())
        self.assertFalse(profile["quantitative_profile"]["discussion_word_share"]["enabled"])
        # Exercise the non-synthetic gate with synthetic data only inside this test.
        self.manifest["example_only"] = False
        self.manifest["selection_criteria"] = "Synthetic one-occasion learner survey"
        audit = validate_corpus(self.save())
        # Simulate human attestations only in this temporary fixture.
        for check, paper in zip(self.manifest["spot_checks"], audit["eligible_papers"]):
            check.update(reviewer_type="human", source_sha256=paper["source_sha256"],
                         document_sha256=paper["document_sha256"])
        self.manifest["metric_reviews"].pop("first_person_per_1000_words")
        profile, _ = build_profile(self.save())
        self.assertEqual(profile["selection_criteria"], self.manifest["selection_criteria"])
        self.assertTrue(profile["quantitative_profile"]["discussion_word_share"]["enabled"])
        self.assertFalse(profile["quantitative_profile"]["first_person_per_1000_words"]["enabled"])
        self.manifest["pool_review"] = None
        profile, _ = build_profile(self.save())
        self.assertFalse(profile["quantitative_profile"]["discussion_word_share"]["enabled"])

    def test_chinese_words_require_located_segmentation_and_separate_languages(self):
        scope = self.manifest["scope"]
        scope.update(language="zh", tokenization_id="synthetic-manual")
        self.add(0)
        self.add(1, language="en")
        doc = {"sections": [{"id": "d", "kind": "body", "role": "discussion", "heading_level": 1,
                             "source_location": "Synthetic", "text": "我们分析，结果。", "word_tokens": ["我们", "分析", "结果"]}],
               "tokenization_id": "synthetic-manual", "tokenization_review": reviewed(), "extraction_review": reviewed()}
        for i in range(2):
            (self.root / f"document-{i}.json").write_text(json.dumps(doc))
        profile, rows = build_profile(self.save())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["body_words"], 3)
        self.assertAlmostEqual(rows[0]["metrics"]["first_person_per_1000_words"], 1000/3)
        doc["sections"][0]["word_tokens"] = ["我们", "分析结果"]
        self.assertIsNone(article_metrics(doc, "zh")["body_words"])
        del doc["tokenization_review"]
        self.assertIsNone(article_metrics(doc, "zh")["metrics"]["discussion_word_share"])
        self.assertIn("language_mismatch", profile["corpus_info"]["excluded_papers"][0]["reasons"])
        self.alter_document(0, lambda d: d.update(tokenization_id="different"))
        self.assertEqual(build_profile(self.save())[0]["corpus_info"]["sample_size"], 0)

    def test_apply_uses_fresh_quality_gates_matched_scope_and_body_coverage(self):
        for i in range(15):
            self.add(i)
        criteria = "Synthetic comparable tasks"
        self.manifest["selection_criteria"] = criteria
        target = {"scope": self.manifest["scope"].copy(), "journal_id": "synthetic-journal",
                  "selection_criteria": criteria, "selection_review": reviewed(), "body_coverage": "complete",
                  "document": document(100)}
        self.manifest["move_definitions"]["scope"] = {"definition": "Bound the claim", "section_role": "discussion"}
        self.manifest["metric_reviews"]["scope"] = reviewed()
        for i in range(15):
            self.alter_document(i, lambda doc: doc.update(moves=[{"move_id": "scope",
                **reviewed(), "present": True, "section_id": "d", "source_location": "Discussion",
                "start": 0, "end": 3, "text": "May"}]))
        profile, _ = build_profile(self.save())
        self.assertFalse(compare_target(profile, target)["quantitative"])
        # Synthetic records exercise eligibility in this temporary fixture only.
        self.manifest["example_only"] = False
        audit = validate_corpus(self.save())
        for check, paper in zip(self.manifest["spot_checks"], audit["eligible_papers"]):
            check.update(reviewer_type="human", source_sha256=paper["source_sha256"],
                         document_sha256=paper["document_sha256"])
        profile, _ = build_profile(self.save())
        applied = compare_target(profile, target)
        self.assertEqual(applied["quantitative"]["discussion_word_share"]["n_eligible"], 15)
        self.assertNotIn("parenthetical_citation_share", applied["quantitative"])
        self.assertEqual(len(applied["rhetorical_references"]["scope"]["anchors"]), 15)
        self.assertFalse(compare_target(profile, dict(target, body_coverage="section"))["quantitative"])
        for changed in ({"journal_id": "other"}, {"selection_review": {}}, {"selection_criteria": "other"},
                        {"scope": dict(target["scope"], study_tags=["replication-study"])},
                        {"document": dict(target["document"], extraction_review=None)}):
            comparison = compare_target(profile, dict(target, **changed))
            self.assertFalse(comparison["quantitative"])
            self.assertFalse(comparison["rhetorical_references"])
            self.assertTrue(comparison["limitations"])

    def test_malformed_move_annotations_are_excluded(self):
        self.add(1)
        self.alter_document(1, lambda data: data.update(moves={"bad": True}))
        self.manifest["move_definitions"]["m"] = {"definition": "Example", "section_role": "discussion"}
        metric = build_profile(self.save())[0]["rhetorical_profile"]["m"]
        self.assertEqual(metric["quality_status"], "needs_revision")
        self.assertEqual(metric["eligible"], 0)

    def test_real_pool_needs_distinct_current_human_source_checks(self):
        for i in range(15):
            self.add(i)
        self.manifest["example_only"] = False
        profile, _ = build_profile(self.save())
        self.assertFalse(profile["quantitative_profile"]["discussion_word_share"]["enabled"])
        papers = profile["corpus_info"]["eligible_papers"]
        checks = self.manifest["spot_checks"]
        for i in range(5):
            checks[i].update(reviewer_type="human", source_sha256=papers[i]["source_sha256"],
                             document_sha256=papers[i]["document_sha256"])
        checks.append(checks[0].copy())
        checks[4]["reviewer_type"] = "model"
        self.assertEqual(validate_corpus(self.save())["spot_checks"]["human_completed"], 4)
        checks[4]["reviewer_type"] = "human"
        self.alter_document(4, lambda d: d["sections"][1].update(text="Changed synthetic text."))
        audit = validate_corpus(self.save())
        self.assertEqual(audit["spot_checks"]["human_completed"], 4)
        self.assertEqual(audit["quality_status"], "unreviewed")

    def test_incomplete_or_unsupported_scope_cannot_enable_metrics(self):
        for i in range(15):
            self.add(i, designs=[])
        self.manifest["example_only"] = False
        self.manifest["scope"]["designs"] = []
        profile, _ = build_profile(self.save())
        self.assertFalse(profile["corpus_info"]["scope_complete"])
        self.assertEqual(profile["corpus_info"]["sample_size"], 0)
        self.assertEqual(len(profile["corpus_info"]["excluded_papers"]), 15)
        self.assertFalse(profile["quantitative_profile"]["discussion_word_share"]["enabled"])

    def test_mixed_orientation_keeps_only_comparable_papers(self):
        self.manifest["scope"]["orientation"] = "mixed-methods"
        self.add(0)
        self.add(1, orientation="quantitative")
        profile, _ = build_profile(self.save())
        corpus = profile["corpus_info"]
        self.assertTrue(corpus["scope_complete"])
        self.assertEqual(corpus["sample_size"], 1)
        self.assertIn("orientation_mismatch", corpus["excluded_papers"][0]["reasons"])
        self.assertFalse(any(metric["enabled"] for metric in profile["quantitative_profile"].values()))

    def test_stage_and_tag_scopes_remain_separate(self):
        for tags, stage in ((["registered-report"], "stage-1"), (["registered-report"], "stage-2"),
                            (["replication-study"], None), (["registered-report", "replication-study"], "stage-2")):
            with self.subTest(tags=tags, stage=stage):
                self.manifest["papers"] = []
                self.manifest["scope"].update(study_tags=tags, stage=stage)
                self.add(0)
                self.add(1, stage="stage-2" if stage != "stage-2" else "stage-1")
                audit = validate_corpus(self.save())
                self.assertTrue(audit["scope_complete"])
                self.assertEqual(audit["sample_size"], 1)
                self.assertIn("stage_mismatch", audit["excluded_papers"][0]["reasons"])

    def test_new_genre_scopes_and_invalid_classifications(self):
        for genre, design, orientation, valid in (
                ("review-article", ["systematic-review", "meta-analysis"], "quantitative", True),
                ("methodological-paper", ["observational"], "qualitative", True),
                ("conceptual-paper", ["theoretical"], None, True),
                ("research-note", ["unknown-design"], "quantitative", False),
                ("research-note", ["experimental"], None, False)):
            with self.subTest(genre=genre, orientation=orientation):
                self.manifest["scope"].update(article_type=genre, designs=design, orientation=orientation)
                self.assertEqual(validate_corpus(self.save())["scope_complete"], valid)
        for tags, stage in ((["registered-report"], None), ([], "stage-1"), (["unknown"], None)):
            self.manifest["scope"].update(orientation="quantitative", study_tags=tags, stage=stage)
            self.assertFalse(validate_corpus(self.save())["scope_complete"])

    def test_rhetorical_positive_absence_and_faulty_anchor_are_separate(self):
        for i in range(3):
            self.add(i)
        self.manifest["move_definitions"] = {"bounded": {"definition": "A bounded interpretation", "section_role": "discussion"}}
        self.manifest["metric_reviews"]["bounded"] = reviewed()
        positive = {"move_id": "bounded", "section_id": "d", "present": True,
                    "source_location": "Discussion", **reviewed()}
        # Use exact offsets, then corrupt one copy to verify rejection.
        text = document()["sections"][2]["text"]
        positive.update(start=text.index("We may"), end=text.index("We may") + len("We may differ"), text="We may differ")
        negative = {"move_id": "bounded", "section_id": "d", "present": False,
                    "read_scope": "full_section", "source_location": "Discussion", **reviewed()}
        self.alter_document(0, lambda doc: doc.update(moves=[positive]))
        self.alter_document(1, lambda doc: doc.update(moves=[negative]))
        bad = {**positive, "text": "unmatched quote"}
        self.alter_document(2, lambda doc: doc.update(moves=[bad]))
        profile, _ = build_profile(self.save())
        metric = profile["rhetorical_profile"]["bounded"]
        self.assertEqual((metric["present"], metric["eligible"], metric["proportion"]), (1, 2, .5))
        self.assertEqual(metric["quality_status"], "needs_revision")
        self.assertEqual(metric["exclusions"][0]["paper_id"], "p2")

    def test_cli_writes_new_runs_and_refuses_audit_overwrite(self):
        self.add(0)
        self.save()
        args = [sys.executable, str(ROOT / "scripts/stylometrics.py"), "--manifest", str(self.path), "--output-root", str(self.root / "outputs")]
        first = subprocess.run(args, capture_output=True, text=True, check=True)
        second = subprocess.run(args, capture_output=True, text=True, check=True)
        self.assertNotEqual(first.stdout.strip(), second.stdout.strip())
        self.assertTrue((Path(first.stdout.strip()) / "profile.json").is_file())
        audit_path = self.root / "audit.json"
        audit_path.write_text("original result")
        result = subprocess.run([sys.executable, str(ROOT / "scripts/validate_corpus.py"), "--manifest", str(self.path), "--output", str(audit_path)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(audit_path.read_text(), "original result")

    def test_move_absence_covers_every_subsection_with_the_target_role(self):
        self.add(0)
        self.manifest["move_definitions"] = {"limits": {"definition": "Study limitations", "section_role": "discussion"}}
        self.manifest["metric_reviews"]["limits"] = reviewed()
        def annotate(doc):
            doc["sections"].append({"id": "d2", "kind": "body", "role": "discussion", "heading_level": 2,
                                    "text": "Another discussion subsection.", "source_location": "Discussion subsection 2"})
            doc["moves"] = [{"move_id": "limits", "present": False, "section_id": "d", "read_scope": "full_section",
                              "source_location": "Discussion", **reviewed()}]
        self.alter_document(0, annotate)
        metric = build_profile(self.save())[0]["rhetorical_profile"]["limits"]
        self.assertEqual(metric["eligible"], 0)
        self.assertEqual(metric["quality_status"], "needs_revision")
        self.alter_document(0, lambda doc: doc["moves"][0].update(reviewed_section_ids=["d", "d2"]))
        metric = build_profile(self.save())[0]["rhetorical_profile"]["limits"]
        self.assertEqual((metric["present"], metric["eligible"]), (0, 1))
        self.assertEqual(metric["quality_status"], "reviewed")


class MetricTests(unittest.TestCase):
    def test_canonically_equivalent_english_body_has_same_word_denominator(self):
        for form in ("NFC", "NFD"):
            text = unicodedata.normalize(form, "We coded naïve learners’ élève responses.")
            doc = document()
            doc["sections"] = [dict(doc["sections"][1], text=text)]
            result = article_metrics(doc)
            self.assertEqual(result["body_words"], 6)
            self.assertEqual(result["metrics"]["first_person_per_1000_words"], 1000 / 6)

    def test_body_denominator_excludes_abstract_references_and_figures(self):
        doc = document()
        doc["sections"].append({"id": "f", "kind": "figure", "text": "We " * 100, "source_location": "Figure 1"})
        result = article_metrics(doc)
        self.assertEqual(result["body_words"], 15)
        self.assertAlmostEqual(result["metrics"]["first_person_per_1000_words"], 2000 / 15)
        self.assertAlmostEqual(result["metrics"]["discussion_word_share"], 11 / 15)

    def test_combined_results_discussion_is_not_two_separate_sections(self):
        doc = document()
        doc["sections"][2]["role"] = "results_and_discussion"
        result = article_metrics(doc)["metrics"]
        self.assertIsNone(result["results_word_share"])
        self.assertIsNone(result["discussion_word_share"])
        self.assertIsNotNone(result["results_and_discussion_word_share"])

    def test_candidate_hedges_are_not_confirmed_hedges(self):
        result = article_metrics(document())
        self.assertEqual(len(result["hedge_candidates"]), 2)
        self.assertIsNone(result["metrics"]["hedges_per_1000_words"])

    def test_empty_reviewed_hedges_zero_citations_null(self):
        doc = document()
        doc.update(hedges=[], hedges_review=reviewed(), citations=[], citations_review=reviewed())
        result = article_metrics(doc)["metrics"]
        self.assertEqual(result["hedges_per_1000_words"], 0)
        self.assertIsNone(result["parenthetical_citation_share"])

    def test_multiple_sources_in_same_parenthesis_are_one_location(self):
        doc = document()
        text = doc["sections"][2]["text"]
        quote = "(A, 2024; B, 2025)"
        doc.update(citations_review=reviewed(), citations=[{"section_id": "d", "kind": "parenthetical", "start": text.index(quote), "end": text.index(quote) + len(quote), "text": quote, "source_location": "Discussion"}])
        self.assertEqual(article_metrics(doc)["metrics"]["parenthetical_citation_share"], 1)
        doc["citations"].append(copy.deepcopy(doc["citations"][0]))
        result = article_metrics(doc)
        self.assertIsNone(result["metrics"]["parenthetical_citation_share"])
        self.assertTrue(result["warnings"])
        self.assertIsNotNone(result["metrics"]["first_person_per_1000_words"])

    def test_missing_heading_is_unknown_and_singleton_quartiles_are_defined(self):
        doc = document()
        doc["sections"][1]["heading_level"] = None
        self.assertIsNone(article_metrics(doc)["metrics"]["max_heading_depth"])
        self.assertEqual(distribution([None]), {"n_eligible": 0, "median": None, "q1": None, "q3": None})
        self.assertEqual(distribution([.3, None]), {"n_eligible": 1, "median": .3, "q1": .3, "q3": .3})
        self.assertEqual(distribution([1, 2, 3, 4])["q1"], 1.75)


if __name__ == "__main__":
    unittest.main()
