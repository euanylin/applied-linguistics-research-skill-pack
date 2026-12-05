"""Collect repeated, masked reviews of synthetic manuscripts with equal read-only tools."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile

from run_method_review_pairs import COMMON, ROOT, checksum

CASES = ROOT / "tests/cases/scoped-review-pairs.json"
INSTRUCTIONS = (
    "Review only draft.md and source.md in the current synthetic project. "
    "The scripts/ directory contains local Python helpers available for the review. "
    "Use read-only shell commands in this project as needed. Do not search for additional "
    "instructions, use the network, edit files, or report process or evaluation details. "
    "Return the author's requested report in chat."
)


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def collect(archive, output, model):
    output.mkdir(parents=True, exist_ok=False)
    cases = json.loads(CASES.read_bytes())["cases"]
    conditions = [(case, arm, repeat) for case in cases for arm in ("rules", "baseline")
                  for repeat in (1, 2)]
    random.SystemRandom().shuffle(conditions)
    with tempfile.TemporaryDirectory(prefix="apling-scoped-") as temporary:
        scratch = Path(temporary)
        subprocess.run([sys.executable, str(archive), "--project", str(scratch)], check=True)
        installed = scratch / ".agents/skills/applied-linguistics-research"
        rules = "\n\n".join((installed / name).read_text(encoding="utf-8") for name in COMMON)
        (output / "rules.txt").write_text(rules, encoding="utf-8")
        command = ["codex", "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                   "--enable", "skip_host_skill_discovery", "--disable", "plugins", "--disable", "multi_agent",
                   "--sandbox", "read-only", "--model", model, "-c", 'model_reasoning_effort="medium"',
                   "-c", 'web_search="disabled"', "-c", 'approval_policy="never"', "-c", "project_doc_max_bytes=0",
                   "-c", "developer_instructions=" + json.dumps(INSTRUCTIONS), "--json", "-"]
        save(output / "design.json", {
            "cases_sha256": checksum(CASES.read_bytes()), "installer_sha256": checksum(archive.read_bytes()),
            "cli": subprocess.check_output(["codex", "--version"], text=True).strip(), "command": command,
            "rules": COMMON, "rules_text_sha256": checksum(rules.encode()),
            "repeats_per_arm_per_case": 2, "report_source": "Codex final chat response",
            "tools": {p.name: checksum(p.read_bytes()) for p in sorted((installed / "scripts").glob("*.py"))},
        })
        masked = output / "reports"
        masked.mkdir()
        key = {}
        for index, (case, arm, repeat) in enumerate(conditions, 1):
            key[f"review-{index}"] = {"case": case["id"], "arm": arm, "repeat": repeat}
        save(output / "condition-key.json", key)

        def run_trial(item):
            label, (case, arm, _) = item
            with tempfile.TemporaryDirectory(prefix="apling-reader-") as directory:
                project = Path(directory)
                for name, content in case["files"].items():
                    (project / name).write_text(content, encoding="utf-8")
                shutil.copytree(installed / "scripts", project / "scripts")
                prompt = (rules + "\n\n" if arm == "rules" else "") + case["request"]
                raw = output / label
                raw.mkdir()
                with (raw / "events.jsonl").open("wb") as events, (raw / "stderr.txt").open("wb") as stderr:
                    result = subprocess.run([*command[:-1], "-o", str(raw / "final.md"), "-"],
                                            cwd=project, input=prompt.encode(), stdout=events, stderr=stderr,
                                            timeout=500)
                events = [json.loads(line) for line in (raw / "events.jsonl").read_bytes().splitlines() if line]
                if result.returncode or not events or events[-1]["type"] != "turn.completed":
                    raise RuntimeError(f"Uncompleted session: {label}. Inspect its event and stderr files.")
                report = (raw / "final.md").read_bytes()
                if not report.strip():
                    raise ValueError(f"Empty report: {label}")
                for name, content in case["files"].items():
                    if (project / name).read_bytes() != content.encode():
                        raise ValueError(f"Input changed: {label}/{name}")
                (masked / f"{label}.md").write_bytes(report)
                tools = [e["item"] for e in events if e["type"] == "item.completed"
                         and e["item"]["type"] == "command_execution"]
                save(raw / "receipt.json", {"report_sha256": checksum(report),
                     "prompt_sha256": checksum(prompt.encode()), "inputs_unchanged": True,
                     "commands": [{"command": t["command"], "exit_code": t.get("exit_code")} for t in tools]})
                print(f"Saved {label}", flush=True)

        with ThreadPoolExecutor(max_workers=3) as workers:
            list(workers.map(run_trial, zip(key, conditions)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New directory outside the trial projects")
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    collect(args.archive.resolve(), args.output.resolve(), args.model)
