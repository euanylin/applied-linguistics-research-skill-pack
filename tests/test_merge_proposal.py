"""Synthetic author decisions and manuscript files for the Markdown merge workflow."""
import json
from pathlib import Path
import plistlib
import subprocess
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import merge_proposal as merge
import run_workspace as ws


class ProposalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "manuscript.md"
        self.old = "# Notes\r\nFirst count 12, second count 20.\r\n# End\r\nPrivate.\r\n"
        self.source.write_bytes(self.old.encode())
        self.candidate = self.old.replace("12", "13").replace("20", "21")

    def row(self, old, new, status="pending", **extra):
        return dict(change_id=old, original_location="line 2", proposed_location="line 2",
                    original_text=old, proposed_text=new, reason="Synthetic correction",
                    meaning_changed=True, confirmation=status, **extra)

    def seal(self, rows=None, brief=False):
        run = ws.init_run(None if brief else self.source, self.root, None if brief else "Notes",
                          brief=self.old if brief else None)
        ws.write_json(run / "context.json", dict(primary_task="structural-editor", pipeline=["structural-editor"],
                      loaded_rules=[], host="synthetic", model=None, tools=[], limitations=[]))
        ws.write_new(run / "report.md", "Synthetic proposal.")
        ws.write_json(run / "revision-log.json", rows if rows is not None else
                      [self.row("12", "13"), self.row("20", "21")])
        ws.write_new(run / "evidence-ledger.jsonl", "")
        ws.write_json(run / "audit.json", dict(result="complete", checked_scope="Notes",
                      limitations=[], checks=[dict(name="scope", status="pass", reason="Synthetic test")]))
        ws.write_new(run / "candidate.md", self.candidate)
        seal = ws.digest(ws.finalize_run(run).read_bytes())
        return run, seal

    def test_select_one_on_same_line_and_repeat(self):
        run, seal = self.seal()
        patches = merge.proposal(run, seal)[2]
        self.assertEqual([p["old"] for p in patches], ["12", "20"])
        ids = [patches[1]["id"]]
        self.assertEqual(merge.apply_selection(run, seal, self.source, ids)["result"], "applied")
        self.assertEqual(self.source.read_bytes(), self.old.replace("20", "21").encode())
        self.assertEqual((run / "merge-backup.md").read_bytes(), self.old.encode())
        self.assertEqual(merge.apply_selection(run, seal, self.source, ids)["result"], "already_applied")
        ws.verify_run(run, seal)

    def test_line_location_separates_identical_count_changes_in_adjacent_groups(self):
        self.old = "# Notes\r\nMorning: 7 units.\r\nAfternoon: 7 units.\r\n"
        self.source.write_bytes(self.old.encode())
        self.candidate = self.old.replace("7", "8")
        morning = self.row("7", "8")
        afternoon = dict(morning, change_id="afternoon", original_location="line 3", proposed_location="line 3")
        run, seal = self.seal([morning, afternoon])
        edits = merge.proposal(run, seal)[2]
        self.assertEqual([(p["old"], p["new"], p["line"]) for p in edits], [("7", "8", 2), ("7", "8", 3)])
        merge.apply_selection(run, seal, self.source, [edits[1]["id"]])
        self.assertEqual(self.source.read_bytes(), self.old.replace("Afternoon: 7", "Afternoon: 8").encode())
        self.assertEqual((run / "merge-backup.md").read_bytes(), self.old.encode())
        self.assertIsNone(merge.occurrence("7 or 7\n7", "7", "line 1", 1))
        self.assertIsNone(merge.occurrence("7 or 7\n7", "7", "line 9", 1))

    def test_cr_only_manuscript_preview_uses_physical_lines(self):
        self.old = self.old.replace("\r\n", "\r").replace("First count", "Synthetic note.\u2028First count")
        self.candidate = self.old.replace("12", "13").replace("20", "21")
        self.source.write_bytes(self.old.encode())
        run, seal = self.seal()
        edits = merge.proposal(run, seal)[2]
        self.assertEqual([item["line"] for item in edits], [2, 2])
        merge.apply_selection(run, seal, self.source, [edits[1]["id"]])
        self.assertEqual(self.source.read_bytes(), self.old.replace("20", "21").encode())

    def test_rejected_replacement_and_rejected_deletion(self):
        self.candidate = self.old.replace("12", "13").replace(", second count 20", "")
        run, seal = self.seal([self.row("12", "13", "rejected"),
                               self.row(", second count 20", "", "rejected")])
        edits = merge.proposal(run, seal)[2]
        self.assertTrue(edits)
        self.assertFalse(any(p["selectable"] for p in edits))
        with self.assertRaises(ValueError):
            merge.apply_selection(run, seal, self.source, [p["id"] for p in edits])
        self.assertEqual(self.source.read_bytes(), self.old.encode())

    def test_located_rejection_does_not_block_another_count_with_the_same_new_value(self):
        self.old = "# Synthetic manuscript\r\n\r\n## Notes\r\nMorning count: 17.\r\nAfternoon count: 20.\r\n"
        self.source.write_bytes(self.old.encode())
        self.candidate = self.old.replace("20", "18")
        rejected = self.row("17", "18", "rejected")
        rejected.update(original_location="line 4", proposed_location="line 4")
        pending = self.row("20", "18")
        pending.update(original_location="line 5", proposed_location="line 5")
        run, seal = self.seal([rejected, pending])
        edit, = merge.proposal(run, seal)[2]
        self.assertTrue(edit["selectable"])
        merge.apply_selection(run, seal, self.source, [edit["id"]])
        self.assertEqual(self.source.read_bytes(), self.candidate.encode())
        self.assertEqual((run / "merge-backup.md").read_bytes(), self.old.encode())
        ws.verify_run(run, seal)

    def test_combined_approvals_do_not_bind_a_rejected_count_to_the_other_group(self):
        self.old = "# Notes\r\nMorning count: 17.\r\nAfternoon count: 20.\r\n# End\r\nPrivate.\r\n"
        self.source.write_bytes(self.old.encode())
        self.candidate = self.old.replace("17", "19").replace("20", "18")
        rows = [dict(self.row("17", "18", "rejected"), change_id="previous"),
                self.row("17", "19"),
                dict(self.row("20", "18"), original_location="line 3", proposed_location="line 3")]
        run, seal = self.seal(rows)
        edits = merge.proposal(run, seal)[2]
        self.assertEqual([(p["old"], p["new"], p["selectable"]) for p in edits],
                         [("17", "19", True), ("20", "18", True)])
        ids = [p["id"] for p in edits]
        self.assertEqual(merge.apply_selection(run, seal, self.source, ids)["result"], "applied")
        self.assertEqual(merge.apply_selection(run, seal, self.source, ids)["result"], "already_applied")
        self.assertEqual(self.source.read_bytes(), self.candidate.encode())
        self.assertEqual((run / "merge-backup.md").read_bytes(), self.old.encode())
        ws.verify_run(run, seal)

    def test_rejected_shortened_count_cannot_be_applied(self):
        self.old = "# Notes\r\nThe sample included 120 learners.\r\n"
        self.source.write_bytes(self.old.encode())
        self.candidate = self.old.replace("120", "12")
        for location in ("line 2", None):
            with self.subTest(location=location):
                row = dict(self.row("120", "12", "rejected"), original_location=location, proposed_location=location)
                run, seal = self.seal([row])
                edit, = merge.proposal(run, seal)[2]
                self.assertFalse(edit["selectable"])
                with self.assertRaisesRegex(ValueError, "selectable"):
                    merge.apply_selection(run, seal, self.source, [edit["id"]])
                self.assertFalse((run / "merge-backup.md").exists())
                self.assertEqual(self.source.read_bytes(), self.old.encode())

    def test_rejected_numeric_value_does_not_block_a_distinct_longer_value(self):
        row = self.row("4", "12", "rejected")
        before = "First: 4. Second: 20."
        for chosen, blocked in [("12", True), ("120", False), ("-12", False), ("12.5", False)]:
            candidate = before.replace("4", chosen).replace("20", "12")
            with self.subTest(chosen=chosen):
                self.assertEqual(merge.restores(before, candidate, [row], edits=[(7, 8), (18, 20)], first_line=2), blocked)
        digit = dict(self.row("7", "8", "rejected"), original_location="line 2, column 11", proposed_location="line 2, column 11")
        self.assertTrue(merge.restores("Score: 0.27", "Score: 0.28", [digit], edits=[(10, 11)], first_line=2))

    def test_rejected_paragraph_move_blocks_both_ends_but_allows_independent_correction(self):
        note = "One class had no recording."
        self.old = f"# Notes\n{note}\nCounts were checked.\nBoth groups responded.\nTrial count: 4.\n"
        self.source.write_bytes(self.old.encode())
        self.candidate = self.old.replace(note + "\n", "").replace("Trial count: 4.", note + "\nTrial count: 5.")
        rows = [dict(self.row(note, note, "rejected"), proposed_location="line 4"),
                dict(self.row("4", "5"), original_location="line 5", proposed_location="line 5")]
        run, seal = self.seal(rows)
        edits = merge.proposal(run, seal)[2]
        self.assertEqual([(p["old"], p["new"]) for p in edits if p["selectable"]], [("4", "5")])
        with self.assertRaisesRegex(ValueError, "selectable"):
            merge.apply_selection(run, seal, self.source, [p["id"] for p in edits])
        merge.apply_selection(run, seal, self.source, [p["id"] for p in edits if p["selectable"]])
        self.assertEqual(self.source.read_bytes(), self.old.replace("4", "5").encode())

    def test_rejected_move_is_protected_when_the_diff_moves_its_neighbour(self):
        warning, neighbour = "One class had no delayed recording.", "Scores were masked."
        self.old = f"# Notes\n{warning}\n{neighbour}\n"
        self.source.write_bytes(self.old.encode())
        self.candidate = f"# Notes\n{neighbour}\n{warning}\n"
        row = dict(self.row(warning, warning, "rejected"), proposed_location="line 3")
        run, seal = self.seal([row])
        edits = merge.proposal(run, seal)[2]
        with self.assertRaisesRegex(ValueError, "reinstate|selectable"):
            merge.apply_selection(run, seal, self.source, [p["id"] for p in edits])
        self.assertEqual(self.source.read_bytes(), self.old.encode())
        self.candidate = self.old.replace(warning, "A new note.\n" + warning)
        run, seal = self.seal([row])
        edit, = merge.proposal(run, seal)[2]
        self.assertTrue(edit["selectable"])
        merge.apply_selection(run, seal, self.source, [edit["id"]])
        self.assertEqual(self.source.read_bytes(), self.candidate.encode())

    def test_ambiguous_stale_and_moved_rejections_remain_protected(self):
        text = "Morning: 17. Afternoon: 17.\n"
        new = text[:24] + "18" + text[26:]
        self.assertEqual(new, "Morning: 17. Afternoon: 18.\n")
        row = self.row("17", "18", "rejected")
        for old_at, new_at, expected in [
            ("line 4, column 10", "line 4, column 10", False),
            ("line 4, column 25", "line 4, column 25", True),
            ("line 4", "line 4", True),
            ("Notes", "Notes", True),
            ("line 4, column 8", "line 4, column 8", True),
            ("line 3", "line 3", True),
            ("line 4, column 10", "line 5, column 10", True),
        ]:
            with self.subTest(old_at=old_at, new_at=new_at):
                row.update(original_location=old_at, proposed_location=new_at)
                self.assertEqual(merge.restores(text, new, [row], edits=[(24, 26)], first_line=4), expected)
        row.update(original_location="line 4, column 10", proposed_location="line 4, column 10",
                   supersedes="earlier")
        self.assertTrue(merge.restores(text, new, [row], edits=[(24, 26)], first_line=4))

    def test_adjacent_insertions_cannot_rebuild_a_rejected_replacement(self):
        old = "Score: low.\n"
        row = self.row("low", "below", "rejected")
        row.update(original_location="line 2, column 8", proposed_location="line 2, column 8")
        self.assertTrue(merge.restores(old, "Score: below.\n", [row], edits=[(7, 7)], first_line=2))

    def test_run_detection_uses_manifest_and_handles_damaged_history(self):
        (self.root / "original.md").write_bytes(self.source.read_bytes())
        marker = self.root / "manifest.json"
        marker.write_text("unrelated unstructured metadata")
        self.assertFalse(merge.in_run_workspace(self.source))
        (self.root / "finalized.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "manifest is unreadable"):
            merge.in_run_workspace(self.source)
        marker.write_text('{"project": "synthetic"}')
        self.assertFalse(merge.in_run_workspace(self.source))

    def test_chained_revision_preserves_archived_proposal_and_allows_working_copy(self):
        live = self.source
        prior, prior_seal = self.seal()
        archived = prior.rename(self.root / "archived-review")
        self.source = archived / "candidate.md"
        prior_bytes = {p.name: p.read_bytes() for p in archived.iterdir()}
        self.candidate = self.candidate.replace("13", "14")
        rows = [self.row("13", "14")]
        followup, seal = self.seal(rows)
        selectable = merge.proposal(followup, seal)[2][0]["id"]
        with self.assertRaisesRegex(ValueError, "working manuscript outside the run"):
            merge.apply_selection(followup, seal, self.source, [selectable])
        self.assertEqual({p.name: p.read_bytes() for p in archived.iterdir()}, prior_bytes)
        self.assertFalse((followup / "merge-backup.md").exists())
        ws.verify_run(followup, seal)

        self.source = self.root / "working-copy.md"
        self.source.write_bytes(prior_bytes["candidate.md"])
        retry, retry_seal = self.seal(rows)
        edit = merge.proposal(retry, retry_seal)[2][0]["id"]
        self.assertEqual(merge.apply_selection(retry, retry_seal, self.source, [edit])["result"], "applied")
        self.assertEqual(self.source.read_bytes(), self.candidate.encode())
        self.assertEqual((retry / "merge-backup.md").read_bytes(), prior_bytes["candidate.md"])
        self.assertEqual(live.read_bytes(), self.old.encode())
        ws.verify_run(archived, prior_seal)

    def test_open_run_snapshot_is_also_read_only(self):
        prior = ws.init_run(self.source, self.root)
        self.source = prior / "original.md"
        followup, seal = self.seal()
        edit = merge.proposal(followup, seal)[2][0]["id"]
        with self.assertRaisesRegex(ValueError, "Run artifacts are read-only"):
            merge.apply_selection(followup, seal, self.source, [edit])
        self.assertEqual(self.source.read_bytes(), self.old.encode())

    def test_superseding_text_requires_approval_of_current_exact_version(self):
        self.candidate = self.old.replace("12", "14")
        run, seal = self.seal([self.row("12", "13", "accepted"),
                               self.row("13", "14", supersedes="12")])
        edits = merge.proposal(run, seal)[2]
        self.assertEqual(merge.apply_selection(run, seal, self.source, [edits[0]["id"]])["result"], "applied")
        self.assertEqual(self.source.read_bytes(), self.candidate.encode())

    def test_bad_authorizations_stale_sources_and_damaged_seals(self):
        run, seal = self.seal()
        first = merge.proposal(run, seal)[2][0]["id"]
        for ids in ([], [first, first], ["pending"], [seal]):
            with self.assertRaises(ValueError):
                merge.apply_selection(run, seal, self.source, ids)
        other = self.root / "other.md"
        other.write_bytes(self.source.read_bytes())
        with self.assertRaises(ValueError):
            merge.apply_selection(run, seal, other, [first])
        self.source.write_text("Author changed the original.")
        with self.assertRaisesRegex(ValueError, "changed"):
            merge.apply_selection(run, seal, self.source, [first])
        self.assertFalse((run / "merge-backup.md").exists())
        with self.assertRaises(ValueError):
            merge.proposal(run, "0" * 64)
        (run / "candidate.md").write_text("Changed.")
        with self.assertRaises(ValueError):
            merge.proposal(run, seal)

    def test_concurrent_writer_backup_collision_and_replace_failure(self):
        run, seal = self.seal()
        ids = [p["id"] for p in merge.proposal(run, seal)[2]]
        lock = self.source.with_name(".manuscript.md.apling-lock")
        lock.write_text("other writer")
        with self.assertRaises(FileExistsError):
            merge.apply_selection(run, seal, self.source, ids)
        self.assertEqual(lock.read_text(), "other writer")
        lock.unlink()
        backup = run / "merge-backup.md"
        backup.write_text("different")
        with self.assertRaises(ValueError):
            merge.apply_selection(run, seal, self.source, ids)
        self.assertEqual(backup.read_text(), "different")
        backup.unlink()
        with patch.object(merge.os, "replace", side_effect=OSError("simulated failure")), self.assertRaises(OSError):
            merge.apply_selection(run, seal, self.source, ids)
        self.assertEqual(self.source.read_bytes(), backup.read_bytes())
        self.assertFalse(lock.exists())

    def test_complete_standalone_draft_must_exist_in_seal(self):
        run = ws.init_run(None, self.root, brief="Draft a synthetic section.")
        ws.write_json(run / "context.json", dict(primary_task="section-writer", pipeline=["section-writer"],
                      loaded_rules=[], host="synthetic", model=None, tools=[], limitations=[]))
        ws.write_new(run / "report.md", "Scope reviewed.")
        ws.write_json(run / "revision-log.json", [])
        ws.write_new(run / "evidence-ledger.jsonl", "")
        audit = dict(result="complete", checked_scope="one section", limitations=[],
                     checks=[dict(name="review", status="pass", reason="Synthetic")])
        ws.write_json(run / "audit.json", audit)
        with self.assertRaisesRegex(ValueError, "section-draft"):
            ws.finalize_run(run)
        ws.write_new(run / "section-draft.md", "A synthetic standalone section.")
        audit["supplemental_output_sha256"] = {"section-draft.md": ws.digest((run / "section-draft.md").read_bytes())}
        (run / "audit.json").write_text(json.dumps(audit))
        ws.finalize_run(run)
        self.assertEqual(ws.verify_run(run)["supplemental_files_verified"], 1)
        self.assertFalse((run / "changes.diff").exists())

    def test_rejected_text_remains_protected_across_newline_conventions(self):
        decision = self.row("old lines", "new\nlines", "rejected")
        self.assertTrue(merge.restores("old lines\r\n", "new\r\nlines\r\n", [decision]))

    @unittest.skipUnless(sys.platform == "darwin", "Finder tags require macOS")
    def test_shorter_edit_preserves_finder_tags_and_original_mode(self):
        tag_name = "com.apple.metadata:_kMDItemUserTags"
        tags = plistlib.dumps(["Synthetic review"], fmt=plistlib.FMT_BINARY)
        subprocess.run(["/usr/bin/xattr", "-wx", tag_name, tags.hex(), self.source], check=True)
        self.source.chmod(0o640)
        self.candidate = self.old.replace("12", "7")
        run, seal = self.seal([self.row("12", "7")])
        edit, = merge.proposal(run, seal)[2]
        merge.apply_selection(run, seal, self.source, [edit["id"]])
        retained = subprocess.check_output(["/usr/bin/xattr", "-px", tag_name, self.source], text=True)
        self.assertEqual(bytes.fromhex(retained), tags)
        self.assertEqual(self.source.stat().st_mode & 0o777, 0o640)
        self.assertEqual(self.source.read_bytes(), self.candidate.encode())
        self.assertEqual((run / "merge-backup.md").read_bytes(), self.old.encode())

    @unittest.skipUnless(sys.platform == "darwin", "The macOS metadata copy is platform-specific")
    def test_metadata_copy_failure_leaves_manuscript_and_workspace_intact(self):
        run, seal = self.seal()
        edit = merge.proposal(run, seal)[2][0]
        original_paths = set(self.root.iterdir())
        with patch.object(merge.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)):
            with self.assertRaisesRegex(OSError, "macOS metadata"):
                merge.apply_selection(run, seal, self.source, [edit["id"]])
        self.assertEqual(self.source.read_bytes(), self.old.encode())
        self.assertEqual(set(self.root.iterdir()), original_paths)
        self.assertEqual((run / "merge-backup.md").read_bytes(), self.old.encode())
        self.assertEqual(merge.apply_selection(run, seal, self.source, [edit["id"]])["result"], "applied")

    def test_new_brief_is_verbatim_and_never_a_merge_target(self):
        run, seal = self.seal(brief=True)
        self.assertEqual((run / "brief.md").read_bytes(), self.old.encode())
        with self.assertRaises(ValueError):
            merge.proposal(run, seal)
        for path, brief in ((self.source, "text"), (None, None), (None, "   ")):
            with self.assertRaises(ValueError):
                ws.init_run(path, self.root, brief=brief)


if __name__ == "__main__":
    unittest.main()
