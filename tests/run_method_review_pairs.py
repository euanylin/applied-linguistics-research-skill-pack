"""Collect masked synthetic methodology reviews in independent, read-only Codex sessions."""
import argparse
import hashlib
import json
import random
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests/cases/method-review-pairs.json"
COMMON = ["skills/methodology-reviewer/SKILL.md", "references/workflow.md",
          "references/protocol.md", "references/research-reporting.md"]


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def review_prompt(read_rule, request, case, use_skill):
    rules = []
    if use_skill:
        rules = [*COMMON, case["rule"]]
        if case["id"] == "P-MX":
            rules += ["references/methods/quantitative.md", "references/methods/qualitative.md"]
    parts = [read_rule(path) for path in rules]
    return rules, "\n\n".join([*parts, request, case["input"]])


def collect(output, model, archive, case_path=CASES):
    case_bytes = case_path.read_bytes()
    suite = json.loads(case_bytes)
    output.mkdir(parents=True, exist_ok=False)
    conditions = [(case, use_skill) for case in suite["cases"] for use_skill in (True, False)]
    random.SystemRandom().shuffle(conditions)
    key = {}
    with ZipFile(archive) as package, tempfile.TemporaryDirectory(prefix="apling-paired-") as empty:
        def read_rule(path):
            return package.read("payload/" + path).decode()

        command = ["codex", "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                   "--enable", "skip_host_skill_discovery", "--disable", "plugins",
                   "--disable", "multi_agent", "--disable", "shell_tool", "--disable", "unified_exec",
                   "--sandbox", "read-only", "--model", model, "-c", 'model_reasoning_effort="medium"',
                   "-c", 'web_search="disabled"', "-c", 'project_doc_max_bytes=0',
                   "-c", 'developer_instructions="This is a text-only evaluation. Answer the final manuscript review request in chat. Do not call any tools, search for skills, ask questions or write files. All applicable materials are already in the prompt. Omit process commentary and condition identifiers."',
                   "-c", f'projects.{json.dumps(empty)}.trust_level="untrusted"', "--json", "-"]
        for number, (case, use_skill) in enumerate(conditions, 1):
            rules, prompt = review_prompt(read_rule, suite["request"], case, use_skill)
            result = subprocess.run(command, cwd=empty, input=prompt, text=True, capture_output=True,
                                    timeout=240)
            events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
            if result.returncode or not events or events[-1]["type"] != "turn.completed":
                errors = [e.get("message") or e.get("error") for e in events
                          if e["type"] in {"error", "turn.failed"}]
                raise RuntimeError(f"Model session did not complete: {errors or result.stderr[-1200:]}")
            items = [e["item"] for e in events if e["type"] == "item.completed"]
            # CLI 0.157.1 emits a notice for the skill-discovery switch on otherwise successful turns.
            notices = [item.get("message", "") for item in items if item["type"] == "error"]
            if any(not notice.startswith("Under-development features enabled: skip_host_skill_discovery.")
                   for notice in notices):
                raise RuntimeError(f"Unexpected CLI error items: {notices}")
            unexpected = {item["type"] for item in items} - {"agent_message", "reasoning", "user_message", "error"}
            if unexpected:
                raise RuntimeError(f"Unexpected events invalidated the comparison: {sorted(unexpected)}")
            report = "\n\n".join(item["text"] for item in items if item["type"] == "agent_message").strip()
            if not report:
                raise RuntimeError("Empty model report")
            label = f"review-{number}"
            data = (report + "\n").encode()
            (output / f"{label}.md").write_bytes(data)
            key[label] = {"case": case["id"], "rules": rules, "prompt_sha256": checksum(prompt.encode()),
                          "report_sha256": checksum(data), "cli_notices": notices}
            print(f"{label} saved", flush=True)
    record = {"model_requested": model, "effort": "medium", "cli": subprocess.check_output(
        ["codex", "--version"], text=True).strip(), "cases_sha256": checksum(case_bytes),
        "archive_sha256": checksum(archive.read_bytes()), "reviews": key}
    (output / "condition-key.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New directory for reports and condition key")
    parser.add_argument("--model", required=True)
    parser.add_argument("--archive", required=True, type=Path, help="Reviewed pack supplying the treatment text")
    parser.add_argument("--cases", type=Path, default=CASES, help="Frozen paired-review case file")
    args = parser.parse_args()
    collect(args.output.resolve(), args.model, args.archive, args.cases)
