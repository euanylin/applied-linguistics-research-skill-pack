"""Exercise the standalone archive and project-local install using disposable projects."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts"))
from build_skill_pack import (DEFAULT_OUTPUT, TEACHER_ARCHIVE, TEACHER_INSTALLER, TEACHER_SOURCE,
                              build, refresh_teacher, save_new, source_bytes, teacher_members)
from verify_package import EVIDENCE, RECORD, verify_package


class DistributionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name).resolve()
        self.archive = self.temp / "skills.pyz"
        self.archive.write_bytes(build(ROOT))
        self.project = self.temp / "project with spaces"
        self.project.mkdir()
        self.pack = self.project / ".agents/skills/applied-linguistics-research"

    def install(self, project=None):
        return subprocess.run([sys.executable, str(self.archive), "--project", str(project or self.project)],
                              cwd=self.temp, capture_output=True, text=True)

    def test_installed_cli_mixed_heading_scope_and_recorded_deletion(self):
        self.install().check_returncode()
        script = self.pack / "scripts/run_workspace.py"

        def cli(*args):
            return subprocess.run([sys.executable, "-B", script, *args], cwd=self.project,
                                  capture_output=True, text=True)

        source = self.project / "synthetic.md"
        original = "## Discussion\nSynthetic claim.\n\nReferences\n----------\nSynthetic reference.\n"
        source.write_bytes(original.encode())
        init = cli("init", "--input", source, "--output-root", self.temp / "runs", "--section", "Discussion")
        init.check_returncode()
        run = Path(init.stdout.strip())
        (run / "report.md").write_text("Synthetic test of a proposed deletion.")
        (run / "context.json").write_text(json.dumps(dict(primary_task="language-editor", pipeline=["language-editor"],
            loaded_rules=["references/protocol.md"], host="installed CLI test", model=None, tools=[], limitations=[])))
        (run / "audit.json").write_text(json.dumps(dict(result="complete", checked_scope="Discussion", limitations=[],
            checks=[dict(name="authorized edit", status="pass", reason="Synthetic fixture")])))
        (run / "evidence-ledger.jsonl").write_text("")
        (run / "revision-log.json").write_text(json.dumps([dict(change_id="remove", original_text="Synthetic claim.",
            proposed_text="", original_location="line 2", proposed_location=None, confirmation="pending",
            meaning_changed=True, reason="Remove the synthetic claim.")]))
        candidate = run / "candidate.md"
        removed = original.replace("Synthetic claim.", "")
        for proposal, error in [(removed.replace("reference.", "changed."), "outside the authorized section"),
                                (original, "text difference")]:
            candidate.write_bytes(proposal.encode())
            result = cli("finalize", "--run", run)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertFalse((run / "finalized.json").exists())
        candidate.write_bytes(removed.encode())
        cli("finalize", "--run", run).check_returncode()
        verified = cli("verify", "--run", run)
        verified.check_returncode()
        self.assertEqual(json.loads(verified.stdout)["files_verified"], 9)
        self.assertEqual(source.read_bytes(), original.encode())

    def test_installed_citation_checker_reports_then_resolves_missing_narrative_key(self):
        self.install().check_returncode()
        fixture = ROOT / "tests/fixtures/citation-prose.md"
        bibliography = ROOT / "tests/fixtures/citation-prose.bib"
        draft, bib = self.project / "draft.md", self.project / "refs.bib"
        shutil.copyfile(fixture, draft)
        shutil.copyfile(bibliography, bib)
        command = [sys.executable, "-B", self.pack / "scripts/citation_check.py",
                   "--input", draft, "--bib", bib]
        result = json.loads(subprocess.check_output(command, cwd=self.project))
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["missing_keys"], ["absent2023"])
        mention, = (r for r in result["mentions"] if r["key"] == "absent2023")
        self.assertTrue(draft.read_text().splitlines()[mention["line"] - 1][mention["column"] - 1:].startswith("@absent2023"))
        self.assertEqual(bib.read_bytes(), bibliography.read_bytes())
        with bib.open("a", encoding="utf-8") as stream:
            stream.write("\n@misc{absent2023, title={Synthetic addition}}\n")
        resolved = json.loads(subprocess.check_output(command, cwd=self.project))
        self.assertEqual((resolved["status"], resolved["missing_keys"]), ("pass", []))
        self.assertEqual((resolved["source_identity"], resolved["claim_support"]), ("unverified", "unverified"))
        self.assertEqual(draft.read_bytes(), fixture.read_bytes())

    def test_reproducible_payload_and_all_relative_links(self):
        self.assertEqual(self.archive.read_bytes(), build(ROOT))
        with ZipFile(self.archive) as z:
            manifest = json.loads(z.read("manifest.json"))["files"]
            self.assertEqual(set(z.namelist()), {"__main__.py", "manifest.json", *("payload/" + n for n in manifest)})
            taxonomy = json.loads(z.read("payload/taxonomy.yaml"))
            skills = [taxonomy["entrypoint"], *taxonomy["tasks"]]
            self.assertEqual(len(skills), 13)
            self.assertEqual({n for n in manifest if n.endswith("SKILL.md")}, {f"skills/{s}/SKILL.md" for s in skills})
            for name, checksum in manifest.items():
                self.assertEqual(hashlib.sha256(z.read("payload/" + name)).hexdigest(), checksum)
                self.assertNotRegex(name, r"(^|/)(?:tests|outputs|private|\.git|\.codex)(?:/|$)")
        self.assertEqual(self.install().returncode, 0)
        for path in self.pack.rglob("*.md"):
            for link in re.findall(r"\[[^\]]+\]\(([^)]+)\)", path.read_text()):
                if not re.match(r"[a-z]+://|#", link):
                    self.assertTrue((path.parent / link.split("#")[0]).resolve().is_file(), (path.name, link))
        for name in skills:
            self.assertTrue((self.pack / "skills" / name / "agents/openai.yaml").is_file())

    def test_build_ignores_unlisted_sources_and_protects_existing_output(self):
        source = self.temp / "source"
        with ZipFile(self.archive) as z:
            for name in json.loads(z.read("manifest.json"))["files"]:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(z.read("payload/" + name))
        (source / "distribution").mkdir()
        shutil.copyfile(ROOT / "distribution/install.py", source / "distribution/install.py")
        (source / "references/private-draft.md").write_text("Synthetic private marker.")
        self.assertEqual(build(source), self.archive.read_bytes())
        original = self.archive.read_bytes()
        save_new(self.archive, original)
        with self.assertRaisesRegex(ValueError, "already exists"):
            save_new(self.archive, b"different")
        self.assertEqual(self.archive.read_bytes(), original)

    def test_reusing_existing_build_requires_no_staging_directory(self):
        data = self.archive.read_bytes()
        with patch("build_skill_pack.tempfile.TemporaryDirectory", side_effect=PermissionError):
            save_new(self.archive, data)
            with self.assertRaisesRegex(ValueError, "already exists"):
                save_new(self.archive, b"different")
            link = self.temp / "linked.pyz"
            link.symlink_to(self.archive)
            with self.assertRaisesRegex(ValueError, "already exists"):
                save_new(link, data)
        self.assertEqual(self.archive.read_bytes(), data)

    def test_concurrent_builders_publish_one_intact_archive(self):
        output = self.temp / "new.pyz"
        data = self.archive.read_bytes()
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: save_new(output, data), range(8)))
        self.assertEqual(output.read_bytes(), data)

    def test_default_build_refreshes_one_installer_and_protects_other_files(self):
        path = self.temp / DEFAULT_OUTPUT
        data = self.archive.read_bytes()
        path.parent.mkdir(parents=True)
        with patch("build_skill_pack.ROOT", self.temp), patch("build_skill_pack.build", return_value=data), \
             patch("sys.argv", ["build_skill_pack.py"]), patch("builtins.print"):
            from build_skill_pack import main
            main()
            with ZipFile(path, "a") as previous:
                previous.writestr("payload/synthetic-old-file", b"old")
            main()
            main()
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(list(path.parent.iterdir()), [path])
            path.write_text("unrelated")
            with self.assertRaises(SystemExit):
                main()
            self.assertEqual(path.read_text(), "unrelated")
            path.unlink()
            path.symlink_to(self.archive)
            with self.assertRaises(SystemExit):
                main()
            self.assertTrue(path.is_symlink())
            self.assertEqual(self.archive.read_bytes(), data)

    def test_historical_replay_checks_supplied_archive_bytes(self):
        replay = runpy.run_path(str(ROOT / "tests/results/installed-workflows-2026-11-24/verify.py"))
        check = replay["verify_installers"]
        original = b"Synthetic installer at the time of the trial"
        receipt = {"trial": {"path": "old.pyz", "sha256": hashlib.sha256(original).hexdigest()}}
        for content in (None, b"Synthetic updated installer"):
            if content is not None:
                (self.temp / "old.pyz").write_bytes(content)
            with self.subTest(content=content), self.assertRaisesRegex(ValueError, "missing or different"):
                check(receipt, self.temp)
        (self.temp / "old.pyz").write_bytes(original)
        check(receipt, self.temp)

    def test_package_check_validates_current_archive_source_and_evidence(self):
        receipt = self.temp / RECORD
        receipt.parent.mkdir(parents=True)
        score = self.temp / "synthetic-score.json"
        score.write_bytes(b"{}")
        expected = {score.name: hashlib.sha256(score.read_bytes()).hexdigest()}
        receipt.write_text(json.dumps({"evidence_sha256": expected}))
        (self.temp / EVIDENCE).write_text(json.dumps(expected))
        archive = self.temp / DEFAULT_OUTPUT
        data = self.archive.read_bytes()
        with patch("verify_package.build", return_value=data):
            with self.assertRaises(FileNotFoundError):
                verify_package(self.temp)
            archive.parent.mkdir(parents=True)
            archive.write_bytes(data)
            (self.temp / "scripts").mkdir()
            shutil.copyfile(ROOT / "scripts/build_skill_pack.py", self.temp / "scripts/build_skill_pack.py")
            teacher = self.temp / TEACHER_ARCHIVE
            with self.assertRaises(FileNotFoundError):
                verify_package(self.temp)
            members = teacher_members(self.temp, data)
            members["应用语言学研究技能包/先读我.md"] = b"Synthetic curated reading guide"
            def write_teacher(contents):
                with ZipFile(teacher, "w") as output:
                    for name, payload in contents.items():
                        output.writestr(name, payload)
            code = TEACHER_SOURCE + "scripts/citation_check.py"
            for missing, changes, diagnostic in [
                (None, {TEACHER_INSTALLER: b"stale"}, "stale"),
                (None, {code: b"stale"}, "stale"),
                (code, {}, "Missing"),
                (TEACHER_INSTALLER, {}, "one installer"),
                (None, {"other.pyz": b"stale"}, "one installer"),
            ]:
                contents = members | changes
                if missing:
                    del contents[missing]
                write_teacher(contents)
                before = teacher.read_bytes()
                with self.subTest(diagnostic=diagnostic, missing=missing), self.assertRaisesRegex(ValueError, diagnostic):
                    verify_package(self.temp)
                self.assertEqual(teacher.read_bytes(), before)
                self.assertNotIn("teacher_archive", verify_package(self.temp, self.archive))
            write_teacher(members)
            result = verify_package(self.temp)
            self.assertEqual((result["stage_four_evidence_files"], result["behavior_evidence_files"]), (1, 1))
            self.assertEqual(verify_package(self.temp, self.archive)["archive"], str(self.archive))
            guide = b"Synthetic curated reading guide"
            with self.subTest("unreadable curated material"):
                damaged = teacher.read_bytes().replace(guide, guide.upper())
                self.assertNotEqual(damaged, teacher.read_bytes())
                teacher.write_bytes(damaged)
                with self.assertRaisesRegex(ValueError, "Unreadable.*先读我"):
                    verify_package(self.temp)
                with self.assertRaisesRegex(ValueError, "Unreadable.*先读我"):
                    refresh_teacher(self.temp, data)
                self.assertEqual(teacher.read_bytes(), damaged)
            write_teacher(members)
            archive.write_bytes(b"changed archive")
            with self.assertRaisesRegex(ValueError, "source build"):
                verify_package(self.temp)
            score.write_bytes(b"changed score")
            archive.write_bytes(data)
            with self.assertRaisesRegex(ValueError, score.name):
                verify_package(self.temp)
            receipt.unlink()
            self.assertEqual(verify_package(self.temp, self.archive)["sha256"], hashlib.sha256(data).hexdigest())

    def test_teacher_refresh_preserves_curated_files_and_refuses_ambiguous_archives(self):
        data = self.archive.read_bytes()
        (self.temp / "scripts").mkdir()
        shutil.copyfile(ROOT / "scripts/build_skill_pack.py", self.temp / "scripts/build_skill_pack.py")
        standalone = self.temp / DEFAULT_OUTPUT
        standalone.parent.mkdir(parents=True)
        standalone.write_bytes(data)
        teacher = self.temp / TEACHER_ARCHIVE
        guide = "应用语言学研究技能包/先读我.md"
        history = "应用语言学研究技能包/审阅材料/原始记录.json"
        with ZipFile(teacher, "w") as z:
            z.comment = b"Synthetic curated archive"
            z.writestr(guide, "Synthetic guide")
            z.writestr(history, b"archived synthetic evidence")
            z.writestr(TEACHER_INSTALLER, b"Synthetic previous installer")
        standalone.write_bytes(b"Synthetic incorrect local installer")
        previous = teacher.read_bytes()
        with self.assertRaisesRegex(ValueError, "standalone installer"):
            refresh_teacher(self.temp, data)
        self.assertEqual(teacher.read_bytes(), previous)
        standalone.write_bytes(data)
        refresh_teacher(self.temp, data)
        with ZipFile(teacher) as z:
            self.assertEqual(z.comment, b"Synthetic curated archive")
            self.assertEqual(z.read(guide), b"Synthetic guide")
            self.assertEqual(z.read(history), b"archived synthetic evidence")
            for name, content in teacher_members(self.temp, data).items():
                self.assertEqual(z.read(name), content)
        updated = teacher.read_bytes()
        refresh_teacher(self.temp, data)
        self.assertEqual(teacher.read_bytes(), updated)
        for name in ("extra.pyz", TEACHER_SOURCE + "private-notes.md"):
            teacher.write_bytes(updated)
            with ZipFile(teacher, "a") as z:
                z.writestr(name, b"Unrelated")
            before = teacher.read_bytes()
            with self.assertRaises(ValueError):
                refresh_teacher(self.temp, data)
            self.assertEqual(teacher.read_bytes(), before)
        archived = teacher.rename(self.temp / "external.zip")
        teacher.symlink_to(archived)
        with self.assertRaisesRegex(ValueError, "regular project file"):
            refresh_teacher(self.temp, data)
        self.assertEqual(archived.read_bytes(), before)

    def test_from_standalone_archive_and_preserve_unrelated_files(self):
        other = self.project / ".agents/skills/other/SKILL.md"
        other.parent.mkdir(parents=True)
        other.write_text("Existing unrelated skill.")
        self.assertIn("Installed:", self.install().stdout)
        fixture = self.project / "draft.md"
        fixture.write_text("# Synthetic text\n\n## Results\n\nEight records.\n")
        init = subprocess.run([sys.executable, str(self.pack / "scripts/run_workspace.py"), "init", "--input",
                               str(fixture), "--section", "Results", "--output-root", str(self.project / "outputs")],
                              cwd=self.project, check=True, capture_output=True, text=True)
        self.assertEqual((Path(init.stdout.strip()) / "original.md").read_bytes(), fixture.read_bytes())
        self.assertIn("Already installed:", self.install().stdout)
        self.assertEqual(other.read_text(), "Existing unrelated skill.")

    def test_existing_modified_pack_and_unowned_directory_are_preserved(self):
        self.pack.mkdir(parents=True)
        marker = self.pack / "existing.txt"
        marker.write_text("Retain.")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(list(self.pack.iterdir()), [marker])
        self.pack.rename(self.temp / "unowned")
        self.assertEqual(self.install().returncode, 0)
        rule = self.pack / "references/protocol.md"
        rule.write_text("Local change.")
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(rule.read_text(), "Local change.")

    def test_repeat_install_flags_an_extra_skill_and_preserves_local_files(self):
        self.install().check_returncode()
        other = self.pack.parent / "other/SKILL.md"
        other.parent.mkdir()
        other.write_text("Synthetic separate project skill.")
        note = self.pack / "local-notes.md"
        note.write_text("Synthetic local note.")
        extra = self.pack / "skills/older-editor/SKILL.md"
        extra.parent.mkdir()
        skill_bytes = (self.pack / "skills/structural-editor/SKILL.md").read_bytes()
        extra.write_bytes(skill_bytes)
        repeat = self.install()
        self.assertNotEqual(repeat.returncode, 0)
        self.assertIn("skills/older-editor/SKILL.md", repeat.stderr)
        backup = extra.parent.rename(self.temp / "saved-editor")
        self.assertEqual((backup / "SKILL.md").read_bytes(), skill_bytes)
        self.assertIn("Already installed:", self.install().stdout)
        self.assertEqual(note.read_text(), "Synthetic local note.")
        self.assertEqual(other.read_text(), "Synthetic separate project skill.")

    def test_symbolic_install_directory_and_changed_managed_link_are_refused(self):
        unrelated = self.temp / "unrelated"
        unrelated.mkdir()
        (self.project / ".agents").symlink_to(unrelated, target_is_directory=True)
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(list(unrelated.iterdir()), [])
        (self.project / ".agents").unlink()
        self.assertEqual(self.install().returncode, 0)
        rule = self.pack / "references/protocol.md"
        external = unrelated / "rule"
        rule.rename(external)
        rule.symlink_to(external)
        self.assertNotEqual(self.install().returncode, 0)
        self.assertTrue(rule.is_symlink())

    def test_damaged_archive_does_not_start_installation(self):
        intact = self.archive.rename(self.temp / "intact.pyz")
        with ZipFile(intact) as src, ZipFile(self.archive, "w") as out:
            for name in src.namelist():
                data = src.read(name)
                out.writestr(name, b"changed" if name == "payload/taxonomy.yaml" else data)
        self.assertIn("Checksum mismatch", self.install().stderr)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_unexpected_members_paths_and_unsupported_format(self):
        load = runpy.run_path(str(ROOT / "distribution/install.py"))["load_payload"]
        for name, version, extra, error in (
            ("sample.md", 2, False, "Unsupported"),
            ("sample.md", 1, True, "differ from"),
            ("references//sample.md", 1, False, "Invalid runtime path"),
        ):
            with self.subTest(name=name, version=version, extra=extra):
                data = io.BytesIO()
                with ZipFile(data, "w") as out:
                    out.writestr("__main__.py", "")
                    out.writestr("manifest.json", json.dumps({"format": version, "files": {name: hashlib.sha256(b"").hexdigest()}}))
                    out.writestr("payload/" + name, "")
                    if extra:
                        out.writestr("unlisted.txt", "")
                with ZipFile(data) as archive, self.assertRaisesRegex(ValueError, error):
                    load(archive)

    def test_partial_write_can_be_retried_without_a_partial_skill(self):
        install = runpy.run_path(str(ROOT / "distribution/install.py"))["install"]
        write = Path.write_bytes

        def unavailable(path, data):
            if path.name == "protocol.md":
                raise OSError("Synthetic write interruption")
            return write(path, data)

        with patch.object(Path, "write_bytes", unavailable), self.assertRaisesRegex(OSError, "Synthetic write"):
            install(self.archive, self.project)
        self.assertFalse(self.pack.exists())
        self.assertEqual(list((self.project / ".agents").glob(".apling-stage-*")), [])
        self.assertIn("Installed:", self.install().stdout)

    def test_build_rejects_a_linked_source_file(self):
        outside = self.temp / "external.md"
        outside.write_text("Synthetic private text.")
        (self.project / "rule.md").symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "regular source file"):
            source_bytes(self.project, "rule.md")

    def test_user_configuration_directory_is_refused(self):
        reserved = self.project / ".codex"
        reserved.mkdir()
        self.assertNotEqual(self.install(reserved).returncode, 0)
        self.assertEqual(list(reserved.iterdir()), [])

    def test_concurrent_installers_leave_one_complete_pack(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            attempts = list(pool.map(lambda _: self.install(), range(3)))
        self.assertEqual([result.returncode for result in attempts], [0, 0, 0])
        self.assertEqual(sum(result.stdout.startswith("Installed:") for result in attempts), 1)
        self.assertIn("Already installed:", self.install().stdout)
        self.assertEqual(list((self.project / ".agents").glob(".apling-stage-*")), [])


if __name__ == "__main__":
    unittest.main()
