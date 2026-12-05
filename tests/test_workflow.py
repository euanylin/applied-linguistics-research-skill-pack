import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_workspace as workspace
from citation_check import bibtex_keys, citation_check
from stats_auditor import screen


ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "tests/fixtures/assessment.md").read_text(encoding="utf-8")


def evidence_record(status="supports"):
    return {
        "claim_id": "c1", "claim_text": "The score increased immediately.",
        "claim_version": "proposed", "manuscript_location": "Discussion paragraph 1",
        "related_claim_ids": [], "source_id": "manuscript:results", "source_type": "manuscript",
        "purpose": "evidence", "read_scope": "excerpt", "source_location": "Results paragraph 1",
        "citation_match": "not_applicable", "source_identity": "not_applicable",
        "support_level": status, "reason": "Results reports an immediate increase, not a delayed measure.",
    }


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="apling-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "manuscript.md"
        self.source.write_bytes(TEXT.encode())
        self.run = workspace.init_run(self.source, self.root / "outputs", "Discussion")

    def records(self, candidate=TEXT):
        if candidate is not None:
            (self.run / "candidate.md").write_bytes(candidate.encode())
        workspace.write_json(self.run / "context.json", {
            "primary_task": "language-editor", "pipeline": ["language-editor"],
            "loaded_rules": ["references/protocol.md"], "host": "unittest", "model": None,
            "tools": ["Python standard library"], "limitations": ["Fixture, not a model evaluation"],
        })
        workspace.write_new(self.run / "report.md", "Synthetic test report: checked Discussion only.\n")
        workspace.write_json(self.run / "revision-log.json", [])
        workspace.write_new(self.run / "evidence-ledger.jsonl", "")
        workspace.write_json(self.run / "audit.json", {
            "result": "complete", "checked_scope": "Discussion", "limitations": [],
            "checks": [{"name": "test operation", "status": "pass", "reason": "Synthetic test fixture"}],
        })

    def test_selected_snapshot_sealed_and_tampering_rejected(self):
        reference = self.root / "reference.md"
        reference.write_text("Describe recruitment.")
        for tamper in (True, False):
            self.run = workspace.init_run(self.source, self.root, "Discussion", [reference])
            self.records()
            snapshot = self.run / "selected-references.json"
            if tamper:
                snapshot.write_text("{}")
                with self.assertRaisesRegex(ValueError, "snapshot changed"):
                    workspace.finalize_run(self.run)
            else:
                record = {**evidence_record("unverified"), "purpose": "exemplar", "source_type": "literature",
                          "source_id": "user-ref:1", "source_location": "line 1", "source_quote": "recruitment",
                          "manuscript_line": 12, "manuscript_quote": "The mean score rose"}
                (self.run / "evidence-ledger.jsonl").write_text(json.dumps(record))
                seal = json.loads(workspace.finalize_run(self.run).read_text())
                self.assertEqual(seal["files"][snapshot.name], workspace.digest(snapshot.read_bytes()))
        self.assertEqual(reference.read_text(), "Describe recruitment.")

    def section_records(self, result="partial", candidate=None):
        self.records(candidate)
        context = self.run / "context.json"
        current = json.loads(context.read_bytes())
        context.write_text(json.dumps(current | {"primary_task": "section-writer", "pipeline": ["section-writer"]}))
        audit = self.run / "audit.json"
        current = json.loads(audit.read_bytes())
        audit.write_text(json.dumps(current | {"result": result}))

    def test_partial_section_deliveries_bind_every_draft(self):
        self.run = workspace.init_run(None, self.root, brief="Draft the synthetic Results.")
        self.section_records()
        draft = self.run / "section-draft.md"
        draft.write_text("Twelve responses. [Follow-up unavailable.]")
        with self.assertRaisesRegex(ValueError, "Register section-draft.md"):
            workspace.finalize_run(self.run)
        audit = self.run / "audit.json"
        record = json.loads(audit.read_bytes())
        for content in (" \n", "Twelve responses. [Follow-up unavailable.]"):
            draft.write_text(content)
            record["supplemental_output_sha256"] = {draft.name: workspace.digest(draft.read_bytes())}
            audit.write_text(json.dumps(record))
            if not content.strip():
                with self.assertRaisesRegex(ValueError, "must contain text"):
                    workspace.finalize_run(self.run)
            else:
                workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["supplemental_files_verified"], 1)
        draft.write_text("A different count.")
        with self.assertRaisesRegex(ValueError, "changed supplemental"):
            workspace.verify_run(self.run)

    def test_partial_report_without_a_draft_and_relocated_brief(self):
        self.run = workspace.init_run(None, self.root, brief="Draft synthetic Results from missing records.")
        self.section_records()
        workspace.finalize_run(self.run)
        copied = self.root / "archived"
        shutil.copytree(self.run, copied)
        workspace.verify_run(copied)
        (copied / "section-draft.md").write_text("Added after sealing.")
        with self.assertRaisesRegex(ValueError, "Register section-draft.md"):
            workspace.verify_run(copied)
        for text in ("Changed brief", None):
            if text is None:
                (self.run / "brief.md").unlink()
            else:
                (self.run / "brief.md").write_text(text)
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "brief.md"):
                workspace.verify_run(self.run)

    def test_candidate_cannot_substitute_for_a_new_section_from_notes(self):
        for source, brief, section in [(None, "Draft synthetic Methods.", None), (self.source, None, None),
                                       (self.source, None, "Discussion")]:
            self.run = workspace.init_run(source, self.root, section, brief=brief)
            self.section_records("complete", candidate=(self.run / "original.md").read_text())
            if section is None:
                with self.subTest(brief=brief), self.assertRaisesRegex(ValueError, "Deliver new prose"):
                    workspace.finalize_run(self.run)
                self.assertFalse((self.run / "finalized.json").exists())
            else:
                workspace.finalize_run(self.run)
                workspace.verify_run(self.run)
        self.assertEqual(self.source.read_text(), TEXT)

    def test_whole_manuscript_edit_with_a_separate_section_needs_an_editing_route(self):
        self.run = workspace.init_run(self.source, self.root)
        self.section_records("complete", candidate=TEXT)
        draft = self.run / "section-draft.md"
        draft.write_text("Synthetic new section.")
        audit = self.run / "audit.json"
        record = json.loads(audit.read_bytes())
        record["supplemental_output_sha256"] = {draft.name: workspace.digest(draft.read_bytes())}
        audit.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "Deliver new prose"):
            workspace.finalize_run(self.run)
        ctx = self.run / "context.json"
        record = json.loads(ctx.read_bytes())
        record["pipeline"].append("language-editor")
        ctx.write_text(json.dumps(record))
        workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["supplemental_files_verified"], 1)

    def test_unique_runs_do_not_overwrite(self):
        second = workspace.init_run(self.source, self.root / "outputs", "Discussion")
        self.assertNotEqual(self.run, second)
        self.assertEqual((self.run / "original.md").read_bytes(), self.source.read_bytes())

    def test_preserves_crlf_snapshot(self):
        data = TEXT.replace("\n", "\r\n").encode()
        self.source.write_bytes(data)
        second = workspace.init_run(self.source, self.root / "outputs", "Discussion")
        self.assertEqual((second / "original.md").read_bytes(), data)

    def test_local_edit_and_final_hashes(self):
        self.records(TEXT.replace("participants was", "participants were"))
        finalized = json.loads(workspace.finalize_run(self.run).read_text())
        self.assertIn("participants were", (self.run / "changes.diff").read_text())
        self.assertEqual(self.source.read_bytes(), TEXT.encode())
        for filename, sha in finalized["files"].items():
            self.assertEqual(workspace.digest((self.run / filename).read_bytes()), sha)

    def test_outside_edit_rejected_and_original_preserved(self):
        self.records(TEXT.replace("Two intact classes", "Two randomized classes"))
        with self.assertRaisesRegex(ValueError, "outside"):
            workspace.finalize_run(self.run)
        self.assertEqual(self.source.read_bytes(), TEXT.encode())
        self.assertFalse((self.run / "changes.diff").exists())

    def test_source_update_requires_new_run(self):
        self.records()
        updated = TEXT + "\nAuthor update.\n"
        self.source.write_bytes(updated.encode())
        with self.assertRaisesRegex(ValueError, "Source manuscript changed"):
            workspace.finalize_run(self.run)
        self.assertEqual(self.source.read_bytes(), updated.encode())

    def test_snapshot_tampering_rejected(self):
        self.records()
        (self.run / "original.md").write_text("altered")
        with self.assertRaisesRegex(ValueError, "snapshot changed"):
            workspace.finalize_run(self.run)

    def test_resealing_refused(self):
        self.records()
        workspace.finalize_run(self.run)
        saved = (self.run / "finalized.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "already exist"):
            workspace.finalize_run(self.run)
        self.assertEqual((self.run / "finalized.json").read_bytes(), saved)

    def test_existing_diff_not_overwritten(self):
        self.records()
        (self.run / "changes.diff").write_text("existing output")
        with self.assertRaisesRegex(ValueError, "already exist"):
            workspace.finalize_run(self.run)
        self.assertEqual((self.run / "changes.diff").read_text(), "existing output")

    def test_report_only_has_no_diff(self):
        self.records(candidate=None)
        result = json.loads(workspace.finalize_run(self.run).read_text())
        self.assertFalse((self.run / "changes.diff").exists())
        self.assertEqual(result["automatic_checks"]["outside_scope_unchanged"], "not_applicable")

    def test_archived_verification_is_local_and_detects_changed_outputs(self):
        self.records()
        seal = workspace.finalize_run(self.run)
        checksum = workspace.digest(seal.read_bytes())
        self.source.unlink()
        self.assertEqual(workspace.verify_run(self.run, checksum)["files_verified"], 9)
        with self.assertRaisesRegex(ValueError, "Seal checksum"):
            workspace.verify_run(self.run, "0" * 64)
        (self.run / "report.md").write_text("Modified report")
        with self.assertRaisesRegex(ValueError, "report.md"):
            workspace.verify_run(self.run)

    def test_seal_failure_after_diff_can_retry(self):
        self.records()
        with patch.object(workspace, "write_json", side_effect=OSError("no space")):
            with self.assertRaises(OSError):
                workspace.finalize_run(self.run)
        self.assertFalse((self.run / "changes.diff").exists())
        self.assertFalse((self.run / "finalized.json").exists())
        self.assertTrue(workspace.finalize_run(self.run).is_file())

    def test_local_observations_validated_before_and_after_sealing(self):
        self.records(candidate=None)
        path = self.run / "摘要计数.json"
        path.write_text('{"synthetic":true}')
        sha = workspace.digest(path.read_bytes())
        audit_file = self.run / "audit.json"
        audit = json.loads(audit_file.read_bytes())
        for forbidden in ("../article.json", "sub/report.json", "audit.json"):
            audit["supplemental_output_sha256"] = {forbidden: sha}
            audit_file.write_text(json.dumps(audit))
            with self.assertRaisesRegex(ValueError, "supplemental filename"):
                workspace.finalize_run(self.run)
        audit["supplemental_output_sha256"] = {path.name: sha}
        audit_file.write_text(json.dumps(audit))
        workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["supplemental_files_verified"], 1)
        path.write_text("{}")
        with self.assertRaisesRegex(ValueError, "changed supplemental"):
            workspace.verify_run(self.run)

    def test_archived_report_only_refuses_unsealed_candidate_or_outside_file_list(self):
        self.records(candidate=None)
        seal = workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["files_verified"], 7)
        (self.run / "candidate.md").write_text("Unsealed")
        with self.assertRaisesRegex(ValueError, "file list"):
            workspace.verify_run(self.run)
        data = json.loads(seal.read_text())
        data["files"]["../external"] = "0" * 64
        seal.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "file list"):
            workspace.verify_run(self.run)

    def test_new_selection_validates_both_ends_of_a_report_only_suggestion(self):
        ref = self.root / "example.md"
        ref.write_text("State the timing.")
        named = self.root / "list.json"
        named.write_text(json.dumps({"name": "Timing", "references": ["example.md"]}))
        self.run = workspace.init_run(self.source, self.root, "Discussion", [ref], named)
        self.records(candidate=None)
        bundle = json.loads((self.run / "selected-references.json").read_text())
        self.assertEqual([p["selected_via"] for p in bundle["references"]], ["argument", "reference_list"])
        row = {**evidence_record("unverified"), "purpose": "exemplar", "source_id": "user-ref:1",
               "source_type": "literature", "source_quote": "timing", "source_location": "line 1",
               "claim_version": "original", "manuscript_quote": "immediately after instruction", "manuscript_line": 12}
        for changes in ({"manuscript_line": 9}, {"manuscript_quote": "at follow-up"},
                        {"manuscript_line": None}, {"claim_version": "proposed"}):
            (self.run / "evidence-ledger.jsonl").write_text(json.dumps({**row, **changes}))
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                workspace.finalize_run(self.run)
        (self.run / "evidence-ledger.jsonl").write_text(json.dumps(row))
        self.assertTrue(workspace.finalize_run(self.run).is_file())

    def test_missing_record_rejected(self):
        self.records()
        (self.run / "audit.json").unlink()
        with self.assertRaisesRegex(ValueError, "Missing required"):
            workspace.finalize_run(self.run)

    def test_write_failure_does_not_touch_source(self):
        self.records(TEXT.replace("participants was", "participants were"))
        with patch.object(workspace, "write_new", side_effect=OSError("simulated disk failure")):
            with self.assertRaises(OSError):
                workspace.finalize_run(self.run)
        self.assertEqual(self.source.read_bytes(), TEXT.encode())
        self.assertFalse((self.run / "finalized.json").exists())

    def test_no_change_is_a_valid_proposal(self):
        self.records()
        workspace.finalize_run(self.run)
        self.assertEqual((self.run / "changes.diff").read_bytes(), b"")

    def test_unknown_route_or_depth_is_correctable_before_sealing(self):
        self.records(candidate=None)
        path = self.run / "context.json"
        context = json.loads(path.read_bytes())
        for invalid in ({"primary_task": "citation_matching"}, {"pipeline": ["citation_matching"]},
                        {"pipeline": ["methodology-reviewer", "language-editor"]},
                        {"pipeline": "citation-auditor"}, {"depth": "full key comparison"}):
            path.write_text(json.dumps(context | invalid))
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                workspace.finalize_run(self.run)
            self.assertFalse((self.run / "finalized.json").exists())
        path.write_text(json.dumps(context | {"primary_task": "citation-auditor", "pipeline": ["citation-auditor"],
                                              "depth": "standard"}))
        workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["files_verified"], 7)

    def test_unknown_main_task_can_keep_supported_fallback(self):
        self.records(candidate=None)
        path = self.run / "context.json"
        context = json.loads(path.read_bytes()) | {"primary_task": None, "depth": None}
        for pipeline in ([], ["language-editor"]):
            workspace.validate_context(context | {"pipeline": pipeline})

    def test_mixed_heading_styles_keep_references_outside_discussion(self):
        draft = "## Discussion\nSynthetic observation.\n\nReferences\n----------\nSynthetic source.\n"
        self.source.write_bytes(draft.encode())
        self.run = workspace.init_run(self.source, self.root / "outputs", "Discussion")
        self.records(draft.replace("Synthetic source.", "Changed source."))
        with self.assertRaisesRegex(ValueError, "outside the authorized section"):
            workspace.finalize_run(self.run)
        self.assertFalse((self.run / "finalized.json").exists())
        (self.run / "candidate.md").write_bytes(draft.replace("observation", "finding").encode())
        workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["files_verified"], 9)
        self.assertEqual(self.source.read_bytes(), draft.encode())

    def test_real_section_with_a_displayed_prompt_can_seal_only_its_own_changes(self):
        draft = ("## Results {#res}\n\n<pre>\n## Results\n## Stimulus\n</pre>\n\n"
                 "We observed twelve responses.\n\n## Discussion\n\nInterpretation.\n")
        self.source.write_text(draft)
        with self.assertRaisesRegex(ValueError, "found 0"):
            workspace.init_run(self.source, self.root, "Stimulus")
        self.run = workspace.init_run(self.source, self.root, "Results")
        self.records(draft.replace("Interpretation.", "Revised interpretation."))
        with self.assertRaisesRegex(ValueError, "outside the authorized section"):
            workspace.finalize_run(self.run)
        self.assertFalse((self.run / "finalized.json").exists())
        (self.run / "candidate.md").write_text(draft.replace("We observed", "We recorded"))
        workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["files_verified"], 9)
        self.assertEqual(self.source.read_bytes(), draft.encode())

    def test_unapplied_deletion_and_insertion_cannot_seal(self):
        sentence = "This proves a lasting improvement in language ability."
        self.records(TEXT.replace("participants was", "participants were"))
        entry = dict(change_id="claim", original_location="Discussion", proposed_location="Discussion",
                     reason="Synthetic substantive change.", confirmation="pending", meaning_changed=True)
        for old, new in [(sentence, ""), ("", sentence)]:
            (self.run / "revision-log.json").write_text(json.dumps([dict(entry, original_text=old, proposed_text=new)]))
            for candidate in (TEXT, TEXT.replace("participants was", "participants were")):
                (self.run / "candidate.md").write_text(candidate)
                with self.subTest(old=old, candidate=candidate), self.assertRaisesRegex(ValueError, "text difference"):
                    workspace.finalize_run(self.run)
                self.assertFalse((self.run / "changes.diff").exists())
                self.assertFalse((self.run / "finalized.json").exists())

    def test_replacement_must_occur_on_the_stated_group_line(self):
        before = "# Discussion\r\nMorning: 17.\r\nAfternoon: 18. Reference count: 17.\r\nCount approved.\r\n"
        self.source.write_bytes(before.encode())
        self.run = workspace.init_run(self.source, self.root, "Discussion")
        self.records(before)
        entry = dict(change_id="morning", original_text="17", proposed_text="18",
                     original_location="line 2, column 10", proposed_location="line 2, column 10",
                     reason="Synthetic correction", confirmation="pending", meaning_changed=True)
        log = self.run / "revision-log.json"
        log.write_text(json.dumps([entry]))
        with self.assertRaisesRegex(ValueError, "unchanged section"):
            workspace.finalize_run(self.run)
        candidate = self.run / "candidate.md"
        candidate.write_bytes(before.replace("Count approved.", "Count recorded.").encode())
        with self.assertRaisesRegex(ValueError, "stated line"):
            workspace.finalize_run(self.run)
        log.write_text(json.dumps([dict(entry, original_location="line 3", proposed_location="line 3")]))
        with self.assertRaisesRegex(ValueError, "recorded replacement"):
            workspace.finalize_run(self.run)
        candidate.write_bytes(before.replace("Morning: 17", "Morning: 18").encode())
        log.write_text(json.dumps([dict(entry, original_location="line 4")]))
        with self.assertRaisesRegex(ValueError, "stated line"):
            workspace.finalize_run(self.run)
        log.write_text(json.dumps([entry]))
        workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["files_verified"], 9)

    def test_repeated_quote_checked_at_changed_manuscript_line(self):
        original = "Title\r\n=====\r\n\r\nDiscussion\r\n----------\r\nGroup A: repeated.\r\nGroup B: repeated.\r\n"
        proposed = original.replace("Group A: repeated.", "Group A: revised.")
        self.source.write_bytes(original.encode())
        self.run = workspace.init_run(self.source, self.root / "outputs", "Discussion")
        self.records(proposed)
        entry = dict(change_id="remove", original_text="repeated.", proposed_text="", proposed_location=None,
                     reason="Synthetic deletion.", confirmation="pending", meaning_changed=True)
        for location in ("line 7", "line 6, column 1"):
            (self.run / "revision-log.json").write_text(json.dumps([dict(entry, original_location=location)]))
            with self.subTest(location=location), self.assertRaises(ValueError):
                workspace.finalize_run(self.run)
        (self.run / "revision-log.json").write_text(json.dumps([dict(entry, original_location="line 6, column 10")]))
        workspace.finalize_run(self.run)
        self.assertEqual(self.source.read_bytes(), original.encode())

    def test_same_line_counts_must_be_a_replacement_in_the_sealed_text(self):
        line = "First wave enrolled 24 learners and the second wave enrolled 29 learners."
        before = f"# Discussion\n{line}\n"
        self.source.write_bytes(before.encode())
        self.run = workspace.init_run(self.source, self.root, "Discussion")
        self.records(before.replace("the second wave", "the later wave"))
        entry = dict(change_id="first", original_text="24", proposed_text="29",
                     original_location="line 2", proposed_location="line 2",
                     reason="Synthetic count correction.", confirmation="pending", meaning_changed=True)
        log = self.run / "revision-log.json"
        for location in ("line 2", "Discussion"):
            log.write_text(json.dumps([dict(entry, original_location=location, proposed_location=location)]))
            with self.subTest(location=location), self.assertRaisesRegex(ValueError, "recorded replacement"):
                workspace.finalize_run(self.run)
            self.assertFalse((self.run / "changes.diff").exists())
            self.assertFalse((self.run / "finalized.json").exists())
        candidate = self.run / "candidate.md"
        candidate.write_bytes(before.replace("24", "29").encode())
        log.write_text(json.dumps([dict(entry, proposed_location=f"line 2, column {line.index('29') + 1}")]))
        with self.assertRaisesRegex(ValueError, "recorded replacement"):
            workspace.finalize_run(self.run)
        log.write_text(json.dumps([entry]))
        workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["files_verified"], 9)
        self.assertEqual(self.source.read_bytes(), before.encode())

    def test_located_replacements_with_repeats_context_and_movement(self):
        def row(old, new, **changes):
            return dict(change_id="edit", original_text=old, proposed_text=new, confirmation="pending") | changes

        initial = "A: 24 learners. B: 24 learners."
        changed = initial.replace("A: 24", "A: 29")
        for old, new, location in [("24", "29", "line 1"), ("24 learners", "29 learners", "Discussion"),
                                   ("A: 24", "A: 29", "line 1, column 1")]:
            with self.subTest(old=old):
                workspace.verify_revision_texts([row(old, new, original_location=location)], initial, changed)
        for before, after, record in [
                (initial, changed, row("24", "29", original_location=f"line 1, column {initial.rindex('24') + 1}")),
                (initial, changed, row("24", "29",
                                       original_location=f"Discussion, line 1, column {initial.rindex('24') + 1}")),
                ("A: 24 learners. B: 29 learners.", "A: 25 learners. B: 30 learners.", row("24", "30")),
                ("A: 24 learners. B: 29 learners.", "A: 24 learners. Later: 29 learners.",
                 row("24 learners", "29 learners"))]:
            with self.subTest(before=before, after=after), self.assertRaisesRegex(ValueError, "recorded replacement"):
                workspace.verify_revision_texts([record], before, after)

        moved = "First note.\nUnchanged long paragraph in the middle.\nAnother stable paragraph.\n"
        revised = moved[len("First note.\n"):] + "Updated note.\n"
        workspace.verify_revision_texts([row("First note.", "Updated note.")], moved, revised)
        workspace.verify_revision_texts([row("First note.", "First note.")], moved, revised.replace("Updated", "First"))
        chain = [row("24", "intermediate count"), row("intermediate count", "29", change_id="final", supersedes="edit")]
        workspace.verify_revision_texts(chain, initial, changed)
        with self.assertRaisesRegex(ValueError, "recorded replacement"):
            workspace.verify_revision_texts(chain, "A: 24. B: 29.", "A: 24. Later: 29.")
        # A narrower later log may quote only part of the preceding proposal.
        partial = [row("A: 24", "A: preliminary count"), row("preliminary count", "29", change_id="final", supersedes="edit")]
        workspace.verify_revision_texts(partial, initial, changed)
        with self.assertRaisesRegex(ValueError, "recorded replacement"):
            workspace.verify_revision_texts(partial, "A: 24. B: 29.", "A: 24. Later: 29.")
        workspace.verify_revision_texts([partial[0], partial[1] | {"proposed_text": "24"}], initial, initial)
        workspace.verify_revision_texts([row("24", "29", original_location="Discussion, lines 1–3")],
                                        "Header\nA: 24.\nEnd.", "Header\nA: 29.\nEnd.")
        workspace.verify_revision_texts([row("5", "15")], "A: 5. B: 15.", "A: 15. B: 15.")
        workspace.verify_revision_texts([row("15", "5")], "A: 15. B: 5.", "A: 5. B: 5.")

    def test_one_sided_positions_use_physical_manuscript_lines(self):
        for ending in ("\n", "\r", "\r\n"):
            with self.subTest(ending=ending):
                with_quote = ending.join(["# Discussion", "Notes\u2028and comments.", "A: repeated.", "B: repeated."])
                without_quote = with_quote.replace("B: repeated.", "B: .")
                for insert in (False, True):
                    before, after = (without_quote, with_quote) if insert else (with_quote, without_quote)
                    where = "proposed_location" if insert else "original_location"
                    entry = dict(change_id="repeat", original_text="" if insert else "repeated",
                                 proposed_text="repeated" if insert else "", confirmation="pending")
                    for erroneous in ("line 3, column 4", "line 4, column 5"):
                        with self.assertRaises(ValueError):
                            workspace.verify_revision_texts([entry | {where: erroneous}], before, after)
                    workspace.verify_revision_texts([entry | {where: "line 4, column 4"}], before, after)

    def test_literal_unicode_separator_in_evidence_ledger_remains_part_of_claim(self):
        self.records()
        row = evidence_record() | {"claim_text": "The score increased.\u2028Only immediate scores are available."}
        (self.run / "evidence-ledger.jsonl").write_bytes((json.dumps(row, ensure_ascii=False) + "\n").encode())
        workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["files_verified"], 9)

    def test_repeated_insertion_columns_and_double_count(self):
        old, new = "A one / B end", "A one / B one end"
        entry = dict(change_id="add", original_text="", proposed_text="one", confirmation="pending")
        for location in ("Discussion", "line 1"):
            workspace.verify_revision_texts([dict(entry, proposed_location=location)], old, new)
        with self.assertRaises(ValueError):
            workspace.verify_revision_texts([dict(entry, proposed_location="line 1, column 3")], old, new)
        active = dict(entry, proposed_location="line 1, column 11")
        workspace.verify_revision_texts([active], old, new)
        with self.assertRaises(ValueError):
            workspace.verify_revision_texts([active, dict(active, change_id="again")], old, new)
        # Two removals exist, but the log claims the same occurrence twice.
        deletion = dict(change_id="a", original_text="one", proposed_text="", original_location="line 1, column 3",
                        confirmation="pending")
        with self.assertRaisesRegex(ValueError, "already recorded"):
            workspace.verify_revision_texts([deletion, dict(deletion, change_id="b")], new, "A / B end")
        with self.assertRaisesRegex(ValueError, "several occurrences"):
            workspace.verify_revision_texts([dict(deletion, original_location="Discussion")], new, "A / B end")

    def test_one_sided_changes_through_intermediate_versions(self):
        def row(cid, old, new, **links):
            return dict(change_id=cid, original_text=old, proposed_text=new, confirmation="pending", **links)
        chain = [row("edit", "Old", "Intermediate"), row("delete", "Intermediate", "", supersedes="edit")]
        workspace.verify_revision_texts(chain, "Old.", ".")
        with self.assertRaisesRegex(ValueError, "text difference"):
            workspace.verify_revision_texts(chain, "Old.", "Old.")
        added = [row("insert", "", "Draft"), row("final", "Draft", "Final", supersedes="insert")]
        workspace.verify_revision_texts(added, "Start", "Start Final")
        workspace.verify_revision_texts([*added, row("cancel", "Final", "", supersedes="final")], "Start", "Start")

    def test_substantive_change_must_match_both_scoped_versions(self):
        before, after = "a lasting improvement", "an immediate difference"
        self.records(TEXT.replace(before, after))
        entry = dict(change_id="duration", original_text=before, proposed_text=after,
                     original_location="Discussion", proposed_location="Discussion",
                     confirmation="pending", meaning_changed=True, reason="Synthetic scope correction.")
        log = self.run / "revision-log.json"
        for change in ({"original_text": "Two intact classes"}, {"proposed_text": "Further research is needed."},
                       {"original_text": "", "proposed_text": ""}):
            log.write_text(json.dumps([{**entry, **change}]))
            with self.subTest(change=change), self.assertRaises(ValueError):
                workspace.finalize_run(self.run)
        log.write_text(json.dumps([entry]))
        self.assertTrue(workspace.finalize_run(self.run).is_file())

    def test_intermediate_and_rejected_proposals_need_not_appear_in_final_copy(self):
        def entry(cid, old, new, **other):
            return dict(change_id=cid, original_text=old, proposed_text=new,
                        **({"confirmation": "pending"} | other))
        entries = [entry("early", "A\nB", "Intermediate"),
                   entry("late", "Intermediate", "Later", supersedes="early"),
                   entry("unused", "", "Rejected", confirmation="rejected")]
        workspace.verify_revision_texts(entries, "A\r\nB", "Later")
        workspace.verify_revision_texts([entry("addition", "", "Later"), entry("deletion", "Before", "")], "Before", "Later")
        for changes in (dict(supersedes="late"), dict(original_text="Wrong")):
            with self.assertRaises(ValueError):
                workspace.verify_revision_texts([entries[0] | changes, *entries[1:]], "A\nB", "Later")

    def test_local_source_quote_uses_snapshot_and_report_seals_it(self):
        source = self.root / "excerpt.txt"
        source.write_bytes("Synthetic excerpt\r\n课堂问卷\r\n只测即时体验。".encode())
        self.run = workspace.init_run(self.source, self.root, "Discussion", evidence_sources=[source])
        self.records(candidate=None)
        row = {**evidence_record("partial"), "claim_version": "original", "source_type": "literature",
               "source_id": "local-source:1", "source_location": "lines 2-3", "source_quote": "问卷\n只测即时"}
        source.write_text("A later edition.")
        ledger = self.run / "evidence-ledger.jsonl"
        for change in (dict(source_quote="延迟测验"), dict(source_location="line 3"), dict(source_id="local-source:2"),
                       dict(source_location="lines 2-8"), dict(purpose="exemplar", support_level="unverified")):
            ledger.write_text(json.dumps(row | change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                workspace.finalize_run(self.run)
        ledger.write_text(json.dumps(row))
        saved = json.loads(workspace.finalize_run(self.run).read_bytes())
        self.assertIn("source-evidence.json", saved["files"])
        self.assertEqual(workspace.verify_run(self.run)["files_verified"], 8)
        (self.run / "source-evidence.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "changed sealed file"):
            workspace.verify_run(self.run)

    @unittest.skipUnless(shutil.which("pdftotext"), "local PDF extraction needs pdftotext")
    def test_pdf_evidence_seals_the_physical_page_and_retains_the_scan_gap(self):
        pdf = ROOT / "tests/fixtures/synthetic-repair-observations.pdf"
        self.run = workspace.init_run(self.source, self.root, "Discussion", evidence_sources=[pdf])
        self.records(candidate=None)
        bundle = json.loads((self.run / "source-evidence.json").read_bytes())
        src, = bundle["sources"]
        self.assertEqual(src["sha256"], workspace.digest(pdf.read_bytes()))
        self.assertEqual(len(src["pages"]), 3)
        self.assertIsNone(src["pages"][1])
        row = {**evidence_record("supports"), "source_id": "local-source:1", "source_type": "literature",
               "source_location": "PDF page 3", "source_quote": "Seven of the ten pairs completed an immediate repair."}
        ledger = self.run / "evidence-ledger.jsonl"
        for change in (dict(source_location="PDF page 1"), dict(source_location="PDF page 2"),
                       dict(source_location="PDF page 43"), dict(source_location="line 1"),
                       dict(source_quote="Eight of the ten pairs"), dict(source_location=None),
                       dict(read_scope="full_text"), dict(purpose="exemplar", support_level="unverified")):
            ledger.write_text(json.dumps(row | change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                workspace.finalize_run(self.run)
        gap = {**row, "claim_id": "gap", "read_scope": "metadata", "support_level": "unverified",
               "source_location": "PDF page 2", "reason": "Image-only appendix."}
        del gap["source_quote"]
        ledger.write_text("\n".join(map(json.dumps, (row, gap))))
        workspace.finalize_run(self.run)
        self.assertEqual(workspace.verify_run(self.run)["files_verified"], 8)

    def test_pdf_text_failures_and_all_scan_sources_stay_unverified(self):
        from local_evidence import snapshot, verify_quotes
        pdf = ROOT / "tests/fixtures/synthetic-repair-observations.pdf"
        gap = {**evidence_record("unverified"), "source_id": "local-source:1", "source_location": None,
               "read_scope": "metadata"}
        for error in (FileNotFoundError("pdftotext"), subprocess.TimeoutExpired("pdftotext", 90),
                      subprocess.CalledProcessError(1, "pdftotext")):
            with self.subTest(error=error), patch("local_evidence.pdf_pages", side_effect=error):
                bundle = snapshot([pdf])
                self.assertEqual(bundle["sources"][0]["status"], "unavailable")
                verify_quotes(bundle, [gap])
                with self.assertRaises(ValueError):
                    verify_quotes(bundle, [gap | {"source_location": "PDF page 1"}])
        with patch("local_evidence.pdf_pages", return_value=["", "\ufffd"]):
            bundle = snapshot([pdf])
        self.assertEqual(bundle["sources"][0]["pages"], [None, None])
        self.assertEqual(bundle["sources"][0]["status"], "unavailable")
        verify_quotes(bundle, [gap | {"source_location": "PDF page 2"}])
        with self.assertRaises(ValueError):
            verify_quotes(bundle, [gap | {"source_location": "PDF page 2", "source_quote": "imagined"}])

    def test_pdf_wrapping_and_mixed_source_locator_types(self):
        from local_evidence import verify_quotes
        sources = {"sources": [dict(id="local-source:1", status="available", pages=["Synthetic\n finding."]),
                               dict(id="local-source:2", status="available", lines=["Synthetic finding."])]}
        row = {**evidence_record("supports"), "source_id": "local-source:1",
               "source_location": "PDF page 1", "source_quote": "Synthetic finding."}
        verify_quotes(sources, [row, row | {"source_id": "local-source:2", "source_location": "line 1"}])
        with self.assertRaises(ValueError):
            verify_quotes(sources, [row | {"source_id": "local-source:2"}])
        with self.assertRaises(ValueError):
            verify_quotes(sources, [row | {"source_quote": "synthetic finding"}])

    def test_local_quote_cannot_change_a_number_by_clipping_its_edges(self):
        from local_evidence import verify_quotes
        passage = "Synthetic: 48 cards, −2.75 points, +1.2e-3 and 1,024 cases (52%). 共48份。"
        sources = {"sources": [dict(id="local-source:1", status="available", pages=[passage]),
                               dict(id="local-source:2", status="available", lines=[passage])]}
        for source_id, loc in (("local-source:1", "PDF page 1"), ("local-source:2", "line 1")):
            row = {**evidence_record("supports"), "source_id": source_id, "source_location": loc}
            for quote in ("8 cards", "2.75 points", "−2.7", "1.2e-3", "+1.2", "024 cases", "52", "8份"):
                with self.subTest(loc=loc, quote=quote), self.assertRaisesRegex(ValueError, "number"):
                    verify_quotes(sources, [row | {"source_quote": quote}])
            for quote in ("48 cards", "−2.75 points", "+1.2e-3", "1,024 cases", "52%", "48份"):
                verify_quotes(sources, [row | {"source_quote": quote}])
        sources["sources"][1]["lines"] = ["Synthetic: 48 cards, then 8 cards."]
        verify_quotes(sources, [row | {"source_quote": "8 cards"}])

    def test_title_only_local_entry_keeps_location_without_a_content_quote(self):
        title = "Synthetic title about classroom interaction"
        source = self.root / "reading-list.md"
        source.write_text("   \n" + title + "\n")
        self.run = workspace.init_run(self.source, self.root, "Discussion", evidence_sources=[source])
        self.records(candidate=None)
        row = {**evidence_record("unverified"), "read_scope": "metadata", "source_type": "literature",
               "source_id": "local-source:1", "source_location": "line 2", "source_identity": "unverified",
               "reason": "Only the synthetic title is available."}
        ledger = self.run / "evidence-ledger.jsonl"
        ledger.write_text(json.dumps(row | {"source_quote": title}))
        with self.assertRaisesRegex(ValueError, "quote"):
            workspace.finalize_run(self.run)
        for location in (None, "", "bibliography", "line 0", "line 1", "line 3", "lines 2-1", "lines 2-3"):
            ledger.write_text(json.dumps(row | {"source_location": location}))
            with self.subTest(location=location), self.assertRaises(ValueError):
                workspace.finalize_run(self.run)
            self.assertFalse((self.run / "finalized.json").exists())
        ledger.write_text(json.dumps(row))
        self.assertTrue(workspace.finalize_run(self.run).is_file())

    def test_wrapped_local_title_and_unverified_excerpt_can_share_a_source(self):
        source = self.root / "synthetic-reading.md"
        source.write_text("Synthetic reading list\nA title wrapped\nacross two lines\nAn excerpt.\n")
        self.run = workspace.init_run(self.source, self.root, "Discussion", evidence_sources=[source])
        self.records(candidate=None)
        row = {**evidence_record("unverified"), "source_type": "literature", "source_id": "local-source:1",
               "read_scope": "metadata", "source_location": "lines 2-3", "reason": "Only a title is available."}
        excerpt = row | {"claim_id": "c2", "read_scope": "excerpt", "source_location": None,
                         "reason": "The synthetic excerpt gives no information about this outcome."}
        (self.run / "evidence-ledger.jsonl").write_text(json.dumps(row) + "\n" + json.dumps(excerpt))
        self.assertTrue(workspace.finalize_run(self.run).is_file())

    def test_missing_local_source_allows_an_unverified_record(self):
        self.run = workspace.init_run(self.source, self.root, "Discussion", evidence_sources=[self.root / "absent.txt"])
        self.records(candidate=None)
        record = {**evidence_record("unverified"), "source_id": "local-source:1", "source_type": "literature",
                  "source_location": None, "source_identity": "unverified", "read_scope": "metadata"}
        (self.run / "evidence-ledger.jsonl").write_text(json.dumps(record | {"read_scope": "full_text"}))
        with self.assertRaisesRegex(ValueError, "Unavailable"):
            workspace.finalize_run(self.run)
        (self.run / "evidence-ledger.jsonl").write_text(json.dumps(record))
        self.assertTrue(workspace.finalize_run(self.run).is_file())

    def test_legacy_run_without_source_snapshot_keeps_its_custom_source_ids(self):
        manifest_path = self.run / "manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest.pop("revision_trace_version")
        manifest_path.write_text(json.dumps(manifest))
        self.records(candidate=None)
        row = {**evidence_record(), "claim_version": "original", "source_id": "local-source:legacy-paper"}
        (self.run / "evidence-ledger.jsonl").write_text(json.dumps(row))
        self.assertTrue(workspace.finalize_run(self.run).is_file())

    def test_diff_marks_missing_terminal_newline(self):
        self.source.write_bytes(b"## Discussion\nOld sentence.")
        self.run = workspace.init_run(self.source, self.root / "outputs", "Discussion")
        self.records("## Discussion\nNew sentence.")
        workspace.finalize_run(self.run)
        diff = (self.run / "changes.diff").read_text()
        self.assertIn("-Old sentence.\n\\ No newline", diff)
        self.assertIn("+New sentence.\n\\ No newline", diff)

    def test_unified_patch_keeps_cr_only_and_unicode_separators_in_lf_records(self):
        for separator in ("\r", "\u2028"):
            before = f"Synthetic sample{separator}Count: 7.{separator}"
            after = before.replace("7", "8")
            self.source.write_bytes(before.encode())
            self.run = workspace.init_run(self.source, self.root / "outputs")
            self.records(after)
            workspace.finalize_run(self.run)
            marker = "\n\\ No newline at end of file\n"
            expected = "--- original.md\n+++ candidate.md\n@@ -1 +1 @@\n-" + before + marker + "+" + after + marker
            self.assertEqual((self.run / "changes.diff").read_bytes(), expected.encode())

    def test_numeric_relationships_are_not_claimed_as_auto_proven(self):
        self.records(TEXT.replace("rose from 61 to 68 immediately after instruction. This", "rose from 68 to 61 immediately after instruction. This"))
        result = json.loads(workspace.finalize_run(self.run).read_text())
        self.assertIn("semantic_preservation", result["not_proven"])


class ScopeTests(unittest.TestCase):
    def test_html_literal_blocks_cannot_open_or_truncate_an_authorized_section(self):
        for tag in ("PRE", "script", "style", "textarea"):
            with self.subTest(tag=tag):
                draft = (f"## Results\r\n\r\n<{tag} class=\"stimulus\">\r\n"
                         "## Results\r\n~~~\r\nSkipped prompt\r\n===\r\n<!--\r\n"
                         f"</{tag}>\r\n\r\nObserved counts.\r\n\r\n## Discussion\r\nOutside.\r\n")
                self.assertEqual(workspace.section_span(draft, "Results"), (0, draft.index("## Discussion")))
                with self.assertRaisesRegex(ValueError, "found 0"):
                    workspace.section_span(draft, "Skipped prompt")
        for prefix in ("~~~html\n<pre>\n~~~\n\n", "<!--\n<pre>\n-->\n\n"):
            draft = prefix + "## Results\n\nActual text.\n\n</pre>\n\n## Discussion\n"
            self.assertEqual(workspace.section_span(draft, "Results"), (len(prefix), draft.index("## Discussion")))

    def test_attribute_titles_accept_visible_or_source_spelling_and_preserve_ambiguity(self):
        attrs = '{#res .numbered data-note="first {cohort}"}'
        for heading in ("## 2. Results " + attrs + "\n", "2. Results " + attrs + "\n-----------\n"):
            with self.subTest(heading=heading):
                draft = heading + "\nCurrent finding.\n\n## Discussion\nOther.\n"
                for title in ("2. RESULTS", "2. Results " + attrs):
                    self.assertEqual(workspace.section_span(draft, title), (0, draft.index("## Discussion")))
                duplicate = draft + "\n## 2. Results\nSecond finding.\n"
                with self.assertRaisesRegex(ValueError, "found 2"):
                    workspace.section_span(duplicate, "2. Results")
                self.assertEqual(workspace.section_span(duplicate, "2. Results " + attrs),
                                 (0, draft.index("## Discussion")))
        for heading in ("## Results {research note}", r"## Results \{#literal}", "## Results {#printed} ###"):
            with self.subTest(heading=heading), self.assertRaisesRegex(ValueError, "found 0"):
                workspace.section_span(heading + "\n\nSynthetic.\n", "Results")
        items = "1. First answer\n2. Second answer\n---\n"
        with self.assertRaisesRegex(ValueError, "found 0"):
            workspace.section_span(items, "2. Second answer")

    def test_html_literal_end_preserves_following_text_and_its_original_position(self):
        for block in ('<pre data-prompt="</pre>">## Example</pre>', '<PRE>\r\n<!-- prompt\r\n</PRE>'):
            with self.subTest(block=block):
                text = block + "<style>p = 5</style> Observed p = 1.2.\r\n"
                number, offset, line = list(workspace.markdown_prose_lines(text, skip_html_literals=True))[-1]
                start = text.index(" Observed")
                self.assertEqual(line, "\0" * (start - offset) + text[start:])
                self.assertEqual(number, len(text.splitlines()))
                for tail in ("## Discussion\r\n", " Discussion\r\n------\r\n"):
                    draft = block + tail + "Valid prose.\r\n"
                    self.assertEqual(workspace.section_span(draft, "Discussion"), (len(block), len(draft)))
                with self.assertRaisesRegex(ValueError, "found 0"):
                    workspace.section_span(block + " ## Discussion\n", "Discussion")
        draft = "<pre>\n\n## Results\n\nNo closing tag.\n"
        self.assertEqual(workspace.section_span(draft, "Results"), (draft.index("## Results"), len(draft)))

    def test_synthetic_indented_and_flow_metadata_is_not_body_text(self):
        for metadata in ('  title: Demo\n  notes: p = 8', '{"title":"Demo","notes":"p = 8"}',
                         '{\n  title: Demo,\n  notes: p = 8\n} # end'):
            with self.subTest(metadata=metadata):
                start = f"---\n{metadata}\n---\n\n"
                manuscript = start + "## Results\nVisible p = .02.\n"
                self.assertEqual(list(workspace.markdown_headings(manuscript)), [(len(start), 2, "Results")])
                self.assertEqual([row["text"] for row in screen(manuscript)["observations"]], ["p = .02"])

    def test_yaml_front_matter_is_outside_headings_and_statistical_prose(self):
        for end in ("---", "..."):
            text = ("\ufeff---\r\n# Results\r\ntitle: Synthetic manuscript\r\nnote: 'p = 5 <!--'\r\n"
                    + end + "\r\n\r\n## Results\r\nVisible p = .025.\r\n## Discussion\r\n")
            self.assertEqual(workspace.section_span(text, "Results"),
                             (text.index("## Results"), text.index("## Discussion")))
            self.assertEqual(screen(text)["observations"],
                             [dict(kind="p_value", line=8, column=9, text="p = .025", issue=None)])
        for prefix in ("---\n\n", "---\nSynthetic study\n---\n\n", "---\ntitle: no closing delimiter\n"):
            text = prefix + "## Results\np = .2\n"
            self.assertEqual(workspace.section_span(text, "Results"), (len(prefix), len(text)))

    def test_synthetic_hidden_headings_leave_original_section_boundaries(self):
        text = ("\ufeff<!-- archived draft\r\n# Results\r\n~~~\r\n-->\r\n"
                "# Results <!-- approved heading -->\r\nVisible data.\r\n"
                "<!--\r\nHidden Appendix\r\n============\r\n# Discussion\r\n-->\r\n"
                "More results.\r\n# Discussion\r\nOutside scope.\r\n")
        self.assertEqual(workspace.section_span(text, "Results"),
                         (text.index("# Results <!--"), text.rindex("# Discussion")))
        with self.assertRaisesRegex(ValueError, "found 0"):
            workspace.section_span(text, "Hidden Appendix")
        title = "## Results <!--x--> overview\nVisible.\n## Discussion\nOutside.\n"
        self.assertEqual(workspace.section_span(title, "Results overview"), (0, title.index("## Discussion")))
        self.assertEqual([line for _, _, line in workspace.markdown_prose_lines(title)], title.splitlines(True))

    def test_synthetic_comments_exclude_only_hidden_statistics(self):
        text = ("# Results\r\n"
                "p = .01 <!-- p = 9 --> p = 1.20.\r\n"
                "<!-- working notes\r\np = 6 and CI [4, 2]\r\n--> p = .03.\r\n"
                "~~~md\r\n<!-- literal p = 8\r\n~~~\r\n"
                "Inline ``a ` and <!-- literal p = 4`` then p = .04.\r\n"
                "Literal `code spans\r\n<!-- p = 3` followed by p = .05.\r\n"
                "\\<!-- escaped marker. p = .06.\r\n"
                "# Discussion\r\np = 7.\r\n")
        rows = screen(text, "Results")["observations"]
        self.assertEqual([(row["line"], row["text"]) for row in rows],
                         [(2, "p = .01"), (2, "p = 1.20"), (5, "p = .03"), (9, "p = .04"),
                          (11, "p = .05"), (12, "p = .06")])
        self.assertEqual([row["issue"] for row in rows if row["issue"]], ["check_probability_bound"])
        for row in rows:
            self.assertEqual(row["column"], 1 + text.splitlines()[row["line"] - 1].index(row["text"]))

    def test_synthetic_unclosed_comment_and_indented_literal(self):
        text = "# Results\n    <!-- code example\n\nVisible p = .05.\n<!--\n# Archived\np = 4\n"
        self.assertEqual(workspace.section_span(text, "Results"), (0, len(text)))
        self.assertEqual([row["text"] for row in screen(text, "Results")["observations"]], ["p = .05"])

    def test_first_heading_after_bom_and_empty_sibling_protect_scope(self):
        text = "\ufeff## 讨论\r\n正文\r\n##\r\n只读\r\n"
        a, b = workspace.section_span(text, "讨论")
        self.assertEqual(text[a:b], "## 讨论\r\n正文\r\n")

    def test_nested_heading_included(self):
        text = "## Discussion\nA\n### Limits\nB\n## End\nC\n"
        start, end = workspace.section_span(text, "discussion")
        self.assertEqual(text[start:end], "## Discussion\nA\n### Limits\nB\n")

    def test_fenced_headings_ignored(self):
        text = "```md\n## Discussion\n```\n## Discussion\nA\n## End\n"
        start, end = workspace.section_span(text, "Discussion")
        self.assertEqual(text[start:end], "## Discussion\nA\n")

    def test_duplicate_heading_rejected(self):
        with self.assertRaisesRegex(ValueError, "found 2"):
            workspace.section_span("## Discussion\nA\n## Discussion\nB\n", "Discussion")

    def test_missing_heading_rejected(self):
        with self.assertRaisesRegex(ValueError, "found 0"):
            workspace.section_span("Discussion\n----------\nA", "Methods")

    def test_setext_nesting_fences_and_mixed_duplicates(self):
        text = ("\ufeffStudy\r\n=====\r\n\r\nGeneral\r\nDiscussion\r\n---\r\nA\r\n\r\n---\r\n"
                "~~~\r\nReferences\r\n---\r\n~~~\r\n### Limits\r\nB\r\n# Appendix\r\nC\r\n")
        a, b = workspace.section_span(text, "General Discussion")
        self.assertEqual(text[a:b], text[text.index("General"):text.index("# Appendix")])
        self.assertEqual(workspace.section_span(text, "Study"), (1, b))
        with self.assertRaisesRegex(ValueError, "found 2"):
            workspace.section_span("## Discussion\n\nDiscussion\n---\n", "discussion")
        for body in ("    Code\n---\n", "> Code\n---\n", "- Code\n---\n", "Code\n\n---\n"):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, "found 0"):
                workspace.section_span(body, "Code")

    def test_explicit_whole_input_scope(self):
        self.assertEqual(workspace.section_span("A\n", None), (0, 2))

    def test_numbered_heading_requires_full_title(self):
        text = "## 4. Discussion ##\nA\n"
        self.assertEqual(workspace.section_span(text, "4. discussion"), (0, len(text)))


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.audit = {"result": "complete", "checked_scope": "Discussion", "limitations": [],
                      "checks": [{"name": "support", "status": "pass", "reason": "Read source"}]}

    def test_all_support_levels_kept_distinct(self):
        for status in ("supports", "partial", "unsupported", "contradicts", "unverified"):
            with self.subTest(status=status):
                workspace.validate_records([], [evidence_record(status)], self.audit)

    def test_metadata_cannot_prove_support(self):
        item = evidence_record()
        item["read_scope"] = "metadata"
        with self.assertRaisesRegex(ValueError, "read content"):
            workspace.validate_records([], [item], self.audit)

    def test_an_exemplar_cannot_verify_a_study_even_without_reserved_id(self):
        item = {**evidence_record(), "purpose": "exemplar", "source_id": "local-published-example"}
        with self.assertRaisesRegex(ValueError, "exemplar"):
            workspace.validate_records([], [item], self.audit)

    def test_judgment_requires_source_anchor(self):
        item = evidence_record()
        item["source_location"] = None
        with self.assertRaisesRegex(ValueError, "source location"):
            workspace.validate_records([], [item], self.audit)

    def test_not_run_cannot_be_complete(self):
        self.audit["checks"][0]["status"] = "not_run"
        with self.assertRaisesRegex(ValueError, "cannot be complete"):
            workspace.validate_records([], [], self.audit)
        self.audit["result"] = "partial"
        workspace.validate_records([], [], self.audit)

    def test_malformed_revision_rejected(self):
        with self.assertRaisesRegex(ValueError, "Missing fields"):
            workspace.validate_records([{"change_id": "x"}], [], self.audit)


class CitationTests(unittest.TestCase):
    def setUp(self):
        self.bib = (ROOT / "tests/fixtures/references.bib").read_text()

    def test_matched_keys_do_not_prove_identity(self):
        result = citation_check("Reported before [@demo2020; @demo2021].", self.bib)
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["source_identity"], "unverified")
        self.assertEqual(result["claim_support"], "unverified")

    def test_each_prose_mention_located_and_code_samples_ignored(self):
        text = "~~~md\n[@fake]\n~~~\n正文 [@demo2020] 和 `[@fake]`。\n[@demo2020; @missing]"
        result = citation_check(text, self.bib)
        self.assertEqual([(r["key"], r["line"]) for r in result["mentions"]],
                         [("demo2020", 4), ("demo2020", 5), ("missing", 5)])
        for row in result["mentions"]:
            self.assertTrue(text.splitlines()[row["line"] - 1][row["column"] - 1:].startswith("@" + row["key"]))
        self.assertEqual(result["missing_keys"], ["missing"])

    def test_missing_keys(self):
        result = citation_check("See [@missing].", self.bib)
        self.assertEqual(result["missing_keys"], ["missing"])
        self.assertEqual(result["status"], "fail")

    def test_narrative_missing_key_is_visible_beside_matched_bracketed_keys(self):
        manuscript = (ROOT / "tests/fixtures/citation-prose.md").read_text()
        bibliography = (ROOT / "tests/fixtures/citation-prose.bib").read_text()
        result = citation_check(manuscript, bibliography)
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["missing_keys"], ["absent2023"])
        self.assertEqual(result["duplicate_keys"], [])
        self.assertEqual(result["uncited_keys"], ["unused2022"])
        self.assertEqual([r["key"] for r in result["mentions"]],
                         ["demo2020", "absent2023", "demo2021", "demo2020", "pilot--v2."])
        for row in result["mentions"]:
            source = manuscript.splitlines()[row["line"] - 1][row["column"] - 1:]
            self.assertTrue(source.startswith("@" + row["key"]) or source.startswith("@{" + row["key"] + "}"))
        self.assertEqual((result["source_identity"], result["claim_support"]), ("unverified", "unverified"))

    def test_pandoc_key_boundaries_and_source_columns(self):
        text = "\ufeff中文（@姓2022：结论）。\r\n[@Foo_bar.baz.; @Foo_bar--baz; @{https://example.org/a--b}]."
        result = citation_check(text, "")
        self.assertEqual([r["key"] for r in result["mentions"]],
                         ["姓2022", "Foo_bar.baz", "Foo_bar", "https://example.org/a--b"])
        self.assertEqual(result["mentions"][0], {"key": "姓2022", "line": 1, "column": 4})

    def test_citekey_after_underscore_and_footnote_source_locations(self):
        text = ("Synthetic comparison [@demo2020]. See _@absent_.\n"
                "group_@demo2021 and ordinary group@literal. See note.[^s]\n"
                "Mail <19_@example.org> or researcher@example.org.\n\n"
                "[^s]: Compare _@{demo2020}_.\n")
        result = citation_check(text, self.bib)
        self.assertEqual([(r["key"], r["line"]) for r in result["mentions"]],
                         [("demo2020", 1), ("absent_", 1), ("demo2021", 2), ("demo2020", 5)])
        self.assertEqual((result["missing_keys"], result["status"]), (["absent_"], "fail"))
        for row in result["mentions"]:
            self.assertEqual(text.splitlines()[row["line"] - 1][row["column"] - 1], "@")

    def test_optional_pandoc_body_checks_occurrences_separately_from_source(self):
        def cite(*keys):
            return {"t": "Cite", "c": [[{"citationId": key, "citationPrefix": [], "citationSuffix": []}
                                        for key in keys], []]}
        annotated = cite("demo2020")
        annotated["c"][0][0]["citationSuffix"] = [cite("demo2021")]
        blocks = [{"t": "Para", "c": [annotated, {"t": "Note", "c": [
            {"t": "Para", "c": [cite("missing", "demo2020")]}]}]}]
        text = "Synthetic report [@demo2020].\n\n[^unused]: @sourceonly.\n"
        bib = self.bib + "\n@article{demo2020,title={Synthetic duplicate}}"
        with patch("citation_check.subprocess.run") as reader:
            basic = citation_check(text, bib)
            reader.assert_not_called()
            self.assertNotIn("pandoc_body", basic)
            reader.return_value.stdout = json.dumps({"meta": {"nocite": cite("metadata")}, "blocks": blocks}).encode()
            extended = citation_check(text, bib, pandoc_body=True)
            body = extended.pop("pandoc_body")
            self.assertEqual(extended, basic)
            self.assertEqual(body["keys_in_order"], ["demo2020", "demo2021", "missing", "demo2020"])
            self.assertEqual((body["status"], body["missing_keys"], body["duplicate_cited_keys"]),
                             ("fail", ["missing"], ["demo2020"]))
            reader.return_value.stdout = json.dumps({"blocks": [cite("demo2020")]}).encode()
            self.assertEqual(citation_check(text, self.bib, pandoc_body=True)["pandoc_body"]["status"], "pass")
            reader.return_value.stdout = b'{"blocks":[]}'
            self.assertEqual(citation_check(text, bib, pandoc_body=True)["pandoc_body"]["status"], "no_citations")

    def test_unavailable_body_parser_keeps_source_check_and_no_inferred_keys(self):
        text = "Synthetic result [@demo2020]."
        with patch("citation_check.subprocess.run") as reader:
            for error in (FileNotFoundError("pandoc"), subprocess.TimeoutExpired("pandoc", 90),
                          subprocess.CalledProcessError(1, "pandoc")):
                reader.side_effect = error
                result = citation_check(text, self.bib, pandoc_body=True)
                self.assertEqual(result["status"], "pass")
                self.assertEqual(result["pandoc_body"], {"status": "unverified", "reason": str(error)})
            reader.side_effect = None
            for invalid in (b"not JSON", b'{"meta":{}}', b'{"blocks":null}', b'{"blocks":[{"t":"Cite","c":[]}]}'):
                reader.return_value.stdout = invalid
                self.assertEqual(citation_check(text, self.bib, pandoc_body=True)["pandoc_body"]["status"], "unverified")

    def test_literal_citation_examples_do_not_count_as_manuscript_evidence(self):
        text = ('---\nnocite: "@metadata"\n---\n\n'
                'Read ``@sample and\n`@inner` example`` then @demo2020.\n'
                '[page](docs/(local)/@literal) <https://example.org/u/@angle> https://example.org/u/@bare\n'
                '<span title="@attribute">visible @demo2021</span> and \\@escaped.\n\n'
                '[portal]: notes/@destination\n\n    A code sample uses @indented\n')
        result = citation_check(text, self.bib)
        self.assertEqual(result["status"], "pass")
        self.assertEqual([r["key"] for r in result["mentions"]], ["demo2020", "demo2021"])
        self.assertEqual(citation_check("Only `@sample`, me@example.org and \\@literal.", self.bib)["status"], "not_run")

    def test_numbered_examples_and_citations_sharing_a_label(self):
        text = ("See @trial before its example.\n\n(@trial) First utterance.\n"
                "@second) Second utterance, citing [@demo2020].\n\n"
                "Examples @trial and @second are related. The article [see @trial, p. 3] is distinct.\n"
                "An unlisted @other is a citation.")
        self.assertEqual([r["key"] for r in citation_check(text, "")["mentions"]], ["demo2020", "trial", "other"])

    def test_thematic_breaks_footnotes_and_unclosed_link_parenthesis(self):
        text = "---\n\n@one occurs here.\n\n---\n\n[^note]: Compare @two.\n[unfinished](text\n@three also occurs."
        self.assertEqual([r["key"] for r in citation_check(text, "")["mentions"]], ["one", "two", "three"])

    def test_duplicate_entries_not_repeated_mentions(self):
        result = citation_check("See [@demo2020] and [@demo2020].", self.bib)
        self.assertEqual(result["status"], "pass")
        duplicate = citation_check("[@demo2020]", self.bib + "\n@article{demo2020, title={Repeat}}")
        self.assertEqual(duplicate["duplicate_keys"], ["demo2020"])
        self.assertEqual(duplicate["status"], "fail")

    def test_author_year_matching_not_claimed(self):
        result = citation_check("Example (2020) found an effect.", self.bib)
        self.assertEqual(result["status"], "not_run")

    def test_duplicate_keys_reported_without_citekeys(self):
        result = citation_check("Example (2020).", self.bib + "\n@article{demo2020,title={Repeat}}")
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["duplicate_keys"], ["demo2020"])

    def test_uncited_entries_are_only_reported(self):
        result = citation_check("[@demo2020]", self.bib)
        self.assertEqual(result["uncited_keys"], ["demo2021"])
        self.assertEqual(len(bibtex_keys(self.bib)), 2)

    def test_comments_macros_and_nested_entries(self):
        bib = '% @article{fake, title={x}}\n@string{pub="Publisher"}\n@comment{ignore @article{alsofake,x}}\n@article(real, title={Use (nested) {text}}, year="2020")'
        self.assertEqual(bibtex_keys(bib), ["real"])

    def test_unbalanced_bibtex_not_silently_passed(self):
        with self.assertRaises(ValueError):
            bibtex_keys("@article{broken, title={missing}")
        with self.assertRaises(ValueError):
            bibtex_keys("Not a bibliography")

    def test_literal_quote_in_braced_title(self):
        self.assertEqual(bibtex_keys('@article{real, title={The " character}, year={2020}}'), ["real"])


if __name__ == "__main__":
    unittest.main()
