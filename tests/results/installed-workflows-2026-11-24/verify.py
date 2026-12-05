"""Replay saved installed-project trials against the original fixtures and locally retained host logs."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from run_workspace import section_span, verify_run
from local_evidence import verify_quotes


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_installers(bundles, archive_root):
    for bundle in bundles.values():
        archive = archive_root / bundle["path"]
        if not archive.is_file() or sha(archive) != bundle["sha256"]:
            raise ValueError(f"Historical installer missing or different: {bundle['path']}. "
                             "Supply the original tree with --archive-root, or use --records-only "
                             "to check the retained trial evidence.")


def verify(archive_root=ROOT, *, records_only=False):
    receipt = HERE / "results.json"
    historical = load(HERE.parent / "stage4-acceptance/closeout.json")
    if sha(receipt) != historical["evidence_sha256"][str(receipt.relative_to(ROOT))]:
        raise ValueError("Historical trial receipt differs from the stage-four acceptance record")
    record = load(receipt)
    suite = load(ROOT / "tests/cases/installed-workflows.json")
    definitions = {r["id"]: r for r in suite["cases"]}
    assert set(definitions) == {r["id"] for r in record["trials"]}
    earlier = load(ROOT / "tests/results/stage4-install/verification.json")
    if not records_only:
        verify_installers(record["tested_bundles"], archive_root)
    expected_skills = sorted(r["name"] for r in earlier["discovery"])
    for trial in record["trials"]:
        case = definitions[trial["id"]]
        run = ROOT / trial["run"]
        verify_run(run, trial["seal_sha256"])
        assert trial["source_hashes"] == {s: sha(ROOT / s) for s in case["fixtures"]}
        assert all(sha(run.parent / "inputs" / Path(s).name) == h for s, h in trial["source_hashes"].items())
        assert sha(run / "original.md") in trial["source_hashes"].values()
        events = ROOT / trial["host_log"]
        assert sha(events) == trial["host_log_sha256"]
        rows = [json.loads(l) for l in events.read_text().splitlines()]
        assert rows[0]["installed_skills"] == expected_skills
        assert rows[-1]["params"]["turn"]["status"] == "completed"
        commands = [r["params"]["item"]["command"] for r in rows
                    if r.get("params", {}).get("item", {}).get("type") == "commandExecution"]
        assert all("/.codex/memories" not in command and str(ROOT) not in command for command in commands)
        assert case["request"] == next(r["params"]["item"]["content"][0]["text"] for r in rows
                                      if r.get("params", {}).get("item", {}).get("type") == "userMessage")
        context = load(run / "context.json")
        assert context["primary_task"] == trial["observed_route"]
        assert context["primary_task"] == case["expected_task"]
        if case["id"] == "I09":
            assert context["pipeline"] == ["structural-editor", "language-editor"]
        assert trial["tested_build"] in record["tested_bundles"]
        assert load(run / "audit.json")["result"] == trial["delivery"]
        candidate = run / "candidate.md"
        if case["id"] in {"I05", "I09"}:
            before, after = [(run / n).read_bytes().decode() for n in ("original.md", "candidate.md")]
            section = "Discussion" if case["id"] == "I05" else "讨论"
            i, j = section_span(before, section)
            k, l = section_span(after, section)
            assert before[:i] == after[:k] and before[j:] == after[l:] and before != after
        else:
            assert not candidate.exists()
        if (run / "source-evidence.json").exists():
            ledger = [json.loads(line) for line in (run / "evidence-ledger.jsonl").read_text().splitlines()]
            verify_quotes(load(run / "source-evidence.json"), ledger)
    for key in ("native_word_zotero", "published_comparison", "corpus"):
        assert sha(ROOT / record[key]["path"]) == record[key]["sha256"]
    word_path = ROOT / record["native_word_zotero"]["path"]
    word = load(word_path)
    assert all(word["checks"].values()) and len(word["checks"]) == 14
    for name, digest in word["files_sha256"].items():
        assert sha(word_path.parent / name) == digest
    verify_run((ROOT / record["published_comparison"]["path"]).parent / "apling-v61ry_se",
               record["prior_to_comparison_seal"])
    control = record["single_file_control"]
    case = next(c for c in suite["controls"] if c["id"] == control["id"])
    assert control["new_files"] == 1 and control["input_unchanged"] and control["installed_tree_unchanged"]
    assert sha(ROOT / control["report_path"]) == control["report_sha256"]
    assert sha(ROOT / control["host_log"]) == control["host_log_sha256"]
    events = [json.loads(line) for line in (ROOT / control["host_log"]).read_text().splitlines()]
    assert events[0]["installed_skills"] == expected_skills
    assert events[-1]["params"]["turn"]["status"] == "completed"
    assert case["request"] == next(e["params"]["item"]["content"][0]["text"] for e in events
                                  if e.get("params", {}).get("item", {}).get("type") == "userMessage")
    return len(record["trials"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--records-only", action="store_true", help="Verify the retained records without old installer files")
    mode.add_argument("--archive-root", type=Path, default=ROOT, help="Root containing the original installer paths in results.json")
    args = parser.parse_args()
    try:
        count = verify(args.archive_root, records_only=args.records_only)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Replay failed: {error}\n")
    print(f"Verified {count} installed-project trial records.")
    print("Historical installer bytes: not checked." if args.records_only else "Verified historical installer checksums.")
