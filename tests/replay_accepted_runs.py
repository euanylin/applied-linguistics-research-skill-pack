"""Rebuild sealed stage-one and stage-two synthetic deliveries with the current workspace engine."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run_workspace import RECORD_FILES, digest, finalize_run, init_run, verify_run

RESULTS = ROOT / "tests/results"
ARCHIVES = {"stage_one": RESULTS / "acceptance-2026-11-13",
            "stage_two": RESULTS / "stage2-full-replay-2026-11-20"}


def check_hashes(folder, hashes):
    for name, expected in hashes.items():
        if digest((folder / name).read_bytes()) != expected:
            raise ValueError(f"Archive checksum differs: {name}")
    return len(hashes)


def verify_installed_files(pack, bundle_sha256):
    expected = json.loads((RESULTS / "installed-manifest-hashes.json").read_bytes())[bundle_sha256]
    manifest = (pack / ".pack-manifest.json").read_bytes()
    if digest(manifest) != expected:
        raise ValueError(f"Installed manifest differs from the original installer: {pack}")
    return check_hashes(pack, json.loads(manifest)["files"])


def replay(folder, destination):
    counts = {"runs": 0, "identical_diffs": 0, "report_only": 0, "historical_route_mismatches": 0}
    for seal in sorted(folder.rglob("finalized.json")):
        old = seal.parent
        verify_run(old)
        manifest = json.loads((old / "manifest.json").read_bytes())
        run = init_run(old / "original.md", destination, manifest["section"])
        for name in RECORD_FILES:
            shutil.copyfile(old / name, run / name)
        if (old / "candidate.md").is_file():
            shutil.copyfile(old / "candidate.md", run / "candidate.md")
        # Keep the archived route error visible, then replay the manuscript and diff in the temporary copy.
        context_file = run / "context.json"
        context = json.loads(context_file.read_bytes())
        if context["primary_task"] is not None and context["pipeline"] and context["primary_task"] != context["pipeline"][0]:
            try:
                finalize_run(run)
            except ValueError as error:
                if "first task in a declared pipeline" not in str(error):
                    raise
            else:
                raise ValueError(f"Expected inconsistent historical route to be rejected: {old}")
            context["primary_task"] = context["pipeline"][0]
            context_file.write_text(json.dumps(context, ensure_ascii=False), encoding="utf-8")
            counts["historical_route_mismatches"] += 1
        try:
            new_seal = finalize_run(run)
            verify_run(run)
        except (ValueError, OSError) as error:
            raise ValueError(f"{old.relative_to(RESULTS)}: {error}") from error
        if json.loads(new_seal.read_bytes())["result"] != json.loads(seal.read_bytes())["result"]:
            raise ValueError(f"Changed completion state: {old}")
        diff = run / "changes.diff"
        if diff.exists():
            if diff.read_bytes() != (old / diff.name).read_bytes():
                raise ValueError(f"Changed unified diff: {old}")
            counts["identical_diffs"] += 1
        else:
            counts["report_only"] += 1
        counts["runs"] += 1
    if not counts["runs"]:
        raise ValueError(f"No archived deliveries in {folder}")
    return counts


def main():
    one = ARCHIVES["stage_one"]
    receipt = json.loads((RESULTS / "stage2-acceptance-2026-11-22.json").read_bytes())
    results = {"stage_one_archive_hashes": check_hashes(one, json.loads((one / "archive-sha256.json").read_bytes())),
               "stage_two_receipt_hashes": check_hashes(RESULTS, receipt["verification"]["evidence_sources_sha256"])}
    with tempfile.TemporaryDirectory(prefix="apling-replay-") as temporary:
        for stage, folder in ARCHIVES.items():
            results[stage] = replay(folder, Path(temporary) / stage)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
