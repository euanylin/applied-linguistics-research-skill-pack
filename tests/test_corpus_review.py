"""Synthetic editions for the corpus source-review workflow."""
import json
import unittest

import test_corpus as fixtures
from corpus_review import compare_editions, make_packet, worksheet


class CorpusReviewTests(unittest.TestCase):
    def setUp(self):
        # Reuse the same normalized synthetic papers as the BUILD contract tests.
        self.corpus = fixtures.CorpusTests()
        self.corpus.setUp()
        self.addCleanup(self.corpus.doCleanups)
        self.corpus.manifest["selection_criteria"] = "Synthetic English single-occasion survey."

    def test_copied_annotation_with_wrong_paper_id_retains_an_auditable_exclusion(self):
        corpus = self.corpus
        corpus.add(1)
        corpus.manifest["move_definitions"]["limits"] = {"definition": "Bound the claim", "section_role": "discussion"}
        def moves(doc):
            doc["moves"] = [dict(paper_id="p0", move_id="limits", present=True, section_id="d",
                                 start=0, end=3, text="May", source_location="Discussion", **fixtures.reviewed())]
        corpus.alter_document(1, moves)
        packet = make_packet(corpus.save())
        self.assertEqual(packet["metrics"]["limits"]["scorable"], 0)
        self.assertEqual(packet["metrics"]["limits"]["quality_status"], "needs_revision")
        self.assertEqual(packet["review_queue"][0]["paper_id"], "p1")
        self.assertIn("different paper", packet["review_queue"][0]["moves_to_check"]["limits"]["reason"])

    def test_same_scope_compares_identity_and_version_hashes(self):
        corpus = self.corpus
        for n in range(3):
            corpus.add(n)
        old, _ = fixtures.build_profile(corpus.save())
        profile_path = corpus.root / "previous.json"
        profile_path.write_text(json.dumps(old))
        previous_bytes = profile_path.read_bytes()
        corpus.alter_document(1, lambda doc: doc["sections"][1].update(text="Corrected synthetic sample."))
        corpus.manifest["papers"].pop(2)
        corpus.add(3)
        search_log = corpus.root / "search.json"
        search_log.write_text('{"synthetic":true}')
        packet = make_packet(corpus.save(), profile_path, search_log=search_log)
        delta = packet["comparison"]
        self.assertEqual(delta["retained"], ["10.1234/synthetic.0"])
        self.assertEqual(delta["removed"], ["10.1234/synthetic.2"])
        self.assertEqual(delta["added"], ["10.1234/synthetic.3"])
        self.assertEqual(set(delta["changed"]["10.1234/synthetic.1"]), {"document_sha256"})
        self.assertEqual(profile_path.read_bytes(), previous_bytes)
        self.assertEqual(set(packet["discovery_records"]), {"search"})

    def test_changed_or_unregistered_criteria_do_not_establish_growth(self):
        self.corpus.add(1)
        old, _ = fixtures.build_profile(self.corpus.save())
        current = {**old, "selection_criteria": "Different design eligibility"}
        result = compare_editions(old, current)
        self.assertEqual(result["differences"], ["selection_criteria"])
        self.assertNotIn("added", result)
        for profile in (current, old):
            profile.pop("selection_criteria")
        self.assertNotIn("added", compare_editions(old, current))

    def test_human_queue_uses_current_hashes_and_exposes_missing_denominators(self):
        corpus = self.corpus
        for n in range(7):
            corpus.add(n)
        corpus.add(7, retraction_status="retracted")
        corpus.manifest["move_definitions"] = {"scope": {"definition": "Synthetic bounded interpretation",
                                                        "section_role": "discussion"}}
        corpus.alter_document(6, lambda d: d["sections"][2].update(role="results_and_discussion"))
        manifest = corpus.save()
        audit = fixtures.validate_corpus(manifest)
        for check, paper in zip(corpus.manifest["spot_checks"][:2], audit["eligible_papers"]):
            check.update(reviewer_type="human", source_sha256=paper["source_sha256"],
                         document_sha256=paper["document_sha256"])
        corpus.manifest["spot_checks"][1]["source_sha256"] = "0" * 64
        packet = make_packet(corpus.save())
        ids = [r["paper_id"] for r in packet["review_queue"]]
        self.assertEqual(len(ids), 4)
        self.assertEqual(packet["spot_checks"]["human_completed"], 1)
        self.assertNotIn("p0", ids)
        self.assertNotIn("p7", ids)
        self.assertIn("p6", ids)
        self.assertEqual(packet["metrics"]["discussion_word_share"]["missing"], 1)
        self.assertEqual(packet["metrics"]["scope"]["missing"], 7)
        self.assertEqual(packet["review_queue"][0]["moves_to_check"]["scope"]["present"], None)
        self.assertIn("Open original", worksheet(packet, corpus.root))
        self.assertFalse(any(m["enabled"] for m in packet["metrics"].values()))

    def test_empty_and_fully_checked_pools_need_no_new_source_checks(self):
        corpus = self.corpus
        packet = make_packet(corpus.save())
        self.assertEqual(packet["review_queue"], [])
        self.assertEqual(packet["sample_size"], 0)
        corpus.add(0)
        audit = fixtures.validate_corpus(corpus.save())
        paper = audit["eligible_papers"][0]
        corpus.manifest["spot_checks"][0].update(reviewer_type="human", source_sha256=paper["source_sha256"],
                                                 document_sha256=paper["document_sha256"])
        self.assertEqual(make_packet(corpus.save())["review_queue"], [])
